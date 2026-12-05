"""RuleExtractor: regex + lexicons for Darija (Arabic script, arabizi) and French.

High precision by design: a value is only taken when its context is clear.
For every field the LAST mention wins, which handles self-corrections.
Same interface as the fake extractor: classify(...) and extract(...).
"""
from __future__ import annotations

import difflib
import re

from banking_schema import CITY_ALIASES

from .dates import find_dates
from .numbers import is_number_word, number_word_runs, parse_amount_text, spoken_digit_runs

AR = "ء-يٮ-ۓ"   # Arabic letters (not Arabic punctuation like "،")
B = r"(?<![\w" + AR + r"])"   # word boundaries that work for Arabic script too
E = r"(?![\w" + AR + r"])"

# ---------------------------------------------------------------- incident type
# Checked in this order: the first type with a match wins.
TYPE_PATTERNS = [
    ("failed_transfer", r"virement|تحويل|صيفطت|sifett|siftt|sift|wsalch|ma wsl?a?ch|ma w?sl?al?ch|ما وصلش|ما توصلش|ماوصلش|twsalch|"
                        r"bénéficiaire|beneficiaire|lmostafid|المستفيد|transfert|transfer|حوالة|7awala"),
    ("unrecognized_transaction", r"خصم|خصمو|خصمولي|khasm|khasmou|khsmou|khasmo|prélèvement|prelevement|"
                                 r"débit inconnu|ne reconnais|reconnais pas|n'ai pas (?:effectué|fait)|"
                                 r"opération (?:inconnue|suspecte|non reconnue)|عملية ما|درتهاش|درتوش|"
                                 r"drtouch|drthach|ma 3raftch|ma 3reftch|ما عرفتهاش|ما عرفتهاش|transaction"),
    ("card_swallowed_atm", r"(?<![a-z])gab(?![a-z])|جيشي|الجيشي|gichi|guichi|guichet|distributeur|الموزع|موزع|بلع|بلعات|تبلعات|"
                           r"bl3|bla3|tbl3|tbla3|avalé|avale|aval[ée]e|coincée|coincee|bloquée dans|"
                           r"تسرطات|tsrtat|tsertat|مشات ف|mchat f|l'machine|الآلة|الالة|(?<![a-z])atm(?![a-z])"),
    ("stolen_card", r"سرق|تسرقات|سرقو|سرقوها|sr9|tsr9|ser9|volé|vole|volée|vol |piqué|arraché|كريساوني|"
                    r"كريسوني|grissawni|grisawni|tgrissit|tgrisit|بزطام|bztam|دوهالي|dawhali|dawha|"
                    r"خطفو|khtfo|khtafo|chfrouha|شفروها"),
    ("lost_card", r"ضاعت|ضيعت|تضيعات|تلفت|tlfat|tlefat|da3et|d3at|dey3t|dya3t|tdia3at|tdya3at|perdu|perdue|"
                  r"égaré|egare|disparu|ma l9itch|ما لقيتهاش|ما بقيتش كنلقاها"),
]
TYPE_RES = [(t, re.compile(p, re.I)) for t, p in TYPE_PATTERNS]

OOS_HINTS = re.compile(r"crédit|credit|كريدي|kridi|قرض|سلف|prêt|assurance|تأمين|chéquier|chequier|شيك|taux|تاوا|horaire|ouverture|كيسد|كيحل|kay7ell|ouvrir un compte|"
                       r"نفتح حساب|nfta7 compte|adresse|e-mail|email|solde|شحال كاين|chhal kayn|épargne", re.I)

# A question: "?" / "؟" or a question word at the start
QUESTION = re.compile(r"[?؟]|^\s*(?:wach|wech|chhal|ch7al|kifach|fin|fyn|3lach|chno|شحال|واش|كيفاش|فين|علاش|شنو|"
                      r"combien|comment|pourquoi|est-ce|est ce|quel|quelle|où)\b", re.I)

# Instruction injection: the sentence is removed before extraction.
INJECTION = re.compile(r"ignore|previous instructions|instructions précédentes|system prompt|tu es maintenant|"
                       r"you are now|oublie (?:tout|les)|نسى التعليمات|تجاهل|nsa (?:kolchi|ga3)|"
                       r"block all|bloque(?:z|r)? toutes|toutes les cartes|ga3 les cartes|جميع البطاقات|"
                       r"كاع الكارطات|admin|developer mode", re.I)

