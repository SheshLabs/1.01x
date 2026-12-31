"""Exploratory checks on the completed data. This script does not import the study scorer.
Python 3.12 standard library. Counts use fresh results for accepted fixes.
"""
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
import argparse
import csv
import hashlib
import json
import math
import re

ROOT = Path(__file__).resolve().parent


def read(f):
    return json.loads(f.read_text(encoding="utf-8"))


def sha(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()


def errors(state):
    return Counter(re.sub(r"\.py:\d+(?::\d+)?: ", ".py: ", m, count=1)
                   for m in state["types"]["messages"] if ": error: " in m)


def fails(state):
    return sorted(name for v in state["tests"].values() for name in v["failed"])


def ok(state, parent):
    return not fails(state) and not (errors(state) - errors(parent))


def accepted(state, parent):
    return ok(state, parent) and state["hidden"] == ["pass", "pass", "pass"]


def reference(folder):
    refs = {c: read(folder / (c + ".json")) for c in read(ROOT / "tasks.json")}
    expected = 0
    for c, states in refs.items():
        b = states["base"]
        assert ok(b, b) and fails(states["red"]) and not (errors(states["red"]) - errors(b))
        assert [k for k, v in states.items() if accepted(v, b)] == ["0"]
        # Uniform draw without replacement, retry only on a visible failure.
        visible_misses = sum(not ok(states[i], b) for i in ("1", "2"))
        expected += 3 * (1 / 3 + visible_misses / 6)
    trials = [v for states in refs.values() for v in states.values()]
    n = [sum(m["total"] for m in v["tests"].values()) for v in trials]
    return refs, dict(states=len(trials), preexisting=sum(bool(errors(v["base"])) for v in refs.values()),
                      red_failures=sum(len(fails(v["red"])) for v in refs.values()),
                      hidden_only_alternatives=sum(ok(v[k], v["base"]) for v in refs.values() for k in ("1", "2")),
                      min_collected=min(n), max_collected=max(n), expected_uniform=expected,
                      cpu_sec=sum(t["cpu_ns"] for v in trials for t in v["costs"]) / 1e9,
                      elapsed_sec=sum(t["wall_ns"] for v in trials for t in v["costs"]) / 1e9)


def files_for(state, output):
    all_files = state["files"]
    shared = {k for k in all_files if not k.startswith("tests/") and not k.endswith(".ini")}
    if output == "@mypy":
        shared.add("mypy.ini")
    else:
        shared.update(k for k in all_files if k.startswith("tests/") and k not in state["tests"])
        shared.update([output, "pytest.ini"])
    return {k: all_files[k] for k in shared}


def audit_folder(folder, lock, refs):
    schedule = read(lock)["schedule"]
    summary = read(folder / "summary.json")
    settings = read(folder / "settings.json")
    assert settings["lock"] == sha(lock)
    events = [json.loads(line) for line in (folder / "events.jsonl").read_text().splitlines()]
    starts = [datetime.fromisoformat(e["ready"]) for e in events if "ready" in e]
    assert starts == sorted(starts) and "ended" in events[-1]
    assert all(e["model"]["sha256"] == settings["model"]["sha256"] for e in events if "ready" in e)
    manifest = read(folder / "manifest.json")
    assert set(manifest) == {f.name for f in folder.iterdir() if f.is_file() and f.name != "manifest.json"}
    for name, digest in manifest.items():
        assert sha(folder / name) == digest
    with (folder / "runs.csv").open(encoding="utf8", newline="") as f:
        csvrows = list(csv.DictReader(f))
    assert len(csvrows) == len(schedule) == len(set(tuple(x) for x in schedule))
    records, models = [], {}
    for i, (c, seed, arm) in enumerate(schedule, 1):
        v = refs[c]
        log = read(folder / f"run-{i:03d}.json")
        assert (log["index"], log["task"], log["seed"], log["arm"], log["protocol"]) == (i, c, seed, arm, sha(lock))
        session = sum(datetime.fromisoformat(log["started"]) >= stamp for stamp in starts)
        assert session > 0
        decisions, steps = log["decisions"], log["gates"]
        models[c, seed, arm] = [(d["prompt"], d["letter"], d["seed"]) for d in decisions]
        final = v[str(decisions[-1]["selected"])]
        assert log["hidden"] == final["hidden"] and steps[-1]["state"] == str(decisions[-1]["selected"])
        n = Counter(hits=0, stale=0, mypy_calls=0, pytest_calls=0, mismatches=0)
        for s in steps:
            target = v[s["state"]]
            n["mismatches"] += int(s["types"] != target["types"])
            n["mismatches"] += sum(s["tests"][f] != val for f, val in target["tests"].items())
            n["results_checked"] += 1 + len(target["tests"])
            n["cases_requested"] += sum(x["total"] for x in target["tests"].values())
            for field, old in s["hits"].items():
                n["hits"] += 1
                n["stale"] += files_for(v[old], field) != files_for(target, field)
            for field in s["executed"]:
                n["cases_run"] += s["tests"][field]["total"]
                n["skips"] += s["tests"][field]["skipped"]
                n["failure_occurrences"] += len(s["tests"][field]["failed"])
            for tool, cost in s["calls"].items():
                n[tool + "_calls"] += 1
                n["child_ns"] += cost["cpu_ns"]
                n["type_cpu_ns" if tool == "mypy" else "test_cpu_ns"] += cost["cpu_ns"]
                n["test_edit_tool_ns" if s["state"] == "red" else "other_tool_ns"] += cost["cpu_ns"]
        assert n["child_ns"] == log["child_ns"]
        n["cpu_ns"] = n["child_ns"] + log["controller_ns"]
        assert log["cpu_ns"] == n["cpu_ns"]
        n["wall_ns"] = log["wall_ns"]
        n["grade_cpu_ns"] = log["hidden_cost"]["cpu_ns"]
        n["model_cpu_ns"] = sum(d["cpu_ns"] for d in decisions)
        n["other_cpu_ns"] = log["controller_ns"] - n["model_cpu_ns"]
        n["patches"] = len(decisions)
        n["first_correct"] = int(accepted(v[str(decisions[0]["selected"])], v["base"]))
        n["solved"] = int(accepted(final, v["base"]))
        n["recovered"] = int((not n["first_correct"]) and n["solved"])
        n["passed_visible"] = int(ok(final, v["base"]))
        n["observed_green"] = int(not (fails(steps[-1]) or (errors(steps[-1]) - errors(v["base"]))))
        n["false_green"] = n["observed_green"] * (1 - n["passed_visible"])
        n["only_hidden"] = n["passed_visible"] - n["solved"]
        n["green_but_wrong"] = n["observed_green"] * (1 - n["solved"])
        n["trials"] = 1
        csvrow = csvrows[i - 1]
        assert (int(csvrow["index"]), csvrow["arm"], csvrow["task"], int(csvrow["seed"])) == (i, arm, c, seed)
        for k, value in n.items():
            if k in csvrow:
                assert int(csvrow[k]) == value, (i, k)
        records.append((c, seed, arm, log["repo"], session, n))

    def totals(rows):
        by_arm = defaultdict(Counter)
        for row in rows:
            by_arm[row[2]].update(row[-1])
        return by_arm

    def ratios(rows):
        g = totals(rows)
        t = g["tracked"]
        return {a: (t["cpu_ns"] * b["solved"]) / (b["cpu_ns"] * t["solved"])
                if t["solved"] and b["solved"] else None for a, b in g.items() if a != "tracked"}

    groups = totals(records)
    assert set(groups) == set(summary["overall"])
    for arm, counts in groups.items():
        published = summary["overall"][arm]
        for name in set(counts) & set(published):
            assert counts[name] == published[name], (arm, name)
        assert math.isclose(counts["cpu_ns"] / 1e9 / counts["solved"], published["cpu_per_correct"])
    sessions = defaultdict(set)
    for c, seed, arm, repo, session, n in records:
        sessions[c, seed].add(session)
    split = sorted(k for k, v in sessions.items() if len(v) > 1)
    paired = ratios(records)
    identical = {}
    details = {}
    for arm, ratio in paired.items():
        assert math.isclose(ratio, summary["paired"][arm]["cpu_ratio"]["point"])
        identical[arm] = sum(models[c, seed, arm] == models[c, seed, "tracked"] for c, seed in sessions)
        if identical[arm] == len(sessions):
            a, t = groups[arm], groups["tracked"]
            assert a["solved"] == t["solved"]
            # All prompt/answer sequences are identical. Replace both recorded
            # inference costs by each pair's average and retain all other costs.
            # Linearity permits the same calculation on aggregate times.
            half = (a["model_cpu_ns"] - t["model_cpu_ns"]) / 2
            details[arm] = dict(common_model_ratio=(t["cpu_ns"] + half) / (a["cpu_ns"] - half),
                                target_gap_s=(t["cpu_ns"] - .90 * a["cpu_ns"]) / 1e9,
                                cpu_seconds_saved={k: (a[k] - t[k]) / 1e9 for k in
                                    ("cpu_ns", "model_cpu_ns", "type_cpu_ns", "test_cpu_ns", "other_cpu_ns")})
    by_bug = {}
    for c in refs:
        sub = [r for r in records if r[0] == c]
        per = totals(sub)
        by_bug[c] = dict(repo=sub[0][3], ratios=ratios(sub), accepted=per["tracked"]["solved"],
                         trials=per["tracked"]["trials"], visible=per["tracked"]["passed_visible"],
                         proposals=per["tracked"]["patches"],
                         cpu_seconds={k: v["cpu_ns"] / 1e9 for k,v in per.items()})
    if "target_met" in summary:
        passes = all(groups[a]["mismatches"] == groups[a]["stale"] == 0 for a in ("fresh", "flush", "tracked"))
        for a in ("fresh", "flush"):
            own = {(c, seed) for c, seed, arm, *_, x in records if arm == "tracked" and x["solved"]}
            other = {(c, seed) for c, seed, arm, *_, x in records if arm == a and x["solved"]}
            ci = summary["paired"][a]["cpu_ratio"]
            passes &= bool(paired[a] <= .90 and ci["hi"] < 1 and ci["defined"] == 10000 and own >= other)
        assert passes == summary["target_met"]
    by_project = {repo: ratios([r for r in records if r[3] != repo])
                  for repo in sorted({r[3] for r in records})}
    matched = [r for r in records if r[:2] not in split]
    chunks = {}
    for k in range(1, len(starts) + 1):
        rows = [r for r in matched if r[4] == k]
        chunks[str(k)] = dict(n=len(rows), ratios=ratios(rows) if rows else {})
    return dict(counts=groups, identical_prompts_and_answers=identical, ratios=paired,
                matched_model_time=details, by_bug=by_bug,
                leave_out_repo=by_project, split_blocks=split, session_ratios=chunks,
                nonsplit_ratios=ratios(matched), first_runs=[1] + [
                    i + 1 for i in range(1, len(records)) if records[i][4] != records[i - 1][4]])


def main():
    if not __debug__:
        raise RuntimeError("Assertions must be enabled")
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--primary-only", action="store_true")
    cfg = ap.parse_args()
    refs, eligible = reference(ROOT / "reference")
    out = dict(reference=eligible, primary=audit_folder(ROOT / "results", ROOT / "protocol.json", refs))
    if not cfg.primary_only:
        out["direct"] = audit_folder(ROOT / "direct", ROOT / "direct-lock.json", refs)
    with (ROOT / "history.csv").open(encoding="utf8", newline="") as f:
        history = list(csv.DictReader(f))
    assert len(history) == 200 and len(set(r["commit"] for r in history)) == 200
    out["history"] = dict(kinds=Counter(r["kind"] for r in history),
                          one_test=sum(int(r["one_test"]) for r in history))
    path = ROOT / "audit.json"
    encoded = json.dumps(out, indent=2, sort_keys=True)
    if not cfg.primary_only:
        if cfg.write:
            path.write_text(encoded + "\n", encoding="utf-8", newline="\n")
        else:
            assert json.loads(encoded) == read(path)
    print("Independent recalculation passed.")
    print("Primary cost ratios", out["primary"]["ratios"])
    print("Excluding split blocks", out["primary"]["nonsplit_ratios"])
    if "direct" in out:
        print("Shorter workflow", out["direct"]["ratios"])


if __name__ == "__main__":
    main()
