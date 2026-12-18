"""Optional shared backend (Redis) used to make several API worker processes behave as one service:
semantic cache, telemetry stream, and SRE control state. Absent Redis, every consumer falls back to process-local state."""
import os

import time

_client = None
_tried = False
_down_until = 0.0
RETRY_AFTER_S = 5.0


def mark_down():
    """A Redis call failed: stop using it for RETRY_AFTER_S so requests degrade to process-local state instead of
    paying a connect timeout each time (then probe again)."""
    global _tried, _client, _down_until
    _down_until = time.monotonic() + RETRY_AFTER_S
    _tried, _client = False, None


def redis_client():
    global _client, _tried
    if time.monotonic() < _down_until:
        return None
    if not _tried:
        _tried = True
        try:
            import redis
            c = redis.Redis.from_url(os.getenv("REDIS_URL", "redis://localhost:6379"), socket_connect_timeout=0.3, socket_timeout=2.0)
            c.ping()
            _client = c
        except Exception:
            _client = None
    return _client


def reset():
    global _client, _tried, _down_until
    _client, _tried, _down_until = None, False, 0.0