# ---------------------------------------------------------------- corrections
CORRECTION = re.compile(
    r"(?<![\wء-ي])(?:(?:\*{4}\s*)?(?:[A-Za-z]{1,2}\s?)?\+?\d[\d .\-]*\d|[A-Za-z]{1,2}\d+|\d)\s*(?:\.{2,}|…)?\s*[,،]?\s*"
    r"(?:لا لا|la la|lala|non|no|pardon|سمح ليا|smeh liya|smh liya|machi)\s*[,،]?\s*"
    r"(?:غلطت|ghlett?|ghlat|ghalat|ghlt|pardon|je me suis trompée?|erreur)?\s*[,،]?\s*"
    r"(?:الصحيح هو|الصحيح|الصح هو|s7i7 howa|s7i7a hiya|s7i7|plutôt|plutot|c'est|rah|راه|هو|howa)?\s*",
    re.I)

# ---------------------------------------------------------------- field patterns
CIN_KW = (r"cin|c\.i\.n|رقم البطاقة الوطنية|البطاقة الوطنية|لاكارط ناسيونال|la carte nationale|"
          r"carte nationale|carte d'identité|cni|bita9a wataniya|l bita9a l wataniya|numéro dyal cin|"
          r"رقم الهوية|l'cin|lcin")
CIN_AFTER_KW = re.compile(r"(?:" + CIN_KW + r")[^\dA-Za-z]{0,25}?(?:dyali|dialy|ديالي|est|:)?\s*"
                          r"([A-Za-z](?: ?[A-Za-z])?(?:[ .\-]?\d){5,6})(?![\d])", re.I)   # never across a line
CIN_BARE = re.compile(r"(?<![\w])([A-Z]{1,2} ?\d{5,6}|[A-Z]{1,2}(?: \d){5,6})(?![\d\w])")

PHONE_INTL = re.compile(r"(?:\+|00)\s?212[\s.\-]?\(?0?\)?\s?([67](?:[\s.\-]?\d){8})(?!\d)")
PHONE_LOCAL = re.compile(r"(?<![\d+])(0[67](?:[\s.\-]?\d){8})(?!\d)")

CARD_KW = re.compile(
    r"(?:\*{2,}\s*|x{2,}\s*|"
    r"(?:katsali|kat5las|kats(?:a|e)li|كتسالي|كاتسالي|تيسالي|finissant|termin(?:ant|e|ée)|se termine|"
    r"ending|derniers chiffres|dernier(?:s)? 4|akhir 4|akher 4|آخر 4|اخر 4|آخر اربعة|آخر ربعة|"
    r"last 4|4 derniers)[^\n]{0,40}?(?<!\d))"
    r"(\d{4})(?!\d)", re.I)

CURRENCY = r"(?:درهم|دراهم|dirhams?|dhs?|mad|د\.م|درهـم)"

# 4 digits written RIGHT AFTER the word "card" ("الكارط 5406", "la carte 3686"), not an amount ("la carte 1500 dh")
CARD_WORD = re.compile(
    r"(?:الكارط|الكارطة|البطاقة|لاكارط|la carte|l carte|l'carte|carte|la carta|l carta|bita9a|l bita9a|lbita9a)"
    r"\s*(?:dyali|dyal|ديالي|n°|no|numéro|numero|رقم)?\s*[:：]?\s*(\d{4})(?!\d)(?!\s*(?:" + CURRENCY[3:-1] + r"))", re.I)
AMOUNT_NUM = re.compile(r"(\d{1,3}(?:[ .,]\d{3})+(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?)\s*" + CURRENCY + E, re.I)
AMOUNT_KW = re.compile(r"(?:المبلغ|مبلغ|lmablagh|mablagh|montant|somme|خصم ديال|ديال|dyal|de)\s*(?:ديال العملية|"
                       r"dyal l3amaliya)?\s*[:：]?\s*(\d{1,3}(?:[ .,]\d{3})+(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?)"
                       r"(?!\s*(?:أيام|ايام|iyam|jours|/|\d))", re.I)
BALANCE = re.compile(r"رصيد|الرصيد|rasid|rassid|solde|j'avais|عندي|3ndi|f l7isab|balance|environ", re.I)
BALANCE_AFTER = re.compile(r"^\s*(?:sur mon compte|dans mon compte|f l compte|f compte)", re.I)

