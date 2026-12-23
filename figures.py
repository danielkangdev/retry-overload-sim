"""Draw the article figures as SVG from results.json. Standard library only."""
import json
from pathlib import Path

from sim import Config, run

HERE = Path(__file__).parent
BLUE, INK, MUTED, GRID, BG = "#257de0", "#191919", "#666666", "#e7e7e7", "#ffffff"
rows = json.loads((HERE / "results.json").read_text(encoding="utf-8"))


def text(x, y, s, size=13, fill=INK, anchor="start", weight=400):
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" '
            f'text-anchor="{anchor}" font-weight="{weight}">{s}</text>')


def save(name, w, h, title, parts):
    (HERE / name).write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
        f'role="img" aria-label="{title}" font-family="system-ui, Segoe UI, Arial, sans-serif">'
        f'<rect width="{w}" height="{h}" fill="{BG}"/>' + "".join(parts) + "</svg>\n", encoding="utf-8")


def timeline():
    panels = [
        ("no retries", "No retries"),
        ("backoff 0.1s + jitter", "3 attempts, backoff from 0.1 s"),
        ("backoff 1s + jitter", "3 attempts, backoff from 1 s"),
        ("backoff 0.1s + jitter + 10% budget", "+ retry budget of 10%"),
        ("backoff 0.1s + jitter, drop after 1s", "+ server drops work after 1.0 s"),
        ("backoff 0.1s + jitter, drop after 0.5s", "+ server drops work after 0.5 s"),
    ]
    series = {r["label"]: r["series"]["ok"] for r in rows if "series" in r}
    t0, t1, top = 10, 70, 1100
    pw, ph, gx, gy, left, y0 = 250, 130, 34, 62, 52, 92
    p = [text(left, 26, "Requests answered in time, per second", 17, weight=600),
         text(left, 47, "600 new requests/s, capacity 1,000/s. Capacity falls to 100/s for 10 s (shaded), then fully returns.",
              13, MUTED)]
    for i, (label, name) in enumerate(panels):
        x, y = left + (i % 3) * (pw + gx), y0 + (i // 3) * (ph + gy)
        fx = lambda t: x + (t - t0) / (t1 - t0) * pw
        fy = lambda v: y + ph - v / top * ph
        p.append(text(x, y - 9, name, 13, weight=600))
        p.append(f'<rect x="{fx(20):.1f}" y="{y}" width="{fx(30) - fx(20):.1f}" height="{ph}" fill="#f1f1f1"/>')
        for v in (0, 500, 1000):
            p.append(f'<line x1="{x}" x2="{x + pw}" y1="{fy(v):.1f}" y2="{fy(v):.1f}" stroke="{GRID}"/>')
            if i % 3 == 0:
                p.append(text(x - 8, fy(v) + 4, f"{v:,}", 12, MUTED, "end"))
        for t in (20, 30, 50, 70):
            p.append(text(fx(t), y + ph + 17, f"{t} s" if t == 70 else t, 12, MUTED, "middle"))
        # Each value covers one second, so draw it at the middle of that second.
        pts = " ".join(f"{fx(s + .5):.1f},{fy(series[label][s]):.1f}" for s in range(t0, t1))
        p.append(f'<polyline points="{pts}" fill="none" stroke="{BLUE}" stroke-width="2" stroke-linejoin="round"/>')
    save("fig-timeline.svg", 890, 440, "Requests answered in time under six retry policies", p)


def delay():
    trigs, bases = (1, 2, 5, 10, 20), ("0.1", "1", "5", "10", "20", "40", "80", "160")
    cell = {}
    for r in rows:
        if r["group"] == "delay":
            cell.setdefault(r["label"], []).append(r["recovery"])
    left, y0, cw, ch = 150, 112, 84, 44
    p = [text(24, 26, "Does a longer backoff rescue the service?", 17, weight=600),
         text(24, 47, "3 attempts, full jitter, 600 new requests/s. Blue cells recovered in all 5 runs, with the slowest recovery time. Others never did.",
              13, MUTED),
         text(left, 82, "First backoff (upper limit, before jitter)", 12, MUTED)]
    for j, b in enumerate(bases):
        p.append(text(left + j * cw + cw / 2, 102, f"{b} s", 12, MUTED, "middle"))
    for i, t in enumerate(trigs):
        y = y0 + i * ch
        p.append(text(left - 12, y + ch / 2 + 4, f"{t} s slowdown", 12, MUTED, "end"))
        for j, b in enumerate(bases):
            v = cell[f"{t}/{b}"]
            good = [x for x in v if x is not None]
            assert len(good) in (0, len(v)), "mixed cell: change the caption"
            x = left + j * cw
            p.append(f'<rect x="{x + 1}" y="{y + 1}" width="{cw - 2}" height="{ch - 2}" rx="4" '
                     f'fill="{BLUE if good else "#f1f1f1"}"/>')
            label = ("at once" if max(good) == 0 else f"{max(good)} s") if good else "stuck"
            p.append(text(x + cw / 2, y + ch / 2 + 4, label, 13, "#ffffff" if good else MUTED, "middle",
                          600 if good else 400))
    save("fig-backoff-length.svg", 850, 350, "Recovery by slowdown length and first backoff", p)


def relapse():
    panels = (("none", "No jitter: exactly 80 s"), ("equal", "Equal jitter: 40 to 80 s"), ("full", "Full jitter: 0 to 80 s"))
    t0, t1, top, left, y0, pw, ph, gx = 10, 190, 1100, 52, 92, 250, 130, 34
    p = [text(left, 26, "Requests answered in time, per second", 17, weight=600),
         text(left, 47, "3 attempts, first backoff 80 s. Capacity falls to 100/s for 10 s (shaded). One run each.", 13, MUTED)]
    for i, (kind, name) in enumerate(panels):
        ok = run(Config(load=0.6, trigger=10.0, base=80.0, jitter=kind, horizon=200.0))["ok"]
        x = left + i * (pw + gx)
        fx = lambda t: x + (t - t0) / (t1 - t0) * pw
        fy = lambda v: y0 + ph - v / top * ph
        p.append(text(x, y0 - 9, name, 13, weight=600))
        p.append(f'<rect x="{fx(20):.1f}" y="{y0}" width="{fx(30) - fx(20):.1f}" height="{ph}" fill="#f1f1f1"/>')
        for v in (0, 500, 1000):
            p.append(f'<line x1="{x}" x2="{x + pw}" y1="{fy(v):.1f}" y2="{fy(v):.1f}" stroke="{GRID}"/>')
            if i == 0:
                p.append(text(x - 8, fy(v) + 4, f"{v:,}", 12, MUTED, "end"))
        for t in (30, 100, 180):
            p.append(text(fx(t), y0 + ph + 17, f"{t} s" if t == 180 else t, 12, MUTED, "middle"))
        pts = " ".join(f"{fx(s + .5):.1f},{fy(ok[s]):.1f}" for s in range(t0, t1))
        p.append(f'<polyline points="{pts}" fill="none" stroke="{BLUE}" stroke-width="2" stroke-linejoin="round"/>')
    save("fig-jitter.svg", 890, 250, "Requests answered in time with three kinds of jitter", p)


timeline()
relapse()
delay()
