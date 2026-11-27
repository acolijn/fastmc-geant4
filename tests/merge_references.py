#!/usr/bin/env python
"""Add up reference files of make_python_reference.py made with different seeds.

Usage: merge_references.py <output> <input> <input> ...
"""

import json
import sys


def main():
    out, paths = sys.argv[1], sys.argv[2:]
    merged = None
    for path in paths:
        with open(path) as handle:
            part = json.load(handle)
        if merged is None:
            merged = part
            merged["seed"] = [part["seed"]]
            continue
        for key in ("energy_keV", "nscatter", "edep_max_keV", "source"):
            assert merged[key] == part[key], f"{key} differs in {path}"
        merged["seed"].append(part["seed"])
        for key, value in part.items():
            if key in ("primaries", "events", "seconds") or key.startswith("sum_w"):
                merged[key] += value
            elif isinstance(value, dict):
                assert merged[key]["edges"] == value["edges"]
                for name in ("sum_w", "sum_w2"):
                    merged[key][name] = [a + b for a, b in zip(merged[key][name], value[name])]
    with open(out, "w") as handle:
        json.dump(merged, handle, indent=1)
    rate = merged["sum_w"] / merged["primaries"]
    error = merged["sum_w2"] ** 0.5 / merged["primaries"]
    print(f"{len(paths)} files, {merged['primaries']} primaries, events per primary {rate:.5e} +- {error:.1e}")


if __name__ == "__main__":
    main()