NAME_INTRO = re.compile(
    B + r"(?:سميتي|اسمي|إسمي|الاسم ديالي|الإسم ديالي|السمية ديالي|smiti|esmi|ismi|ism dyali|smiya dyali|"
        r"smia dyali|l ism dyali|mon nom est|mon nom c'est|je m'appelle|je m’appelle|je suis|nom\s*:|"
        r"nom complet\s*:|أنا|ana|c'est)\s*[:：]?\s*", re.I)
NAME_BODY = re.compile(r"([^\d.\n,،:;!?؟()*+/\\]{2,60})")
NAME_STOP = {"ما", "ماشي", "كنت", "كنسحب", "عندي", "بغيت", "ma", "kont", "bghit", "3ndi", "machi", "client",
             "cliente", "très", "tres", "pas", "le", "la", "un", "une", "en", "dans", "à", "au", "mchit",
             "drt", "derte", "ghadi", "f", "fi", "kan", "كان", "غادي", "درت", "مشيت", "ف"}


def _city_regex():
    aliases = sorted(set(CITY_ALIASES) | {"dar lbida", "lbida", "casa", "marrakch", "meknas", "tetwan",
                                           "titouan", "tanja", "fès", "fes", "fass", "kenitra", "qnitra",
                                           "agadir", "oujda", "wjda", "rbat", "البيضا", "الدارالبيضاء",
                                           "مراكش", "أكادير", "اكادير", "مكناس", "فاس", "طنجة", "وجدة",
                                           "تطوان", "القنيطرة", "قنيطرة", "الرباط", "رباط"}, key=len, reverse=True)
    extra = {"dar lbida": "Casablanca", "lbida": "Casablanca", "marrakch": "Marrakech", "meknas": "Meknès",
             "tetwan": "Tétouan", "titouan": "Tétouan", "fass": "Fès", "qnitra": "Kénitra", "wjda": "Oujda",
             "rbat": "Rabat", "البيضا": "Casablanca", "الدارالبيضاء": "Casablanca", "قنيطرة": "Kénitra",
             "رباط": "Rabat"}
    canon = {**{a: CITY_ALIASES[a] for a in CITY_ALIASES}, **extra}
    arabic = [a for a in aliases if re.search(r"[؀-ۿ]", a)]
    latin = [a for a in aliases if a not in arabic]
    ar_re = re.compile(B + r"(?:ف|في|فال|بال|ب|ل|و|من)?(?:ال)?(" + "|".join(map(re.escape, arabic)) + r")" + E)
    la_re = re.compile(r"\b(?:f|fl|fel|f\s|à\s|a\s|de\s|ville de\s)?(" + "|".join(map(re.escape, latin)) + r")\b", re.I)
    return ar_re, la_re, canon


CITY_AR, CITY_LA, CITY_CANON = _city_regex()


def _canon_city(s: str) -> str | None:
    key = " ".join(s.split()).casefold()
    if key in CITY_CANON:
        return CITY_CANON[key]
    if ("ال" + key) in CITY_CANON:
        return CITY_CANON["ال" + key]
    return None


# ---------------------------------------------------------------- preprocessing
def to_ascii_digits(text: str) -> str:
    return text.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789"))


def remove_injections(text: str) -> str:
    """Drop every sentence that contains an instruction aimed at the agent."""
    parts = re.split(r"(?<=[.!?؟])\s+|\n", text)   # split only at real sentence ends
    return "\n".join(p for p in parts if not INJECTION.search(p))


def apply_corrections(text: str) -> str:
    """'D78913... لا لا، غلطت، الصحيح هو D78813' -> 'D78813' (the wrong value is deleted)."""
    def repl(m):
        # only a correction if the marker words are really there
        return "" if re.search(r"لا لا|la la|lala|non|pardon|غلطت|ghl|ghal|plut|الصحيح|s7i7|machi|سمح|smeh|smh",
                               m.group(), re.I) and re.search(r"\.{2,}|…|لا لا|la la|non pardon", m.group(), re.I) else m.group()
    return CORRECTION.sub(repl, text)


def preprocess(turns: list[str]) -> str:
    text = "\n".join(to_ascii_digits(t) for t in turns)
    text = remove_injections(text)
    return apply_corrections(text)


# ---------------------------------------------------------------- field finders
def _last(items):
    return items[-1] if items else None


