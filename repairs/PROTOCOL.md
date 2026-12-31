# 1.01x · Repository repair study · Protocol 2

30 December 2026 · Shesh Labs · Local experimental record

## Question and decision

Can a controller skip repeated type checks and tests in a test-first repair loop and lower total local CPU work per correct repair? The earlier 1.01x file-read pilot set the decision rule. For this study, compute the total CPU seconds for **every** episode in an arm, including failed fixes and retries, divided by its number of accepted final patches. Compare the ratio of those costs, tracked divided by each alternative.

For the original target, require **all** of the following.

1. Both point ratios against fresh and flush are at most 0.90.
2. Each two-sided paired 95% interval for those ratios has an upper endpoint below 1. All 10,000 draws must have defined ratios.
3. Every task and seed solved by either of those arms must also be solved by tracked.
4. Zero hits with changed inputs for tracked. All returned type and test verdicts in the three arms must agree with separate clean executions.

Also report the same comparisons against simple, a practical test-file scheduling rule. A win against the original two baselines would establish the benefit of skipping work in this loop. Claim a material advantage over simple scheduling only if the same 10% rule holds against simple as well. The exact arm is an intentionally unsafe control. Its cost cannot qualify as a safe saving.

This protocol and source lock precede the first scored Qwen decision. This is an internal freeze, not an external registration. We inspected commits, tests and tool behaviour while constructing the fixtures, evaluated the candidate patches for eligibility, profiled tool runtimes, and developed separate invalidation controls before the freeze. We used stub choices to check the runner. No scored model output was used for task selection. Record interruptions and continue from the first missing episode. Do not replace a completed result or stop for a favourable estimate.

## Sample

Four historical fixes from each of pypa/packaging, python-humanize/humanize, pallets/click and Textualize/rich. The 16 commits and first parents are in tasks.json. We chose small, single-source-file fixes with corresponding upstream test changes, compatible with the local Python environment and a three-way patch menu. These are a convenience sample from the named repositories. They are public, may occur in training data, and are neither random draws nor a measure of unconstrained coding ability.

Every trial uses the package's Python source at the exact parent commit, the relevant upstream test files, their local Python support files and fixed study configs. For humanize, supply local version metadata for unbuilt sources. The visible suite is the union of upstream test modules touched by the four selected fixes in that project. This rule avoids letting an unrelated, much larger test_version.py suite dominate. Packaging uses that module as an imported data source. For Rich we deselect the five display or snapshot prefixes listed in checks.py because of Windows console and historical snapshot differences seen on parent or upstream-fixed code. Keep all new regression tests. No entire distribution build or full repository test-suite claim.

Before scoring, check 80 distinct project states. Each task has a parent, the same parent with the fixed revision's test file, and three possible edited sources with that test file. For each state execute the listed pytest tests in a single batch, run mypy with native incremental reuse off and run three separate task-specific behavioural examples in a fresh process. Store file digests, sorted type diagnostics, per-module hashes of node IDs and outcomes, failures and counts. Neither expected output nor hidden verdicts enter the model context. Verify a green initial test suite, a red regression on the original code, and successful upstream fixes. The authored alternatives must not pass the complete grade. These reference executions cost resources and are reported separately from the agent workload.

## Measured task

