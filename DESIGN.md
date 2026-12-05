# Banking incident agent: design (v2, based on the provided files)

## 1. What the files tell us

| Finding | Source | Consequence |
|---|---|---|
| Score = 45 field acc + 20 (1 - halluc.) + 15 status + 20 missing F1. Doing nothing scores ~28. | `evaluate.py` | Hallucination is counted **per conversation**: one invented value spoils the whole example. Leaving a field null is cheap; a wrong value costs on two counts. |
| Fields are compared **after** `normalize_field` (name casefolded, CIN uppercased with spaces removed, phone `+212` → `0`, city aliases). | `banking_schema.py` | We import `banking_schema` directly so we normalise exactly like the jury. |
| `missing` is scored as a **set** (order ignored). | `evaluate.py` | `missing` = `required_fields(type)` minus the known fields, computed in code. |
| `APPLICABLE_BY_TYPE`: `card_last4` never applies to `failed_transfer`, `amount_mad` only to `unrecognized_transaction` and `failed_transfer`. | `banking_schema.py` | Code forces those fields to null: it's a free guard against hallucination. |
| City is kept even when optional (e.g. a lost card "fal Bida" → Casablanca). | dev | Always extract the city when one is named. |
| Weekday = 2 to 6 days before `today` (never the same day); absolute dates `dd/mm` without a year are always in the past. | train + dev | Rule: most recent such weekday strictly before today; for `dd/mm` take the year of `today`, or the year before if the date would be in the future. |
| Data is generated from templates; the hidden test set has **unseen phrasings**. | DATASET_CARD | Rules alone overfit and an LLM alone hallucinates, so we combine both (section 2). |
| ATM slang: `GAB`, `الجيشي`, `gichi`, `بلع`, `tbl3at`, `تسرطات`; attached preposition `fmeknes`, `فالرباط`. | dev | Lexicons in the rules and few-shot examples for the LLM. |
| `create_ticket` itself refuses incomplete or invalid declarations; `block_card` checks that the card belongs to the CIN. | `bank_tools.py` | Second layer of safety, but our policy still checks before calling. |
| DB names keep the script they were given in (Latin or Arabic). | `bank_customers.json` | Identity check: compare `norm_name`, **or** the phone (the phone is the robust one across scripts). |

## 2. Best solution: two extractors + code arbitration

```
                ┌─ RuleExtractor (regex + Darija/French lexicons, CPU, ~1 ms)
user turns ─────┤                                                    ├─► Fuse & validate ─► required/missing/status ─► output
                └─ LLMExtractor (Qwen2.5-7B-Instruct AWQ on T4, JSON) ┘
```

**RuleExtractor (high precision).** Handles CIN (`J 211337`, `r490782`, `F 8 3 1 1 7 3`), phones (`+212`, `06.69…`, spaced, spoken `sifr setta…` / `صفر ستة…`), amounts (`7.900`, `8 550`, `1192,50`, spoken `tmenyat alaf w seb3mya…`, `تلات آلاف و…`), the card number after `****` or `katsali b` / `كتسالي ب`, dates (`lbare7`, `اليوم`, `ce matin`, `9bel 5 iyam`, `قبل 6 أيام`, weekdays in all three scripts, `dd/mm`, `12 mars`), cities, and corrections (`la la, ghlett, s7i7 howa X` → take X). It knows the distractors: a number after `rasid`, `solde` or `الرصيد` is never the amount.

**LLMExtractor (coverage).** The prompt returns **raw spans**, not computed values: `name`, `cin_text`, `phone_text`, `incident_type`, `date_expression`, `amount_text`, `card_text`, `city_text`, `is_incident`, `lang`. Code then turns those spans into values (numbers in words, dates). Few-shot examples come from `train`, one per hard-case tag. vLLM guided JSON means no parse failures.

**Fusion (per field)**
1. Each candidate is normalised and must pass `validate_fields` (format, date within the last 365 days).
2. **Grounding check:** the value must be traceable in the text (its digits appear in order in the digit stream of the message; the name appears as written). If not, it is a hallucination and is dropped.
3. Both extractors agree → keep the value. Only one has a valid, grounded value → keep it. They conflict → the rules win for digit fields (CIN, phone, card, amount); the LLM wins for `incident_type`, `full_name` and `is_incident`.
4. Drop the fields that don't apply to the type (`APPLICABLE_BY_TYPE`).
5. `missing` and `status` are pure code.

This also lets us run **rules-only** if the GPU is unavailable or slow: a safe fallback score.

## 3. LangGraph graph (Levels 2 and 3)

The state is kept by a `MemorySaver` checkpointer (one `thread_id` per conversation). One graph run per customer message.

```
START → guard ─┬─ out_of_scope / injection only ─→ reply_refuse ─→ END
               └─ incident ─→ extract (rules ∥ LLM, on ALL user turns + asked_field hint)
extract → fuse → merge (last value wins) → policy
policy ─┬─ need verify         ─→ verify (find_customer) ─→ policy
        ├─ block allowed       ─→ block_card ─→ policy
        ├─ verify failed twice ─→ escalate_to_human ─→ reply_handoff ─→ END
        ├─ something missing   ─→ reply_ask_one ─→ END
        └─ complete & verified ─→ create_ticket (+ escalate if amount > 10 000) ─→ reply_confirm ─→ END
```

- **Re-extracting from all turns each time** is what Level 1 already does (the turns are joined), so Levels 1 and 2 share one code path. Corrections ("la la, ghlett…") come for free because the last mention wins.
- `asked_field` hint: if the agent asked for the phone and the customer just types `0612345678` or `sifr setta…`, that value is put into that field.
- `policy` is a plain Python function, a **deterministic state machine**. Tools are called only from it, never chosen by the LLM. That covers rule 7 (no tool calls ordered from inside a message) and makes `actions_log.jsonl` clean and predictable.
- Verification: `find_customer(cin)`; OK if `norm_name` matches **or** the phone matches, and `card_last4` is in `cards` (card incidents). If it fails: ask once to re-check ("verify_attempts"); a second failure means `escalate_to_human` and no other action.
- Blocking: lost, stolen or unrecognized transaction, and the card is verified → `block_card` straight away (before the declaration is complete), only once.
- `amount_mad > 10 000` → `create_ticket`, then `escalate_to_human`, and the customer is told an advisor will call back.
- Replies: **templates** per (field × language), taken from the `reply` texts in train (Arabic, arabizi, French). They're always correct; the LLM is optional and only rephrases. Ask for missing fields in `FIELDS` order (that matches the gold replies).

## 4. Files to write

```
agent/numbers.py     spoken numbers & digits: Darija (ar + arabizi) + French
agent/dates.py       relative / weekday / absolute → ISO, from `today`
agent/rules.py       RuleExtractor
agent/llm.py         LLMExtractor (OpenAI-compatible client → vLLM), prompt + few-shot
agent/rag.py         RAG: few-shot examples retrieved from train (char n-gram TF-IDF)
agent/fuse.py        normalise, ground, arbitrate, required/missing/status
agent/replies.py     templates per language
agent/graph.py       LangGraph state, nodes, policy, tools
run_level1.py        jsonl → predictions.jsonl  (--rules-only flag)
chat.py              terminal demo
```

## 5. Plan
1. `numbers.py`, `dates.py`, `rules.py`, `fuse.py`, `run_level1.py` → **rules-only score on dev** (CPU, works locally).
2. Error analysis by tag → fix.
3. vLLM + Qwen on the server → LLM branch + fusion → compare.
4. Graph + chat + tools → rehearse the scenarios (correction, out of scope, injection, CIN not found, > 10k).
