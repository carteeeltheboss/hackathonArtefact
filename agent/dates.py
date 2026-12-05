"""Date expressions -> ISO date, always computed from `today` (never guessed).

Handles: today / yesterday / day before yesterday, "N days ago" (digits or words),
weekdays (most recent such day strictly before today), dd/mm[/yyyy], "12 mars", "17 ماي".
`find_dates(text, today)` returns (position, iso) for every expression found.
"""
from __future__ import annotations

import datetime as dt
import re

from .numbers import words_to_number

TODAY_RE = (r"اليوم|ليوم|هاد الصباح|هاد العشية|هاد الليلة|هاد ليلة|lyoum|lyouma|lyom|had sba7|had sbah|"
            r"had l3chiya|had lil|aujourd'hui|aujourd’hui|ce matin|cet après-midi|cet apres-midi|ce soir|"
            r"tout à l'heure|today")
YESTERDAY_RE = r"البارح|لبارح|البارحة|lbare7|lbareh|lbar7|bare7|lbari7|hier|yesterday"
BEFORE_YESTERDAY_RE = r"قبل البارح|ولبارح|lwel lbare7|wlbare7|awel lbare7|9bel lbare7|avant-hier|avant hier"

WEEKDAYS = {  # Monday = 0
    0: r"الاثنين|الإثنين|التنين|لاثنين|الثنين|tnin|letnin|ltnin|lundi",
    1: r"الثلاثاء|التلات|التلاتاء|tlat|tlata|ttlat|ltlat|mardi",
    2: r"الأربعاء|الاربعاء|الاربع|لاربع|larb3|larb3a|larba|arb3a|mercredi",
    3: r"الخميس|lkhmis|lekhmis|khmis|l5mis|jeudi",
    4: r"الجمعة|الجمعه|jem3a|ljem3a|jom3a|joum3a|ljm3a|vendredi",
    5: r"السبت|sebt|ssebt|sabt|samedi",
    6: r"الأحد|الاحد|الحد|l7ed|l7ad|el had|lhed|dimanche",
}

MONTHS = {
    1: r"janvier|janv|يناير|جانفي|يناير", 2: r"février|fevrier|févr|فبراير|فيفري",
    3: r"mars|مارس", 4: r"avril|أبريل|ابريل|أفريل", 5: r"mai|ماي|مايو",
    6: r"juin|يونيو|يونيه|جوان", 7: r"juillet|يوليوز|يوليو|جويلية", 8: r"août|aout|غشت|أغسطس|اوت",
    9: r"septembre|sept|شتنبر|سبتمبر", 10: r"octobre|oct|أكتوبر|اكتوبر",
    11: r"novembre|nov|نونبر|نوفمبر", 12: r"décembre|decembre|déc|دجنبر|ديسمبر",
}

AR = "ء-يٮ-ۓ"   # Arabic letters (not punctuation like "،")
B = r"(?<![\w" + AR + r"])"   # word boundary that also works for Arabic script
E = r"(?![\w" + AR + r"])"

_AGO = re.compile(
    B + r"(?:قبل|9bel|9bal|qbel|kbel|il y a|ya|depuis|هادي|هادا|hadi|hadchi|ça fait|ca fait|cela fait)"
        r"\s+(\S+(?:\s+\S+){0,3}?)\s+"
        r"(?:أيام|ايام|يام|يوم|iyam|ayam|yam|iyyam|jours|jour|nhar|days)" + E, re.I)
_DDMM = re.compile(r"(?<![\d/])(\d{1,2})[/\-.](\d{1,2})(?:[/\-.](\d{2,4}))?(?![\d/])")
_DAY_MONTH = re.compile(
    r"(?<!\d)(\d{1,2})(?:er)?\s+(?:de\s+)?(" + "|".join(MONTHS.values()) + r")" + E + r"(?:\s+(\d{4}))?", re.I)


def _shift(today: dt.date, days: int) -> dt.date:
    return today - dt.timedelta(days=days)


def last_weekday(today: dt.date, weekday: int) -> dt.date:
    """Most recent such day strictly before today (same weekday -> one week ago)."""
    back = (today.weekday() - weekday) % 7 or 7
    return today - dt.timedelta(days=back)


def _month_of(name: str) -> int | None:
    for m, pat in MONTHS.items():
        if re.fullmatch(pat, name, re.I):
            return m
    return None


def _day_month(today: dt.date, day: int, month: int, year: int | None) -> dt.date | None:
    if year is not None and year < 100:
        year += 2000
    try:
        d = dt.date(year or today.year, month, day)
    except ValueError:
        return None
    if year is None and d > today:          # no year written: it was last year
        try:
            d = dt.date(today.year - 1, month, day)
        except ValueError:
            return None
    return d


def find_date_spans(text: str, today_iso: str) -> list[tuple[int, int, str]]:
    """(start, end, iso) for every date expression: the span is the text the customer wrote."""
    today = dt.date.fromisoformat(today_iso)
    found: list[tuple[int, int, dt.date]] = []

    for m in re.finditer(B + "(?:" + BEFORE_YESTERDAY_RE + ")" + E, text, re.I):
        found.append((m.start(), m.end(), _shift(today, 2)))
    taken = [(m.start(), m.end()) for m in re.finditer(BEFORE_YESTERDAY_RE, text, re.I)]

    def free(pos):
        return not any(a <= pos < b for a, b in taken)

    for m in re.finditer(B + "(?:" + YESTERDAY_RE + ")" + E, text, re.I):
        if free(m.start()):
            found.append((m.start(), m.end(), _shift(today, 1)))
    for m in re.finditer(B + "(?:" + TODAY_RE + ")" + E, text, re.I):
        found.append((m.start(), m.end(), today))

    for m in _AGO.finditer(text):
        n_txt = m.group(1)
        n = int(n_txt) if n_txt.isdigit() else words_to_number(n_txt.split())
        if n is not None and 0 <= n <= 365:
            found.append((m.start(), m.end(), _shift(today, n)))

    for wd, pat in WEEKDAYS.items():
        # arabizi/latin weekday names are short and ambiguous: require "nhar" / a French name
        latin = "|".join(p for p in pat.split("|") if re.match(r"[a-z]", p))
        arabic = "|".join(p for p in pat.split("|") if not re.match(r"[a-z]", p))
        for m in re.finditer(B + "(?:نهار\\s+)?(?:" + arabic + ")" + E, text):
            found.append((m.start(), m.end(), last_weekday(today, wd)))
        for m in re.finditer(r"\b(?:nhar\s+(?:" + latin + r")|(?:lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche))\b", text, re.I):
            if re.search(latin, m.group(), re.I):
                found.append((m.start(), m.end(), last_weekday(today, wd)))

    for m in _DDMM.finditer(text):
        d = _day_month(today, int(m.group(1)), int(m.group(2)), int(m.group(3)) if m.group(3) else None)
        if d:
            found.append((m.start(), m.end(), d))
    for m in _DAY_MONTH.finditer(text):
        month = _month_of(m.group(2))
        d = _day_month(today, int(m.group(1)), month, int(m.group(3)) if m.group(3) else None) if month else None
        if d:
            found.append((m.start(), m.end(), d))

    return sorted((a, b, d.isoformat()) for a, b, d in found)


def find_dates(text: str, today_iso: str) -> list[tuple[int, str]]:
    """(position, iso) for every date expression, sorted by position."""
    return [(a, iso) for a, _, iso in find_date_spans(text, today_iso)]
