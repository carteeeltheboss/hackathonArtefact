"""Print the field errors of a predictions file against gold, grouped by field.

    python tools/errors.py banking_data/dev.jsonl predictions_dev.jsonl [field]
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "banking_data"))
from banking_schema import FIELDS, normalize_field  # noqa: E402


def load(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def main():
    gold_rows = load(sys.argv[1])
    preds = {r["id"]: r for r in load(sys.argv[2])}
    only = sys.argv[3] if len(sys.argv) > 3 else None
    for g in gold_rows:
        p = preds[g["id"]]
        gold = g["gold"]
        diffs = []
        for f in FIELDS:
            gv, pv = normalize_field(f, gold["fields"].get(f)), normalize_field(f, p["fields"].get(f))
            if gv != pv and (only is None or only == f):
                diffs.append(f"{f}: gold={gold['fields'].get(f)!r} pred={p['fields'].get(f)!r}")
        if only in (None, "status") and gold["status"] != p["status"]:
            diffs.append(f"status: gold={gold['status']} pred={p['status']}")
        if diffs:
            print(f"\n## {g['id']} {g['style']} {g['tags']} today={g['today']}")
            for t in g["user_turns"]:
                print("  >", t)
            for d in diffs:
                print("  !", d)


if __name__ == "__main__":
    main()
