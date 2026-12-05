"""Web demo for the jury: chat on the left, what the agent knows and does on the right.

    python web.py --today 2026-12-05                  rules only
    python web.py --llm --today 2026-12-05            rules + LLM backup + RAG examples
    then open http://localhost:8080

On the hackathon server: python3 web.py --llm --host 0.0.0.0, and from your laptop
ssh -L 8080:localhost:8080 <user>@<server>  then open http://localhost:8080.

Standard library only (http.server). One conversation at a time: it is a demo, not a product.
The page (web/index.html) calls two endpoints:
    POST /api/send  {"message": "..."}  -> the reply + a snapshot of the agent's state
    POST /api/new                        -> new customer
"""
from __future__ import annotations

import argparse
import json
import os
import warnings
from http.server import BaseHTTPRequestHandler, HTTPServer

warnings.filterwarnings("ignore", message=".*Pydantic V1.*")

import agent  # noqa: F401,E402  (puts banking_data on the path)
import bank_tools  # noqa: E402
from banking_schema import FIELDS, required_fields  # noqa: E402

from agent.declaration import missing_fields, status_of  # noqa: E402
from agent.graph import BankAgent  # noqa: E402
from chat import make_extractor, mode_name  # noqa: E402

PAGE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web", "index.html")


class Demo:
    """The running agent + where its conversation starts in the bank's action log."""

    def __init__(self, extractor, today, mode):
        self.extractor, self.mode = extractor, mode
        self.bot = BankAgent(extractor, today=today)
        self.new()

    def new(self):
        self.bot.new_conversation()
        self.log_start = self._log_lines()      # tools called BEFORE this customer are not shown
        self.turn_tools: list[int] = []         # for each tool call: the customer turn that caused it

    @staticmethod
    def _log_lines() -> list[dict]:
        if not os.path.exists(bank_tools.LOG_PATH):
            return []
        with open(bank_tools.LOG_PATH, encoding="utf-8") as f:
            return [json.loads(line) for line in f if line.strip()]

    def send(self, text: str) -> dict:
        reply = self.bot.send(text)
        return {"reply": reply, **self.snapshot()}

    def snapshot(self) -> dict:
        s = self.bot.state() or {}
        decl = s.get("decl") or {f: None for f in FIELDS}
        tools = self._log_lines()[len(self.log_start):]
        out_of_scope = s.get("scope") == "out_of_scope" and not any(decl.values())
        return {
            "today": self.bot.today,
            "mode": self.mode,
            "lang": s.get("lang"),
            "turn": s.get("turn", 0),
            "decl": decl,
            "required": sorted(required_fields(decl.get("incident_type")), key=FIELDS.index),
            "missing": missing_fields(decl),
            "status": status_of(decl, out_of_scope),
            "asked_field": s.get("asked_field"),
            "verify": {"identity_ok": bool(s.get("identity_ok")), "card_ok": s.get("card_ok"),
                       "fails": s.get("verify_fail", 0), "problem": s.get("verify_problem")},
            "blocked_card": s.get("blocked_card"),
            "ticket_id": s.get("ticket_id"),
            "escalated": s.get("escalated"),
            "tools": [{"tool": t["tool"], "args": t["args"], "result": t["result"]} for t in tools],
            "llm": getattr(self.extractor, "stats", None),
        }


def make_handler(demo: Demo):
    class Handler(BaseHTTPRequestHandler):
        def _send(self, code: int, body: bytes, ctype: str):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _json(self, data: dict, code: int = 200):
            self._send(code, json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

        def do_GET(self):
            if self.path in ("/", "/index.html"):
                with open(PAGE, "rb") as f:
                    self._send(200, f.read(), "text/html; charset=utf-8")
            elif self.path == "/api/state":
                self._json(demo.snapshot())
            else:
                self._send(404, b"not found", "text/plain")

        def do_POST(self):
            length = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(length) or b"{}")
            if self.path == "/api/send":
                text = str(body.get("message", "")).strip()
                if not text:
                    return self._json({"error": "empty message"}, 400)
                try:
                    self._json(demo.send(text))
                except Exception as e:             # show the error in the page, keep the server alive
                    self._json({"error": f"{type(e).__name__}: {e}"}, 500)
            elif self.path == "/api/new":
                demo.new()
                self._json(demo.snapshot())
            else:
                self._send(404, b"not found", "text/plain")

        def log_message(self, fmt, *args):           # quiet console: only errors
            pass

    return Handler


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--llm", action="store_true", help="rules + LLM backup (LLM_BACKEND / LLM_MODEL ...)")
    ap.add_argument("--no-rag", action="store_true", help="with --llm: 4 fixed examples instead of RAG")
    ap.add_argument("--today", default=None, help="YYYY-MM-DD, default: real date")
    ap.add_argument("--host", default="127.0.0.1", help="0.0.0.0 to reach it from another machine")
    ap.add_argument("--port", type=int, default=8080)
    a = ap.parse_args()

    if os.path.exists(bank_tools.LOG_PATH):
        os.remove(bank_tools.LOG_PATH)          # the jury must see a clean log
    bank_tools.reset()
    mode = mode_name(a.llm, a.no_rag)
    demo = Demo(make_extractor(a.llm, a.no_rag), a.today, mode)
    # one request at a time (HTTPServer, not ThreadingHTTPServer): the model is not shared safely
    server = HTTPServer((a.host, a.port), make_handler(demo))
    print(f"Agent ready ({mode}, today = {demo.bot.today}). Open http://localhost:{a.port}  (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
