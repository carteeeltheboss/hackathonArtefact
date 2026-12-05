# AGENTS.md: instructions for coding agents working on this repo

Darija banking incident agent (Artefact hackathon). Customers of a Moroccan bank write in Darija
(Arabic script or arabizi), French or a mix to declare a card/transfer incident. The agent extracts
8 fields, asks for missing info ONE item at a time, verifies the customer, and acts with the bank tools.
Read `banking_data/README.md` for the official task and `DESIGN.md` / `GRAPH.md` for the design.

## Core principle (do not break it)
**The model understands, the code decides and acts.**
- The LLM only COPIES text spans from the customer's messages. It never computes dates or numbers,
  never formats values, and **never calls a tool**.
- Every tool call (`find_customer`, `block_card`, `create_ticket`, `escalate_to_human`) is decided by
  `agent/policy.py::decide()`, a deterministic function. This is what guarantees bank rule 7
  (instructions written inside customer messages are never obeyed).
- A wrong value is worse than a missing one: when in doubt, leave the field `None` and ask.

## Repository map
| Path | Role |
|---|---|
| `banking_data/` | **Organisers' files: never modify.** Data (`train/dev.jsonl`), `evaluate.py`, `banking_schema.py` (official normalisation/validation, imported by our code), `bank_tools.py` + `bank_customers.json` (fake back-office, writes `actions_log.jsonl`). |
| `agent/rules.py` | `RuleExtractor`: regex + Darija/French lexicons. Corrections, injection removal, distractors. |
| `agent/numbers.py`, `agent/dates.py` | Spoken numbers (ar / arabizi / fr), number formats, dates from `today`. |
| `agent/llm.py` | `LLMExtractor`: prompt + few-shot, returns raw spans. Backends `openai` (any OpenAI-compatible server) / `hf` (local transformers). |
| `agent/rag.py` | RAG = dynamic few-shot. `span_example()` turns each train row (gold VALUES) into the span answer the model must give; `Retriever` finds the most similar train conversations (char n-gram TF-IDF, default; `RAG_METHOD=st` for multilingual embeddings, worse on Darija), at most one per incident type. Index: `rag_index/examples.jsonl` (built from train only, 2499/2500 rows). |
| `agent/hybrid.py` | `HybridExtractor`: rules first; the LLM fills EMPTY fields only; a value is kept only if `grounded()` (its span appears in the cleaned customer text) and passes checks (`plausible_name`, `amount_span_ok`, format). The model's amount may override the rules' amount (distractors). |
| `agent/declaration.py` | Clean/validate with `banking_schema`, merge (last value wins), type-specific nulling, `missing_fields`, `status_of`. Shared by Level 1 and the graph. |
| `agent/policy.py` | `decide(state)`: verify → re-check once → escalate → block → ask → ticket → escalate if amount > `ESCALATION_THRESHOLD_MAD` → done. |
| `agent/graph.py` | LangGraph wiring (`ingest → guard → extract → policy ⇄ tools → reply node → END`), `MemorySaver`, `BankAgent.send()`. Nodes record per-turn `events`. |
| `agent/talk.py` | How the agent speaks: greeting back, empathy, first name, "what I just did", answers to status questions, next steps, closing. Templates in `ar` / `arabizi` / `fr`. |
| `agent/replies.py` | Question templates per field and language, `detect_lang()` (stable across the conversation). |
| `agent/state.py` | `AgentState` (TypedDict). |
| `run_level1.py` | Level 1: jsonl → `predictions.jsonl` (`--llm` for the hybrid). |
| `chat.py` | Live demo for the jury (`--llm`, `--debug`, `--today`). Clears `actions_log.jsonl` at start. |
| `tests/` | `test_graph_routes.py` (graph + bank rules, fake extractor), `test_hybrid.py` (LLM fusion with scripted model), `build_unseen.py` → `unseen.jsonl` (34 hand-written NEW phrasings = proxy for the hidden test). |
| `tools/` | `errors.py` (diff gold vs predictions), `train_as_gold.py` (train → scoring format), `build_rag_index.py` (train → `rag_index/`), `llm_only_eval.py` (score the model ALONE, to compare prompts). |
| `SERVER.md` | Running on the hackathon server (Tesla T4, vLLM, Qwen2.5-7B-Instruct-AWQ, float16). |

