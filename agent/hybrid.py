"""HybridExtractor: rules first, the LLM fills the gaps, code keeps only grounded values.

    for each field:
        rules found a value             -> keep it (rules are precise on known phrasings)
                                           except the AMOUNT: if the model picks another amount
                                           that is also in the text, the model wins (it understands
                                           "salary", "balance", "another purchase"; rules don't)
        rules found nothing, LLM did    -> keep the LLM value ONLY if the span it copied
                                           really appears in the customer's text
    out of scope: the LLM says "not an incident" and no identity data was given

Grounding is checked against the text AFTER injected instructions and corrected
values are removed, so the model can never bring them back.
The LLM is not called when the rules already produced a complete declaration.
"""
from __future__ import annotations

import json
import os
import re

from banking_schema import required_fields

from .declaration import clean_candidates
from .llm import LLMExtractor
from .numbers import is_number_word, number_word_runs
from .rules import TYPE_RES, RuleExtractor, _canon_city, preprocess, to_ascii_digits

SPAN_OF_FIELD = {"full_name": "full_name", "cin": "cin", "phone": "phone", "card_last4": "card_last4",
                 "amount_mad": "amount", "incident_date": "date", "city": "city"}
IDENTITY_FIELDS = ["full_name", "cin", "phone", "card_last4", "amount_mad"]


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", to_ascii_digits(s)).strip().casefold()


def _compact(s: str) -> str:
    return re.sub(r"[\s.,\-*:/()+]", "", _norm(s))


def grounded(span: str | None, text: str) -> bool:
    """True if the model's span is really in the customer's text (spaces/punctuation ignored)."""
    if not span or not str(span).strip():
        return False
    span = str(span)
    return _norm(span) in _norm(text) or (len(_compact(span)) >= 2 and _compact(span) in _compact(text))


def plausible_name(name: str | None) -> bool:
    """A person's name: 2-4 words, no digits, no number words, no incident words."""
    if not name:
        return False
    words = name.split()
    if not 2 <= len(words) <= 4 or re.search(r"\d", name):
        return False
    if any(is_number_word(w) for w in words):
        return False
    return not any(rx.search(name) for _, rx in TYPE_RES)


def amount_span_ok(span: str | None, text: str) -> bool:
    """Reject numbers that are part of a date (20/3) or glued to other digits."""
    if not span:
        return False
    digits = re.sub(r"\D", "", to_ascii_digits(span))
    if re.search(r"\d\s*/\s*\d", span):           # the span itself is a date ("20/3")
        return False
    if not digits:
        return True                               # amount in words: nothing to check here
    text = to_ascii_digits(text)
    for m in re.finditer(re.escape(to_ascii_digits(span).strip()), text):
        before = text[m.start() - 1] if m.start() > 0 else ""
        after = text[m.end()] if m.end() < len(text) else ""
        if before == "/" or after == "/":          # "20/3" is a date, not 20 dirhams
            return False
    return True


def amount_is_partial(span: str | None, text: str) -> bool:
    """The model copied only a PIECE of a spoken number: 'alaf w tes3mya w khamsin' (1950) out of
    'reb3at alaf w tes3mya w khamsin' (4950). The piece gives a wrong amount: reject it."""
    if not span:
        return False
    text = to_ascii_digits(text).lower()
    piece = " ".join(to_ascii_digits(span).lower().split())
    for m in re.finditer(re.escape(piece), text):
        for a, b, _ in number_word_runs(text):
            if a <= m.start() and m.end() <= b and (a, b) != (m.start(), m.end()):
                return True
    return False


def card_span_ok(span: str | None, text: str) -> bool:
    """4 digits standing alone in the text, not cut out of a CIN or a phone ('M45380' does not give 4538)."""
    digits = re.sub(r"\D", "", to_ascii_digits(span or ""))
    if len(digits) != 4:
        return True                               # spoken digits or bad format: other checks handle it
    return re.search(r"(?<![0-9A-Za-z])" + digits + r"(?![0-9])", to_ascii_digits(text)) is not None


def city_from_span(span: str | None):
    if not span:
        return None
    s = span.strip()
    c = _canon_city(s)
    if c:
        return c
    for prefix in ("فال", "ف", "بال", "f ", "f", "à ", "a "):       # "ففاس", "fmeknes", "à Fès"
        if s.lower().startswith(prefix) and _canon_city(s[len(prefix):]):
            return _canon_city(s[len(prefix):])
    return None


