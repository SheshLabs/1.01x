"""Constrained local repair agent. Only hand-written expressions can be selected."""
import random
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from fixtures import CASES
from reuse import ARMS, Workspace

SEEDS = (17, 47, 83)
CONDITIONS = ("stable", "change")
LETTERS = "ABCDEF"
BUILTINS = {"max": max, "min": min, "abs": abs, "len": len}


def answer(case, source, example):
    # Never execute arbitrary generated text or anything outside the fixed list.
    if not any(source == case.source(expr) for expr in (*case.candidates, case.broken)):
        raise ValueError("Outside the allowed codebook")
    functions = {"__builtins__": BUILTINS}
    exec(compile(source, "<fixture>", "exec"), functions)
    args = example if isinstance(example, tuple) else (example,)
    return functions[case.name](*args)


def validate_tasks():
    assert len({case.ident for case in CASES}) == len(CASES) == 16
    for case in CASES:
        assert len(case.inputs) == len(set(case.inputs)) == 5
        assert len(case.candidates) == len(set(case.candidates)) == len(LETTERS)
        assert case.initial[1][0] == case.revised[1][0] and case.initial[1] != case.revised[1]
        bad = answer(case, case.source(case.broken), case.inputs[0])
        assert bad != case.initial[1][0], case.ident
        for policy, gold in (case.initial, case.revised):
            answers = [tuple(answer(case, case.source(e), x) for x in case.inputs) for e in case.candidates]
            assert answers.count(gold) == 1, (case.ident, policy, answers)
            assert sum(y[0] == gold[0] for y in answers) > 1, case.ident


def schedule():
    # A block retains a task, scenario and seed, but varies the order of its four arms.
    rng = random.Random(20261229)
    blocks = [(case, condition, seed) for case in CASES for condition in CONDITIONS for seed in SEEDS]
    rng.shuffle(blocks)
    for case, condition, seed in blocks:
        order = list(ARMS)
        rng.shuffle(order)
        for arm in order:
            yield case, condition, seed, arm


def prompt(source, rule, visible, choices, reason):
    return ("<|im_start|>system\nYou repair one Python function. Output only the letter of the best return expression."
            "<|im_end|>\n<|im_start|>user\n" + reason + "\nCurrent implementation:\n" + source +
            "Contract: " + rule + "\nVisible test: " + visible + "\nSelect a replacement for the return expression. "
            "Follow the full contract even if the example passes.\n" +
            "\n".join(f"{letter}. {expr}" for letter, expr in zip(LETTERS, choices)) +
            "<|im_end|>\n<|im_start|>assistant\n")


def prepare(root, case):
    # Each of four synthetic project snapshots contains four independent modules and contracts.
    for target in CASES:
        if case.project == target.project:
            (root / (target.name + ".py")).write_text(target.source(target.broken), encoding="utf-8", newline="\n")
            (root / (target.name + ".md")).write_text(target.initial[0], encoding="utf-8", newline="\n")


def episode(case, condition, seed, arm, choose):
    file, spec = case.name + ".py", case.name + ".md"
    gold = (case.revised if condition == "change" else case.initial)[1]
    with TemporaryDirectory() as directory:
        root = Path(directory)
        prepare(root, case)
        cpu_start, start = time.process_time_ns(), time.perf_counter_ns()
        ws = Workspace(root, arm)

        def visible_test():
            source = ws.path(file).read_text(encoding="utf-8")
            example = case.inputs[0]
            actual = answer(case, source, example)
            expected = case.initial[1][0]
            msg = f"input {example!r}, expected {expected!r}, got {actual!r}."
            ws.events.append({"tool": "test", "result": msg, "passed": expected == actual})
            return msg, expected == actual

        feedback, passed = visible_test()
        reason = "Fix the reported bug."
        for attempt in range(2):
            source = ws.read_text(file)
            rule = ws.read_text(spec)
            choices = list(case.candidates)
            sample_seed = seed + 1000 * attempt
            random.Random(sample_seed + 10000 * CASES.index(case)).shuffle(choices)
            message = prompt(source, rule, feedback, choices, reason)
            selected = choose(message, sample_seed)
            letter = selected["letter"]
            if len(letter) != 1 or letter not in LETTERS:
                raise ValueError("Model did not choose an allowed letter")
            ws.events.append({"tool": "model", "prompt": message, "seed": sample_seed, **selected})
            ws.write_text(file, case.source(choices[LETTERS.index(letter)]))
            changed = attempt == 0 and condition == "change"
            if changed:
                ws.write_text(spec, case.revised[0], actor="fixture")
            feedback, passed = visible_test()
            if changed:
                reason = "The contract was revised. Review it again, even if the visible example passed."
            elif passed:
                break
            else:
                reason = "The patch failed the visible test. Try again."
        wall_ns, cpu_ns = time.perf_counter_ns() - start, time.process_time_ns() - cpu_start
        # Evaluation is outside the repair loop, using the actual final source and an uncached judge.
        final = (root / file).read_text(encoding="utf-8")
        hidden = [{"input": x, "expected": y, "got": answer(case, final, x)}
                  for x, y in zip(case.inputs[1:], gold[1:])]
        completed = passed and all(r["expected"] == r["got"] for r in hidden)
        return {"task": case.ident, "condition": condition, "seed": seed, "arm": arm, "events": ws.events,
                "wall_ns": wall_ns, "cpu_ns": cpu_ns, "bookkeeping_ns": ws.bookkeeping_ns,
                "visible": passed, "hidden": hidden, "completed": completed, "patch": final}


if __name__ == "__main__":
    validate_tasks()
    print("16 tasks, 32 unique repair targets, 384 scheduled episodes.")
