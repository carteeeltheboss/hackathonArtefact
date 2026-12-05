"""Numbers written in words (Darija Arabic script, arabizi, French) and number formats.

    parse_amount_text("7.900") -> 7900.0      parse_amount_text("1192,50") -> 1192.5
    words_to_number("tmenyat alaf w seb3mya w khamsin".split()) -> 8750
    spoken_digit_runs("sifr setta jouj ...") -> ["062..."]
"""
from __future__ import annotations

import re

# ---------------------------------------------------------------- vocabulary
DIGITS = {
    # Arabic script
    "صفر": 0, "زيرو": 0, "واحد": 1, "وحدة": 1, "جوج": 2, "زوج": 2, "اثنان": 2, "اثنين": 2,
    "تلاتة": 3, "ثلاثة": 3, "تلاثة": 3, "ربعة": 4, "اربعة": 4, "أربعة": 4, "خمسة": 5,
    "ستة": 6, "سبعة": 7, "تمنية": 8, "ثمانية": 8, "تمانية": 8, "تسعة": 9,
    # arabizi
    "sifr": 0, "sefr": 0, "zero": 0, "zéro": 0, "wahed": 1, "wa7ed": 1, "wahd": 1, "wa7d": 1,
    "jouj": 2, "jooj": 2, "jouje": 2, "zouj": 2, "zooj": 2, "tlata": 3, "tlate": 3, "reb3a": 4,
    "rb3a": 4, "rab3a": 4, "arba3a": 4, "khamsa": 5, "5amsa": 5, "setta": 6, "sta": 6, "stta": 6,
    "seb3a": 7, "sb3a": 7, "sab3a": 7, "tmenya": 8, "tmnya": 8, "tmanya": 8, "tmenia": 8,
    "tmnia": 8, "tes3a": 9, "ts3a": 9, "tis3a": 9, "tsa3d": 9, "tes3oud": 9,
    # French
    "un": 1, "une": 1, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "six": 6, "sept": 7,
    "huit": 8, "neuf": 9,
}

TEENS_TENS = {
    "عشرة": 10, "عشر": 10, "حداش": 11, "طناش": 12, "تلطاش": 13, "ربعطاش": 14, "خمسطاش": 15,
    "سطاش": 16, "سبعطاش": 17, "تمنطاش": 18, "تسعطاش": 19,
    "عشرين": 20, "تلاتين": 30, "ثلاثين": 30, "ربعين": 40, "اربعين": 40, "أربعين": 40,
    "خمسين": 50, "ستين": 60, "سبعين": 70, "تمانين": 80, "ثمانين": 80, "تسعين": 90,
    "3achra": 10, "3ashra": 10, "hdach": 11, "7dach": 11, "tnach": 12, "tlettach": 13, "tltach": 13,
    "rb3tach": 14, "rba3tach": 14, "khmstach": 15, "khamstach": 15, "settach": 16, "sttach": 16,
    "sb3tach": 17, "sba3tach": 17, "tmntach": 18, "tmentach": 18, "ts3tach": 19, "tsa3tach": 19,
    "3echrin": 20, "3achrin": 20, "3ichrin": 20, "tlatin": 30, "tlatine": 30, "reb3in": 40,
    "rb3in": 40, "arb3in": 40, "khamsin": 50, "khamsine": 50, "settin": 60, "sttin": 60,
    "seb3in": 70, "sb3in": 70, "tmanin": 80, "tmanine": 80, "tes3in": 90, "ts3in": 90,
    "dix": 10, "onze": 11, "douze": 12, "treize": 13, "quatorze": 14, "quinze": 15, "seize": 16,
    "vingt": 20, "vingts": 20, "trente": 30, "quarante": 40, "cinquante": 50, "soixante": 60,
}

