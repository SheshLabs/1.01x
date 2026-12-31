# 1.01x · Does checking file versions before a read pay off?

Shesh Labs · 29 December 2026 · Protocol v1 · Local, exploratory systems pilot

We test a file-read decision before tool execution. The Context & Evidence Lab
selects text after execution and is not used in the treatment. Per-file cache
invalidation is an established technique. This experiment tests its value in a
particular workflow and makes no claim of algorithmic novelty.

## Fixed design

- Four small, purpose-built Python projects (parcel, clock, stock and labels),
  each with four independent single-function bugs. These are artificial fixtures,
  not bugs taken from production repositories. Each episode gets a clean copy of
  its project. The agent sees only the targeted module, its written contract and
  one public example. It cannot see the four hidden checks or the answer key.
- The same local Qwen2.5-Coder-0.5B-Instruct Q4_K_M model selects one of six
  manually written return expressions. The model selects a patch, not a tool
  sequence. A Python controller requests each tool. No arbitrary generated code
  runs. One expression per contract passes all five checks. The visible example
  alone admits more than one. Simple validation of the answer keys and cache
  mechanics precedes the model runs.
- Start with a failing visible test, then request the module and contract, ask
  for a patch, write it and run the visible test again. Under **stable** rules,
  retry once only if this fails. Under **change**, the fixture revises the
  contract after the first patch. A second pass is required even if the public
  example passes. The controller flags the revision but does not supply the new
  rule. The public example is intentionally compatible with both rules. Each
  pass requests both files. All writes and visible tests always execute.
- Stop after at most two proposals. To count as solved the last patch must pass
  the public check and all four hidden checks for the final contract. The judge
  reopens the final file outside the cache. Keep every failure and retry. Record
  an infrastructure interruption separately and do not select the best run.
- Seeds 17, 47 and 83 vary sampling and option order within each bug. The same
  order and sampling seed apply across treatments and both contract conditions.
  Retry seeds add 1,000. Shuffle task blocks and arm order within each block
  with seed 20261229. The 16 bugs × 2 conditions × 3 seeds form 96 matched
  blocks with 4 runs each (384 runs). Half the blocks force a change. This
  artificial frequency is not an estimate of how often real projects change.
- Frozen source hashes in protocol.json include tasks, prompts, run order,
  settings, decisions, checks, scoring and this document. The freeze is a local
  record of the design, not an independent registration.

## Treatments

Each run starts with an empty cache. The only eligible tool is read_text(filename).
The filename is its complete argument. No tool output is reused across runs.

1. **fresh** executes every read.
2. **exact** keys only by filename and never invalidates. This deliberately
   unsafe stress control can return outdated content after a write.
3. **flush** keys by filename and clears everything after any write. This safe
   baseline may have no reuse opportunities in the two-pass loop.
4. **tracked** keeps the result only when the file's version still matches.
   All writes by the agent and the fixture increment the version of the affected
   file. This is the 1.01x prototype. No external writes bypass the controller.
   A production implementation would need a reliable change signal or a fresh
   read. We do not infer freshness from names or timestamps alone.

Count a read as stale when it returns an older version than the current file.
Staleness is a property of a returned version. It need not cause a failed fix.
Each pair in which just one run solves the task is counted in its direction.

## Outcome and stopping rule

The primary cost is local **process CPU seconds per correct fix**, summed over
all attempts (including failures) and divided by solved runs. A successful
pilot requires tracked to use at least 10% less CPU time per solve than both
fresh and flush, with both paired 95% interval upper bounds for the ratio
below 1, no task lost against either safe baseline and no stale reads.
Any undefined bootstrap ratio fails this criterion. No early stopping.

Report completion, paired differences, elapsed time per task and per solve,
model input and output tokens, requested and executed tools, cache hits,
stale reads and bookkeeping time. A tool execution means a file read, agent
write or visible test. Model calls, the fixture's edit and hidden grading
are counted separately from tools. Request counts include cache hits. A
fresh test always reads the current module internally.

CPU and wall timers start immediately before constructing the interceptor and
end after the last visible test. They include all model calls, cache checks,
logging into memory, reads, writes, fixture edits, retries and tests. Reuse
bookkeeping time is a subset of wall time. Fixture creation, final grading,
log serialization, model load and three unrelated warm-ups are excluded.
Model load and warm-up are recorded separately. Process CPU time includes
multiple threads and may exceed elapsed time. Local inference has no hosted
API bill. We do not measure electricity, hardware depreciation, cloud pricing
or monetary savings. Timing depends on the machine and other work.

For differences use tracked minus the comparison arm. For ratios use tracked
divided by that arm. Resample four base bugs with replacement within each
project, retaining both scenarios, all seeds and the four matched runs per bug.
Use 10,000 paired bootstrap draws, seed 20261229, and the 2.5th and 97.5th
percentiles with linear interpolation. Report defined draws for each measure.
Intervals describe sensitivity to the mix of these tasks. Three runs on the
same task are not three independent bugs. The small hand-built set and
constrained patch menu limit generalisation to other agents or real projects.

## Reproduce

Use Python 3.12 from this directory without the -O option. The archived
settings and episodes are in results/ when using the results download.

    python agent.py
    python score.py results

Both commands use only the standard library. Scoring replays the recorded
model choices, reconstructs every prompt, executes the example checks again,
grades the final patches and checks the CSV and summary. This verifies the
logged trajectory. Reproducing model choices and timings requires a fresh run.

Use a fresh virtual environment for a model run. The tested CPU wheel index
for Windows is https://abetlen.github.io/llama-cpp-python/whl/cpu/ .
Obtain the pinned model from the original publisher at
https://huggingface.co/Qwen/Qwen2.5-Coder-0.5B-Instruct-GGUF/resolve/ebb2015119c907b064c512bf053e945850b5875f/qwen2.5-coder-0.5b-instruct-q4_k_m.gguf .
The runner checks the SHA-256 hash before inference.

    python -m pip install --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cpu/ -r requirements.txt
    python run.py qwen2.5-coder-0.5b-instruct-q4_k_m.gguf replication
    python score.py replication

Use one BLAS and OpenMP thread (OPENBLAS_NUM_THREADS=1, OMP_NUM_THREADS=1).
The model uses four CPU threads, no GPU offload, a 1,024-token window and
no prompt reuse. Each call resets the context and samples one letter with
temperature 0.35, top-p 0.95, top-k 40, min-p 0, repeat penalty 1. The runner
records the platform and package versions. It will not overwrite a run.
Floating point decisions and timing can vary across builds and hardware.

Independent reruns and differences are welcome at hello@sheshlabs.com.
Please include the protocol digest, runtime, hardware and failures.
