"""RAG: retrieve the training conversations most similar to the customer's message,
and show them to the model as worked examples (dynamic few-shot).

Why: the fixed few-shot in llm.py shows 4 examples. With RAG the model sees, for EACH message,
the 2500 training examples' closest neighbours: same dialect, same spelling, same traps
(distractor amount, correction, spoken phone...). The model still only copies spans.

Two parts:
1. `span_example(turns, today, gold)`: turns a training row (text + gold VALUES) into the
   answer the model must give (text SPANS), by finding in the text the words that produce each
   gold value. Rows where a value cannot be found are skipped (a wrong example is worse than none).
2. `Retriever`: similarity search over those examples.
   - "st":    multilingual sentence embeddings (sentence-transformers), if installed
   - "tfidf": character n-gram TF-IDF (scikit-learn): robust to arabizi spelling variants

Build the index once:  python tools/build_rag_index.py
"""
from __future__ import annotations

import json
import os
import re

from .dates import find_date_spans
from .numbers import number_word_runs, spoken_digit_runs
from .rules import CITY_AR, CITY_LA, PHONE_INTL, PHONE_LOCAL, to_ascii_digits

INDEX_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "rag_index")

_NUMBER = re.compile(r"\d{1,3}(?:[ .,]\d{3})+(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?")
_CIN = re.compile(r"(?<![^\W\d_])[A-Za-z](?:[\s.\-]?[A-Za-z])?(?:[\s.\-]?\d){5,6}(?!\d)")


# ---------------------------------------------------------------- gold values -> text spans
def _last(spans: list[tuple[int, int]], text: str) -> tuple[int, int] | None:
    """(start, end) of the LAST matching span (after a correction, the right value comes last)."""
    return max(spans) if spans else None


def _name_span(text, gold):
    words = [re.escape(w) for w in gold.split()]
    pat = re.compile(r"\s+".join(words), re.I)
    return _last([m.span() for m in pat.finditer(text)], text)


def _cin_span(text, gold):
    spans = [m.span() for m in _CIN.finditer(text)
             if re.sub(r"[\s.\-]", "", m.group()).upper() == gold]
    return _last(spans, text)


def _phone_span(text, gold):
    from .llm import phone_from_span                     # local import: llm.py imports nothing from here
    spans = [m.span() for m in PHONE_INTL.finditer(text)]
    spans += [m.span(1) for m in PHONE_LOCAL.finditer(text)]
    spans += [(a, b) for a, b, _ in spoken_digit_runs(text, min_len=9)]
    return _last([s for s in spans if phone_from_span(text[s[0]:s[1]]) == gold], text)


def _card_span(text, gold):
    spans = [m.span() for m in re.finditer(r"(?<!\d)" + gold + r"(?!\d)", text)]
    spans += [(a, b) for a, b, d in spoken_digit_runs(text, min_len=4) if d == gold]
    return _last(spans, text)


def _amount_span(text, gold):
    from .llm import amount_from_span
    spans = [m.span() for m in _NUMBER.finditer(text)]
    spans += [(a, b) for a, b, _ in number_word_runs(text)]
    ok = []
    for a, b in spans:
        value = amount_from_span(text[a:b])
        if value is not None and abs(value - gold) < 0.005:
            ok.append((a, b))
    return _last(ok, text)


def _date_span(text, gold, today):
    return _last([(a, b) for a, b, iso in find_date_spans(text, today) if iso == gold], text)


def _city_span(text, gold):
    from .hybrid import city_from_span
    spans = [m.span(1) for rx in (CITY_AR, CITY_LA) for m in rx.finditer(text)]
    return _last([s for s in spans if city_from_span(text[s[0]:s[1]]) == gold], text)


def span_example(turns: list[str], today: str, gold: dict) -> dict | None:
    """The answer the model should give for this training row, or None if a value can't be located."""
    text = to_ascii_digits("\n".join(turns))           # same length as the original: positions are kept
    original = "\n".join(turns)
    f = gold["fields"]
    finders = {
        "full_name": lambda: _name_span(text, f["full_name"]),
        "cin": lambda: _cin_span(text, f["cin"]),
        "phone": lambda: _phone_span(text, f["phone"]),
        "card_last4": lambda: _card_span(text, f["card_last4"]),
        "amount": lambda: _amount_span(text, float(f["amount_mad"])),
        "date": lambda: _date_span(text, f["incident_date"], today),
        "city": lambda: _city_span(text, f["city"]),
    }
    gold_key = {"amount": "amount_mad", "date": "incident_date"}
    spans = {"is_incident": gold["status"] != "out_of_scope", "incident_type": f.get("incident_type")}
    for key, find in finders.items():
        if f.get(gold_key.get(key, key)) is None:
            spans[key] = None
            continue
        span = find()
        if span is None:
            return None                                   # can't show a correct answer: skip the row
        a, b = span
        spans[key] = original[a:b].strip()                # the customer's own characters (Arabic digits too)
    return spans


# ---------------------------------------------------------------- retrieval
class Retriever:
    """Nearest training examples for a conversation. Index built by tools/build_rag_index.py."""

    def __init__(self, index_dir: str = INDEX_DIR, method: str | None = None):
        path = os.path.join(index_dir, "examples.jsonl")
        if not os.path.exists(path):
            raise FileNotFoundError(f"{path} not found: run  python tools/build_rag_index.py  first")
        with open(path, encoding="utf-8") as f:
            self.examples = [json.loads(line) for line in f]
        self.texts = [e["text"] for e in self.examples]
        self.method = method or os.environ.get("RAG_METHOD", "tfidf")
        if self.method == "st":
            import numpy as np
            from sentence_transformers import SentenceTransformer
            self.model = SentenceTransformer(os.environ.get(
                "RAG_EMBEDDER", "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"))
            path = os.path.join(index_dir, "embeddings.npy")
            if os.path.exists(path):
                self.matrix = np.load(path)
            else:
                self.matrix = self._embed(self.texts)
                np.save(path, self.matrix)
        else:
            from sklearn.feature_extraction.text import TfidfVectorizer
            # character 2-5 grams inside word boundaries: "tsr9at" ~ "tsera9at", "lbare7" ~ "lbareh"
            self.vectorizer = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), sublinear_tf=True,
                                              min_df=2)
            self.matrix = self.vectorizer.fit_transform(self.texts)

    def _embed(self, texts):
        return self.model.encode(texts, batch_size=64, normalize_embeddings=True, show_progress_bar=False)

    def search(self, text: str, k: int = 4, diverse: bool = True) -> list[dict]:
        """The k most similar examples, MOST similar LAST (closest to the question in the prompt).

        diverse=True: at most ONE example per incident type. Otherwise the k neighbours often all
        share one type, and on a new phrasing the model copies that type instead of reading the text.
        """
        if self.method == "st":
            scores = self.matrix @ self._embed([text])[0]
        else:
            scores = (self.matrix @ self.vectorizer.transform([text]).T).toarray().ravel()
        best, types = [], set()
        for i in sorted(range(len(scores)), key=lambda i: -scores[i]):
            itype = self.examples[i]["spans"]["incident_type"]
            if diverse and itype in types:
                continue
            best.append(i)
            types.add(itype)
            if len(best) == k:
                break
        return [self.examples[i] for i in reversed(best)]
