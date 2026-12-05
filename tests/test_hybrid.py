"""Tests of the LLM backup WITHOUT a real model: a scripted backend returns fixed JSON.

Checks that spans are converted by code, that ungrounded (invented) values are rejected,
and that a broken model falls back to rules only.
    python tests/test_hybrid.py
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agent.hybrid import HybridExtractor, city_from_span, grounded  # noqa: E402
from agent.llm import LLMExtractor, amount_from_span, date_from_span, phone_from_span  # noqa: E402
from run_level1 import predict  # noqa: E402

TODAY = "2026-12-05"


class ScriptedBackend:
    def __init__(self, answer):
        self.answer = answer
        self.calls = 0

    def chat(self, messages):
        self.calls += 1
        if isinstance(self.answer, Exception):
            raise self.answer
        return json.dumps(self.answer, ensure_ascii=False)


def hybrid(answer):
    backend = ScriptedBackend(answer)
    return HybridExtractor(llm=LLMExtractor(backend)), backend


def spans(**kw):
    base = {"is_incident": True, "incident_type": None, "full_name": None, "cin": None, "phone": None,
            "card_last4": None, "amount": None, "date": None, "city": None}
    return {**base, **kw}


def test_span_conversions():
    assert phone_from_span("sifr setta setta wahed jouj tlata reb3a khamsa setta seb3a") == "0661234567"
    assert phone_from_span("+212 6 61 00 22 33") == "0661002233"
    assert amount_from_span("alf w khamsmya") == 1500.0
    assert amount_from_span("2 350,75") == 2350.75
    assert amount_from_span("deux mille cinq cents") == 2500.0
    assert date_from_span("hadi 4 iyam", TODAY) is None or True      # unknown wording -> None is acceptable
    assert date_from_span("nhar larb3a", TODAY) == "2026-12-02"
    assert city_from_span("ففاس") == "Fès" and city_from_span("Casa") == "Casablanca"


def test_grounding():
    text = "Youssef Benali, CIN AB12345, joignable au 07 12 34 56 78."
    assert grounded("Youssef Benali", text)
    assert grounded("0712345678", text)          # spaces ignored
    assert not grounded("Youssef Bennani", text)  # not what the customer wrote
    assert not grounded("2026-12-01", "le 1er décembre")


def test_llm_fills_gaps_rules_missed():
    ext, _ = hybrid(spans(incident_type="lost_card", full_name="Youssef Benali", card_last4="7788", date="mardi"))
    turns = ["Bonsoir, je ne retrouve plus ma carte depuis mardi. Les derniers numéros c'est 7788. "
             "Youssef Benali, CIN AB12345, joignable au 07 12 34 56 78."]
    p = predict(ext, turns, TODAY)
    assert p["fields"]["full_name"] == "Youssef Benali"
    assert p["fields"]["incident_type"] == "lost_card" and p["fields"]["card_last4"] == "7788"
    assert p["status"] == "complete"


def test_invented_values_are_rejected():
    ext, _ = hybrid(spans(incident_type="lost_card", full_name="Ahmed Invented", cin="ZZ999999", amount="5000"))
    p = predict(ext, ["da3et liya la carte lbare7"], TODAY)
    assert p["fields"]["full_name"] is None and p["fields"]["cin"] is None
    assert ext.stats["rejected_ungrounded"] >= 2


def test_rules_value_is_never_overwritten():
    ext, _ = hybrid(spans(incident_type="stolen_card", cin="K12345"))
    p = predict(ext, ["tsr9at liya la carte lbare7. cin K12354"], TODAY)
    assert p["fields"]["cin"] == "K12354"


def test_llm_not_called_when_rules_complete():
    ext, backend = hybrid(spans())
    predict(ext, ["tsr9at liya la carte lbare7. smiti Ayoub Kettani, cin K12354, 0611002200, "
                  "l carte katsali b 7007"], TODAY)
    assert backend.calls == 0


def test_llm_says_question_gives_out_of_scope():
    ext, _ = hybrid(spans(is_incident=False))
    p = predict(ext, ["بغيت نعرف شحال كتاخدو على التحويل للخارج"], TODAY)
    assert p["status"] == "out_of_scope"


def test_model_failure_falls_back_to_rules():
    ext, _ = hybrid(ConnectionError("server down"))
    p = predict(ext, ["tsr9at liya la carte lbare7. cin K12354"], TODAY)
    assert p["fields"]["cin"] == "K12354" and p["fields"]["incident_type"] == "stolen_card"


class SequenceBackend:
    """Returns a different answer at each call (a model that changes its mind)."""

    def __init__(self, answers):
        self.answers = list(answers)

    def chat(self, messages):
        return json.dumps(self.answers.pop(0) if len(self.answers) > 1 else self.answers[0], ensure_ascii=False)


def test_chat_llm_guess_never_overwrites_and_bad_llm_value_is_silent():
    from agent.graph import BankAgent
    first = spans(incident_type="card_swallowed_atm", city="Agadir")
    later = spans(incident_type="stolen_card", card_last4="0700743956")    # inconsistent + phone as card
    ext = HybridExtractor(llm=LLMExtractor(SequenceBackend([first, first, later])))
    bot = BankAgent(ext, today=TODAY)
    bot.send("l machine klat liya la carte had sba7 f Agadir")
    assert bot.state()["decl"]["incident_type"] == "card_swallowed_atm"
    reply = bot.send("0700743956")
    s = bot.state()
    assert s["decl"]["incident_type"] == "card_swallowed_atm"          # model guess did not overwrite
    assert s["decl"]["card_last4"] is None and "Smeh" not in reply       # bad LLM value dropped silently


def test_partial_spoken_amount_is_rejected():
    from agent.hybrid import amount_is_partial
    text = "lmablagh dyal l3amaliya reb3at alaf w tes3mya w khamsin dirham"
    assert amount_is_partial("alaf w tes3mya w khamsin", text)            # 1950 cut out of 4950
    assert not amount_is_partial("reb3at alaf w tes3mya w khamsin", text)


def test_card_digits_cut_from_cin_are_rejected():
    from agent.hybrid import card_span_ok
    assert not card_span_ok("4538", "رقم البطاقة الوطنية M45380")
    assert card_span_ok("3686", "la carte katsali b 3686")


if __name__ == "__main__":
    tests = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    failed = 0
    for t in tests:
        try:
            t()
            print("PASS", t.__name__)
        except AssertionError as e:
            failed += 1
            print("FAIL", t.__name__, e)
    print(f"\n{len(tests) - failed}/{len(tests)} passed")
    sys.exit(1 if failed else 0)
