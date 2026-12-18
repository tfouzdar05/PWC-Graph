"""Dev-only sampling profiler (PROFILE_SAMPLE=1): py-spy needs ptrace rights, this does not. Aggregates, per process, the
innermost project frame of every thread every 5 ms and dumps top entries to /tmp/prof_<pid>.txt every 10 s."""
import collections
import os
import sys
import threading
import time


def start():
    counts, total = collections.Counter(), [0]

    def loop():
        me = threading.get_ident(); last = time.time()
        while True:
            time.sleep(0.005)
            for tid, fr in sys._current_frames().items():
                if tid == me:
                    continue
                stack, f = [], fr
                while f:
                    stack.append(f"{os.path.basename(f.f_code.co_filename)}:{f.f_code.co_name}"); f = f.f_back
                if stack[0].startswith(("selectors", "threading.py:wait", "queue.py", "base_events.py:_run_once", "thread.py:_worker")) and not any("src" in x for x in []):
                    continue  # idle thread
                total[0] += 1
                seen = set()
                for s in stack:
                    if s not in seen:
                        seen.add(s); counts[s] += 1
            if time.time() - last > 10:
                last = time.time()
                with open(f"/tmp/prof_{os.getpid()}.txt", "w") as fh:
                    fh.write(f"busy samples {total[0]}\n")
                    for k, v in counts.most_common(45):
                        fh.write(f"{100 * v / max(total[0], 1):5.1f}% {k}\n")
    threading.Thread(target=loop, daemon=True).start()
