"""Supplementary schedule. No changes to the original experiment or its verdict."""
import argparse
import importlib.metadata as md
import json
from pathlib import Path
import platform
import random
import tempfile
import time

import analysis
import experiment as ex
import projects as p
import reference as ref
import repairs
from reuse import Gate

ARMS = ("fresh", "tracked")
LOCK = p.ROOT / "direct-lock.json"


def schedule():
    rng = random.Random(20261231)
    pairs = [(c, seed) for c in p.TASKS for seed in ex.SEEDS]
    rng.shuffle(pairs)
    order = []
    for c, seed in pairs:
        arms = list(ARMS)
        rng.shuffle(arms)
        order.extend([[c, seed, arm] for arm in arms])
    return order


def check_lock(freeze=False):
    expected = dict(protocol=ex.check_lock(), schedule=schedule(),
                    inputs={name: ex.file_hash(p.ROOT / name) for name in ("DIRECT.md", "direct.py")})
    if freeze:
        if LOCK.exists():
            raise FileExistsError(LOCK)
        ref.to_file(LOCK, dict(frozen_at=ex.now(), **expected))
    stored = analysis.read(LOCK)
    stored.pop("frozen_at")
    assert stored == expected
    return ex.file_hash(LOCK)


def repair(c, seed, arm, model, tree, native, menu):
    task = p.TASKS[c]
    stamp = ex.now()
    start, cpu = time.perf_counter_ns(), time.process_time_ns()
    gate = Gate(tree, task["repo"], arm, native)
    steps = [gate.check("red")]
    ids = ex.choices(c, seed)
    decisions = []
    for n in range(2):
        prompt = ex.message(task, menu, ids, steps[-1]["observed"])
        request_seed = seed + 1000 * n
        answer = model(prompt, request_seed, len(ids))
        letter = answer["letter"]
        assert len(letter) == 1 and letter in "ABC"[:len(ids)]
        chosen = ids["ABC".index(letter)]
        decisions.append(dict(prompt=prompt, seed=request_seed, order=list(ids), selected=chosen, **answer))
        ids.remove(chosen)
        gate.write(task["src"], menu[3][chosen])
        steps.append(gate.check(str(chosen)))
        if not any(steps[-1]["observed"].values()):
            break
    controller = time.process_time_ns() - cpu
    wall = time.perf_counter_ns() - start
    children = sum(x["cpu_ns"] for s in steps for x in s["calls"].values())
    return dict(task=c, seed=seed, repo=task["repo"], arm=arm, started=stamp, gates=steps,
                decisions=decisions, cpu_ns=controller + children, controller_ns=controller,
                child_ns=children, wall_ns=wall)


def validate(row, i, lock, refs, menus):
    c, seed, arm = schedule()[i - 1]
    task, v = p.TASKS[c], refs[c]
    assert (row["task"], row["seed"], row["arm"], row["repo"], row["index"], row["protocol"]) == (
        c, seed, arm, task["repo"], i, lock)
    steps, decisions = row["gates"], row["decisions"]
    assert [s["state"] for s in steps] == ["red"] + [str(d["selected"]) for d in decisions]
    assert 1 <= len(decisions) <= 2 and (len(decisions) == 2) == any(steps[1]["observed"].values())
    assert v["red"]["types"] == v["base"]["types"]
    ids = ex.choices(c, seed)
    for n, d in enumerate(decisions):
        assert d["order"] == ids and d["seed"] == seed + 1000 * n
        assert d["prompt"] == ex.message(task, menus[c], ids, steps[n]["observed"])
        assert d["selected"] == ids.pop("ABC".index(d["letter"]))
        assert d["tokens"]["completion_tokens"] == 1 and d["cpu_ns"] > 0
        assert d["tokens"]["total_tokens"] == d["tokens"]["prompt_tokens"] + 1
    mismatches = cases = hits = 0
    fields = p.suite(task["repo"])
    for s in steps:
        state = v[s["state"]]
        assert set(s["calls"]) == {"mypy", "pytest"} and s["executed"] == fields
        assert set(s["tests"]) == set(fields)
        assert all(x["cpu_ns"] > 0 and x["wall_ns"] > 0 for x in s["calls"].values())
        hits += len(s["hits"])
        mismatches += int(s["types"] != state["types"])
        mismatches += sum(s["tests"][f] != state["tests"][f] for f in fields)
        cases += sum(s["tests"][f]["total"] for f in s["executed"])
        assert s["observed"] == dict(failures=ref.bad(s["tests"]),
                                    new_types=ref.regression(steps[0]["types"], s["types"]))
    final = steps[-1]["state"]
    assert row["hidden"] == v[final]["hidden"]
    visible = not (ref.bad(v[final]["tests"]) or ref.regression(v["base"]["types"], v[final]["types"]))
    solved = visible and row["hidden"] == ["pass"] * 3
    child = {tool: sum(s["calls"][tool]["cpu_ns"] for s in steps) for tool in ("mypy", "pytest")}
    assert sum(child.values()) == row["child_ns"]
    assert row["cpu_ns"] == row["controller_ns"] + row["child_ns"]
    assert row["wall_ns"] >= sum(s["wall_ns"] for s in steps) + sum(d["wall_ns"] for d in decisions)
    model = sum(d["cpu_ns"] for d in decisions)
    assert row["controller_ns"] >= model
    return dict(index=i, repo=task["repo"], task=c, seed=seed, arm=arm, solved=int(solved),
                final_option=int(final), mismatches=mismatches, hits=hits, patches=len(decisions),
                mypy_calls=len(steps), pytest_calls=len(steps), cases_run=cases,
                input_tokens=sum(d["tokens"]["prompt_tokens"] for d in decisions), output_tokens=len(decisions),
                cpu_ns=row["cpu_ns"], wall_ns=row["wall_ns"], type_cpu_ns=child["mypy"],
                test_cpu_ns=child["pytest"], model_cpu_ns=model, other_cpu_ns=row["controller_ns"] - model,
                book_wall_ns=sum(s["bookkeeping_ns"] for s in steps),
                grade_cpu_ns=row["hidden_cost"]["cpu_ns"], grade_wall_ns=row["hidden_cost"]["wall_ns"])


