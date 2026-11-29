"""Baseline: 'one good prompt'. Same rules and the full library pasted in, but no tools,
no tracker access, no code-enforced checks. Used in the evaluation for comparison."""
from __future__ import annotations

import json
import re
import time

import anthropic

from .agent import DEFAULT_MODEL
from .prompts import BASELINE_SYSTEM
from .tools import LIBRARY

LIB_TEXT = "\n\n".join(c["text"] for c in LIBRARY.values())


def run_baseline(request: str, requester: str = "Marketing manager", model: str = DEFAULT_MODEL,
                 client: anthropic.Anthropic | None = None) -> dict:
    client = client or anthropic.Anthropic()
    t0 = time.time()
    resp = client.messages.create(
        model=model, max_tokens=1500, system=BASELINE_SYSTEM.format(library=LIB_TEXT),
        messages=[{"role": "user", "content": f"Requester: {requester}\n\nRequest:\n{request}"}])
    text = "".join(b.text for b in resp.content if b.type == "text")
    m = re.search(r"\{.*\}", text, re.S)
    try:
        final = json.loads(m.group(0)) if m else {}
    except json.JSONDecodeError:
        final = {}
    final = {"route": final.get("route", "UNPARSEABLE"), "answer": final.get("answer", text),
             "citations": final.get("citations", []), "caveats": ""}
    return {"request": request, "final": final, "analyses": {}, "estimates": {}, "tickets": {},
            "usage": {"input_tokens": resp.usage.input_tokens, "output_tokens": resp.usage.output_tokens},
            "seconds": round(time.time() - t0, 1)}
