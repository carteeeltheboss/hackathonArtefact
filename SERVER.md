# Running on the hackathon server (T4, 16 GB)

## 1. Check the machine
```bash
nvidia-smi                       # must show a Tesla T4
python3 --version                # 3.10 on Ubuntu 22.04 is fine
```

## 2. Install
```bash
pip install langgraph vllm scikit-learn   # vLLM pulls a matching torch; this takes a few minutes
python3 tools/build_rag_index.py          # RAG index from train (a few seconds)
```

## 3. Start the model server (keep this terminal open, or use tmux)
T4 has no bfloat16: force float16. AWQ 4-bit 7B uses ~5.5 GB, leaving room for the KV cache.
```bash
python3 -m vllm.entrypoints.openai.api_server \
    --model Qwen/Qwen2.5-7B-Instruct-AWQ --quantization awq --dtype float16 \
    --max-model-len 4096 --gpu-memory-utilization 0.85 --port 8000
```
Fallback if AWQ is a problem: `--model Qwen/Qwen2.5-3B-Instruct --dtype float16`.

## 4. Point the agent to it
```bash
export LLM_BACKEND=openai
export LLM_BASE_URL=http://localhost:8000/v1
export LLM_MODEL=Qwen/Qwen2.5-7B-Instruct-AWQ
```

## 5. Measure (always compare with rules only)
```bash
python3 run_level1.py --data tests/unseen.jsonl --out p_unseen_rules.jsonl
python3 run_level1.py --data tests/unseen.jsonl --out p_unseen_llm.jsonl --llm
python3 banking_data/evaluate.py --gold tests/unseen.jsonl --pred p_unseen_rules.jsonl
python3 banking_data/evaluate.py --gold tests/unseen.jsonl --pred p_unseen_llm.jsonl
python3 run_level1.py --data banking_data/dev.jsonl --out p_dev_llm.jsonl --llm   # must stay ~100
```
Keep `--llm` only if it is better on unseen AND not worse on dev.

`--llm` uses RAG (examples retrieved from train). To compare with the 4 fixed examples (separate cache per prompt):
```bash
LLM_CACHE=c_fixed.json python3 run_level1.py --data tests/unseen.jsonl --out p_unseen_fixed.jsonl --llm --no-rag
LLM_CACHE=c_lo_fixed.json python3 tools/llm_only_eval.py --data banking_data/dev.jsonl --every 2 --out lo_fixed.jsonl
LLM_CACHE=c_lo_rag.json python3 tools/llm_only_eval.py --data banking_data/dev.jsonl --every 2 --out lo_rag.jsonl --rag
python3 banking_data/evaluate.py --gold lo_fixed_gold.jsonl --pred lo_rag.jsonl
```

## 6. At 16h00: the hidden test
```bash
python3 run_level1.py --data test.jsonl --out predictions.jsonl --llm   # rules + LLM + RAG (or without --llm: rules only)
git add predictions.jsonl && git commit -m "Test predictions" && git push
```

## 7. Demo
```bash
python3 chat.py --llm --debug        # clears actions_log.jsonl at start
python3 web.py --llm --host 0.0.0.0 --today 2026-12-05     # web demo on port 8080
# from your laptop: ssh -L 8080:localhost:8080 <user>@<server>, then open http://localhost:8080
```

## Local 4-bit Qwen comparison on the T4

These commands use the cached Qwen revision from the sibling `finetuning/` project. Run them with
the GPU idle. The repo's retrieval index is built from the organizers' training split.

```bash
cd /workspace/hackathonArtefact
export HF_HUB_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1
export LLM_BACKEND=local-qwen
unset LLM_ADAPTER LLM_CACHE
~/atlas-ft/.venv/bin/python chat.py --llm --debug --keep-log
```

For the fine-tuned run, set `LLM_ADAPTER=/workspace/finetuning/adapter` and repeat the command.
The existing span prompt, grounding checks and bank policy are shared between the two runs.

To compare the frozen development subset and all 34 repo-supplied unseen examples, use
`tools/compare_local_qwen.py --out /path/to/baseline-results`, then repeat with `LLM_ADAPTER`
set and a separate output directory. Each run also replays a two-turn simulated banking case and
writes its tool-call trace. Keep the output directories local.
