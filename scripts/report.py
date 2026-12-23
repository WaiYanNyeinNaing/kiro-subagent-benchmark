#!/usr/bin/env python3
"""Build the one-page benchmark report from a results dir.

  .venv/bin/python scripts/report.py results/<run>            # writes report.html, summary.json, summary.csv, picks.json
  .venv/bin/python scripts/report.py results/<run> --apply    # also writes each picked model into agents/<name>.json

Pick rule per agent: among models whose quality is within 5 points of the best and at least 75%,
choose the lowest credits per task; ties go to the faster model. If none reach 75%, take the best
quality and flag it as weak.
"""
from __future__ import annotations

import csv
import html
import json
import math
import sys
from collections import defaultdict
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parent.parent
MIN_Q, TOLERANCE = 0.75, 0.05


def load(run: Path) -> list[dict]:
    return [json.loads(l) for l in (run / "results.jsonl").read_text().splitlines() if l.strip()]


def aggregate(rows: list[dict]) -> dict:
    g = defaultdict(list)
    for r in rows:
        g[(r["agent"], r["model"])].append(r)
    cells = {}
    for (ag, m), rs in g.items():
        cells[(ag, m)] = {"agent": ag, "model": m, "runs": len(rs),
                          "quality": mean(r["quality"] for r in rs),
                          "pass_rate": mean(r["passed"] for r in rs),
                          "credits": mean(r["credits"] for r in rs),
                          "wall_s": mean(r["wall_s"] for r in rs),
                          "tool_calls": mean(r["tool_calls"] for r in rs)}
    return cells


def pick(cells: dict, agents: list[str], models: list[str]) -> dict:
    picks = {}
    for ag in agents:
        cs = [cells[(ag, m)] for m in models if (ag, m) in cells]
        if not cs:
            continue
        best = max(c["quality"] for c in cs)
        ok = [c for c in cs if c["quality"] >= max(MIN_Q, best - TOLERANCE)]
        weak = not ok
        pool = ok or [c for c in cs if c["quality"] == best]
        p = min(pool, key=lambda c: (c["credits"], c["wall_s"]))
        rest = sorted((c for c in cs if c is not p), key=lambda c: (-c["quality"], c["credits"]))
        picks[ag] = {**p, "weak": weak, "best_quality": best, "runner_up": rest[0]["model"] if rest else None}
    return picks


