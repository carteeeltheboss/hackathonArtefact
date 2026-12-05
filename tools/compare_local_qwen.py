"""Score the repo's hybrid extractor with the local Qwen pair and replay a live case."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agent.graph import BankAgent
from agent.hybrid import HybridExtractor
from agent.llm import LLMExtractor, LocalQwenBackend, parse_json
import bank_tools
from evaluate import read_jsonl, score
from run_level1 import predict, turns_of


class MeasuredBackend(LocalQwenBackend):
    def __init__(self):
        super().__init__()
        self.calls = Counter()

    def chat(self, messages):
        self.calls["responses"] += 1
        response = super().chat(messages)
        if type(parse_json(response).get("is_incident")) is bool:
            self.calls["span_contract"] += 1
        return response


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    if os.environ.get("LLM_CACHE"):
        parser.error("Unset LLM_CACHE to benchmark fresh model calls.")
    backend = MeasuredBackend()
    extractor = HybridExtractor(llm=LLMExtractor(backend=backend, rag=True))
    report = {}
    datasets = {
        "dev_subset": ROOT.parent / "finetuning/results/dev_subset.jsonl",
        "unseen": ROOT / "tests/unseen.jsonl",
    }
    for name, path in datasets.items():
        rows = read_jsonl(path)
        start = perf_counter()
        predictions = []
        calls_before = backend.calls.copy()
        stats_before = extractor.stats.copy()
        with (args.out / f"{name}.jsonl").open("w") as file:
            for index, row in enumerate(rows, 1):
                result = {"id": row["id"], **predict(extractor, turns_of(row), row["today"])}
                predictions.append(result)
                print(json.dumps(result, ensure_ascii=False), file=file, flush=True)
                if index % 5 == 0:
                    print(f"{name}: {index}/{len(rows)}", flush=True)
        report[name] = {
            **score(rows, predictions), "wall_seconds": perf_counter() - start,
            "hybrid": {key: value - stats_before[key] for key, value in extractor.stats.items()},
            **dict(backend.calls - calls_before),
        }
        print(f"{name}: {report[name]['score']:.2f}", flush=True)

    # Keep simulated bank actions in this comparison's output directory.
    bank_tools.LOG_PATH = str(args.out / "graph_actions.jsonl")
    Path(bank_tools.LOG_PATH).write_text("")
    bank_tools.reset()
    bot = BankAgent(extractor, today="2026-12-05")
    messages = [
        "Bonjour, j’ai perdu ma carte bancaire. Je m’appelle Hicham Skalli, "
        "mon CIN est L22700, mon numéro est 0668772018 et ma carte finit par 3686.",
        "C'était hier.",
    ]
    report["graph"] = [
        {"reply": bot.send(message), "asked_field": bot.state().get("asked_field"),
         "ticket": bot.state().get("ticket_id")}
        for message in messages
    ]
    report["tools"] = [row["tool"] for row in read_jsonl(bank_tools.LOG_PATH)]
    (args.out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main()
