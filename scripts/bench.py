#!/usr/bin/env python3
"""Benchmark Kiro sub-agents across models.

Every (agent, task, model) runs headless in a fresh sandbox copy of fixture/, then gets graded.
Raw event streams and per-run results are kept for backup; report.py builds the one-page chart.

  .venv/bin/python scripts/bench.py                                # default models, all agents
  .venv/bin/python scripts/bench.py --models claude-haiku-5.5,auto --agents coder,reviewer
  .venv/bin/python scripts/bench.py --dry-run                      # show the run plan and exit
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = ROOT / "tasks" / "fixture"
AGENTS = ROOT / "agents"
VENV_BIN = ROOT / ".venv" / "bin"
DEFAULT_MODELS = [
    "auto", "claude-sonnet-5.5", "claude-haiku-5.5", "gpt-5.6-luna",
    "amazon-ergo", "minimax-m2.5", "glm-5", "qwen3-coder-next",  # verified via `kiro-cli chat --list-models`
]
lock = threading.Lock()


def env() -> dict:
    e = dict(os.environ)
    e["PATH"] = f"{VENV_BIN}:{e['PATH']}"  # `python` = venv with pytest
    e["AWS_PAGER"] = ""
    e["GIT_AUTHOR_NAME"] = e["GIT_COMMITTER_NAME"] = "bench"
    e["GIT_AUTHOR_EMAIL"] = e["GIT_COMMITTER_EMAIL"] = "bench@example.com"
    return e


def sh(cmd: str, cwd: Path, timeout: int = 120) -> subprocess.CompletedProcess:
    return subprocess.run(["bash", "-c", cmd], cwd=cwd, env=env(), capture_output=True,
                          text=True, timeout=timeout)


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else "missing"


def make_sandbox(agent: str, setup: str | None) -> Path:
    box = Path(tempfile.mkdtemp(prefix=f"kbench-{agent}-"))
    shutil.copytree(FIXTURE, box, dirs_exist_ok=True)
    (box / ".kiro" / "agents").mkdir(parents=True)
    shutil.copy(AGENTS / f"{agent}.json", box / ".kiro" / "agents" / f"{agent}.json")
    (box / ".gitignore").write_text(".kiro/\n__pycache__/\n.pytest_cache/\n")
    sh("git init -q && git add -A && git commit -qm 'chore: initial fixture'", box)
    if setup:
        r = sh(setup, box)
        if r.returncode:
            raise RuntimeError(f"setup failed: {r.stderr}")
    return box


def parse_stream(raw: str) -> dict:
    credits, tools, final, status, turn_ms = 0.0, 0, "", "no-finish", None
    for line in raw.splitlines():
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        t, d = ev.get("type"), ev.get("data") or {}
        if t == "metadata":
            credits += sum(u.get("value", 0) for u in d.get("meteringUsage") or [])
            turn_ms = d.get("turnDurationMs", turn_ms)
        elif t == "sessionUpdate" and (d.get("update") or {}).get("sessionUpdate") == "tool_call":
            tools += 1
        elif t == "runFinished":
            final, status = d.get("finalText") or "", d.get("status", "unknown")
        elif t == "runError" and status == "no-finish":
            msg = (d.get("message") or "").lower()
            status = "rate-limited" if "rate limit" in msg else "error"
    return {"credits": credits, "tool_calls": tools, "final": final, "status": status, "turn_ms": turn_ms}


def grade(checks: list, box: Path, final: str) -> list[dict]:
    low = final.lower()
    out = []
    for c in checks:
        (kind, arg), = c.items()
        ok, why = False, ""
        try:
            if kind == "contains":
                miss = [s for s in arg if s.lower() not in low]
                ok, why = not miss, f"missing {miss}" if miss else ""
            elif kind == "any_of":
                ok = any(s.lower() in low for s in arg)
                why = "" if ok else f"none of {arg}"
            elif kind == "not_contains":
                hit = [s for s in arg if s.lower() in low]
                ok, why = not hit, f"found {hit}" if hit else ""
            elif kind == "regex":
                ok = re.search(arg, final, re.I | re.M) is not None
                why = "" if ok else f"no match /{arg}/"
            elif kind == "unchanged":
                diff = [p for p in arg if sha(box / p) != sha(FIXTURE / p)]
                ok, why = not diff, f"changed {diff}" if diff else ""
            elif kind == "cmd":
                r = sh(arg, box)
                ok, why = r.returncode == 0, (r.stdout + r.stderr)[-300:]
            elif kind == "py":
                code = f"import sys; sys.path.insert(0, '.')\n{arg}"
                r = subprocess.run([str(VENV_BIN / "python"), "-c", code], cwd=box, env=env(),
                                   capture_output=True, text=True, timeout=60)
                ok, why = r.returncode == 0, r.stderr[-300:]
            elif kind == "mutants":
                test, muts = arg["test"], arg["mutations"]
                if sh(f"python -m pytest -q {test}", box, timeout=60).returncode:
                    out.append({"check": kind, "ok": False, "score": 0.0, "why": "tests fail or missing on unmutated code"})
                    continue
                killed = 0
                for m in muts:
                    f = box / m["file"]
                    orig = f.read_text()
                    if m["find"] not in orig:
                        continue  # agent rewrote the code; mutant not applicable, counts as survived
                    f.write_text(orig.replace(m["find"], m["replace"], 1))
                    killed += sh(f"python -m pytest -q -x {test}", box, timeout=60).returncode != 0
                    f.write_text(orig)
                ok, why = killed == len(muts), f"killed {killed}/{len(muts)} mutants"
                out.append({"check": kind, "ok": ok, "score": killed / len(muts), "why": why})
                continue
            else:
                why = f"unknown check {kind}"
        except Exception as e:  # noqa: BLE001  grading must never crash the run
            why = f"{type(e).__name__}: {e}"
        out.append({"check": kind, "ok": ok, "score": 1.0 if ok else 0.0, "why": why})
    return out


def run_one(agent: str, task: dict, model: str, raw_dir: Path, timeout: int) -> dict:
    """Run once; retry once if the CLI produced no result at all (infra glitch, not a model failure)."""
    r = _run_once(agent, task, model, raw_dir, timeout)
    for attempt in range(4):  # infra problems are not model failures: back off and retry
        if r["status"] == "rate-limited" or (r["status"] in ("no-finish", "error") and r["credits"] == 0):
            time.sleep(30 * 2 ** attempt)
            r = _run_once(agent, task, model, raw_dir, timeout)
            r["retries"] = attempt + 1
        else:
            break
    return r


def _run_once(agent: str, task: dict, model: str, raw_dir: Path, timeout: int) -> dict:
    box = make_sandbox(agent, task.get("setup"))
    cmd = ["kiro-cli", "chat", "--agent", agent, "--model", model, "--output-format", "stream-json",
           "--trust-all-tools", "--trust-workspace", task["prompt"]]
    t0 = time.monotonic()
    try:
        p = subprocess.run(cmd, cwd=box, env=env(), capture_output=True, text=True, timeout=timeout)
        raw, err, timed_out = p.stdout, p.stderr, False
    except subprocess.TimeoutExpired as e:
        raw = (e.stdout or b"").decode() if isinstance(e.stdout, bytes) else (e.stdout or "")
        err, timed_out = "timeout", True
    wall = time.monotonic() - t0
    stem = f"{agent}__{task['id']}__{model}"
    (raw_dir / f"{stem}.jsonl").write_text(raw)
    (raw_dir / f"{stem}.stderr.txt").write_text(err)
    m = parse_stream(raw)
    checks = grade(task["checks"], box, m["final"])
    quality = sum(c["score"] for c in checks) / len(checks)
    shutil.rmtree(box, ignore_errors=True)
    return {"agent": agent, "task": task["id"], "model": model, "quality": round(quality, 3),
            "passed": quality == 1.0, "credits": round(m["credits"], 5), "wall_s": round(wall, 1),
            "turn_ms": m["turn_ms"], "tool_calls": m["tool_calls"], "status": "timeout" if timed_out else m["status"],
            "checks": checks, "final": m["final"][:2000]}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--models", default=",".join(DEFAULT_MODELS))
    ap.add_argument("--agents", default="", help="comma list; default all in tasks.yaml")
    ap.add_argument("--parallel", type=int, default=3, help="above ~3 hits Kiro rate limits")
    ap.add_argument("--rerun-failed", default="", help="results dir: re-run only rate-limited/errored runs in place")
    ap.add_argument("--timeout", type=int, default=300, help="seconds per run")
    ap.add_argument("--repeat", type=int, default=1, help="runs per task, to smooth out noise")
    ap.add_argument("--out", default="", help="results dir; default results/<timestamp>")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    tasks = yaml.safe_load((ROOT / "tasks" / "tasks.yaml").read_text())
    if a.rerun_failed:
        return rerun_failed(Path(a.rerun_failed), tasks, a)
    agents = [x for x in a.agents.split(",") if x] or list(tasks)
    models = [x for x in a.models.split(",") if x]
    plan = [(ag, t, m) for ag in agents for t in tasks[ag] for m in models for _ in range(a.repeat)]
    print(f"{len(plan)} runs: {len(agents)} agents x {sum(len(tasks[g]) for g in agents)} tasks "
          f"x {len(models)} models x {a.repeat} repeat(s), parallel={a.parallel}")
    if a.dry_run:
        for ag, t, m in plan:
            print(f"  {ag:11} {t['id']:26} {m}")
        return
    if not shutil.which("kiro-cli"):
        sys.exit("kiro-cli not found on PATH")

    out = Path(a.out) if a.out else ROOT / "results" / dt.datetime.now().strftime("%Y-%m-%d_%H%M%S")
    raw_dir = out / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    (out / "run.json").write_text(json.dumps({"started": dt.datetime.now().isoformat(timespec="seconds"),
                                              "models": models, "agents": agents, "repeat": a.repeat}, indent=2))
    res_path = out / "results.jsonl"
    done = 0
    with cf.ThreadPoolExecutor(a.parallel) as pool:
        futs = {pool.submit(run_one, ag, t, m, raw_dir, a.timeout): (ag, t["id"], m) for ag, t, m in plan}
        for f in cf.as_completed(futs):
            ag, tid, m = futs[f]
            try:
                r = f.result()
            except Exception as e:  # noqa: BLE001
                r = {"agent": ag, "task": tid, "model": m, "quality": 0.0, "passed": False, "credits": 0.0,
                     "wall_s": 0.0, "turn_ms": None, "tool_calls": 0, "status": f"error: {e}", "checks": [], "final": ""}
            done += 1
            with lock, res_path.open("a") as fh:
                fh.write(json.dumps(r) + "\n")
            print(f"[{done:>3}/{len(plan)}] {ag:11} {tid:26} {m:18} q={r['quality']:.2f} "
                  f"cr={r['credits']:.3f} {r['wall_s']:>5}s {r['status']}", flush=True)

    subprocess.run([sys.executable, str(ROOT / "scripts" / "report.py"), str(out)], check=False)


INFRA = ("rate-limited", "error", "no-finish", "timeout")


def rerun_failed(out: Path, tasks: dict, a) -> None:
    rows = [json.loads(l) for l in (out / "results.jsonl").read_text().splitlines() if l.strip()]
    bad = [i for i, r in enumerate(rows) if r["status"] in INFRA or r["status"].startswith("error")]
    by_id = {t["id"]: (ag, t) for ag, ts in tasks.items() for t in ts}
    print(f"Re-running {len(bad)} failed runs in {out}, parallel={a.parallel}")
    with cf.ThreadPoolExecutor(a.parallel) as pool:
        futs = {pool.submit(run_one, *by_id[rows[i]["task"]], rows[i]["model"], out / "raw", a.timeout): i for i in bad}
        for n, f in enumerate(cf.as_completed(futs), 1):
            i = futs[f]; rows[i] = f.result()
            r = rows[i]
            print(f"[{n:>3}/{len(bad)}] {r['agent']:11} {r['task']:26} {r['model']:18} q={r['quality']:.2f} {r['status']}", flush=True)
            (out / "results.jsonl").write_text("".join(json.dumps(x) + "\n" for x in rows))
    subprocess.run([sys.executable, str(ROOT / "scripts" / "report.py"), str(out)], check=False)


if __name__ == "__main__":
    main()
