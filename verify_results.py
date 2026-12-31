"""Recompute the 1.01x repository study's point estimates with the standard library.

Run python verify_results.py beside agent-reuse-v2.zip. Checks the published
archive and its manifest, schedules, final grades, tool calls, timing totals,
and any CSV mirrors in benchmarks/. No extraction, network or model required.
For full replay checks and bootstrap intervals see verify.py inside the ZIP.
"""
from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path
import re
import sys
from zipfile import BadZipFile, ZipFile


ZIP_SHA256 = "9285d01259ab4a92c393ebcd10170b9ab71c42edd5214464703b1f270fdf0200"
PREFIX = "agent-reuse-v2/"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read_bundle(path):
    require(hashlib.sha256(path.read_bytes()).hexdigest() == ZIP_SHA256,
            f"{path.name}: expected the unchanged published v2 ZIP")
    with ZipFile(path) as archive:
        hashes = json.loads(archive.read(PREFIX + "SHA256.json"))
        require(len(hashes) + 1 == len(archive.namelist()), "archive member count")
        files = {}
        for name, digest in hashes.items():
            data = archive.read(PREFIX + name)
            require(hashlib.sha256(data).hexdigest() == digest, f"checksum: {name}")
            files[name] = data
    print(f"Verified {len(files)} archived files.")
    return files


def errors(state):
    # A patch may move pre-existing diagnostics to different line numbers.
    return Counter(re.sub(r"^(.+?\.py):\d+(?::\d+)?: ", r"\1: ", msg)
                   for msg in state["types"]["messages"] if ": error: " in msg)


def grade(run, reference):
    gates = run["gates"]
    final = reference[gates[-1]["state"]]
    require(final["hidden"] == run["hidden"], f"hidden grade: run {run['index']}")
    passed = not (errors(final) - errors(reference["base"]) or
                  any(test["failed"] for test in final["tests"].values()))
    calls = [tool for step in gates for tool in step["calls"]]
    child = sum(cost["cpu_ns"] for step in gates for cost in step["calls"].values())
    require(run["cpu_ns"] == run["controller_ns"] + child == run["controller_ns"] + run["child_ns"],
            f"CPU accounting: run {run['index']}")
    mismatches = 0
    for step in gates:
        clean = reference[step["state"]]
        mismatches += step["types"] != clean["types"]
        mismatches += sum(step["tests"][k] != v for k, v in clean["tests"].items())
    return dict(solved=int(passed and final["hidden"] == ["pass"] * 3),
                mypy_calls=calls.count("mypy"), pytest_calls=calls.count("pytest"),
                mismatches=mismatches, cpu_ns=run["cpu_ns"], wall_ns=run["wall_ns"])


def report(files, folder, protocol, mirror, expected):
    table = files[folder + "/runs.csv"].decode("utf-8").splitlines()
    if mirror.exists():
        require(mirror.read_text(encoding="utf-8").splitlines() == table,
                f"{mirror.name}: CSV differs from archive")
        print(f"Verified {mirror.name}.")
    schedule = json.loads(files[protocol])["schedule"]
    rows = list(csv.DictReader(table))
    require(len(rows) == len(schedule) == expected, f"{folder}: incomplete schedule")
    summary = json.loads(files[folder + "/summary.json"])
    totals, successes = defaultdict(Counter), defaultdict(set)
    for index, (row, plan) in enumerate(zip(rows, schedule), 1):
        name = f"{folder}/run-{index:03d}.json"
        run = json.loads(files[name])
        task, seed, arm = plan
        require([run["task"], run["seed"], run["arm"]] == plan, f"{name}: schedule")
        score = grade(run, json.loads(files[f"reference/{task}.json"]))
        fields = dict(index=index, repo=run["repo"], task=task, seed=seed, arm=arm,
                      final_option=run["gates"][-1]["state"], **score)
        require(run["index"] == index and all(row[k] == str(v) for k, v in fields.items()),
                f"{name}: CSV mismatch")
        totals[arm].update(n=1, **score)
        if score["solved"]:
            successes[arm].add((task, seed))

    print(f"{folder} ({expected} runs)   fixed    mypy  pytest  mismatches   CPU/fix  wall/fix (s)")
    require(set(totals) == set(summary["overall"]), f"{folder}: policies")
    for arm in summary["overall"]:
        counts = totals[arm]
        require(all(v == summary["overall"][arm][k] for k, v in counts.items()),
                f"{folder}/{arm}: summary mismatch")
        # All attempts count towards cost, including failures and retries.
        fixed = counts["solved"]
        print(f"  {arm:18} {fixed:2}/{counts['n']} {counts['mypy_calls']:7} {counts['pytest_calls']:7}"
              f" {counts['mismatches']:11} {counts['cpu_ns']/1e9/fixed:9.4f} {counts['wall_ns']/1e9/fixed:9.4f}")

    for arm in ("fresh", "flush", "simple"):
        if arm not in totals:
            continue
        require(successes[arm] == successes["tracked"], f"{folder}/{arm}: different fixes")
        # The denominators cancel because both policies fixed the same cases.
        cpu = 1 - totals["tracked"]["cpu_ns"] / totals[arm]["cpu_ns"]
        wall = 1 - totals["tracked"]["wall_ns"] / totals[arm]["wall_ns"]
        print(f"  tracked vs {arm}: {cpu:+.2%} CPU, {wall:+.2%} elapsed saved per fix")


def verify(root):
    files = read_bundle(root / "agent-reuse-v2.zip")
    csv_dir = root / "benchmarks"
    report(files, "results", "protocol.json", csv_dir / "repository-runs.csv", 240)
    report(files, "direct", "direct-lock.json", csv_dir / "repository-direct.csv", 96)


if __name__ == "__main__":
    try:
        verify(Path(__file__).resolve().parent)
    except (OSError, ValueError, KeyError, BadZipFile) as exc:
        sys.exit(f"Verification failed: {exc}")