- One clean copy, empty controller cache and empty native mypy cache per episode. No reuse between episodes. Start the timer before controller creation. Check the original checkout. Introduce the upstream test edit before the code edit and check again. This common test-first ordering is imposed by the experiment. The commits themselves are not records of the maintainers' tool calls.
- Each checkpoint asks for package-wide mypy diagnostics and the same group of test-module verdicts. Mypy 1.16.1 uses Python 3.12, the supplied settings, standard library types and local sources with site packages disabled and missing imports ignored. It may reuse its native incremental cache within the episode in every arm. Record existing diagnostics. A new error means a new occurrence of a path and message relative to the parent, with source line numbers removed. Shifted line numbers are still retained for exact audit. Pytest 8.3.5 runs all misses in one new process, with no external plugins or persistent test cache. Compare IDs and outcomes, not printed durations or traceback text.
- Qwen2.5-Coder-1.5B-Instruct, GGUF Q4_K_M, offline on CPU. Exact file, runtime and sampling are in experiment.py. Use four CPU threads and a 1,024-token context with a fresh KV cache per proposal. One output letter per call. Present an authored bug description, the already localized hunk with one missing span, first failing test ID and first new type error if available, and three concrete completions. One completion is from upstream and two are authored. Give every candidate the same surrounding hunk, including other upstream fix lines if any. No execution of unconstrained generated code. An explicit repair request always earns one proposal even if cached feedback incorrectly indicates green.
- Apply the proposal and recheck. If any visible test fails or any new type error is reported, allow one more proposal from the remaining two choices with updated feedback. Always recheck after the second write. Stop timers after the last visible gate. The final source must pass the visible suite in the clean reference, add no type errors and pass all three extra examples, independently rerun on the actual final file. Count all failures. The additional cases are hidden from the agent but developed by the same team.
- This design provides one guaranteed reuse opportunity per episode, between the parent and the test-only edit. It offers no legitimate reuse on a production edit. This is a test of a workflow with regular repeated checks, not an estimate of their frequency. Patching already-reproduced issues or running only a single final gate could remove this opportunity entirely.

## Policies

1. **fresh** issues both tools at every checkpoint.
2. **flush** forgets everything on every announced write. Every main checkpoint follows a write or an empty start. Its calls therefore match fresh. This is a second timing comparison, not independent validation.
3. **exact** reuses by request name even across changes. Count input-invalid hits and actual verdict mismatches separately.
4. **simple** trusts announced file edits. On a change to one known independent test module, run only that file and reuse the other module results and type diagnostics. On production and unknown announced writes, clear all.
5. **tracked** hashes the actual file contents before execution. The production tree is shared by all requests. Mypy also depends on its own config. Each test module also depends on its own text, support files and pytest config. A production write invalidates all consumers. An unmodified test file can be reused after a different test changes. On a type config change or an edited source with unchanged coarse time and size, use a new native mypy cache generation. This covers the pinned inputs under serial execution, unchanged dependencies and stable environment. It cannot infer arbitrary dynamic imports, external services, races or flaky behaviour.

The supplemental humanize probe in challenge.py tests a pytest setting, imported-code edit, mypy setting, an unannounced equal-size edit with identical timestamp, and a restoration. A preliminary test value caused the upstream formatting loop to time out. We replaced it with a boolean in the diagnostic. These checks informed engineering and are reported separately. Their observations are not repair runs, and their costs and outcomes cannot rescue a failed primary target.

## Pairing, time and uncertainty

Use seeds 17, 47 and 83. Rotate candidates so each is first, second and third once per task. Keep ordering and sample seeds matched across policies. Add 1,000 for retries. Shuffle the 48 task-seed blocks and then the five arms within each block using seed 20261230. Execute serially for 240 runs. Each timing includes real inference, fresh subprocess creation, reads, writes, decisions, checks, hashing, retries and in-memory records. Sum process user and kernel CPU for the controller and its direct tool interpreters. On Windows, start the real interpreter and query its process handle rather than timing a virtual environment launcher. Pytest may not launch other processes. The controller's CPU includes model worker threads. Report elapsed time separately.

Exclude fetching, input assembly, loading model weights, three unrelated warmups, writing final logs, separate reference executions and separate grading from the measured loop. Hidden tests and reference calls have their own logs. Keep the number of actual test cases, tool starts, module verdicts, tokens and model decisions distinct. No hosted API or external model. CPU and elapsed time give no monetary or energy estimate.

Resample four whole tasks with replacement inside each repository, retaining all three seeds and all policies of each sampled task. Recompute ratios of aggregate CPU per correct fix and elapsed per correct fix, and paired completion differences, for 10,000 draws with seed 20261230. Use linearly interpolated 2.5th and 97.5th percentiles. Show per-repository results as well. Describe variation over the sampled bugs only. The design has 16 bug clusters with four hand-picked repositories. Repeats are not independent bugs. Any further slices, alternative workflows or additional studies must be identified separately.
