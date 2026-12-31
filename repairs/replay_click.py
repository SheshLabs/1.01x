"""Small, unscored demo of P001 and P002. Actual mypy/pytest plus saved or new Qwen choices."""
import argparse
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import analysis
import experiment as ex
import projects as p
import reference as judge
import repairs
from reuse import Gate


CASE = "bf1e8be"


def replay(model=None, fetch=False):
    lock = ex.check_lock()
    task = p.TASKS[CASE]
    assert task["repo"] == "click" and task["upstream"] == "https://github.com/pallets/click"
    repo = p.LAB / "click"
    if fetch and not repo.exists():
        p.LAB.mkdir(exist_ok=True, parents=True)
        subprocess.run(["git", "-c", "core.autocrlf=false", "clone", "--no-tags", "--depth=260",
                        "--branch", task["tag"], task["upstream"] + ".git", str(repo)], check=True)
    if not repo.exists():
        raise SystemExit("No Click checkout. Use --fetch-click or run projects.py first.")
    assert p.git("click", "rev-parse", task["commit"] + "^").decode().strip() == task["parent"]
    refs = analysis.read(p.ROOT / "reference" / (CASE + ".json"))
    menu = repairs.menu(CASE)
    assert list(menu[:3]) == analysis.read(p.ROOT / "menus.json")[CASE]
    assert ex.file_hash(p.ROOT / "reference" / (CASE + ".json")) == analysis.read(
        p.ROOT / "results/settings.json")["ref"][CASE]
    generate = ex.load_model(model)[0] if model else None
    print("Actual tool executions with", "fresh Qwen inference." if model else "recorded model choices.")
    print("This is a demonstration. Timings do not enter the primary result.")
    for i, arm in enumerate(("exact", "tracked"), 1):
        row = analysis.read(p.ROOT / "results" / f"run-{i:03d}.json")
        assert (row["protocol"], row["task"], row["seed"], row["arm"]) == (lock, CASE, 83, arm)
        original = analysis.verdict(row, refs, menu[:3])
        with TemporaryDirectory(dir=p.LAB) as td:
            tree = p.prepare(CASE, Path(td) / "project")
            gate = Gate(tree, "click", arm, Path(td) / "native")
            print(f"P{i:03d} {arm}")

            def check(state, index):
                assert judge.hashes(tree) == refs[state]["files"]
                result = gate.check(state)
                for field in ("state", "hits", "executed", "types", "tests", "observed"):
                    if result[field] != row["gates"][index][field]:
                        raise RuntimeError(f"P{i:03d}, {state}: different {field} from recorded run")
                print(" ", state, "mypy", "run" if "mypy" in result["calls"] else "reused",
                      "pytest modules run", len(result["executed"]), "failures seen", len(result["observed"]["failures"]))
                return result

            check("base", 0)
            gate.write(task["test"], p.grab(task, task["test"]))
            current = check("red", 1)
            ids = ex.choices(CASE, 83)
            for index, saved in enumerate(row["decisions"]):
                prompt = ex.message(task, menu, ids, current["observed"])
                assert saved["prompt"] == prompt and ids == saved["order"]
                letter = generate(prompt, 83 + 1000 * index, len(ids))["letter"] if generate else saved["letter"]
                if letter != saved["letter"]:
                    raise RuntimeError(f"Qwen returned {letter}, originally {saved['letter']}. Record the difference.")
                proposal = ids.pop("ABC".index(letter))
                assert proposal == saved["selected"]
                print("  choice", letter, menu[2][proposal])
                gate.write(task["src"], menu[3][proposal])
                current = check(str(proposal), index + 2)
                if not any(current["observed"].values()):
                    break
            assert current["state"] == row["gates"][-1]["state"]
            clean = judge.validation(tree, CASE)
            for key in ("files", "types", "tests", "hidden"):
                assert clean[key] == refs[current["state"]][key], (arm, key)
            visible = not (judge.bad(clean["tests"]) or judge.regression(refs["base"]["types"], clean["types"]))
            correct = visible and clean["hidden"] == ["pass"] * 3
            assert correct == bool(original["solved"])
            print("  clean failures", judge.bad(clean["tests"]), "extra checks",
                  clean["hidden"].count("pass"), "/ 3", "accepted" if correct else "rejected")
    print("P001 and P002 reproduced on this machine.")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Assertions are required")
    ap = argparse.ArgumentParser()
    ap.add_argument("--fetch-click", action="store_true", help="Clone Click only when absent")
    ap.add_argument("--model", type=Path, help="Use the pinned Qwen model instead of the saved letters")
    args = ap.parse_args()
    replay(args.model, args.fetch_click)