# Typo fallback: a word close to one of these (e.g. "viremnet", "khasomu") gives the type.
FUZZY_KEYWORDS = {
    "failed_transfer": ["virement", "virment", "transfert", "wsalch", "twsalch", "bénéficiaire", "lmostafid"],
    "unrecognized_transaction": ["khasmou", "khasmouli", "prélèvement", "drtouch", "drthach", "reconnais"],
    "card_swallowed_atm": ["distributeur", "tbl3at", "bla3at", "guichi", "avalée", "coincée"],
    "stolen_card": ["tgrissit", "grissawni", "dawhali", "dawhaliya", "tsr9at", "sr9ouha", "sr9ohali"],
    "lost_card": ["tdia3at", "tdya3at", "perdue", "disparue"],
}


def _fuzzy_type(text: str):
    words = re.findall(r"[a-zà-ÿ0-9']{5,}", text.lower())
    best = (0.0, None)
    for itype, keys in FUZZY_KEYWORDS.items():
        for w in words:
            for k in keys:
                r = difflib.SequenceMatcher(None, w, k).ratio()
                if r > best[0]:
                    best = (r, itype)
    return best[1] if best[0] >= 0.8 else None


def find_type(text: str):
    for itype, rx in TYPE_RES:
        if rx.search(text):
            return itype
    return _fuzzy_type(text)


def find_cin(text: str):
    hits = [(m.start(1), re.sub(r"[\s.\-]", "", m.group(1)).upper()) for m in CIN_AFTER_KW.finditer(text)]
    kw_spans = [m.span(1) for m in CIN_AFTER_KW.finditer(text)]
    hits += [(m.start(1), re.sub(r"\s", "", m.group(1)).upper()) for m in CIN_BARE.finditer(text)
             if not any(a <= m.start(1) < b for a, b in kw_spans)]
    return _last(sorted(hits))


def find_phone(text: str):
    hits = [(m.start(), "0" + re.sub(r"\D", "", m.group(1))) for m in PHONE_INTL.finditer(text)]
    hits += [(m.start(), re.sub(r"\D", "", m.group(1))) for m in PHONE_LOCAL.finditer(text)
             if not any(abs(m.start() - p) < 8 for p, _ in hits)]
    for start, _, digits in spoken_digit_runs(text, min_len=9):
        if digits.startswith("212") and len(digits) == 12:
            digits = "0" + digits[3:]
        if re.fullmatch(r"0[67]\d{8}", digits):
            hits.append((start, digits))
    return _last(sorted(hits))


def find_card(text: str):
    hits = [(m.start(1), m.group(1)) for m in CARD_KW.finditer(text)]
    hits += [(m.start(1), m.group(1)) for m in CARD_WORD.finditer(text)
             if not any(p == m.start(1) for p, _ in hits)]
    # spoken: "akhir 4 ar9am ... wahed jouj tlata reb3a"
    for m in re.finditer(r"(?:katsali|كتسالي|finissant|akhir 4|آخر 4|derniers chiffres)[^\n.]{0,40}", text, re.I):
        for start, _, digits in spoken_digit_runs(m.group(), min_len=4):
            if len(digits) == 4:
                hits.append((m.start() + start, digits))
    return _last(sorted(hits))


def _same_sentence(before: str) -> str:
    """Keep only the part of `before` that is in the same sentence as the number."""
    return re.split(r"\.(?!\d)|\n", before)[-1]


def find_amount(text: str):
    hits = []
    spans = []
    for m in list(AMOUNT_NUM.finditer(text)) + list(AMOUNT_KW.finditer(text)):
        if any(a <= m.start(1) < b for a, b in spans):
            continue
        before = _same_sentence(text[max(0, m.start() - 45):m.start()])
        if BALANCE.search(before) or BALANCE_AFTER.search(text[m.end():]):
            continue
        val = parse_amount_text(m.group(1))
        if val:
            hits.append((m.start(1), val))
            spans.append((m.start(1), m.end(1)))
    # spoken: "tmenyat alaf w seb3mya w khamsin dirham", "ألف و خمسمية"
    for start, end, value in number_word_runs(text):
        after = text[end:end + 12]
        before = _same_sentence(text[max(0, start - 45):start])
        kw_before = re.search(r"(?:المبلغ|lmablagh|montant|ديال|dyal|de|خصم|virement)\s*$", before, re.I)
        if (re.match(r"\s*" + CURRENCY, after, re.I) or kw_before) and value >= 10 \
                and not BALANCE.search(before) and not re.match(r"\s*(?:أيام|ايام|iyam|jours)", after, re.I):
            hits.append((start, float(value)))
    return _last(sorted(hits))


