"""Discrete-event simulation of client retries against one overloaded service.

Standard library only. The model:

* One queue feeding WORKERS workers, first in first out unless lifo is set. Service times are exponential.
  Normal capacity is CAPACITY requests/s.
* A trigger cuts capacity to TRIGGER_FACTOR for `trigger` seconds, then
  capacity goes back to normal. Everything after that is self-inflicted.
* A client gives up on an attempt after TIMEOUT seconds. The server is not
  told, so it still does the work (unless a shedding policy skips it).
* A failed attempt may be retried, up to `attempts` attempts in total.
"""
import heapq
import random
from collections import deque
from dataclasses import dataclass

CAPACITY = 1000.0      # requests/s
WORKERS = 10
TIMEOUT = 1.0          # s
TRIGGER_AT = 20.0      # s
TRIGGER_FACTOR = 0.1   # capacity left during the trigger


@dataclass(frozen=True)
class Config:
    load: float = 0.6            # fresh requests as a fraction of capacity (open loop)
    attempts: int = 3            # total attempts per request, including the first
    base: float = 0.0            # first backoff in s, doubles each time; 0 = retry at once
    jitter: str = "full"         # full: 0 to backoff; equal: half to all of it; none: exactly it
    budget: float | None = None  # retries earned per request, e.g. 0.1
    budget_from: str = "fresh"   # what earns them: every "fresh" request or only a "success"
    lifo: bool = False           # serve the newest waiting request first
    queue_limit: int | None = None   # reject when this many are waiting
    drop_after: float | None = None  # skip work that has waited longer than this
    trigger: float = 10.0        # s
    horizon: float = 150.0       # s
    clients: int | None = None   # closed loop: this many clients, one request each
    think: float = 1.0           # closed loop: mean pause between requests, s
    seed: int = 1


class Request:
    __slots__ = ("born", "tries", "done")

    def __init__(self, born):
        self.born, self.tries, self.done = born, 0, False


class Attempt:
    __slots__ = ("req", "sent", "over")

    def __init__(self, req, sent):
        self.req, self.sent, self.over = req, sent, False


def run(cfg):
    """Return per-second series: fresh, sent, ok (by finish time), failed, queue."""
    rng = random.Random(cfg.seed)
    n = int(cfg.horizon)
    out = {k: [0] * n for k in ("fresh", "sent", "ok", "failed", "wasted", "rejected", "queue")}
    heap, seq = [], 0
    queue, busy = deque(), 0
    tokens, token_cap = 0.0, 100.0
    trigger_end = TRIGGER_AT + cfg.trigger
    mean = WORKERS / CAPACITY

    def push(t, kind, obj=None):
        nonlocal seq
        seq += 1
        heapq.heappush(heap, (t, seq, kind, obj))

    def count(key, t):
        out[key][int(t)] += 1

    def start_work(t):
        nonlocal busy
        while busy < WORKERS and queue:
            a = queue.pop() if cfg.lifo else queue.popleft()
            if cfg.drop_after is not None and t - a.sent > cfg.drop_after:
                fail(a, t)      # the server says no, so the client hears at once
                continue
            slow = TRIGGER_AT <= t < trigger_end
            busy += 1
            push(t + rng.expovariate(1 / mean) / (TRIGGER_FACTOR if slow else 1), "finish", a)

    def earn():
        nonlocal tokens
        if cfg.budget is not None:
            tokens = min(token_cap, tokens + cfg.budget)

    def finished(req, t, ok):
        count("ok" if ok else "failed", t)
        if ok and cfg.budget_from == "success":
            earn()
        if cfg.clients:
            push(t + rng.expovariate(1 / cfg.think), "fresh")

    def fail(a, t):
        nonlocal tokens
        if a.over:
            return
        a.over = True
        req = a.req
        allowed = req.tries < cfg.attempts
        if allowed and cfg.budget is not None:
            allowed = tokens >= 1
            if allowed:
                tokens -= 1
        if not allowed:
            finished(req, t, False)
            return
        delay = cfg.base * 2 ** (req.tries - 1)
        low = {"full": 0, "equal": delay / 2, "none": delay}[cfg.jitter]
        push(t + (rng.uniform(low, delay) if low < delay else delay), "send", req)

    def send(req, t):
        req.tries += 1
        count("sent", t)
        a = Attempt(req, t)
        if cfg.queue_limit is not None and len(queue) >= cfg.queue_limit:
            count("rejected", t)
            fail(a, t)
            return
        queue.append(a)
        push(t + TIMEOUT, "timeout", a)
        start_work(t)

    if cfg.clients:
        for _ in range(cfg.clients):
            push(rng.expovariate(1 / cfg.think), "fresh")
    else:
        push(rng.expovariate(cfg.load * CAPACITY), "fresh")
    for s in range(n):
        push(float(s), "sample", s)

    while heap:
        t, _, kind, obj = heapq.heappop(heap)
        if t >= cfg.horizon:
            break
        if kind == "fresh":
            count("fresh", t)
            if cfg.budget_from == "fresh":
                earn()
            if not cfg.clients:
                push(t + rng.expovariate(cfg.load * CAPACITY), "fresh")
            send(Request(t), t)
        elif kind == "send":
            send(obj, t)
        elif kind == "timeout":
            fail(obj, t)
        elif kind == "finish":
            busy -= 1
            if obj.over:
                count("wasted", t)
            else:
                obj.over = True
                finished(obj.req, t, True)
            start_work(t)
        else:
            out["queue"][obj] = len(queue)
    return out


def recovery_time(out, cfg):
    """Seconds from the end of the trigger until 5 straight seconds in which at
    least 95% of finished requests succeeded. None if that never happens."""
    end = int(TRIGGER_AT + cfg.trigger)
    good = 0
    for s in range(end, int(cfg.horizon)):
        ok, bad = out["ok"][s], out["failed"][s]
        good = good + 1 if ok and ok >= 0.95 * (ok + bad) else 0
        if good == 5:
            return s - 4 - end
    return None


def tail(out, key, seconds=30):
    return sum(out[key][-seconds:]) / seconds
