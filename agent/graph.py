"""LangGraph wiring: nodes, routers and the BankAgent wrapper used by the chat.

See GRAPH.md for the diagram. One graph run = one customer message.
"""
from __future__ import annotations

import datetime as dt
import uuid

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

import bank_tools
from banking_schema import FIELDS, norm_name

from . import replies, talk
from .declaration import clean_candidates, merge, missing_fields
from .policy import card_needed, decide, identity_key
from .state import AgentState, empty_decl


def build_graph(extractor, checkpointer=None):
    """`extractor` must provide:
        classify(user_turns, decl) -> "incident" | "out_of_scope" | "chitchat"
        extract(user_turns, today, asked_field) -> {field: raw value or None}
    """

    # ------------------------------------------------------------ understand
    def ingest(state: AgentState) -> dict:
        turn = state.get("turn", 0) + 1
        last = state["user_turns"][-1]
        update = {"turn": turn, "lang": replies.detect_lang(last, state.get("lang")),
                  "invalid": [], "reply": "", "next_action": "",
                  "events": [],                              # what happens during THIS turn (for the reply)
                  "question": talk.detect_question(last),    # "is my identity verified?" etc.
                  "greeted": talk.is_greeting(last)}
        if turn == 1:  # first message: start a fresh declaration
            update.update(decl=empty_decl(), verify_fail=0, identity_ok=False, card_ok=None,
                          ticket_failed=False, asked_field=None, checked_key=None,
                          recheck_turn=None, verify_problem=None, blocked_card=None,
                          ticket_id=None, escalated=None, customer=None,
                          odd_amount=None, amount_confirmed=None)
        return update

    def guard(state: AgentState) -> dict:
        last = state["user_turns"][-1]
        in_progress = any(v is not None for v in state["decl"].values())
        if not in_progress and talk.is_greeting_only(last):
            return {"scope": "greeting"}                     # "salam" alone: welcome, not a refusal
        scope = extractor.classify(state["user_turns"], state["decl"])
        if scope == "out_of_scope" and in_progress and state.get("question"):
            scope = "chitchat"                               # a question about OUR declaration: answer it
        return {"scope": scope}

    def extract_and_fuse(state: AgentState) -> dict:
        raw = extractor.extract(state["user_turns"], state["today"], state.get("asked_field"))
        valid, invalid = clean_candidates(raw, state["today"])
        # The LLM only fills EMPTY fields: a model guess never replaces a known value.
        # Real corrections by the customer come from the rules ("la la ghlett", new value).
        for f in raw.get("_from_llm", []):
            if state["decl"].get(f) is not None:
                valid.pop(f, None)
        before = state["decl"]
        decl = merge(before, valid, invalid)
        # the customer answered but we could not use it (e.g. first name only): explain and re-ask
        unclear = [f for f in raw.get("_unclear", []) if decl.get(f) is None]
        update = {}

        # an amount under 10 DH is unusual ("-5dh"): ask to confirm once, accept if repeated
        amount = decl.get("amount_mad")
        if amount is not None and amount < 10 and amount != state.get("amount_confirmed"):
            if state.get("odd_amount") == amount:
                update["amount_confirmed"] = amount
            else:
                decl = {**decl, "amount_mad": None}
                unclear.append("amount_mad")
                update["odd_amount"] = amount

        events = list(state.get("events", []))
        if decl.get("incident_type") and decl.get("incident_type") != before.get("incident_type"):
            events.append("type_new")                         # say something human about the incident
        if any(decl.get(f) is not None and decl.get(f) != before.get(f) for f in FIELDS):
            events.append("info_new")
        if decl.get("full_name") and decl.get("full_name") != before.get("full_name"):
            events.append("name_new")
        return {**update, "decl": decl, "invalid": invalid + unclear, "events": events}

    # ------------------------------------------------------------ decide
    def policy(state: AgentState) -> dict:
        return {"next_action": decide(state)}

    # ------------------------------------------------------------ act (tools)
    def verify_customer(state: AgentState) -> dict:
        decl = state["decl"]
        res = bank_tools.find_customer(decl["cin"])
        out = {"customer": res, "checked_key": identity_key(decl)}
        problem = None
        if not res.get("found"):
            problem = "cin"
        else:
            name_ok = bool(decl.get("full_name")) and norm_name(decl["full_name"]) == norm_name(res["full_name"])
            phone_ok = bool(decl.get("phone")) and decl["phone"] == res["phone"]
            if not (name_ok or phone_ok):
                if not decl.get("phone") or not decl.get("full_name"):
                    # rule 1 is "name OR phone": wait for the other one before calling it a failure
                    return {**out, "identity_ok": False, "card_ok": None}
                problem = "cin"
            else:
                out["identity_ok"] = True
                if not state.get("identity_ok"):
                    out["events"] = state.get("events", []) + ["verified"]
                card = decl.get("card_last4")
                if card_needed(decl) and card:
                    out["card_ok"] = card in [c["last4"] for c in res["cards"]]
                    if not out["card_ok"]:
                        problem = "card"
                else:
                    out["card_ok"] = None
        if problem:
            out.update(verify_problem=problem, verify_fail=state.get("verify_fail", 0) + 1)
            if problem == "cin":
                out.update(identity_ok=False, card_ok=None)
        else:
            out.update(verify_problem=None, recheck_turn=None)
        return out

    def block_card(state: AgentState) -> dict:
        card = state["decl"]["card_last4"]
        res = bank_tools.block_card(state["decl"]["cin"], card)
        events = state.get("events", []) + (["blocked"] if res.get("ok") else [])
        return {"blocked_card": card, "events": events}   # remembered even on failure: never retried

    def create_ticket(state: AgentState) -> dict:
        res = bank_tools.create_ticket(state["decl"], today=state["today"])
        if res.get("ok"):
            return {"ticket_id": res["ticket_id"], "events": state.get("events", []) + ["ticket"]}
        return {"ticket_failed": True}

    def escalate(state: AgentState) -> dict:
        reason_by_action = {
            "escalate_identity": ("identity", "identity could not be verified"),
            "escalate_ticket": ("ticket", "ticket refused by the back-office"),
            "escalate_amount": ("amount", f"amount above {bank_tools.ESCALATION_THRESHOLD_MAD} MAD"),
        }
        kind, reason = reason_by_action[state["next_action"]]
        bank_tools.escalate_to_human(reason, state["decl"].get("cin"))
        events = state.get("events", []) + (["advisor"] if kind == "amount" else [])
        return {"escalated": kind, "events": events}

    # ------------------------------------------------------------ reply (ends the turn)
    def ask_one(state: AgentState) -> dict:
        invalid = state.get("invalid") or []
        todo = [f for f in FIELDS if f in invalid] or missing_fields(state["decl"])
        field = todo[0] if todo else "cin"
        return {"reply": talk.ask_reply(state, field, invalid=field in invalid), "asked_field": field}

    def ask_recheck(state: AgentState) -> dict:
        problem = state.get("verify_problem") or "cin"
        return {"reply": talk.recheck_reply(state, problem),
                "recheck_turn": state["turn"], "asked_field": "cin" if problem == "cin" else "card_last4"}

    def confirm(state: AgentState) -> dict:
        return {"reply": talk.confirm_reply(state), "asked_field": None}

    def handoff(state: AgentState) -> dict:
        return {"reply": talk.handoff_reply(state), "asked_field": None}

    def refuse(state: AgentState) -> dict:
        return {"reply": talk.refuse_reply(state)}

    def welcome(state: AgentState) -> dict:
        return {"reply": talk.welcome_reply(state)}

    # ------------------------------------------------------------ routers
    def route_after_guard(state: AgentState) -> str:
        if state["scope"] == "incident":
            return "extract"
        if state["scope"] == "greeting":
            return "welcome"
        in_progress = any(v is not None for v in state["decl"].values())
        return "policy" if in_progress else "refuse"

    def route_policy(state: AgentState) -> str:
        return state["next_action"]

    # ------------------------------------------------------------ wiring
    g = StateGraph(AgentState)
    for name, fn in [("ingest", ingest), ("guard", guard), ("extract", extract_and_fuse),
                     ("policy", policy), ("verify_customer", verify_customer),
                     ("block_card", block_card), ("create_ticket", create_ticket),
                     ("escalate", escalate), ("ask_one", ask_one), ("ask_recheck", ask_recheck),
                     ("confirm", confirm), ("handoff", handoff), ("refuse", refuse),
                     ("welcome", welcome)]:
        g.add_node(name, fn)

    g.add_edge(START, "ingest")
    g.add_edge("ingest", "guard")
    g.add_conditional_edges("guard", route_after_guard,
                            {"extract": "extract", "policy": "policy", "refuse": "refuse", "welcome": "welcome"})
    g.add_edge("extract", "policy")
    g.add_conditional_edges("policy", route_policy, {
        "verify": "verify_customer",
        "recheck": "ask_recheck",
        "escalate_identity": "escalate",
        "escalate_ticket": "escalate",
        "escalate_amount": "escalate",
        "block": "block_card",
        "ask": "ask_one",
        "ticket": "create_ticket",
        "handed_off": "handoff",
        "done": "confirm",
    })
    for tool_node in ("verify_customer", "block_card", "create_ticket", "escalate"):
        g.add_edge(tool_node, "policy")          # act, then decide again
    for reply_node in ("ask_one", "ask_recheck", "confirm", "handoff", "refuse", "welcome"):
        g.add_edge(reply_node, END)               # say something, wait for the customer

    return g.compile(checkpointer=checkpointer or MemorySaver())


class BankAgent:
    """One object per running demo. `send(text)` returns the agent's reply."""

    def __init__(self, extractor, today: str | None = None):
        self.graph = build_graph(extractor)
        self.today = today or dt.date.today().isoformat()
        self.new_conversation()

    def new_conversation(self):
        self.config = {"configurable": {"thread_id": str(uuid.uuid4())}, "recursion_limit": 25}

    def send(self, text: str) -> str:
        out = self.graph.invoke({"user_turns": [text], "today": self.today}, self.config)
        return out["reply"]

    def state(self) -> dict:
        return self.graph.get_state(self.config).values
