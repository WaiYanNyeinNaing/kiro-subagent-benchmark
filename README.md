<h1 align="center">Kiro Sub-agent Benchmark</h1>
<p align="center">Calibrate which Kiro model each of your sub-agents should use. Measure quality, credits and latency per task, then pick on data.</p>
<p align="center">
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-green"></a>
  <img alt="Python 3.10+" src="https://img.shields.io/badge/python-3.10%2B-blue">
  <img alt="Kiro CLI" src="https://img.shields.io/badge/Kiro%20CLI-required-lightgrey">
</p>

> **`auto` is a good default while you're still deciding which model fits.** Once you have specific sub-agents and tasks, calibrate on your own tasks.

```mermaid
flowchart LR
    A[Your sub-agents<br/>and tasks] --> B[Run on Kiro models<br/>fresh sandbox]
    B --> C[Auto-grade]
    C --> D[Quality, credits,<br/>latency per task]
    D --> E[Pick the model]
```

<a href="assets/report.png"><img alt="Quality, credits and time per model" src="assets/report-snapshot.png"></a>

<p align="center"><a href="assets/report.png"><b>See the full report →</b></a></p>

## What I Tested

8 sub-agents, 28 custom tasks, 8 Kiro models, one run per task (December 2026). A script graded every answer. No LLM judge.

| Sub-agent | Tested on | Picked model | Credits/task |
|---|---|---|---|
| explorer | Find a config value and call sites | qwen3-coder-next | 0.073 |
| researcher | Answer with facts and a source URL | claude-haiku-5.5 | 0.028 |
| coder | Fix a bug, add a feature | claude-haiku-5.5 | 0.042 |
| tester | Write tests that catch planted bugs | qwen3-coder-next | 0.109 |
| reviewer | Flag SQL injection, pass a clean diff | claude-haiku-5.5 | 0.023 |
| doc-writer | README, diagram, docstrings | claude-haiku-5.5 | 0.043 |
| git-ops | Conventional commits, PR text | claude-haiku-5.5 | 0.026 |
| aws-ops | IAM policy, CLI command, CloudFormation | claude-haiku-5.5 | 0.016 |

- **The best model differs by sub-agent.** Every pick scored 100%.
- **`auto` was the fastest (14s) but not the cheapest.** The picks used 83% fewer credits than `auto`.
- **Pick rule:** the cheapest model within 5 points of the best quality and at least 75%.

**Limits.** One run per task, so one flaky answer moves a category by 25 to 50 points. 44 of 224 runs hit rate limits and are excluded. Treat this as a worked example. Your tasks will rank models differently.

## Run It on Your Own Tasks

You need [Kiro CLI](https://kiro.dev) (logged in) and Python 3.10+.

```bash
# 1. Setup and free checks
python3 -m venv .venv && .venv/bin/pip install pytest pyyaml
.venv/bin/python tests/selftest_graders.py
.venv/bin/python scripts/bench.py --dry-run

# 2. Run the models you have (see: kiro-cli chat --list-models)
.venv/bin/python scripts/bench.py --models auto,claude-haiku-5.5 --agents coder --repeat 3

# 3. Compare, then write the picks into agents/*.json
.venv/bin/python scripts/report.py results/<run> --apply
```

**Use your own agents and tasks:** put configs in `agents/`, add tasks to `tasks/tasks.yaml` (a prompt plus automatic checks, listed at the top of that file), and swap `tasks/fixture/` for your own codebase. Add a gold answer to `tests/selftest_graders.py` for each new task.

> [!WARNING]
> Runs use `--trust-all-tools` and inherit your environment, including AWS credentials. Use a throwaway AWS profile, or skip `aws-ops` with `--agents explorer,researcher,coder,tester,reviewer,doc-writer,git-ops`. Keep `--parallel` at 3 or lower to avoid rate limits.

## License

MIT. See [LICENSE](LICENSE).

---

Personal project. Not affiliated with or endorsed by Amazon or AWS. Not an official AWS benchmark.
