"""The `policy` router: decides the next action from the state, in code.

Pure function, no side effects. Each rule points to the bank rule it implements
(README, "The bank's rules"). The first matching rule wins.
"""
from __future__ import annotations

from bank_tools import ESCALATION_THRESHOLD_MAD

from .declaration import missing_fields

BLOCK_TYPES = {"lost_card", "stolen_card", "unrecognized_transaction"}   # rules 2, 3
CARD_TYPES = {"lost_card", "stolen_card", "card_swallowed_atm", "unrecognized_transaction"}


def identity_key(decl: dict) -> list:
    return [decl.get("cin"), decl.get("full_name"), decl.get("phone"), decl.get("card_last4")]


def card_needed(decl: dict) -> bool:
    return decl.get("incident_type") in CARD_TYPES


def verified(state: dict) -> bool:
    """Identity matches and, for card incidents, the card is one of the customer's."""
    if not state.get("identity_ok"):
        return False
    return state.get("card_ok") is True or not card_needed(state["decl"])


def decide(state: dict) -> str:
    decl = state["decl"]
    turn = state.get("turn", 0)

    # rule 1: case already handed to a human for identity or ticket problems
    if state.get("escalated") in ("identity", "ticket"):
        return "handed_off"

    # rule 1: check identity as soon as we have a CIN plus a name or phone,
    # and again whenever one of them (or the card) changes
    has_identity = decl.get("cin") and (decl.get("full_name") or decl.get("phone"))
    if has_identity and identity_key(decl) != state.get("checked_key"):
        return "verify"

    # rule 1: failed check -> ask once; the same data again or a 2nd failure -> human
    if state.get("verify_problem"):
        recheck_turn = state.get("recheck_turn")
        if state.get("verify_fail", 0) >= 2 or (recheck_turn is not None and turn > recheck_turn):
            return "escalate_identity"
        if recheck_turn is None:
            return "recheck"

    # rules 2, 3: block as soon as identity and card are verified, even if fields are missing
    if (decl.get("incident_type") in BLOCK_TYPES and state.get("identity_ok")
            and state.get("card_ok") is True and state.get("blocked_card") != decl.get("card_last4")):
        return "block"

    # Level 2: ask for ONE missing or invalid thing
    if state.get("invalid") or missing_fields(decl):
        return "ask"

    # complete but not verified yet (e.g. card not on file still pending)
    if not verified(state):
        return "ask" if not has_identity else "recheck"

    # rule 6: every complete, verified declaration ends with a ticket
    if not state.get("ticket_id"):
        if state.get("ticket_failed"):
            return "escalate_ticket"
        return "ticket"

    # rule 5: large amount -> also a human
    amount = decl.get("amount_mad")
    if amount is not None and amount > ESCALATION_THRESHOLD_MAD and state.get("escalated") != "amount":
        return "escalate_amount"

    return "done"
