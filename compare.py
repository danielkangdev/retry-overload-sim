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
    if old.keys() != new.keys():
        print("the two files hold different experiments")
        return 1
    same = sum(old[k] == new[k] for k in old)
    flipped = [k for k in old if (old[k]["recovery"] is None) != (new[k]["recovery"] is None)]
    print(f"{len(old)} runs, {same} identical, {len(flipped)} with a different outcome")
    for k in flipped:
        print("  different outcome:", k)
    return 1 if flipped else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
