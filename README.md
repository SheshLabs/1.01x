<a href="https://www.sheshlabs.com/1-01x">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="./benchmarks/cover-dark.webp">
    <img src="./benchmarks/cover-light.webp" width="100%" alt="1.01x by Shesh Labs">
  </picture>
</a>

**When can an AI agent trust a previous result?** A coding agent adds a failing test. The package it tests hasn’t changed. Can it skip the package type check, run just that test and still catch a bad patch?

[Shesh Labs](https://www.sheshlabs.com/) studies that decision in **1.01x**. We track which inputs each tool depends on, measure the cost of getting a correct fix and study which earlier outputs a model needs for its next decision.

[Replay a repair](https://www.sheshlabs.com/repository-checks#trace) · [Read the report](https://www.sheshlabs.com/repository-checks) · [Three-page brief](benchmarks/agent-reuse-v2-brief.pdf) · [Try the evidence selector](https://www.sheshlabs.com/1-01x#demo)

## Verify the results

Clone this repository and run the following commands with Python 3.12. The checks use the standard library and recorded runs. They work offline without model weights or API keys.

```sh
git clone https://github.com/SheshLabs/1.01x.git
cd 1.01x
python verify_results.py
python repairs/test_reuse.py
python replay.py
```

- [verify_results.py](verify_results.py) checks the 336 repair runs against clean reference grades, the experiment schedules and the published CSVs. It prints calls, mismatches and cost per correct fix.
- [test_reuse.py](repairs/test_reuse.py) exercises the controller with stand-in tools, including a same-size edit that preserves the timestamp.
- [replay.py](replay.py) runs the original offline verification, including the uncertainty intervals, and reconstructs 768 earlier pilot episodes. It uses temporary directories. For a permanent working copy, run `python replay.py --extract replay-output` and open `replay-output/repairs/review.html`. Run the [pilot scoring commands](pilot/README.md#reproduce) from `replay-output/pilot/`, which contains the recorded episodes.

To test the evidence selector and replay the retrieval benchmark separately, use Node.js 22 or newer.

```sh
node --test evidence/select.test.mjs
node evidence/benchmark.mjs
```

## What happened on 16 Python bugs?

We tested four historical bugs each from Click, humanize, packaging and Rich. Each policy ran on the same 48 bug and seed pairs. A local Qwen2.5-Coder-1.5B model chose from three patches, with up to one retry. The controller scheduled the checks. The results apply to this constrained repair task.

| Policy | Correct fixes | mypy launches | pytest launches | CPU seconds per fix |
| --- | ---: | ---: | ---: | ---: |
| Rerun every check | 40/48 | 171 | 171 | 19.64 |
| Clear on every edit | 40/48 | 171 | 171 | 19.58 |
| Reuse by command name | 21/48 | 48 | 48 | 17.84 |
| Trust reported edits | 40/48 | 123 | 171 | 18.01 |
| **1.01x · track input contents** | **40/48** | **123** | **171** | **17.86** |

**The main study missed its 10% target.** Tracking inputs saved 9.09% CPU time per correct fix versus rerunning every check (paired 95% interval 7.29% to 10.83%). It saved 8.79% versus clearing on every edit. The simpler file rule came close. The 0.82% advantage over that rule had an interval spanning zero.

**The order of work mattered.** The new test gave 1.01x a chance to reuse a type check and unchanged test results. After a production edit it reran everything. In a [separate 96-run comparison](repairs/DIRECT.md) that began with the failing test already present, 1.01x used 0.85% more CPU time per correct fix.

**Fewer calls can hide failures.** Reusing results by command name gave a green signal in all 48 cases. Only 21 passed the final grade. We include failures and retries in the CPU total before dividing by correct fixes.

[Main protocol](repairs/PROTOCOL.md) · [Run tables](benchmarks/) · [Controller](repairs/reuse.py) · [Fresh replication instructions](repairs/REPLICATION.md)

## Earlier experiments

| Question | Result | Explore |
| --- | --- | --- |
| Should the agent read a file again? | On synthetic bugs, version checks avoided 10 of 712 tool executions with the 0.5B model and 6 of 696 with the 1.5B model. | [Pilot code](pilot/) · [Report](https://www.sheshlabs.com/agent-reuse) |
| How much evidence should the model see? | Across 800 IndicQA questions, adaptive retrieval used 34.9% fewer evidence bytes than keeping three passages, but lost ten additional paired sources. | [Module and tests](evidence/) · [Report](https://www.sheshlabs.com/adaptive-budget) |

Selecting from completed outputs changes what the model reads. Skipping a call requires deciding whether a previous result is still valid before the tool runs.

## Reproduction and attribution

The [repair archive](agent-reuse-v2.zip) and [pilot archive](agent-reuse-results-v1.zip) preserve the original records, source, settings and checksums. Offline replay checks the saved observations. Measuring new timings and model choices requires the pinned environments and separate model downloads.

[Ananya Raj Mohan Singh Bhadauriya](https://github.com/armsbh) led the research at Shesh Labs. Codex assisted with implementation, experiments and reporting. The studies are local measurements from the lab. Independent replication reports are welcome through [GitHub Issues](https://github.com/SheshLabs/1.01x/issues).

[Citation](CITATION.cff) · [Third-party notices](NOTICES.txt) · [Research roadmap](https://www.sheshlabs.com/research#roadmap) · [hello@sheshlabs.com](mailto:hello@sheshlabs.com)
