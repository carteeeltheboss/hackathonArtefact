"""Score the MODEL ALONE (no rules), to compare prompts: fixed few-shot vs RAG examples.

In the real pipeline the rules answer first and the model only fills gaps, so dev/unseen scores
say little about the prompt. Here every field comes from the model's spans.

    python tools/llm_only_eval.py --data banking_data/dev.jsonl --every 2 --out p_fixed.jsonl
    python tools/llm_only_eval.py --data banking_data/dev.jsonl --every 2 --out p_rag.jsonl --rag
    python banking_data/evaluate.py --gold <the --gold-out file> --pred p_rag.jsonl
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import agent  # noqa: E402,F401
from agent.hybrid import HybridExtractor  # noqa: E402
from agent.llm import LLMExtractor  # noqa: E402
from run_level1 import predict  # noqa: E402


class ModelOnly:
    """Extractor interface of run_level1.predict(), answered by the model only."""

    def __init__(self, rag: bool):
        self.hybrid = HybridExtractor(llm=LLMExtractor(rag=rag))      # reused for its answer cache (LLM_CACHE)

    def extract(self, turns, today, asked_field=None):
        spans = self.hybrid._spans(turns, today, asked_field)
        values = LLMExtractor.to_values(spans, today)
        values["_is_incident"] = spans.get("is_incident")
        return values


ap = argparse.ArgumentParser()
ap.add_argument("--data", required=True)
ap.add_argument("--every", type=int, default=1, help="keep one row in N (faster)")
ap.add_argument("--out", required=True)
ap.add_argument("--gold-out", default=None, help="where to write the matching gold rows")
ap.add_argument("--rag", action="store_true")
a = ap.parse_args()

rows = [json.loads(line) for line in open(a.data, encoding="utf-8")][::a.every]
model = ModelOnly(a.rag)
start = time.time()
with open(a.out, "w", encoding="utf-8") as out:
    for r in rows:
        out.write(json.dumps({"id": r["id"], **predict(model, r["user_turns"], r["today"])},
                             ensure_ascii=False) + "\n")
gold_out = a.gold_out or a.out.replace(".jsonl", "_gold.jsonl")
with open(gold_out, "w", encoding="utf-8") as g:
    for r in rows:
        g.write(json.dumps(r, ensure_ascii=False) + "\n")
print(f"{len(rows)} rows, {time.time() - start:.0f}s, gold rows in {gold_out}")
