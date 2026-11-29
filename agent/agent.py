"""The Research Desk agent: a Claude tool-use loop with a code-validated final answer."""
from __future__ import annotations

import csv
import json
import os
import time
from datetime import datetime
from typing import Callable

import anthropic

from .prompts import AGENT_SYSTEM
from .tools import OUT_DIR, TOOL_SPECS, Session, dispatch

DEFAULT_MODEL = os.getenv("RESEARCH_DESK_MODEL", "claude-sonnet-5-5")
MAX_TURNS = 14


def run_agent(request: str, requester: str = "Marketing manager", model: str = DEFAULT_MODEL,
              on_event: Callable[[dict], None] | None = None, persist: bool = True,
              client: anthropic.Anthropic | None = None) -> dict:
    """Run one request end to end. Returns final draft, full trace and usage."""
    client = client or anthropic.Anthropic()
    session = Session(request=request, requester=requester, persist=persist)
    trace: list[dict] = []

    def emit(ev):
        trace.append(ev)
        if on_event:
            on_event(ev)

    messages = [{"role": "user", "content": f"Requester: {requester}\n\nRequest:\n{request}"}]
    usage = {"input_tokens": 0, "output_tokens": 0}
    t0 = time.time()
    for turn in range(MAX_TURNS):
        resp = client.messages.create(model=model, max_tokens=2500, system=AGENT_SYSTEM,
                                      tools=TOOL_SPECS, messages=messages)
        usage["input_tokens"] += resp.usage.input_tokens
        usage["output_tokens"] += resp.usage.output_tokens
        messages.append({"role": "assistant", "content": resp.content})
        tool_results = []
        for block in resp.content:
            if block.type == "text" and block.text.strip():
                emit({"type": "thinking", "text": block.text.strip()})
            elif block.type == "tool_use":
                emit({"type": "tool_call", "tool": block.name, "input": block.input})
                try:
                    out = dispatch(session, block.name, dict(block.input))
                except TypeError as e:  # bad arguments from the model
                    out = {"error": f"Bad arguments: {e}"}
                emit({"type": "tool_result", "tool": block.name, "output": out})
                tool_results.append({"type": "tool_result", "tool_use_id": block.id,
                                     "content": json.dumps(out, default=str)})
        if session.final:
            break
        if not tool_results:  # model stopped without submitting
            messages.append({"role": "user", "content": "You must finish by calling submit_response."})
            continue
        messages.append({"role": "user", "content": tool_results})

    result = {
        "request": request, "requester": requester, "model": model,
        "final": session.final or {"route": "ERROR", "answer": "Agent did not submit a response.",
                                   "citations": [], "caveats": ""},
        "analyses": session.analyses, "estimates": session.estimates, "tickets": session.tickets,
        "rejections": session.rejections, "trace": trace, "usage": usage,
        "seconds": round(time.time() - t0, 1),
    }
    if persist:
        log_request(result)
    return result


def log_request(result: dict, status: str = "drafted") -> None:
    OUT_DIR.mkdir(exist_ok=True)
    path = OUT_DIR / "request_log.csv"
    new = not path.exists()
    with open(path, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["timestamp", "requester", "request", "route", "citations", "tickets",
                        "status", "seconds", "input_tokens", "output_tokens"])
        fin = result["final"]
        w.writerow([datetime.now().isoformat(timespec="seconds"), result["requester"],
                    result["request"], fin["route"], ";".join(fin["citations"]),
                    ";".join(result["tickets"]), status, result["seconds"],
                    result["usage"]["input_tokens"], result["usage"]["output_tokens"]])


if __name__ == "__main__":
    import sys
    q = " ".join(sys.argv[1:]) or "Are younger Canadians using AI for money advice, and is it growing?"
    r = run_agent(q, on_event=lambda e: print(f"[{e['type']}] {e.get('tool','')} "
                                              f"{json.dumps(e.get('input', e.get('text','')))[:200]}"))
    print("\n=== ROUTE:", r["final"]["route"], "===\n")
    print(r["final"]["answer"])
    print("\nCitations:", r["final"]["citations"])