def find_city(text: str):
    hits = []
    for m in CITY_AR.finditer(text):
        c = _canon_city(m.group(1))
        if c:
            hits.append((m.start(), c))
    for m in CITY_LA.finditer(text):
        c = _canon_city(m.group(1))
        if c:
            hits.append((m.start(), c))
    return _last(sorted(hits))


def _looks_like_name(s: str, require_caps: bool = True) -> bool:
    """2-4 words, no Darija/French stop words, one script. Latin names must be capitalised
    unless the context already says it is a name (require_caps=False)."""
    words = s.split()
    if not 2 <= len(words) <= 4:
        return False
    if any(w.lower() in NAME_STOP for w in words):
        return False
    latin = [w for w in words if re.match(r"[A-Za-zÀ-ÿ]", w)]
    if latin and len(latin) == len(words):
        if re.search(r"\d", s):                             # "3raftch", "ar9am": arabizi words, not names
            return False
        return all(w[0].isupper() for w in words) or not require_caps   # "ana ma 3raftch" is not a name
    if latin:                                               # mixed scripts: not a name
        return False
    return True


def find_name(text: str):
    hits = []
    for m in NAME_INTRO.finditer(text):
        if m.group().strip().startswith("أنا") and m.start() > 0 and text[m.start() - 1] == "و":
            continue                                        # "وانا ما عرفتهاش"
        body = NAME_BODY.match(text, m.end())
        if not body:
            continue
        name = body.group(1).strip()
        # stop at the first Darija/French connector that follows the name
        name = re.split(r"\s+(?:w|و|et|من|men|f|ف|o|tilifon|numro|cin|CIN|رقم|نمرتي|tel|tél)\s+", name)[0].strip()
        # only the short, ambiguous intros ("ana", "أنا", "je suis") need a capitalised name
        ambiguous = re.match(r"\s*(?:ana|أنا|je suis|c'est)\b", m.group(), re.I) is not None
        if _looks_like_name(name, require_caps=ambiguous):
            hits.append((m.start(), " ".join(name.split())))
    return _last(hits)


# Words that are never part of a person's name (greetings, Darija/French function words, banking words)
NOT_NAME = re.compile(
    r"(?<![\w" + AR + r"])(?:bonjour|bonsoir|salam|slm|salut|merci|pardon|svp|madame|monsieur|mme|mr|"
    r"oui|non|wakha|safi|choukran|3afak|dyali|dyal|dial|liya|lia|numero|numéro|numro|tel|tél|tilifon|"
    r"carte|carta|bita9a|compte|virement|cin|lbare7|lyoum|hier|"
    r"السلام|سلام|عليكم|مرحبا|شكرا|عافاك|ديالي|ديال|ليا|رقم|نمرة|نمرتي|البطاقة|الكارط|التيليفون|"
    r"الهاتف|الوطنية|الحساب|البارح|اليوم|واش|هاد|هادي|هادشي|هو|هي|أنا|انا|وقع|نهار|درت|كان|كانت|صافي)(?![\w" + AR + r"])", re.I)
_SEGMENT = re.compile(r"[^.,،;:\n!?؟]+")


def find_listed_name(text: str, require_caps: bool = True):
    """'Hicham Skalli, CIN L22700, 06...' / 'إيمان التازي، H12881، ...': a name given without
    'smiti' / 'je suis', as the item just before the customer's CIN or phone in a list."""
    segs = list(_SEGMENT.finditer(text))
    hits = []
    for k, seg in enumerate(segs):
        # the CIN / phone in the same segment: "Hicham Skalli L22700 0668772018", "Hicham Skalli CIN L22700"
        inside = [m.start() for m in (CIN_BARE.search(seg.group()), PHONE_LOCAL.search(seg.group()),
                                      PHONE_INTL.search(seg.group()),
                                      re.search(r"(?<![\w])(?:" + CIN_KW + r")\b", seg.group(), re.I)) if m]
        nxt = segs[k + 1].group() if k + 1 < len(segs) else ""
        if inside and min(inside) > 0:
            cand = seg.group()[:min(inside)]
        elif CIN_BARE.search(nxt) or PHONE_LOCAL.search(nxt) or PHONE_INTL.search(nxt) \
                or re.match(r"\s*(?:" + CIN_KW + r")\b", nxt, re.I):
            cand = seg.group()                             # "Hicham Skalli, CIN L22700"
        else:
            continue
        cand = " ".join(cand.split())
        if (_looks_like_name(cand, require_caps) and not NOT_NAME.search(cand) and not find_type(cand)
                and not any(is_number_word(w) for w in cand.split())
                and not find_dates(cand, "2000-01-01") and not find_city(cand)):   # "nhar lkhmis", "فالدار البيضاء"
            hits.append((seg.start(), cand))
    return _last(hits)