# Before "alf / ألف" the teens take an "-ar" ending: "khmstachar alf" = 15 000, "خمسطاشر ألف".
# Also accept "sh" for "ch" (khmstash). Generated from the forms above, so the list stays consistent.
for _w, _v in list(TEENS_TENS.items()):
    if 11 <= _v <= 19:
        if _w.endswith("طاش") or _w.endswith("داش"):
            TEENS_TENS[_w + "ر"] = _v                                   # خمسطاشر
        elif _w.endswith("ach"):
            for _form in (_w, _w[:-2] + "sh"):                          # khmstach / khmstash
                for _end in ("", "ar", "er", "ra"):
                    TEENS_TENS.setdefault(_form + _end, _v)

HUNDREDS = {
    "مية": 100, "مائة": 100, "ميّة": 100, "مياة": 100, "ميتين": 200, "تلتمية": 300, "تلاتمية": 300,
    "ربعمية": 400, "خمسمية": 500, "ستمية": 600, "سبعمية": 700, "تمنمية": 800, "تسعمية": 900,
    "mya": 100, "miya": 100, "mia": 100, "mitin": 200, "mytin": 200, "tlatmya": 300, "tletmya": 300,
    "rb3mya": 400, "reb3mya": 400, "rba3mya": 400, "khamsmya": 500, "khmsmya": 500,
    "settmya": 600, "sttmya": 600, "stmya": 600, "seb3mya": 700, "sb3mya": 700, "tmenmya": 800,
    "tmnmya": 800, "tes3mya": 900, "ts3mya": 900,
}

# count words used before "alaf / آلاف" (3000 = tlat alaf)
COUNTS = {
    "تلت": 3, "تلات": 3, "ثلاث": 3, "ربع": 4, "اربع": 4, "أربع": 4, "خمس": 5, "ست": 6, "سبع": 7,
    "تمن": 8, "ثمان": 8, "تسع": 9, "عشر": 10,
    "tlat": 3, "tlt": 3, "tlatt": 3, "tlatat": 3, "rb3": 4, "reb3": 4, "rba3": 4, "reb3at": 4,
    "rb3at": 4, "khams": 5, "khamsat": 5, "sett": 6, "stt": 6, "sttat": 6, "settat": 6, "seb3": 7,
    "sb3": 7, "seb3at": 7, "sb3at": 7, "tmen": 8, "tmn": 8, "tmenyat": 8, "tmnyat": 8,
    "tes3": 9, "ts3": 9, "tes3at": 9, "ts3at": 9, "3achr": 10, "3achrt": 10,
}

THOUSAND = {"ألف": 1000, "الف": 1000, "آلاف": 1000, "الاف": 1000, "ألاف": 1000,
            "alf": 1000, "alaf": 1000, "alaaf": 1000, "alef": 1000, "mille": 1000, "milles": 1000}
TWO_THOUSAND = {"ألفين": 2000, "الفين": 2000, "alfin": 2000, "alfine": 2000}
CENT = {"cent": 100, "cents": 100}
JOINERS = {"و", "w", "ou", "et", "o"}


# endings of number words (teens, tens, "N-at" counts): an unknown word with such an ending is probably a number
_NUMBERISH = re.compile(r"(?:ach|ash|achar|ashar|acher|in|ine|at|طاش|طاشر|ين|ات)$")


def _clean(tok: str) -> str:
    return tok.strip(".,،:;!?؟()").lower()


def _strip_waw(tok: str) -> str:
    """Arabic 'و' is often glued to the next number: 'وخمسين' -> 'خمسين'."""
    if len(tok) > 2 and tok.startswith("و") and is_number_word(tok[1:]):
        return tok[1:]
    return tok


def is_number_word(tok: str) -> bool:
    t = _clean(tok)
    return (t in DIGITS or t in TEENS_TENS or t in HUNDREDS or t in COUNTS or t in THOUSAND
            or t in TWO_THOUSAND or t in CENT or "-" in t and all(is_number_word(p) for p in t.split("-")))


