"""Compare two result files run by run.

    python compare.py committed.json results.json

Fails if any run changed from recovered to stuck or back.
"""
import json
import sys


def load(path):
    with open(path, encoding="utf-8") as f:
        return {(r["group"], r["label"], json.dumps(r["config"], sort_keys=True)): r for r in json.load(f)}


def main(old_path, new_path):
    old, new = load(old_path), load(new_path)
    shared = [k for k in old if k in new]
    print(f"{len(new) - len(shared)} new runs, {len(old) - len(shared)} no longer present")
    same = sum(all(new[k].get(f) == v for f, v in old[k].items()) for k in shared)
    flipped = [k for k in shared if (old[k]["recovery"] is None) != (new[k]["recovery"] is None)]
    print(f"{len(shared)} shared runs, {same} identical, {len(flipped)} with a different outcome")
    for k in flipped:
        print("  different outcome:", k)
    return 1 if flipped else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
