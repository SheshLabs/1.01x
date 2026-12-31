# Benchmark records

| Data | Design |
| --- | --- |
| [Main study](repository-runs.csv) | 16 bugs × 3 seeds × 5 policies. Add a regression test before the patch. |
| [Shorter workflow](repository-direct.csv) | 16 bugs × 3 seeds × 2 policies. Start with the failing test already present. |
| [File-read pilot](agent-reuse-runs.csv) | 384 synthetic episodes per model. Keep the two models separate. |
| [Retrieval](../evidence/per-query.csv) | 800 IndicQA questions and 50 transfer cases. |

Compare policies on matching tasks and seeds within a workflow. Count CPU time for every attempt, including failures and retries, then divide by correct fixes. The `exact` policy reuses a result by name even if its inputs changed. The `tracked` policy checks input versions.

[Repair summary](repository-summary.json) · [Interval cross-check](intervals.json) · [Pilot summary](agent-reuse-summary.json) · [Research brief](agent-reuse-v2-brief.pdf)
