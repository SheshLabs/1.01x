"""Independent numerical check of paired task-resampling intervals.

All compared policies here pass or fail on the same pairs. Every bug has at
least one accepted trial. In every draw the same, nonzero counts therefore
cancel from each per-correct cost ratio. This permits exact weighted counting
of the resampling distribution for these comparisons. The locked decision
uses the 10,000 sampled draws in analysis.py.
"""
from bisect import bisect_right
from collections import Counter, defaultdict
from itertools import combinations_with_replacement, product, accumulate
from math import factorial, prod
from pathlib import Path
import argparse
import json

ROOT = Path(__file__).resolve().parent
RESOLUTION = 10 ** 9


def read(p):
    return json.loads(p.read_text(encoding="utf-8"))


def four_bugs(costs):
    assert len(costs) == 4
    options = []
    for selected in combinations_with_replacement(range(4), 4):
        weight = factorial(4) // prod(factorial(n) for n in Counter(selected).values())
        chosen = [costs[i] for i in selected]
        options.append((sum(x for x, _ in chosen), sum(y for _, y in chosen), weight))
    assert len(options) == 35 and sum(w for _, _, w in options) == 256
    return options


def combine(a, b):
    return [(u + x, v + y, w * z) for (u, v, w), (x, y, z) in product(a, b)]


def count_at(left, right, threshold):
    """For each left draw, binary search the compatible right draws using integer arithmetic."""
    keys, weights = zip(*sorted((RESOLUTION * x - threshold * y, w) for x, y, w in right))
    prefix = list(accumulate(weights, initial=0))
    return sum(w * prefix[bisect_right(keys, threshold * y - RESOLUTION * x)] for x, y, w in left)


def bounds(four_sets):
    a, b, c, d = map(four_bugs, four_sets)
    left, right = combine(a, b), combine(c, d)
    total = sum(w for _, _, w in left) * sum(w for _, _, w in right)
    assert total == 4 ** 16
    top = 1 + max(x * RESOLUTION // y for group in four_sets for x, y in group)
    assert count_at(left, right, top) == total and count_at(left, right, 0) == 0

    def find(rank):
        # Return the first 1e-9 grid point whose CDF includes this zero-based rank.
        low, high = 0, top
        while high - low > 1:
            mid = (low + high) // 2
            if count_at(left, right, mid) > rank:
                high = mid
            else:
                low = mid
        return high / RESOLUTION

    def quantile(numerator):
        rank, frac = divmod((total - 1) * numerator, 40)
        v0 = find(rank)
        # If the next rank lies on the same point, avoid a second bisection.
        if count_at(left, right, round(v0 * RESOLUTION)) > rank + 1:
            return v0
        return v0 + (find(rank + 1) - v0) * (frac / 40)

    return dict(lo=quantile(1), hi=quantile(39), ordered_draws=total)


def checks(folder, other):
    refs = {c: read(ROOT / "reference" / (c + ".json")) for c in read(ROOT / "tasks.json")}
    per_task = defaultdict(lambda: defaultdict(dict))
    for file in sorted(folder.glob("run-*.json")):
        r = read(file)
        if r["arm"] not in ("tracked", *other):
            continue
        # The separate reference verifier requires option zero to be the sole accepted state.
        c = r["task"]
        assert refs[c]["0"]["hidden"] == ["pass"] * 3
        pair = (r["arm"], r["seed"])
        data = per_task[r["repo"]][c]
        assert pair not in data
        data[pair] = (r["cpu_ns"], r["decisions"][-1]["selected"] == 0)
    assert len(per_task) == 4
    results = {}
    for arm in other:
        projects = []
        for tasks in per_task.values():
            costs = []
            for seed_data in tasks.values():
                x, y = [[seed_data[name, seed] for seed in (17, 47, 83)] for name in ("tracked", arm)]
                assert [g for _, g in x] == [g for _, g in y] and any(g for _, g in x)
                costs.append((sum(n for n, _ in x), sum(n for n, _ in y)))
            projects.append(costs)
        results[arm] = bounds(projects)
        primary = read(folder / "summary.json")["paired"][arm]["cpu_ratio"]
        results[arm]["largest_abs_difference_from_sampled_endpoints"] = max(
            abs(primary[k] - results[arm][k]) for k in ("lo", "hi"))
    return results


def self_check():
    # The CDF counter can also be tested by direct multiplication on small cases.
    a = [(1, 6, 2), (3, 4, 1), (7, 8, 6)]
    b = [(1, 1, 3), (1, 5, 10)]
    for level in range(0, 11):
        threshold = level * RESOLUTION // 10
        assert count_at(a, b, threshold) == sum(w for x, y, w in combine(a, b)
                                               if RESOLUTION * x <= threshold * y)
    trial = bounds([[(10, 20)] * 4] * 4)
    assert trial["lo"] == trial["hi"] == .5


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Assertions are required")
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--primary-only", action="store_true")
    cfg = ap.parse_args()
    self_check()
    result = dict(main=checks(ROOT / "results", ["fresh", "flush", "simple"]))
    if not cfg.primary_only:
        result["direct"] = checks(ROOT / "direct", ["fresh"])
        path = ROOT / "intervals.json"
        if cfg.write:
            path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
        else:
            assert result == read(path)
    print(json.dumps(result, indent=2))