class HybridExtractor:
    def __init__(self, rules=None, llm=None, always_call_llm: bool = False, cache_path: str | None = None):
        self.rules = rules or RuleExtractor()
        self.llm = llm or LLMExtractor()
        self.always = always_call_llm
        self.cache_path = cache_path or os.environ.get("LLM_CACHE")
        self._cache: dict = {}
        if self.cache_path and os.path.exists(self.cache_path):
            with open(self.cache_path, encoding="utf-8") as f:
                self._cache = json.load(f)
        self.stats = {"llm_calls": 0, "filled": 0, "rejected_ungrounded": 0, "rejected_check": 0,
                      "amount_overridden": 0}

    def _spans(self, turns, today, asked_field):
        """Model answer for these turns. Cached in memory, and on disk if LLM_CACHE is set,
        so changing the fusion code can be re-measured without calling the model again."""
        key = [list(turns), today, asked_field]
        if getattr(self.llm, "retriever", None):          # RAG prompt: a different answer, a different key
            key.append("rag")
        key = json.dumps(key, ensure_ascii=False)
        if key not in self._cache:
            self.stats["llm_calls"] += 1
            self._cache[key] = self.llm.spans(list(turns), today, asked_field)
            if self.cache_path and self._cache[key]:
                with open(self.cache_path, "w", encoding="utf-8") as f:
                    json.dump(self._cache, f, ensure_ascii=False)
        return self._cache[key]

    @staticmethod
    def _complete(values: dict) -> bool:
        itype = values.get("incident_type")
        return itype is not None and all(values.get(f) is not None for f in required_fields(itype))

    # -------------------------------------------------------------- interface used by graph/run_level1
    def classify(self, user_turns, decl):
        verdict = self.rules.classify(user_turns, decl)
        in_progress = decl and any(v is not None for v in decl.values())
        if verdict == "out_of_scope" or (verdict == "incident" and not in_progress):
            spans = self._spans([user_turns[-1]], "2000-01-01", None)
            if spans.get("is_incident") is True:
                return "incident"
            if spans.get("is_incident") is False and not in_progress:
                # rules saw an incident word, but no identity data and the model says it is a question
                rule_vals = self.rules.extract([user_turns[-1]], "2000-01-01", None, dates=False)
                if not any(rule_vals.get(f) for f in IDENTITY_FIELDS):
                    return "out_of_scope"
        return verdict

    def extract(self, user_turns, today, asked_field=None):
        values = self.rules.extract(user_turns, today, asked_field)
        if self._complete(values) and not self.always:
            values["_is_incident"] = True
            return values

        spans = self._spans(user_turns, today, asked_field)
        if not spans:                                   # model down: rules only
            return values
        clean_text = preprocess(user_turns)             # injections and corrected values removed
        llm_values = LLMExtractor.to_values(spans, today)
        llm_values["city"] = city_from_span(spans.get("city"))
        from_llm: list[str] = []

        for field, span_key in SPAN_OF_FIELD.items():
            new, span = llm_values.get(field), spans.get(span_key)
            if new is None:
                continue
            if not grounded(span, clean_text):
                self.stats["rejected_ungrounded"] += 1
                continue
            if (field == "full_name" and not plausible_name(new)) or \
                    (field == "amount_mad" and not amount_span_ok(span, clean_text)) or \
                    (field == "amount_mad" and amount_is_partial(span, clean_text)) or \
                    (field == "card_last4" and not card_span_ok(span, clean_text)) or \
                    clean_candidates({field: new}, today)[1]:      # bad format (e.g. phone as card)
                self.stats["rejected_check"] += 1                  # dropped silently: not the customer's fault
                continue
            if values.get(field) is None:
                values[field] = new
                from_llm.append(field)
                self.stats["filled"] += 1
            elif field == "amount_mad" and new != values[field]:
                values[field] = new                     # the model understood which amount it is
                from_llm.append(field)
                self.stats["amount_overridden"] += 1

        if values.get("incident_type") is None and spans.get("is_incident") and spans.get("incident_type"):
            values["incident_type"] = spans["incident_type"]
            from_llm.append("incident_type")
            self.stats["filled"] += 1
        values["_is_incident"] = spans.get("is_incident")
        values["_from_llm"] = from_llm        # the graph never lets these overwrite a known value
        return values