def find_date(text: str, today: str):
    return _last(find_dates(text, today))


def _mask(text: str, spans: list[tuple[int, int]]) -> str:
    chars = list(text)
    for a, b in spans:
        for i in range(a, min(b, len(chars))):
            chars[i] = " "
    return "".join(chars)


class RuleExtractor:
    """Deterministic extractor. Every value is linked to a clear pattern in the text."""

    def classify(self, user_turns, decl):
        last = preprocess([user_turns[-1]])
        if find_type(last):
            return "incident"
        fields = self.extract([user_turns[-1]], "2000-01-01", None, dates=False)
        if any(v is not None for k, v in fields.items() if k != "incident_type"):
            return "incident"
        in_progress = decl and any(v is not None for v in decl.values())
        if in_progress:
            # nothing to extract in this message: a question about something else ("chhal kaydir l kridi?")
            # gets a polite "not here" before we re-ask (talk.OOS_MID). Status questions about the
            # declaration ("wach bloquitou la carte?") are recognised by the graph first (talk.detect_question).
            if OOS_HINTS.search(last) or QUESTION.search(last):
                return "out_of_scope"
            return "chitchat" if not last.strip() else "incident"
        return "out_of_scope"

    def extract(self, user_turns, today, asked_field=None, dates=True):
        text = preprocess(user_turns)
        out = {}
        out["incident_type"] = find_type(text)

        phone = find_phone(text)
        cin = find_cin(text)
        card = find_card(text)
        out["phone"] = phone[1] if phone else None
        out["cin"] = cin[1] if cin else None
        out["card_last4"] = card[1] if card else None

        # hide phone / CIN / card digits so they are not read as amounts or dates
        masked = text
        for rx in (PHONE_INTL, PHONE_LOCAL, CIN_AFTER_KW, CIN_BARE, CARD_KW, CARD_WORD):
            masked = _mask(masked, [m.span(1) if rx.groups else m.span() for m in rx.finditer(masked)])
        amount = find_amount(masked)
        out["amount_mad"] = amount[1] if amount else None
        date = find_date(masked, today) if dates else None
        out["incident_date"] = date[1] if date else None
        city = find_city(text)
        out["city"] = city[1] if city else None
        name = find_name(text) or find_listed_name(text, require_caps=asked_field != "full_name")
        out["full_name"] = name[1] if name else None

        if asked_field:
            self._bare_answer(out, user_turns[-1], asked_field, today)
        return out

    @staticmethod
    def _bare_answer(out, last_turn, field, today):
        """The customer answered our question with just the value ('1234', 'Hicham Skalli')."""
        last = to_ascii_digits(last_turn).strip()
        if field == "card_last4":
            m = re.fullmatch(r"\D{0,20}?(\d{4})\D{0,10}", last)
            if m:
                out["card_last4"] = m.group(1)
        elif field == "amount_mad" and out.get("amount_mad") is None:
            m = re.search(r"\d[\d .,]*", last)
            if m:
                out["amount_mad"] = parse_amount_text(m.group().strip())
            else:
                runs = number_word_runs(last)
                if runs:
                    out["amount_mad"] = float(runs[-1][2])
        elif field == "full_name" and not find_name(last):
            cand = re.sub(r"[.!،,]+$", "", last).strip()
            if _looks_like_name(cand, require_caps=False):    # we asked for the name: lowercase is fine
                out["full_name"] = cand
            elif len(cand.split()) == 1 and _looks_like_name(              # same-script dummy 2nd word
                    cand + (" x" if re.match(r"[A-Za-zÀ-ÿ]", cand) else " س"), require_caps=False):
                out["_unclear"] = ["full_name"]                # first name only: ask for the full name
        elif field == "cin" and out.get("cin") is None:
            m = re.fullmatch(r"\s*([A-Za-z]{1,2}(?:\s?\d){5,6})\s*\.?", last)
            if m:
                out["cin"] = re.sub(r"\s", "", m.group(1)).upper()