# ---------- Rendering: Amazon Ergo launch-page style (aboutamazon.com/amazon-ergo) ----------
E = html.escape
CSS = """
:root{--bg:#faf9f5;--ink:#141413;--ink2:#3d3d3a;--mute:#6b6a65;--line:#e6e3d8;--hair:#efede6;--card:#fff;
--acc:#2a78d6;--accbg:#eef4fc;--accdk:#184f95;--grey:#8a8985;--stem:#c9c8c3;--pill:#c7dcf6}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.6 system-ui,-apple-system,'Segoe UI',Roboto,'Helvetica Neue',Arial,sans-serif;
-webkit-font-smoothing:antialiased}
.wrap{max-width:1100px;margin:0 auto;padding:40px 28px 32px}
h1{font-size:34px;font-weight:700;letter-spacing:-.02em;margin:0;line-height:1.15}
.lede{font-size:19px;color:var(--mute);margin:8px 0 14px;max-width:760px}
.tags span{display:inline-block;background:#efede4;color:var(--ink2);font-size:12px;padding:3px 9px;border-radius:4px;margin-right:6px}
h2{font-size:22px;font-weight:700;letter-spacing:-.01em;margin:34px 0 12px}
figure{margin:0 0 20px;background:var(--card);border:1px solid var(--line);border-radius:14px;padding:24px 26px 16px}
figure h3{font-size:17px;font-weight:650;margin:0 0 2px}
.sub{font-size:12.5px;color:var(--mute);margin:0 0 14px}.sub b{color:var(--ink2);font-weight:600}
.cap{font-size:12.5px;color:var(--mute);border-top:1px solid var(--hair);padding-top:11px;margin:14px 0 0}
.cap b{color:var(--ink2);font-weight:600}
/* stat tiles */
.stats{display:grid;grid-template-columns:repeat(4,1fr);border-top:1px solid var(--line);border-bottom:1px solid var(--line)}
.stat{text-align:center;padding:22px 10px 20px;border-left:1px solid var(--line)}.stat:first-child{border-left:0}
.stat .t{font-size:14px;font-weight:650}.stat .n{font-size:44px;font-weight:700;letter-spacing:-.03em;line-height:1.15;margin:6px 0 8px}
.pill{display:inline-block;background:var(--accbg);border:1px solid var(--pill);color:var(--accdk);font-size:12px;font-weight:650;
padding:2px 11px;border-radius:999px;white-space:nowrap}
/* dot-on-stem panels */
.panels{display:grid;grid-template-columns:repeat(4,1fr);gap:26px 22px}
.ph{display:flex;justify-content:space-between;align-items:baseline}.ph b{font-size:13.5px}
.rank{color:var(--acc);font-weight:700;font-size:15px}
.pm{font-size:11px;color:var(--mute);margin:0 0 8px}
.row{display:grid;grid-template-columns:112px 1fr 34px;align-items:center;gap:6px;font-size:11.5px;height:23px;padding:0 4px}
.row.win{background:var(--accbg);border-radius:6px;font-weight:650}
.nm{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.trk{position:relative;height:23px}.trk:before{content:"";position:absolute;left:0;right:0;top:50%;border-top:1px solid var(--hair)}
.stem{position:absolute;left:0;top:50%;height:2px;margin-top:-1px;background:var(--stem)}.win .stem{background:var(--acc)}
.dot{position:absolute;top:50%;width:10px;height:10px;margin:-5px 0 0 -5px;border-radius:50%;background:var(--grey)}
.win .dot{background:var(--acc);width:12px;height:12px;margin:-6px 0 0 -6px}
.val{text-align:right;font-variant-numeric:tabular-nums}
/* horizontal cost/speed bars */
.two{display:grid;grid-template-columns:repeat(3,1fr);gap:28px}
.bt{font-size:13px;font-weight:650;margin:0 0 6px}
.brow{display:grid;grid-template-columns:112px 1fr 44px 56px;align-items:center;gap:8px;font-size:12px;height:24px;padding:0 4px}
.brow.win{background:var(--accbg);border-radius:6px;font-weight:650}
.bar{height:9px;border-radius:2px;background:#b4b3af}.win .bar{background:var(--acc)}
.rel{color:var(--mute);font-size:11px;text-align:right;font-weight:400}
/* table */
.tw{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:12.5px}
th,td{padding:9px 8px;text-align:center;border-bottom:1px solid var(--hair);white-space:nowrap;font-variant-numeric:tabular-nums}
thead th{font-size:11px;font-weight:650;color:var(--ink2);border-bottom:1px solid var(--ink)}
th.cat{text-align:left;font-size:12.5px;color:var(--ink)}td.best{background:var(--accbg);font-weight:700;color:var(--accdk)}
td small{display:block;color:var(--mute);font-size:10.5px;font-weight:400}
.legend{font-size:12px;color:var(--mute);margin-top:10px}.legend i{display:inline-block;width:9px;height:9px;border-radius:50%;margin:0 5px 0 12px;vertical-align:-1px}
.foot{font-size:12px;color:var(--mute);margin-top:22px;border-top:1px solid var(--line);padding-top:12px}
@media (max-width:900px){.panels{grid-template-columns:1fr 1fr}.stats{grid-template-columns:1fr 1fr}.two{grid-template-columns:1fr}}
@media print{body{background:#fff}.wrap{padding:6mm}@page{size:A4;margin:6mm}figure{break-inside:avoid}}
"""


def dot_row(name: str, q: float, win: bool) -> str:
    w = f"{100 * max(0.0, min(1.0, q)):.1f}%"
    return (f'<div class="row{" win" if win else ""}"><span class="nm">{E(name)}</span>'
            f'<span class="trk"><span class="stem" style="width:{w}"></span><span class="dot" style="left:{w}"></span></span>'
            f'<span class="val">{q * 100:.0f}</span></div>')


def bar_rows(items: list[tuple[str, float]], fmt, desc: bool = False) -> str:
    items = sorted(items, key=lambda x: x[1], reverse=desc)
    winner = items[0][0]  # best on this panel's own metric
    mx = max(v for _, v in items) or 1
    base = dict(items)[winner] or 1e-9
    out = []
    for m, v in items:
        rel = "best" if m == winner else f"{v / base:.1f}x"
        out.append(f'<div class="brow{" win" if m == winner else ""}"><span class="nm">{E(m)}</span>'
                   f'<span><div class="bar" style="width:{100 * v / mx:.1f}%"></div></span>'
                   f'<span class="val">{fmt(v)}</span><span class="rel">{rel}</span></div>')
    return "".join(out)


