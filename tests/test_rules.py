"""Regression tests for the rule extractor (gaps found while testing hard live scenarios).

Run:  python tests/test_rules.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import agent  # noqa: E402,F401
from agent.numbers import number_word_runs  # noqa: E402
from agent.rules import RuleExtractor, find_amount, find_card, find_listed_name, preprocess  # noqa: E402

TODAY = "2026-12-05"
R = RuleExtractor()


def ext(*turns, asked=None):
    return R.extract(list(turns), TODAY, asked)


# ---------------------------------------------------------------- spoken amounts
def test_teen_thousands_with_ar_ending():
    assert find_amount("sifet virement dyal khmstachar alf dirham")[1] == 15000
    assert find_amount("خمسطاشر ألف درهم")[1] == 15000
    assert find_amount("tnachar alf w khamsmya dh")[1] == 12500


def test_unknown_number_word_before_alf_gives_no_value():
    # never read only "alf" (1000) when the word before it is an unknown number: ask instead
    assert number_word_runs("b3achrin alf dirham") == []
    assert find_amount("بعشرين ألف درهم") is None
    assert find_amount("dyal alf dirham")[1] == 1000          # a real "alf" still works


# ---------------------------------------------------------------- card right after the card word
def test_card_after_card_word():
    assert find_card("سميتي سميرة التازي، B967479، 0701965919، الكارط 5406")[1] == "5406"
    assert find_card("la carte dyali 4455.")[1] == "4455"


def test_amount_after_card_word_is_not_a_card():
    assert find_card("khasmou men la carte 1500 dh") is None
    assert find_card("البطاقة الوطنية B967479") is None


# ---------------------------------------------------------------- name without "smiti" / "je suis"
def test_name_in_identity_list():
    assert ext("Hicham Skalli, CIN L22700, 06 68 77 20 18")["full_name"] == "Hicham Skalli"
    assert ext("إيمان التازي، H12881، 0622547855")["full_name"] == "إيمان التازي"
    assert ext("Hicham Skalli L22700 0668772018")["full_name"] == "Hicham Skalli"
    assert ext("J'ai perdu ma carte samedi. Saïd Bennani, CIN BE121480")["full_name"] == "Saïd Bennani"


def test_no_name_from_greetings_dates_or_cities():
    for text in ["Bonjour Madame, CIN L22700", "salam 3alaykom L22700", "Merci beaucoup, 0612345678",
                 "وقع هادشي نهار الخميس. CIN ديالي G38473", "وقع هادشي. فالدار البيضاء. CIN ديالي G38473",
                 "رقم التيليفون ديالي، 0612345678", "tsr9at liya lbare7, cin L22700"]:
        assert find_listed_name(preprocess([text])) is None, text


def test_lowercase_listed_name_only_when_we_asked_for_it():
    assert ext("hicham skalli, cin L22700")["full_name"] is None
    assert ext("hicham skalli, cin L22700", asked="full_name")["full_name"] == "hicham skalli"


def test_first_name_only_in_arabic_is_unclear():
    assert ext("تسرقات ليا الكارط", "إيمان", asked="full_name").get("_unclear") == ["full_name"]


# ---------------------------------------------------------------- off-topic question mid-declaration
def test_question_mid_declaration_is_out_of_scope():
    decl = {"incident_type": "card_swallowed_atm"}
    assert R.classify(["شحال كيدير الكريدي ديال الطوموبيل عندكم؟"], decl) == "out_of_scope"
    assert R.classify(["fe Rabat"], decl) == "incident"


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
