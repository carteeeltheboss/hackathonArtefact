"""Graph state: everything the agent remembers between two customer messages."""
from __future__ import annotations

import operator
from typing import Annotated, Optional, TypedDict

from banking_schema import FIELDS


def empty_decl() -> dict:
    return {f: None for f in FIELDS}


class AgentState(TypedDict, total=False):
    # conversation
    user_turns: Annotated[list[str], operator.add]  # new messages are appended
    today: str
    lang: str                     # "ar" | "arabizi" | "fr": style of our replies
    turn: int

    # understanding
    scope: str                    # "incident" | "out_of_scope" | "chitchat"
    decl: dict                    # the 8 fields, value or None
    invalid: list[str]            # fields given this turn but rejected by validation
    asked_field: Optional[str]    # what we asked last turn

    # verification
    customer: Optional[dict]      # find_customer result
    identity_ok: bool             # name or phone matches the CIN on file
    card_ok: Optional[bool]       # card in customer's cards (None = not checked yet)
    verify_problem: Optional[str] # "cin" | "card" after a failed check
    verify_fail: int              # failed checks so far
    checked_key: Optional[list]   # (cin, name, phone, card) of the last check
    recheck_turn: Optional[int]   # turn on which we asked the customer to re-check

    # actions
    blocked_card: Optional[str]   # card we already tried to block
    ticket_id: Optional[str]
    ticket_failed: bool
    escalated: Optional[str]      # "identity" | "ticket" | "amount"

    # conversation feel (reset every turn, read by agent/talk.py)
    events: list[str]             # "type_new", "info_new", "name_new", "verified", "blocked", "ticket", "advisor"
    question: Optional[str]       # status question asked by the customer: identity / card / ticket / next / human
    greeted: bool                 # the customer said salam / bonjour in this message
    odd_amount: Optional[float]   # unusual amount waiting for confirmation
    amount_confirmed: Optional[float]

    # control
    next_action: str
    reply: str
