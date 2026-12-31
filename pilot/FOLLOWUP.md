# 1.01x · Sensitivity to the patch selector

29 December 2026. This extension follows inspection of the 0.5B run.

The 0.5B file-version arm completed 18 of 96 runs. An independent uniform picker
would average 17.58 under the same stopping rule. No proposal selected F.
We therefore repeat the full study once with the 1.5B checkpoint in the
same model family and quantization. This is a sensitivity check by the same
lab on the same tasks. It is neither a new test set nor an independent replication.
Keep the original run and report both separately regardless of outcome.

The original protocol, controller, tasks, options, seeds, timing, ordering,
paired estimates and 10% target are unchanged. Only the pinned model changes.
Record both repetitions separately and do not pool the two sets of runs.
The uniform-choice reference and option counts are exploratory diagnostics.
For a stable task with v of six choices passing the visible check, the chance
of passing all checks is 1/6 + (6-v)/36. For a revised task it is 1/6.
This is a design reference, not a significance test or an extra model run.

Use the environment from README.md. The Q4_K_M checkpoint is at
https://huggingface.co/Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF/resolve/f86cb2c1fa58255f8052cc32aeede1b7482d4361/qwen2.5-coder-1.5b-instruct-q4_k_m.gguf .
The wrapper verifies the follow-up lock and the model hash. The runner
and scorer still verify the same original protocol.json as the 0.5B run.
For fresh runs choose an output directory that does not yet exist.

    python repeat.py run qwen2.5-coder-1.5b-instruct-q4_k_m.gguf replication-15
    python repeat.py score replication-15
    python menu.py replication-15

For the combined results archive, no weights or libraries are needed for replay.

    python score.py results
    python repeat.py score followup
    python menu.py results
    python menu.py followup
