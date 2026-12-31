# A shorter workflow · Supplemental comparison

Proposed while the main study was in progress and locked locally before the first supplemental model call. The original 240 runs, protocol, scoring and success rule stay unchanged. Report the two workflows separately regardless of the outcomes.

**Question.** Does checking file contents help when a regression test is already in place at the start of a repair? The primary workflow explicitly checks the project before adding that test. This gives the controller an opportunity to reuse the unchanged portions of the first check. A developer starting with a failing test could skip that first check altogether.

Use all 16 tasks and the three original model seeds, with the same options, model, tools, incremental settings, patch limit, cost boundaries, extra checks and eligibility rule. In a fresh copy of each parent, install the upstream regression test **before** the timer starts. The first timed check now sees the failure and establishes the starting type diagnostics. Verify those match the original parent. Check again after each proposed production edit. Do not reuse any decisions or tool runs from the main study.

Measure fresh execution and content tracking, paired in shuffled blocks using order seed 20261231, for 96 additional runs. Each policy starts with an empty tool and native cache. A production edit changes a shared input to every tool, so we expect zero reuse. Compare CPU time and elapsed time per accepted repair, including failures. Use the original 10,000 paired within-project task resamples, report mismatches and lost repairs, and check every result against clean references. Keep all saved runs and resume missing runs if interrupted.

This comparison measures the effect of removing the guaranteed reuse opportunity. It does not estimate how often real developers run either workflow. Comparisons of absolute times across workflows are descriptive since they run in different sessions. The next independent test would require instrumenting an agent that chooses its own requests.
