"""Replay the stored choices, grade final patches, and compute matched intervals.

Uses only the Python standard library. The replay does not estimate new timings.
"""
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import random
import sys

from agent import ARMS, CASES, CONDITIONS, episode, schedule, validate_tasks
from run import ROOT, RUNTIME, SAMPLING, SHA, digest, inputs


def replay(args, row):
    """Reconstruct every prompt, write, read and test without invoking an LLM."""
    case, condition, seed, arm = args
    generated = iter(e for e in row["events"] if e["tool"] == "model")

    def choose(message, sample_seed):
        event = next(generated)
        assert message == event["prompt"] and sample_seed == event["seed"]
        assert 0 < event["input_tokens"] < RUNTIME["n_ctx"] and event["output_tokens"] == 1
        return {k: event[k] for k in ("letter", "input_tokens", "output_tokens", "inference_ns")}

    check = episode(case, condition, seed, arm, choose)
    for key in ("cpu_ns", "wall_ns", "bookkeeping_ns"):
        assert row[key] >= 0
        check[key] = row[key]
    for a, b in zip(check["events"], row["events"], strict=True):
        if a["tool"] == "read":
            assert b["disk_ns"] >= 0 and (not b["hit"] or b["disk_ns"] == 0)
            a["disk_ns"] = b["disk_ns"]
    assert json.loads(json.dumps(check)) == row
    assert next(generated, None) is None


def measurements(row):
    events = row["events"]
    reads = [e for e in events if e["tool"] == "read"]
    models = [e for e in events if e["tool"] == "model"]
    hits = sum(e["hit"] for e in reads)
    stale = [e for e in reads if e["version"] != e["current"]]
    writes = sum(e.get("actor") == "agent" for e in events)
    tests = sum(e["tool"] == "test" for e in events)
    requests = len(reads) + writes + tests
    return dict(n=1, solved=int(row["completed"]), visible=int(row["visible"]),
                hidden_pass=sum(t["expected"] == t["got"] for t in row["hidden"]),
                proposals=len(models), read_requests=len(reads), hits=hits, stale_reads=len(stale),
                stale_contracts=sum(e["path"].endswith(".md") for e in stale),
                tests=tests, writes=writes, requests=requests, executed=requests - hits,
                input_tokens=sum(e["input_tokens"] for e in models),
                output_tokens=sum(e["output_tokens"] for e in models),
                cpu_ns=row["cpu_ns"], wall_ns=row["wall_ns"], bookkeeping_ns=row["bookkeeping_ns"],
                disk_ns=sum(e["disk_ns"] for e in reads), inference_ns=sum(e["inference_ns"] for e in models))


def aggregate(block):
    data = Counter()
    for row in block:
        data.update(row)
    return data


def rates(total):
    n, correct = total["n"], total["solved"]
    return dict(completion_pct=100 * correct / n, calls_per_task=total["executed"] / n,
                ms_per_task=total["wall_ns"] / n / 1e6,
                tokens_per_task=(total["input_tokens"] + total["output_tokens"]) / n,
                cpu_s_per_fix=total["cpu_ns"] / correct / 1e9 if correct else None,
                wall_s_per_fix=total["wall_ns"] / correct / 1e9 if correct else None)


def contrast(a, b):
    x, y = rates(a), rates(b)
    values = {k: x[k] - y[k] if None not in (x[k], y[k]) else None for k in x}
    values["cpu_ratio"] = x["cpu_s_per_fix"] / y["cpu_s_per_fix"] if x["cpu_s_per_fix"] is not None and y["cpu_s_per_fix"] else None
    return values


def quantile(values, fraction):
    position = (len(values) - 1) * fraction
    i = int(position)
    return values[i] + (values[i + 1] - values[i]) * (position - i) if len(values) > 1 else values[0]


