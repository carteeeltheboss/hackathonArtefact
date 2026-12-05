"""Convert train.jsonl (chat format) to the dev.jsonl format, so evaluate.py can score on it.

    python tools/train_as_gold.py banking_data/train.jsonl train_gold.jsonl
"""
import json
import sys

src, dst = sys.argv[1], sys.argv[2]
with open(src, encoding="utf-8") as f, open(dst, "w", encoding="utf-8") as out:
    for i, line in enumerate(f):
        r = json.loads(line)
        user = next(m["content"] for m in r["messages"] if m["role"] == "user")
        gold = json.loads(next(m["content"] for m in r["messages"] if m["role"] == "assistant"))
        out.write(json.dumps({"id": r.get("id", f"train_{i}"), "today": r["today"], "style": r["style"],
                              "tags": r["tags"], "user_turns": user.split("\n"), "gold": gold},
                             ensure_ascii=False) + "\n")
