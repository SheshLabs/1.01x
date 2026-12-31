"""Repeat the fixed pilot with the 1.5B checkpoint. All other settings are shared."""
import json
import sys
import run


def main():
    lock = json.loads((run.ROOT / "followup.json").read_text("utf-8"))
    for name in ("protocol.json", "repeat.py", "menu.py", "FOLLOWUP.md"):
        if run.digest(run.ROOT / name) != lock[name]:
            raise ValueError("Unexpected follow-up file: " + name)
    if len(sys.argv) < 3 or sys.argv[1] not in ("run", "score"):
        raise SystemExit("python repeat.py run MODEL OUT or python repeat.py score OUT")
    mode = sys.argv.pop(1)
    run.MODEL = "Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF"
    run.REVISION = "f86cb2c1fa58255f8052cc32aeede1b7482d4361"
    run.FILE = "qwen2.5-coder-1.5b-instruct-q4_k_m.gguf"
    run.SHA = "cc324af070c2ecbfd324a30884d2f951a7ff756aba85cb811a6ec436933bb046"
    if mode == "run":
        run.main()
        print("Use python repeat.py score", sys.argv[-1], "for the 1.5B output.")
    else:
        # score imports the expected model hash from run.
        import score
        score.main()


if __name__ == "__main__":
    main()