SKIPPED = 0


def render(run: Path, rows: list[dict], cells: dict, picks: dict, agents: list[str], models: list[str]) -> str:
    meta = json.loads((run / "run.json").read_text()) if (run / "run.json").exists() else {}
    overall = {m: {"quality": mean(r["quality"] for r in rows if r["model"] == m),
                   "credits": mean(r["credits"] for r in rows if r["model"] == m),
                   "wall_s": mean(r["wall_s"] for r in rows if r["model"] == m)} for m in models}
    wins = defaultdict(int)
    for p in picks.values():
        wins[p["model"]] += 1
    top = max(wins, key=lambda m: (wins[m], -overall[m]["credits"]))
    # Best-value overall: cheapest model within 5 pts of the best overall quality.
    value = top  # same rule as the category picks: most categories won
    fastest = min(models, key=lambda m: overall[m]["wall_s"])
    auto_cr = sum(cells[(a, "auto")]["credits"] for a in picks if (a, "auto") in cells)
    pick_cr = sum(p["credits"] for a, p in picks.items() if (a, "auto") in cells)
    saving = f"{1 - pick_cr / auto_cr:.0%}" if auto_cr else "n/a"

    stats = "".join(f'<div class="stat"><div class="t">{t}</div><div class="n">{n}</div><span class="pill">{E(b)}</span></div>' for t, n, b in [
        ("Categories won", f"{wins[top]}/{len(picks)}", f"#1 {top}"),
        ("Quality of picks", f"{mean(p['quality'] for p in picks.values()):.0%}", "avg across categories"),
        ("Credits saved vs Auto", saving, "same tasks, picked models"),
        ("Fastest model", f"{overall[fastest]['wall_s']:.0f}s", f"#1 {fastest}"),
    ])

    panels = []
    for a in agents:
        cs = sorted((cells[(a, m)] for m in models if (a, m) in cells), key=lambda c: (-c["quality"], c["credits"]))
        pk = picks[a]["model"]
        rank = 1 + [c["model"] for c in sorted(cs, key=lambda c: c["credits"])].index(pk)
        panels.append(f'<div><div class="ph"><b>{E(a)}</b><span class="rank" title="cost rank of the pick">'
                      f'{picks[a]["credits"]:.3f} cr</span></div>'
                      f'<div class="pm">pick: {E(pk)}{" · weak" if picks[a]["weak"] else ""} · quality, 0–100</div>'
                      + "".join(dot_row(c["model"], c["quality"], c["model"] == pk) for c in cs) + "</div>")

    head = "".join(f"<th>{E(m)}</th>" for m in models)
    body = ""
    for a in agents:
        tds = ""
        for m in models:
            c = cells.get((a, m))
            if not c:
                tds += "<td>–</td>"; continue
            cls = ' class="best"' if picks[a]["model"] == m else ""
            tds += f'<td{cls}>{c["quality"] * 100:.0f}<small>{c["credits"]:.3f} cr · {c["wall_s"]:.0f}s</small></td>'
        body += f'<tr><th class="cat">{E(a)}</th>{tds}</tr>'
    body += ('<tr><th class="cat">All categories</th>' + "".join(
        f'<td{" class=best" if m == value else ""}><b>{overall[m]["quality"] * 100:.0f}</b>'
        f'<small>{overall[m]["credits"]:.3f} cr · {overall[m]["wall_s"]:.0f}s</small></td>' for m in models) + "</tr>")

    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Sub-agent model benchmark · {E(run.name)}</title><style>{CSS}</style><div class="wrap">
<h1>Which model should each sub-agent use?</h1>
<p class="lede">The same {sum(1 for _ in {r['task'] for r in rows})} custom tasks, run on {len(models)} Kiro models for {len(agents)} sub-agent categories.
Each run used a fresh sandbox, and every answer was graded automatically.</p>
<div class="tags"><span>Kiro</span><span>Sub-agents</span><span>Run {E(run.name)}</span><span>{E(meta.get("started", "")[:10])}</span></div>

<h2>Results</h2>
<div class="stats">{stats}</div>

<h2>Quality by category</h2>
<figure><h3>Sub-agent tasks</h3><p class="sub">Share of checks passed, 0 to 100. <b>Higher is better.</b> Blue = picked model: the cheapest one within 5 points of the best and at least 75.</p>
<div class="panels">{"".join(panels)}</div>
<p class="cap">Bars start at 0 and end at 100. The number at the top right of each panel is the picked model's credits per task. Each task ran {meta.get("repeat", 1)}× per model.</p></figure>

