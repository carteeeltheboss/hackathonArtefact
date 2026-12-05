"""Terminal demo for Levels 2 and 3: the jury types as the customer.

    python chat.py                 rules only
    python chat.py --llm           rules + LLM backup (LLM_BACKEND / LLM_BASE_URL / LLM_MODEL)
    python chat.py --debug         also show the declaration and the actions after each turn

Commands: /new (new customer), /quit
"""
from __future__ import annotations

import argparse
import json
import os
import warnings

# harmless LangChain warning on Python 3.14 ("Pydantic V1 ... not compatible"): keep the demo clean
warnings.filterwarnings("ignore", message=".*Pydantic V1.*")

import agent  # noqa: F401,E402
import bank_tools
from agent.graph import BankAgent


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--llm", action="store_true")
    ap.add_argument("--rag", action="store_true", help="with --llm: few-shot examples retrieved from train")
    ap.add_argument("--debug", action="store_true")
    ap.add_argument("--today", default=None, help="YYYY-MM-DD, default: real date")
    ap.add_argument("--keep-log", action="store_true", help="do not clear actions_log.jsonl at start")
    a = ap.parse_args()

    if not a.keep_log and os.path.exists(bank_tools.LOG_PATH):
        os.remove(bank_tools.LOG_PATH)          # the jury must see a clean log
    bank_tools.reset()

    if a.llm:
        from agent.hybrid import HybridExtractor
        from agent.llm import LLMExtractor
        extractor = HybridExtractor(llm=LLMExtractor(rag=a.rag))
    else:
        from agent.rules import RuleExtractor
        extractor = RuleExtractor()
    bot = BankAgent(extractor, today=a.today)
    mode = ("rules + LLM backup" + (" + RAG examples" if a.rag else "")) if a.llm else "rules only (no LLM)"
    print(f"Agent ready (today = {bot.today}, mode = {mode}). Type /new for a new customer, /quit to stop.\n")

    while True:
        try:
            text = input("Client > ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not text:
            continue
        if text == "/quit":
            break
        if text == "/new":
            bot.new_conversation()
            print("--- new customer ---\n")
            continue
        print("Agent  >", bot.send(text), "\n")
        if a.debug:
            s = bot.state()
            known = {k: v for k, v in s["decl"].items() if v is not None}
            print("   decl   :", json.dumps(known, ensure_ascii=False))
            print("   verify :", {"identity_ok": s.get("identity_ok"), "card_ok": s.get("card_ok"),
                                  "fails": s.get("verify_fail")},
                  "| blocked:", s.get("blocked_card"), "| ticket:", s.get("ticket_id"),
                  "| escalated:", s.get("escalated"))
            if a.llm:
                print("   llm    :", extractor.stats)
            print()


if __name__ == "__main__":
    main()