def words_to_number(tokens: list[str]) -> int | None:
    """Value of a run of number words, or None if it does not parse."""
    total, current, seen = 0, 0, False
    for raw in tokens:
        t = _clean(_strip_waw(raw))
        if t in JOINERS or not t:
            continue
        for part in t.split("-"):           # French "quatre-vingt-dix"
            if part in ("et",):
                continue
            if part in THOUSAND:
                total += (current or 1) * 1000
                current = 0
            elif part in TWO_THOUSAND:
                total += 2000
            elif part in CENT:
                current = (current or 1) * 100 if current < 10 else current + 100
            elif part in HUNDREDS:
                current += HUNDREDS[part]
            elif part in ("vingt", "vingts") and current % 100 == 4:
                current += 76                    # quatre-vingt = 80
            elif part in TEENS_TENS:
                current += TEENS_TENS[part]
            elif part in COUNTS:
                current += COUNTS[part]
            elif part in DIGITS:
                current += DIGITS[part]
            else:
                return None
            seen = True
    return total + current if seen else None


def number_word_runs(text: str) -> list[tuple[int, int, int]]:
    """Find runs of number words. Returns (start, end, value) character spans."""
    runs, toks = [], list(re.finditer(r"[^\s.,،:;!?؟()]+", text))
    i = 0
    while i < len(toks):
        if is_number_word(_strip_waw(toks[i].group())) and _clean(toks[i].group()) not in ("un", "une", "o"):
            j = i
            while j + 1 < len(toks) and (is_number_word(_strip_waw(toks[j + 1].group()))
                                          or (_clean(toks[j + 1].group()) in JOINERS and j + 2 < len(toks)
                                              and is_number_word(_strip_waw(toks[j + 2].group())))):
                j += 1
            value = words_to_number([t.group() for t in toks[i:j + 1]])
            # "XXX alf" where XXX is a number word we do not know ("b3achrin alf", a new spelling):
            # reading only "alf" would give 1000, a WRONG value. Better no value: the agent asks.
            first = _clean(toks[i].group())
            if value is not None and (first in THOUSAND or first in HUNDREDS) and i > 0 \
                    and toks[i - 1].end() + 2 >= toks[i].start() and _NUMBERISH.search(_clean(toks[i - 1].group())) \
                    and not is_number_word(toks[i - 1].group()):
                value = None
            if value is not None:
                runs.append((toks[i].start(), toks[j].end(), value))
            i = j + 1
        else:
            i += 1
    return runs


def spoken_digit_runs(text: str, min_len: int = 4) -> list[tuple[int, int, str]]:
    """Runs of single spoken digits ('sifr setta jouj ...') -> digit strings."""
    out, toks = [], list(re.finditer(r"[^\s.,،:;!?؟()]+", text))
    i = 0
    while i < len(toks):
        j, digits = i, ""
        while j < len(toks):
            t = _clean(_strip_waw(toks[j].group()))
            if t in DIGITS and t not in ("un", "une"):
                digits += str(DIGITS[t])
            elif t.isdigit() and digits:         # mixed: "06 tmenya ..."
                digits += t
            else:
                break
            j += 1
        if len(digits) >= min_len:
            out.append((toks[i].start(), toks[j - 1].end(), digits))
            i = j
        else:
            i += 1
    return out


# ---------------------------------------------------------------- written amounts
def parse_amount_text(s: str) -> float | None:
    """'7.900' -> 7900, '8 550' -> 8550, '1192,50' -> 1192.5, '1,500.50' -> 1500.5."""
    s = s.strip().replace(" ", " ").replace(" ", " ")
    s = re.sub(r"(?<=\d) (?=\d{3}\b)", "", s)            # space thousands
    if "," in s and "." in s:                              # both: the last one is the decimal mark
        dec = "," if s.rfind(",") > s.rfind(".") else "."
        s = s.replace("." if dec == "," else ",", "").replace(dec, ".")
    elif "," in s or "." in s:
        sep = "," if "," in s else "."
        parts = s.split(sep)
        if all(len(p) == 3 for p in parts[1:]) and len(parts[0]) <= 3 and not (sep == "," and len(parts) == 2 and False):
            s = "".join(parts)                             # 7.900 / 11.000 / 1,500
        elif len(parts) == 2 and 1 <= len(parts[1]) <= 2:
            s = parts[0] + "." + parts[1]                  # 1192,50
        else:
            return None
    try:
        return float(s)
    except ValueError:
        return None