<figure><h3>{E(value)} gives the best value across all categories</h3><p class="sub">Averaged over each model's successful task runs. Quality: <b>higher is better</b>. Credits and time: <b>lower is better</b>.</p>
<div class="two"><div><p class="bt">Quality per task (0–100, higher is better)</p>{bar_rows([(m, overall[m]["quality"] * 100) for m in models], lambda v: f"{v:.0f}", desc=True)}</div>
<div><p class="bt">Credits per task</p>{bar_rows([(m, overall[m]["credits"]) for m in models], lambda v: f"{v:.3f}")}</div>
<div><p class="bt">Time per task (seconds)</p>{bar_rows([(m, overall[m]["wall_s"]) for m in models], lambda v: f"{v:.0f}s")}</div></div>
<p class="cap"><b>{E(value)}</b>: {overall[value]["quality"]:.0%} quality at {overall[value]["credits"]:.3f} credits per task.
Best value = the model picked for the most categories ({wins[top]}/{len(picks)}). In each panel, blue marks the best model on that metric, and the multiples compare each row to it.</p></figure>

<figure><h3>Full results</h3><p class="sub">Quality 0–100, with credits per task and seconds. <b>Highlighted</b>: the pick for each category, and the best value in the bottom row.</p>
<div class="tw"><table><thead><tr><th class="cat">Category</th>{head}</tr></thead><tbody>{body}</tbody></table></div>
<div class="legend"><i style="background:#2a78d6"></i>Picked model<i style="background:#8a8985"></i>Other models</div>
<p class="cap"><b>Method.</b> Quality is the share of automatic checks passed: tests pass, mutant tests get caught, files are correct, and the answer has the right facts.
Credits come from Kiro <code>meteringUsage</code> events, and time is wall-clock per run. With one run per task, a single flaky answer can move a category score by 25–50 points, so use <code>--repeat 3</code> before trusting close results.
Raw data: <code>results.jsonl</code>, <code>raw/</code>, <code>summary.json</code>.</p></figure>

<div class="foot">{f"{SKIPPED} of {SKIPPED + len(rows)} runs failed for infrastructure reasons (rate limits) and are excluded from scores. " if SKIPPED else ""}Personal experiment. Not an official AWS benchmark. Run on a personal machine with the Kiro CLI {E(meta.get("started", ""))}.</div>
</div></html>"""


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    run = Path(sys.argv[1]).resolve()
    apply = "--apply" in sys.argv
    all_rows = load(run)
    rows = [x for x in all_rows if x["status"] == "success"]  # infra failures (rate limits, errors) are not scored
    skipped = len(all_rows) - len(rows)
    if skipped:
        print(f"Excluded {skipped} infra-failed runs (rate limit/error). Re-run with: bench.py --rerun-failed {run}")
    agents = list(dict.fromkeys(r["agent"] for r in rows))
    models = list(dict.fromkeys(json.loads((run / "run.json").read_text())["models"]
                                if (run / "run.json").exists() else [r["model"] for r in rows]))
    models = [m for m in models if any(r["model"] == m for r in rows)]
    global SKIPPED
    SKIPPED = skipped
    cells = aggregate(rows)
    picks = pick(cells, agents, models)

    (run / "summary.json").write_text(json.dumps({"cells": list(cells.values()), "picks": picks}, indent=2))
    with (run / "summary.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["agent", "model", "runs", "quality", "pass_rate", "credits", "wall_s", "tool_calls"])
        w.writeheader()
        w.writerows(cells.values())
    (run / "picks.json").write_text(json.dumps({a: p["model"] for a, p in picks.items()}, indent=2))
    (run / "report.html").write_text(render(run, rows, cells, picks, agents, models))
    print(f"\nReport: {run / 'report.html'}")
    for a, p in picks.items():
        print(f"  {a:11} -> {p['model']:18} q={p['quality']:.0%} cr={p['credits']:.3f} {'(weak)' if p['weak'] else ''}")

    if apply:
        for a, p in picks.items():
            f = ROOT / "agents" / f"{a}.json"
            cfg = json.loads(f.read_text())
            cfg["model"] = p["model"]
            f.write_text(json.dumps(cfg, indent=2) + "\n")
        print(f"Applied picks to {ROOT / 'agents'}")


if __name__ == "__main__":
    main()
