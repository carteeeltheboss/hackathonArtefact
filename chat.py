"""Terminal demo for Levels 2 and 3: the jury types as the customer.

    python chat.py                 rules only
    python chat.py --llm           rules + LLM backup with RAG examples (LLM_BACKEND / LLM_BASE_URL / LLM_MODEL)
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


def make_extractor(llm: bool, no_rag: bool = False):
    """Rules only, or rules + LLM backup (RAG examples unless no_rag). Shared with web.py."""
    if llm:
        from agent.hybrid import HybridExtractor
        from agent.llm import LLMExtractor
        return HybridExtractor(llm=LLMExtractor(rag=not no_rag))
    from agent.rules import RuleExtractor
    return RuleExtractor()


def mode_name(llm: bool, no_rag: bool = False) -> str:
    if not llm:
        return "rules only (no LLM)"
    return "rules + LLM backup" + (" + fixed examples" if no_rag else " + RAG examples")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--llm", action="store_true")
    ap.add_argument("--no-rag", action="store_true", help="with --llm: 4 fixed examples instead of RAG")
    ap.add_argument("--debug", action="store_true")
    ap.add_argument("--today", default=None, help="YYYY-MM-DD, default: real date")
    ap.add_argument("--keep-log", action="store_true", help="do not clear actions_log.jsonl at start")
    a = ap.parse_args()

    if not a.keep_log and os.path.exists(bank_tools.LOG_PATH):
        os.remove(bank_tools.LOG_PATH)          # the jury must see a clean log
    bank_tools.reset()

    extractor = make_extractor(a.llm, a.no_rag)
    bot = BankAgent(extractor, today=a.today)
    mode = mode_name(a.llm, a.no_rag)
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
