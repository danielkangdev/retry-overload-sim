"""Print the numbers used in the article from results.json."""
import json
from collections import defaultdict
from pathlib import Path

rows = json.loads((Path(__file__).parent / "results.json").read_text(encoding="utf-8"))
g = defaultdict(lambda: defaultdict(list))
for r in rows:
    g[r["group"]][(r["label"], r["config"].get("load"))].append(r)


def span(v):
    return f"{min(v):.0f}-{max(v):.0f}"


def rec(rs):
    v = [r["recovery"] for r in rs]
    ok = [x for x in v if x is not None]
    return f"{len(ok)}/{len(v)}" + (f" in {min(ok)}-{max(ok)}s" if ok else "")


for name in ("timeline", "open", "closed", "drop", "limit", "edge", "uncapped", "jitter", "lifo", "budget"):
    print("==", name)
    for (label, _), rs in g[name].items():
        print(f"{label:42} recovered {rec(rs):18} last 30s: sent {span([r['sent'] for r in rs]):>10}/s"
              f" ok {span([r['ok'] for r in rs]):>9}/s fresh {span([r['fresh'] for r in rs])}"
              f" queue {span([r['queue_end'] for r in rs])}"
              f" relapsed {sum(r['relapsed'] for r in rs)}/{len(rs)}"
              f" sent per request while slow {min(r['amplification'] for r in rs):.2f}-{max(r['amplification'] for r in rs):.2f}")
print("== delay (rows trigger s, cols base s; seeds recovered / max recovery s)")
by = defaultdict(dict)
for (label, _), rs in g["delay"].items():
    t, b = label.split("/")
    ok = [r["recovery"] for r in rs if r["recovery"] is not None]
    by[t][b] = f"{len(ok)}/{max(ok) if ok else '-'}"
for t, d in by.items():
    print(f"{t:>5}", "  ".join(f"{b}:{v}" for b, v in d.items()))