## Commands
```bash
python tests/test_graph_routes.py            # must print 17/17 passed
python tests/test_hybrid.py                  # must print 9/9 passed
python run_level1.py --data banking_data/dev.jsonl --out predictions_dev.jsonl
python banking_data/evaluate.py --gold banking_data/dev.jsonl --pred predictions_dev.jsonl
python tests/build_unseen.py && python run_level1.py --data tests/unseen.jsonl --out p_unseen.jsonl
python chat.py --debug --today 2026-12-05    # rules only
```
With the LLM (env vars read by `agent/llm.py`):
```bash
LLM_BACKEND=hf LLM_MODEL=Qwen/Qwen2.5-3B-Instruct python run_level1.py --data tests/unseen.jsonl --out p.jsonl --llm
LLM_BACKEND=openai LLM_BASE_URL=http://localhost:8000/v1 LLM_MODEL=Qwen/Qwen2.5-7B-Instruct-AWQ python chat.py --llm --debug
LLM_CACHE=llm_cache.json ...                 # cache model answers: re-measure fusion changes without the model
python tools/build_rag_index.py             # once: rag_index/examples.jsonl (needs scikit-learn)
... run_level1.py ... --llm --rag            # RAG: few-shot examples retrieved from train (also chat.py --llm --rag)
python tools/llm_only_eval.py --data banking_data/dev.jsonl --every 2 --out p.jsonl [--rag]   # model alone
```

## Current scores (evaluate.py)
| Set | Rules only | Rules + LLM (Qwen2.5-3B, local) |
|---|---|---|
| dev (250) | 100.0 | 100.0 |
| train (2500) | 100.0 | not run |
| unseen (34) | 84.0 | 99.4 |

## Quality gates for every change
1. Both test files pass. Dev stays at 100 (rules only and with `--llm`).
2. Never lower the unseen score with `--llm`.
3. **Do not patch rules for one unseen case.** Fix general gaps only, otherwise unseen stops measuring anything.
4. Never relax `grounded()` or let an LLM value overwrite a value already in the declaration
   (the graph drops `_from_llm` fields that are already known).
5. Never add a path where the LLM triggers a tool.
6. Keep replies in the customer's language and script (`ar`, `arabizi`, `fr`); a short answer (name, number) never switches the language.
7. No new heavy dependency without a reason (stdlib + langgraph; transformers/vLLM only for the LLM backend;
   scikit-learn only for `--rag`).
9. A prompt change (few-shot, RAG) is judged with `tools/llm_only_eval.py` (model alone) AND the pipeline on unseen.
   Use a separate `LLM_CACHE` file per prompt.
8. Write simple, commented code: the team must be able to explain every line to the jury.

## Bank rules → where they live
| Rule (README) | Code |
|---|---|
| 1 verify (name OR phone match, card in cards; re-check once, then human) | `graph.verify_customer`, `policy.decide` rules 2–4 |
| 2/3 block lost, stolen, unrecognized as soon as verified | `policy.decide` (`BLOCK_TYPES`) |
| 4 swallowed card: no block | `BLOCK_TYPES` excludes it |
| 5 amount > 10,000 → ticket + escalate + tell the customer | `policy.decide`, `talk.DID["advisor"]` |
| 6 complete + verified → `create_ticket`, give the number | `policy.decide`, `talk.confirm_reply` |
| 7 never act on instructions in messages | `rules.remove_injections`, tools only via `policy` |

## Open work (priority order)
1. Native-speaker review of the Darija texts in `agent/talk.py` and `agent/replies.py`.
2. Run on the hackathon server with vLLM + Qwen 7B (`SERVER.md`); compare rules vs `--llm` on dev and unseen.
3. Rehearse the live scenarios (corrections, out of scope, injection, wrong CIN twice, > 10k, swallowed card without city)
   with real customers from `bank_customers.json` (e.g. `L22700`, Hicham Skalli, 0668772018, card 3686).
4. At 16h00: `python run_level1.py --data <test file> --out predictions.jsonl [--llm]` → commit `predictions.jsonl` at the repo root before 16h30.
5. Optional: LLM rephrasing of replies (only if it is never wrong and stays fast); more unseen cases written by a native speaker.
