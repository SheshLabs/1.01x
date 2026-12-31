# Repository checks

Start with [the controller](reuse.py). Its `Gate.check` decides whether to run the package type checker and which test files still need a fresh result. [The runner](experiment.py) presents a choice of three patches. [The grader](reference.py) compares the final tree with a clean reference and [three extra examples](holdout.py).

The gate assumes a fixed environment and known dependencies between files. Changes to plugins, external services and untracked inputs can invalidate a result. This implementation is scoped to the four projects in [tasks.json](tasks.json).

## Inspect one decision

From the repository root, run the following commands with Python 3.12.

```sh
python repairs/test_reuse.py -v
python replay.py --extract replay-output
cd replay-output/repairs
python verify.py
```

Choose an unused directory name for extraction. The commands restore the original structure, including all 80 reference states and the reports. Open `review.html` and compare P001 and P002. Both start from the same Click bug. The command-name cache hides the failure in P001. In P002 the controller detects the edit, runs the checks and gives the model a chance to retry.

## Collect fresh measurements

The extracted `README.md` contains the complete PowerShell setup and commands for a fresh run. Start there, in the extracted directory. Use a separate work area, Python 3.12, Git and the [pinned requirements](requirements.txt).

1. Fetch the exact upstream revisions listed in [tasks.json](tasks.json). The script `projects.py` checks the parent of each fix.
2. For a real-tool replay of the Click example, run `python replay_click.py --fetch-click` in the configured environment. This uses recorded patch choices by default. The optional `--model` path enables new inference.
3. For the full study, download the pinned Q4_K_M model from [Qwen](https://huggingface.co/Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF/tree/f86cb2c1fa58255f8052cc32aeede1b7482d4361). The runner checks its digest. Build clean references, then run the main and shorter workflows separately. Leave their lock files unchanged.

The original timing environment used Windows 11, a Ryzen 7 5700G and four inference threads. Hardware, system load and library builds can affect timings. Rerun in a disposable environment because replication executes code and tests from upstream repositories.

[Protocol](PROTOCOL.md) · [Shorter comparison](DIRECT.md) · [Release archive](../agent-reuse-v2.zip) · [Source notices](../NOTICES.txt)
