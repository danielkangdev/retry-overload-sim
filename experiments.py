"""Run every experiment in the article and write results.json.

    python experiments.py          # all cores
"""
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from sim import Config, recovery_time, run, tail

SEEDS = (1, 2, 3, 4, 5)
HERE = Path(__file__).parent


def measure(job):
    group, label, kw = job
    cfg = Config(**kw)
    out = run(cfg)
    end = int(20 + cfg.trigger)
    ok, failed = tail(out, "ok"), tail(out, "failed")
    # Recovered means it got healthy after the trigger and was still healthy at the end.
    healthy_at_end = ok > 0 and ok >= 0.95 * (ok + failed)
    r = {"group": group, "label": label, "config": kw,
         "recovery": recovery_time(out, cfg) if healthy_at_end else None,
         # Healthy for a while after the trigger, but not at the end.
         "relapsed": recovery_time(out, cfg) is not None and not healthy_at_end,
         # Attempts sent per fresh request while the service was slow.
         "amplification": sum(out["sent"][20:end]) / max(1, sum(out["fresh"][20:end])),
         "fresh": tail(out, "fresh"), "sent": tail(out, "sent"),
         "ok": tail(out, "ok"), "queue_end": out["queue"][-1],
         "ok_total": sum(out["ok"]), "fresh_total": sum(out["fresh"])}
    if group == "timeline" and cfg.seed == 1:
        r["series"] = {k: out[k] for k in ("fresh", "sent", "ok", "queue")}
    return r


def jobs():
    def add(group, label, **kw):
        for s in SEEDS:
            todo.append((group, label, {**kw, "seed": s}))
    todo = []

    # 1. Same service, same trigger, different client and server policies.
    B = dict(load=0.6, trigger=10.0)
    add("timeline", "no retries", **B, attempts=1)
    add("timeline", "retry at once", **B)
    add("timeline", "backoff 0.1s, no jitter", **B, base=0.1, jitter="none")
    add("timeline", "backoff 0.1s + jitter", **B, base=0.1)
    add("timeline", "backoff 1s + jitter", **B, base=1.0)
    add("timeline", "backoff 0.1s + jitter + 10% budget", **B, base=0.1, budget=0.1)
    add("timeline", "backoff 0.1s + jitter, drop after 1s", **B, base=0.1, drop_after=1.0)
    add("timeline", "backoff 0.1s + jitter, drop after 0.5s", **B, base=0.1, drop_after=0.5)
    add("timeline", "backoff 0.1s + jitter, queue limit 200", **B, base=0.1, queue_limit=200)

    # 2. Where is the edge? Load as a fraction of the predicted limit.
    # Predicted limit: load * attempts = capacity, or load * (1 + budget) = capacity.
    for frac in (0.7, 0.8, 0.9, 0.95, 1.05, 1.1, 1.2):
        for n in (2, 3, 4):
            add("edge", f"{n} attempts @{frac}", load=frac / n, attempts=n, base=0.1, horizon=400.0)
        if frac < 1:
            add("edge", f"1 attempts @{frac}", load=frac, attempts=1, horizon=400.0)
            add("edge", f"10% budget @{frac}", load=frac / 1.1, base=0.1, budget=0.1, horizon=400.0)

    # 3. When is a longer backoff enough? Trigger length against first delay.
    for trig in (1, 2, 5, 10, 20):
        for base in (0.1, 1, 5, 10, 20, 40, 80, 160):
            add("delay", f"{trig}/{base}", load=0.6, trigger=float(trig), base=float(base), horizon=700.0)

    # 4. Same healthy load (800/s), open loop against a fixed set of 2,000 clients
    #    that each wait for their own request before pausing 2.5 s and sending another.
    for base in (0.0, 0.1, 0.5, 1.0, 5.0):
        add("open", f"open/{base}", load=0.8, base=base, horizon=300.0)
        add("closed", f"closed/{base}", clients=2000, think=2.5, base=base, horizon=300.0)

    # 5. How early must the server give up?
    for d in (0.25, 0.5, 0.75, 0.9, 0.95, 1.0):
        add("drop", f"drop after {d}s", **B, base=0.1, drop_after=d)
    for q in (50, 200, 500, 750, 900, 1000, 1200):
        add("limit", f"queue limit {q}", **B, base=0.1, queue_limit=q)

    # 6. No cap on attempts, only backoff (the setting used in arXiv 2606.00942).
    for trig in (1, 2, 5, 10):
        for base in (0.1, 1.0, 5.0):
            add("uncapped", f"uncapped {trig}s/{base}", load=0.6, trigger=float(trig), base=base,
                attempts=1000, horizon=300.0)

    # 7. Does the kind of jitter matter once the backoff is long?
    for kind in ("full", "equal", "none"):
        for base in (0.1, 20, 40, 60, 80, 120, 160):
            add("jitter", f"{kind}/{base}", load=0.6, trigger=10.0, base=float(base), jitter=kind, horizon=700.0)

    # 8. Newest first instead of oldest first.
    for load in (0.6, 0.8, 0.95):
        add("lifo", f"lifo load {load}", load=load, trigger=10.0, base=0.1, lifo=True, horizon=400.0)

    # 9. A retry budget earned by every request, or only by successful ones, in a long slowdown.
    for source in ("fresh", "success"):
        add("budget", f"earned by {source}", load=0.6, trigger=60.0, base=0.1, budget=0.1, budget_from=source,
            horizon=400.0)
    return todo


if __name__ == "__main__":
    with ProcessPoolExecutor() as pool:
        rows = list(pool.map(measure, jobs(), chunksize=1))
    (HERE / "results.json").write_text(json.dumps(rows), encoding="utf-8")
    print(len(rows), "runs")