def compare(pairs, baseline):
    # Keep both scenarios and all seeds together, stratifying by synthetic project.
    projects = defaultdict(list)
    for case in CASES:
        projects[case.project].append(case.ident)
    samples = {arm: {c.ident: aggregate([block[arm] for key, block in pairs.items() if key[0] == c.ident])
                     for c in CASES} for arm in ("tracked", baseline)}
    keys = ("n", "solved", "executed", "input_tokens", "output_tokens", "cpu_ns", "wall_ns")

    def summary(ids):
        return contrast(*({key: sum(sample[i][key] for i in ids) for key in keys} for sample in samples.values()))

    point = summary([case.ident for case in CASES])
    rng = random.Random(20261229)
    draws = defaultdict(list)
    for _ in range(10000):
        ids = [rng.choice(group) for group in projects.values() for _ in group]
        for key, value in summary(ids).items():
            if value is not None:
                draws[key].append(value)
    intervals = {}
    for key, estimate in point.items():
        values = sorted(draws[key])
        intervals[key] = dict(estimate=estimate, defined=len(values),
                              low=quantile(values, 0.025) if values else None,
                              high=quantile(values, 0.975) if values else None)
    switches = Counter((v["tracked"]["solved"], v[baseline]["solved"]) for v in pairs.values())
    return {"tracked_only": switches[1, 0], "baseline_only": switches[0, 1], "contrasts": intervals}


def evaluate(rows):
    pairs = defaultdict(dict)
    flat = []
    for args, row in zip(schedule(), rows, strict=True):
        replay(args, row)
        key = row["task"], row["condition"], row["seed"]
        metrics = measurements(row)
        pairs[key][row["arm"]] = metrics
        flat.append({k: row[k] for k in ("task", "condition", "seed", "arm")} | metrics)
    assert len(pairs) == 96 and all(set(v) == set(ARMS) for v in pairs.values())
    totals = {}
    for condition in ("all", *CONDITIONS):
        totals[condition] = {}
        for arm in ARMS:
            total = aggregate([v[arm] for k, v in pairs.items() if condition == "all" or k[1] == condition])
            totals[condition][arm] = dict(total) | rates(total)
    diffs = {a: compare(pairs, a) for a in ("fresh", "flush", "exact")}
    success = totals["all"]["tracked"]["stale_reads"] == 0
    for arm in ("fresh", "flush"):
        ratio = diffs[arm]["contrasts"]["cpu_ratio"]
        success &= (diffs[arm]["baseline_only"] == 0 and ratio["defined"] == 10000
                    and ratio["estimate"] <= 0.90 and ratio["high"] < 1)
    return {"totals": totals, "paired": diffs, "target_met": success}, flat


def main():
    if len(sys.argv) != 2 or not __debug__:
        raise SystemExit("python score.py OUTPUT_DIRECTORY (do not use -O)")
    validate_tasks()
    folder = Path(sys.argv[1])
    settings = json.loads((folder / "settings.json").read_text("utf-8"))
    assert settings["sha256"] == SHA and settings["sampling"] == SAMPLING and settings["runtime"] == RUNTIME
    assert settings["protocol_sha256"] == digest(ROOT / "protocol.json")
    assert json.loads((ROOT / "protocol.json").read_text("utf-8")) == inputs()
    rows = [json.loads(line) for line in (folder / "episodes.jsonl").read_text("utf-8").splitlines()]
    result, flat = evaluate(rows)
    out = folder / "summary.json"
    rendered = json.dumps(result, indent=2) + "\n"
    if out.exists():
        assert json.loads(out.read_text("utf-8")) == result, "Summary did not reproduce"
    else:
        out.write_text(rendered, encoding="utf-8", newline="\n")
    csv_path = folder / "episodes.csv"
    if csv_path.exists():
        with csv_path.open(encoding="utf-8", newline="") as stream:
            assert list(csv.DictReader(stream)) == [{k: str(v) for k, v in row.items()} for row in flat]
    else:
        with csv_path.open("x", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=flat[0], lineterminator="\n")
            writer.writeheader()
            writer.writerows(flat)
    print(len(rows), "episodes reconstructed. Target met:", result["target_met"])
    for arm, m in result["totals"]["all"].items():
        print(arm, m["solved"], "solved,", m["executed"], "tools,", m["stale_reads"], "stale reads")


if __name__ == "__main__":
    main()
