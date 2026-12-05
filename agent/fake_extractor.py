"""Test double for the real extractor: reads `field=value` pairs from the messages.

Used only to test the graph's routes before the real rules/LLM extractor exists.
    "cin=L22700 phone=0668772018 incident_type=lost_card"
A message containing OOS is out of scope; a message with no `=` is chit-chat.
"""
from __future__ import annotations

import re

from banking_schema import FIELDS

_PAIR = re.compile(r"(\w+)=([^=]+?)(?=\s+\w+=|$)")


class FakeExtractor:
    def classify(self, user_turns, decl):
        last = user_turns[-1]
        if "OOS" in last:
            return "out_of_scope"
        return "incident" if "=" in last else "chitchat"

    def extract(self, user_turns, today, asked_field):
        found = {}
        for turn in user_turns:              # later turns overwrite: last value wins
            for key, value in _PAIR.findall(turn):
                if key in FIELDS:
                    found[key] = value.strip()
        return found
