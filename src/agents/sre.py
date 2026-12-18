"""Agent 2 - SRE: continuous health-check + circuit breaker.
Acts ONLY from a pre-approved runbook (bounded, reversible, logged); anything unresolved goes to the RCA agent."""
import json
import threading
import time
import uuid
from ..config import HP, DEFAULT_MAX_HOPS
from .. import telemetry, shared

P95_LIMIT_MS = 2500.0
WINDOW, MIN_SAMPLES = 20, 5
RUNBOOK = {  # alert -> ordered pre-approved actions
    "latency_p95": ["throttle_hops", "open_breaker"],
    "llm_429": ["fallback_model"],
    "cosmos_throttle": ["throttle_hops"],
}


class SREAgent:
    """Single logical SRE per service. With Redis, any number of API workers share control state (breaker, max_hops,
    fallback, active alerts) and exactly one worker (the leader, via a short Redis lease) runs the health check."""

    def __init__(self):
        self.lock = threading.RLock()
        self._lid = uuid.uuid4().hex
        self._last_load = 0.0
        self.reset()

    @property
    def r(self):
        return shared.redis_client()

    def reset(self):
        self.breaker, self.opened_at = "closed", None
        self.fallback_model = False
        self._local_err = {"429": 0, "cosmos_429": 0}
        self.active = {}  # alert -> {"stage": idx, "since": ts, "tried": [...]}
        self.base_hops = DEFAULT_MAX_HOPS
        self.cool_down_s = 30.0
        self.fresh_after = 0.0  # traces older than the last recovery are stale evidence
        self._last_load = 0.0
        r = self.r
        if r:
            for k in list(r.scan_iter("sre:*")):
                r.delete(k)

    # ---- shared control state
    def _save(self):
        r = self.r
        if not r:
            return
        try:
            r.set("sre:control", json.dumps({"breaker": self.breaker, "opened_at": self.opened_at, "fallback_model": self.fallback_model,
                                             "active": self.active, "fresh_after": self.fresh_after, "max_hops": HP.max_hops}))
        except Exception:
            shared.mark_down()

    def sync(self, force=False):
        """Pull control state published by the leader (throttled to 10 Hz per process)."""
        r = self.r
        if not r or (not force and time.monotonic() - self._last_load < 0.1):
            return
        self._last_load = time.monotonic()
        try:
            raw = r.get("sre:control")
        except Exception:
            shared.mark_down(); return
        if raw:
            d = json.loads(raw)
            self.breaker, self.opened_at, self.fallback_model = d["breaker"], d["opened_at"], d["fallback_model"]
            self.active, self.fresh_after = d["active"], d["fresh_after"]
            HP.max_hops = d["max_hops"]

    def _is_leader(self) -> bool:
        r = self.r
        if not r:
            return True
        try:
            if r.set("sre:leader", self._lid, nx=True, px=5000):
                return True
            if r.get("sre:leader") == self._lid.encode():
                r.pexpire("sre:leader", 5000)
                return True
        except Exception:
            shared.mark_down(); return True  # Redis hiccup: act locally rather than leave the service unsupervised
        return False

    # ---- signals fed by the pipeline
    @property
    def errors(self):
        r = self.r
        if r:
            try:
                v = r.mget("sre:err:429", "sre:err:cosmos_429")
                return {"429": int(v[0] or 0), "cosmos_429": int(v[1] or 0)}
            except Exception:
                shared.mark_down()
        return self._local_err

    def record_error(self, kind):
        r = self.r
        if r:
            try:
                r.incr(f"sre:err:{kind}"); return
            except Exception:
                shared.mark_down()
        with self.lock:
            self._local_err[kind] = self._local_err.get(kind, 0) + 1

    def _reset_errors(self):
        r = self.r
        if r:
            try:
                r.delete("sre:err:429", "sre:err:cosmos_429")
            except Exception:
                shared.mark_down()
        self._local_err = {k: 0 for k in self._local_err}

    def allow_request(self) -> bool:
        self.sync()
        if self.breaker == "open":  # open breaker admits probe traffic once the cool-down elapsed (leader moves it to half_open)
            return time.time() - (self.opened_at or 0) > self.cool_down_s
        return True

    # ---- actions (the complete safe-action library)
    def _act(self, name):
        if name == "throttle_hops":
            HP.max_hops = 1
        elif name == "open_breaker":
            self.breaker, self.opened_at = "open", time.time()
        elif name == "fallback_model":
            self.fallback_model = True

    def _restore(self):
        self.fresh_after = time.time()
        HP.max_hops = self.base_hops
        self.fallback_model = False
        if self.breaker != "closed":
            self.breaker = "closed"

    def _log(self, event, data):
        return telemetry.write("sre", {"event": event, **data})

    # ---- health check
    def _p95_since(self, ts=0.0):
        tr = [t for t in telemetry.query("trace", 500) if t["ts"] > max(ts, self.fresh_after) and not t["blocked"] and not t["cache_hit"] and not t["degraded"]]
        if len(tr) < MIN_SAMPLES:
            return None, len(tr)
        lat = sorted(t["total_ms"] for t in tr[-WINDOW:])
        p95 = lat[min(len(lat) - 1, int(round(0.95 * (len(lat) - 1))))]
        # require a sustained breach (>=3 over-limit samples) so one outlier cannot trip the runbook
        return (p95 if sum(x > P95_LIMIT_MS for x in lat) >= 3 or p95 <= P95_LIMIT_MS else P95_LIMIT_MS), len(tr)

    def health(self):
        self.sync()
        p95, n = self._p95_since(0.0)
        return {"p95_ms": p95, "n": n, "breaker": self.breaker, "max_hops": HP.max_hops,
                "fallback_model": self.fallback_model, "errors": dict(self.errors)}

    def _step(self, alert, st, h):
        """Apply next runbook action (or escalate when the runbook is exhausted)."""
        actions = RUNBOOK[alert]
        nxt = st["stage"] + 1
        if nxt < len(actions):
            self._act(actions[nxt]); st.update(stage=nxt, since=time.time()); st["tried"].append(actions[nxt])
            self._reset_errors()
            self._log("action", {"alert": alert, "action": actions[nxt], "health": h})
            telemetry.write("alert", {"alert": alert, "metric": h, "action": actions[nxt]})
            self._save()  # publish immediately: a slow RCA or a lease hand-over must never replay this action
            if actions[nxt] == "open_breaker" and not st["escalated"]:  # shed traffic gives no further samples to judge -> hand off now
                st["escalated"] = True
                self._escalate(alert, h, st)
        elif not st["escalated"]:
            st["escalated"] = True
            self._escalate(alert, h, st)

    def tick(self):
        with self.lock:
            if not self._is_leader():
                self.sync(force=True)
                return self.health()
            self.sync(force=True)
            if self.breaker == "open" and time.time() - (self.opened_at or 0) > self.cool_down_s:
                self.breaker = "half_open"; self._log("breaker_half_open", {})
            h = self.health()
            checks = {
                "latency_p95": lambda st: self._p95_since(st["since"] if st else 0.0)[0],
                "llm_429": None, "cosmos_throttle": None,
            }
            # latency alert: fire on the window; once active judge only post-action traces (confirm-and-close)
            st = self.active.get("latency_p95")
            p95 = checks["latency_p95"](st)
            if st is None:
                if p95 is not None and p95 > P95_LIMIT_MS:
                    self.active["latency_p95"] = st = {"stage": -1, "since": 0.0, "tried": [], "escalated": False}
                    self._step("latency_p95", st, h)
            elif p95 is not None:
                if p95 > P95_LIMIT_MS:
                    self._step("latency_p95", st, h)
                elif p95 < 0.6 * P95_LIMIT_MS and self.breaker != "open":
                    self._restore(); self._log("resolved", {"alert": "latency_p95", "tried": st["tried"], "p95_ms": p95})
                    self.active.pop("latency_p95")
            # error-count alerts
            for alert, key in (("llm_429", "429"), ("cosmos_throttle", "cosmos_429")):
                st = self.active.get(alert)
                if st is None and self.errors[key] >= 3:
                    self.active[alert] = st = {"stage": -1, "since": 0.0, "tried": [], "escalated": False, "clean": 0}
                    self._step(alert, st, h)
                elif st is not None:
                    if self.errors[key] >= 3:
                        self._step(alert, st, h)
                    else:
                        st["clean"] += 1
                        if st["clean"] >= MIN_SAMPLES * 2:
                            self._restore(); self._log("resolved", {"alert": alert, "tried": st["tried"]}); self.active.pop(alert)
            self._save()
            return h

    def _escalate(self, alert, h, st):
        """Hand off to the RCA agent on its own thread so diagnosis never delays the health check or the lease renewal."""
        from . import rca
        self._save()
        incident = telemetry.write("incident", {"alert": alert, "health": h, "tried": st["tried"], "severity": "high"})
        t = threading.Thread(target=lambda: rca.investigate(incident), daemon=True, name="rca")
        t.start()
        self._rca_thread = t

    def wait_rca(self, timeout=30.0):
        t = getattr(self, "_rca_thread", None)
        if t:
            t.join(timeout)


AGENT = SREAgent()
