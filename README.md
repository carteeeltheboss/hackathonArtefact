# hackathonArtefact
hackathonArtefact pour le 05 Dec 2026

[![Python](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/)
[![PyTorch](https://img.shields.io/badge/PyTorch-2.0%2B-ee4c2c.svg)](https://pytorch.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Hugging Face](https://img.shields.io/badge/Hugging%20Face-Model%20Hub-yellow?logo=huggingface)](https://huggingface.co/carteeeltheboss/qwen2.5-7b-darija-banking-lora)


Darija banking incident agent: a customer writes in Darija (Arabic script or arabizi), French or a mix
to declare a card or transfer incident; the agent extracts the 8 fields, asks for what is missing one
item at a time, verifies the customer and acts with the bank tools.

**Setup:** copy the organisers' `banking_data/` folder to the repo root (it is not in git), then
`pip install langgraph scikit-learn` and `python tools/build_rag_index.py`.

- `AGENTS.md`: repo map, commands, scores, quality gates (start here)
- `DESIGN.md`, `GRAPH.md`: design and LangGraph diagram
- `SERVER.md`: running on the hackathon server (T4, vLLM)
- Demo: `python web.py --today 2026-12-05` then http://localhost:8080 (`--llm` for the model)
