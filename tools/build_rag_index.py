"""Build the RAG index from train.jsonl (train only: dev and unseen stay unseen).

    python tools/build_rag_index.py              # writes rag_index/examples.jsonl
Each line: {"id", "style", "tags", "today", "text", "spans"}; "spans" is the answer the model
must give (llm.py format). Rows whose gold values cannot be located in the text are skipped.
"""
import json
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agent.rag import INDEX_DIR, span_example  # noqa: E402

src = sys.argv[1] if len(sys.argv) > 1 else "banking_data/train.jsonl"
os.makedirs(INDEX_DIR, exist_ok=True)
kept, skipped = 0, Counter()
with open(src, encoding="utf-8") as f, open(os.path.join(INDEX_DIR, "examples.jsonl"), "w", encoding="utf-8") as out:
    for line in f:
        r = json.loads(line)
        user = next(m["content"] for m in r["messages"] if m["role"] == "user")
        gold = json.loads(next(m["content"] for m in r["messages"] if m["role"] == "assistant"))
        turns = user.split("\n")
        spans = span_example(turns, r["today"], gold)
        if spans is None:
            skipped[r["style"]] += 1
            continue
        kept += 1
        out.write(json.dumps({"id": r["id"], "style": r["style"], "tags": r["tags"], "today": r["today"],
                              "text": user, "spans": spans}, ensure_ascii=False) + "\n")
# embeddings.npy (method "st") depends on examples.jsonl: remove it so it is rebuilt
emb = os.path.join(INDEX_DIR, "embeddings.npy")
if os.path.exists(emb):
    os.remove(emb)
print(f"kept {kept}, skipped {sum(skipped.values())} {dict(skipped)}")