def settings_for(refdir, lock):
    return dict(lock=lock, ref={c: ex.file_hash(refdir / (c + ".json")) for c in p.TASKS},
                python=platform.python_version(), os=platform.platform(),
                packages={k: md.version(k) for k in (s.split("==")[0] for s in
                          (p.ROOT / "requirements.txt").read_text().splitlines() if "==" in s)})


def run(dest, refdir, model_file):
    lock = check_lock()
    refs = ref.load_ref(refdir)
    menus = analysis.read(p.ROOT / "menus.json")
    for c, v in refs.items():
        ref.check(c, v)
    dest.mkdir(parents=True, exist_ok=True)
    settings = settings_for(refdir, lock)
    target = dest / "settings.json"
    if target.exists():
        old = analysis.read(target)
        assert all(old[k] == val for k, val in settings.items())
    start = ex.now()
    model, info = ex.load_model(model_file)
    if not target.exists():
        ref.to_file(target, dict(**settings, model=info))

    def note(data):
        with (dest / "events.jsonl").open("a", encoding="utf8", newline="\n") as stream:
            print(json.dumps(data), file=stream)
    note(dict(started=start, ready=ex.now(), model=info))
    i = 0
    try:
        for i, (c, seed, arm) in enumerate(schedule(), 1):
            path = dest / f"run-{i:03d}.json"
            if path.exists():
                validate(analysis.read(path), i, lock, refs, menus)
                continue
            task = p.TASKS[c]
            with tempfile.TemporaryDirectory(dir=p.LAB) as tmp:
                d = Path(tmp)
                tree = p.prepare(c, d / "tree")
                (tree / task["test"]).write_bytes(p.grab(task, task["test"]))
                assert ref.hashes(tree) == refs[c]["red"]["files"]
                menu = repairs.menu(c)
                assert list(menu[:3]) == menus[c]
                for j, data in enumerate(menu[3]):
                    assert p.digest(data) == refs[c][str(j)]["files"][task["src"]]
                row = repair(c, seed, arm, model, tree, d / "native", menu)
                state = row["gates"][-1]["state"]
                assert ref.hashes(tree) == refs[c][state]["files"]
                row.update(index=i, protocol=lock)
                row["hidden"], row["hidden_cost"] = ref.hidden(tree, c)
                validate(row, i, lock, refs, menus)
                tmpfile = path.with_suffix(".partial")
                ref.to_file(tmpfile, row)
                tmpfile.replace(path)
            print(ex.now(), i, "/", len(schedule()), c, seed, arm, round(row["wall_ns"] / 1e9, 2), flush=True)
    except BaseException as err:
        note(dict(interrupted=ex.now(), index=i, error=type(err).__name__))
        raise
    note(dict(ended=ex.now()))


def score(dest, refdir, mode):
    lock = check_lock()
    settings = analysis.read(dest / "settings.json")
    assert settings["lock"] == lock and settings["model"]["sha256"] == ex.CHECKSUM
    assert settings["model"]["settings"] == ex.RUNTIME and settings["model"]["sampling"] == ex.SAMPLE
    refs, menus = ref.load_ref(refdir), analysis.read(p.ROOT / "menus.json")
    for c, v in refs.items():
        assert ex.file_hash(refdir / (c + ".json")) == settings["ref"][c]
        ref.check(c, v)
    rows = []
    for i in range(1, len(schedule()) + 1):
        path = dest / f"run-{i:03d}.json"
        if mode == "progress" and not path.exists():
            break
        rows.append(validate(analysis.read(path), i, lock, refs, menus))
    if mode == "progress":
        print(len(rows), "verified,", sum(x["mismatches"] for x in rows), "verdict differences")
        return
    assert len(list(dest.glob("run-*.json"))) == len(schedule())
    totals = {arm: analysis.totals([r for r in rows if r["arm"] == arm]) for arm in ARMS}
    paired = analysis.compare(rows, "fresh")
    summary = dict(overall=totals, paired={"fresh": paired})
    if mode == "write":
        analysis.save(dest, rows, summary)
    else:
        assert summary == analysis.read(dest / "summary.json")
        for file, h in analysis.read(dest / "manifest.json").items():
            assert ex.file_hash(dest / file) == h, file
    print(mode, len(rows), "runs")
    for arm, g in totals.items():
        print(arm, g["solved"], g["cpu_per_correct"], g["hits"], g["mismatches"])
    print(json.dumps(paired, indent=2))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Assertions are required")
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["freeze", "run", "write", "verify", "progress"])
    ap.add_argument("dest", type=Path, nargs="?", default=p.ROOT / "direct")
    ap.add_argument("--reference", type=Path, default=p.ROOT / "reference")
    ap.add_argument("--model", type=Path, default=p.LAB / ex.MODEL)
    a = ap.parse_args()
    if a.mode == "freeze":
        print(check_lock(True))
    elif a.mode == "run":
        run(a.dest, a.reference, a.model)
    else:
        score(a.dest, a.reference, a.mode)
