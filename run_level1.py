"""Level 1: read conversations, write predictions.jsonl in the format evaluate.py expects.

    python run_level1.py --data banking_data/dev.jsonl --out predictions_dev.jsonl            (rules only)
    python run_level1.py --data banking_data/dev.jsonl --out predictions_dev.jsonl --llm      (rules + LLM)
    python banking_data/evaluate.py --gold banking_data/dev.jsonl --pred predictions_dev.jsonl

--llm reads LLM_BACKEND / LLM_BASE_URL / LLM_MODEL (see agent/llm.py) and uses RAG examples
(rag_index/, built by tools/build_rag_index.py); --no-rag for the 4 fixed examples.
Accepts dev/test rows ({"id","today","user_turns"}) and train rows ({"messages": [...]}).
"""
from __future__ import annotations

import argparse
import json
import time

import agent  # noqa: F401  (puts banking_data on the path)
from agent.declaration import apply_type_rules, clean_candidates, missing_fields, status_of
from agent.rules import RuleExtractor
from agent.state import empty_decl

IDENTITY_FIELDS = ["full_name", "cin", "phone", "card_last4", "amount_mad"]


def turns_of(row: dict) -> list[str]:
    if "user_turns" in row:
        return row["user_turns"]
    user = next(m["content"] for m in row["messages"] if m["role"] == "user")
    return user.split("\n")


def predict(extractor, turns: list[str], today: str) -> dict:
    raw = extractor.extract(turns, today)
    has_identity = any(raw.get(f) for f in IDENTITY_FIELDS)
    # not a declaration: nothing that identifies a customer, and either no incident words
    # or the LLM read it as a question ("combien coûte un virement ?")
    if not has_identity and (raw.get("incident_type") is None or raw.get("_is_incident") is False):
        return {"status": "out_of_scope", "fields": empty_decl(), "missing": []}
    valid, _invalid = clean_candidates(raw, today)
    decl = apply_type_rules({**empty_decl(), **valid})
    return {"status": status_of(decl), "fields": decl, "missing": missing_fields(decl)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", default="predictions.jsonl")
    ap.add_argument("--llm", action="store_true", help="rules + LLM backup (needs a model)")
    ap.add_argument("--no-rag", action="store_true", help="with --llm: 4 fixed examples instead of RAG")
    ap.add_argument("--always-llm", action="store_true", help="call the LLM even when rules are complete")
    a = ap.parse_args()
    if a.llm:
        from agent.hybrid import HybridExtractor
        from agent.llm import LLMExtractor
        extractor = HybridExtractor(llm=LLMExtractor(rag=not a.no_rag), always_call_llm=a.always_llm)
    else:
        extractor = RuleExtractor()
    start = time.time()
    n = 0
    with open(a.data, encoding="utf-8") as f, open(a.out, "w", encoding="utf-8") as out:
        for i, line in enumerate(f):
            if not line.strip():
                continue
            row = json.loads(line)
            pred = predict(extractor, turns_of(row), row["today"])
            out.write(json.dumps({"id": row.get("id", f"row_{i}"), **pred}, ensure_ascii=False) + "\n")
            n += 1
    print(f"wrote {a.out}  ({n} rows, {time.time() - start:.1f}s)")
    if a.llm:
        print("llm stats:", extractor.stats)


if __name__ == "__main__":
    main()
