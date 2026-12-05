"""Pure functions on the declaration: clean candidates, merge, compute missing/status.

Shared by Level 1 (batch scoring) and the LangGraph agent (Levels 2-3).
"""
from __future__ import annotations

from banking_schema import (APPLICABLE_BY_TYPE, CITY_ALIASES, FIELDS, normalize_field,
                            required_fields, validate_fields)


def clean_value(field: str, value):
    """Normalise one raw value to the output format. None if empty."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if field == "full_name":
        return " ".join(str(value).split())
    if field == "city":
        key = " ".join(str(value).split()).casefold()
        return CITY_ALIASES.get(key, str(value).strip())
    if field == "amount_mad":
        return normalize_field("amount_mad", value)
    return normalize_field(field, value)


def clean_candidates(raw: dict, today: str) -> tuple[dict, list[str]]:
    """Return (valid values, invalid field names). A value that breaks a rule is dropped:
    a wrong value costs more than a missing one."""
    values = {f: clean_value(f, raw.get(f)) for f in FIELDS}
    values = {f: v for f, v in values.items() if v is not None}
    errors = validate_fields(values, today)
    invalid = [f for f in FIELDS if f in errors]
    valid = {f: v for f, v in values.items() if f not in errors}
    return valid, invalid


def apply_type_rules(decl: dict) -> dict:
    """Null the fields that cannot apply to this incident type (e.g. card for a transfer)."""
    itype = decl.get("incident_type")
    if itype not in APPLICABLE_BY_TYPE:
        return decl
    allowed = set(APPLICABLE_BY_TYPE[itype])
    return {f: (v if f in allowed else None) for f, v in decl.items()}


def merge(decl: dict, valid: dict, invalid: list[str]) -> dict:
    """Last value wins. An invalid new value also clears the old one (customer said it changed)."""
    out = dict(decl)
    out.update(valid)
    for f in invalid:
        out[f] = None
    return apply_type_rules(out)


def missing_fields(decl: dict) -> list[str]:
    req = required_fields(decl.get("incident_type"))
    return [f for f in FIELDS if f in req and decl.get(f) is None]


def status_of(decl: dict, out_of_scope: bool = False) -> str:
    if out_of_scope:
        return "out_of_scope"
    return "needs_clarification" if missing_fields(decl) else "complete"
