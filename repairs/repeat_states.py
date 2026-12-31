"""Repeat all cache-free checks on recreated trees without loading the language model."""
from pathlib import Path
import argparse
import json

import experiment as ex
import projects as p
import reference as ref


def repeat(out):
    ex.check_lock()
    assert out.resolve() != (p.ROOT / "reference").resolve()
    out.mkdir(exist_ok=True, parents=True)
    original = ref.load_ref(p.ROOT / "reference")
    differences, seen = [], 0
    for c, states in original.items():
        target = out / (c + ".json")
        if target.exists():
            fresh = json.loads(target.read_text(encoding="utf-8"))
        else:
            fresh = ref.reference(c)
            ref.to_file(target, fresh)
        assert set(fresh) == set(states)
        for k, before in states.items():
            assert set(before) == set(fresh[k])
            for name in before:
                if name != "costs" and before[name] != fresh[k][name]:
                    differences.append([c, k, name])
            seen += 1
        print(c, seen, "states,", len(differences), "differences", flush=True)
    stats = dict(reference=ex.file_hash(p.ROOT / "protocol.json"), states=seen,
                 fields=["files", "types", "tests", "hidden"], differences=differences)
    ref.to_file(out / "comparison.json", stats)
    if differences:
        raise SystemExit(f"Inspect differences in {out / 'comparison.json'}")
    print("All", seen, "states agree with the original reference, excluding times.")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Assertions are required")
    ap = argparse.ArgumentParser()
    ap.add_argument("dest", type=Path)
    repeat(ap.parse_args().dest)
