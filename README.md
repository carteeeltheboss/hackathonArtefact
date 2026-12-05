# hackathonArtefact
hackathonArtefact pour le 05 Dec 2026

Darija banking incident agent: a customer writes in Darija (Arabic script or arabizi), French or a mix
to declare a card or transfer incident; the agent extracts the 8 fields, asks for what is missing one
item at a time, verifies the customer and acts with the bank tools.

**Setup:** copy the organisers' `banking_data/` folder to the repo root (it is not in git), then
`pip install langgraph scikit-learn` and `python tools/build_rag_index.py`.

- `AGENTS.md`: repo map, commands, scores, quality gates (start here)
- `DESIGN.md`, `GRAPH.md`: design and LangGraph diagram
- `SERVER.md`: running on the hackathon server (T4, vLLM)
- Demo: `python web.py --today 2026-12-05` then http://localhost:8080 (`--llm` for the model)
