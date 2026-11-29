import sys
from agent.agent import run_agent
import json

q = " ".join(sys.argv[1:])
r = run_agent(q, on_event=lambda e: print(f"[{e['type']}] {e.get('tool','')} "
                                          f"{json.dumps(e.get('input', e.get('text','')))[:200]}"))
print("\n=== ROUTE:", r["final"]["route"], "===\n")
print(r["final"]["answer"])
print("\nCitations:", r["final"]["citations"])
