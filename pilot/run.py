"""Run the fixed, offline 1.01x read-reuse pilot. No hosted model or paid API."""
import hashlib
import importlib.metadata
import json
import platform
import sys
import time
from pathlib import Path

from agent import episode, schedule, validate_tasks

MODEL = "Qwen/Qwen2.5-Coder-0.5B-Instruct-GGUF"
REVISION = "ebb2015119c907b064c512bf053e945850b5875f"
FILE = "qwen2.5-coder-0.5b-instruct-q4_k_m.gguf"
SHA = "1d9614638d18024d0fbb36575a15f1302a3adf044df10345688ec4f6e1c4ff32"
RUNTIME = dict(n_ctx=1024, n_batch=256, n_threads=4, n_threads_batch=4, n_gpu_layers=0)
SAMPLING = dict(max_tokens=1, temperature=0.35, top_p=0.95, top_k=40, min_p=0.0, repeat_penalty=1.0)
GRAMMAR = "root ::= [ABCDEF]"
ROOT = Path(__file__).resolve().parent
SOURCES = ("README.md", "requirements.txt", "fixtures.py", "reuse.py", "agent.py", "run.py", "score.py")


def digest(file):
    with file.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def inputs():
    return {name: digest(ROOT / name) for name in SOURCES}


def main():
    from llama_cpp import Llama, LlamaGrammar

    if len(sys.argv) != 3:
        raise SystemExit("python run.py PATH_TO_GGUF NEW_OUTPUT_DIRECTORY")
    model, dest = Path(sys.argv[1]), Path(sys.argv[2])
    if not __debug__:
        raise SystemExit("Please run without -O")
    if digest(model) != SHA:
        raise SystemExit("Unexpected model hash")
    validate_tasks()
    lock = json.loads((ROOT / "protocol.json").read_text("utf-8"))
    if inputs() != lock:
        raise SystemExit("Study files have changed since the protocol was frozen")
    dest.mkdir()
    start = time.perf_counter()
    llm = Llama(model_path=str(model), verbose=False, **RUNTIME)
    load_s = time.perf_counter() - start

    def choose(prompt, seed):
        start = time.perf_counter_ns()
        llm.reset()
        grammar = LlamaGrammar.from_string(GRAMMAR, verbose=False)
        out = llm.create_completion(prompt=prompt, seed=seed, grammar=grammar, **SAMPLING)
        return {"letter": out["choices"][0]["text"], "input_tokens": out["usage"]["prompt_tokens"],
                "output_tokens": out["usage"]["completion_tokens"], "inference_ns": time.perf_counter_ns() - start}

    # No scored input is used for warm-up. Reset the model before every proposal.
    start = time.perf_counter()
    for seed in (0, 1, 2):
        choose("<|im_start|>user\nPick a letter A to F.<|im_end|>\n<|im_start|>assistant\n", seed)
    warm_s = time.perf_counter() - start
    info = {
        "protocol_sha256": digest(ROOT / "protocol.json"), "model": MODEL, "revision": REVISION, "file": FILE,
        "sha256": SHA, "runtime": RUNTIME, "sampling": SAMPLING, "grammar": GRAMMAR, "load_s": load_s,
        "warmup_s": warm_s, "platform": platform.platform(), "python": platform.python_version(),
        "packages": {n: importlib.metadata.version(n) for n in
                     ("llama-cpp-python", "numpy", "diskcache", "Jinja2", "MarkupSafe", "typing_extensions")},
        "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    (dest / "settings.json").write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")
    with (dest / "episodes.jsonl").open("x", encoding="utf-8", newline="\n") as f:
        for i, args in enumerate(schedule(), start=1):
            row = episode(*args, choose)
            f.write(json.dumps(row, separators=(",", ":")) + "\n")
            f.flush()
            if i % 24 == 0:
                print(i, "/ 384 episodes recorded", flush=True)
    print("Scoring requires python score.py", dest.name)


if __name__ == "__main__":
    main()
