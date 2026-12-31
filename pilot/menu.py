"""Analytical uniform-choice reference and option frequency audit.

Added after seeing the first run. Supply a results directory, e.g. python menu.py results
No model is needed. The reference picker samples independently on every proposal.
"""
import json
from collections import Counter
from fractions import Fraction
from pathlib import Path
import sys
from agent import CASES, SEEDS, LETTERS, answer, validate_tasks


def uniform_reference():
    # In stable cases a second draw occurs only when the first fails the public example.
    # When requirements change there is always a second draw, and only it is graded.
    stable = Fraction(0)
    changed = Fraction(0)
    for case in CASES:
        choices = len(case.candidates)
        p = Fraction(1, choices)
        failures = sum(answer(case, case.source(expr), case.inputs[0]) != case.initial[1][0]
                       for expr in case.candidates)
        stable += p + Fraction(failures, choices) * p
        changed += p
    return stable * len(SEEDS), changed * len(SEEDS)


def main():
    validate_tasks()
    stable, change = uniform_reference()
    print("Expected correct under uniform independent choice")
    print("Stable", float(stable), "Change", float(change), "Total", float(stable + change))
    rows = [json.loads(line) for line in (Path(sys.argv[1]) / "episodes.jsonl").read_text("utf-8").splitlines()]
    for arm in ("fresh", "exact", "flush", "tracked"):
        chosen, correct, all_picks = Counter(), Counter(), Counter()
        for row in rows:
            if row["arm"] != arm:
                continue
            c = next(c for c in CASES if c.ident == row["task"])
            gold = (c.revised if row["condition"] == "change" else c.initial)[1]
            attempts = [e for e in row["events"] if e["tool"] == "model"]
            all_picks.update(e["letter"] for e in attempts)
            last = attempts[-1]
            correct_expr = next(expr for expr in c.candidates
                                if all(answer(c, c.source(expr), x) == y for x, y in zip(c.inputs, gold)))
            key = next(line[0] for line in last["prompt"].splitlines()
                       if line[3:].removesuffix("<|im_end|>") == correct_expr)
            assert (key == last["letter"]) == row["completed"]
            correct[key] += 1
            chosen[last["letter"]] += 1
        print(arm, "A through F")
        for name, counts in [("All picks", all_picks), ("Final picks", chosen), ("Final answer key", correct)]:
            print(name, [counts[c] for c in LETTERS])


if __name__ == "__main__":
    main()
