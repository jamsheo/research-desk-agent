"""Evaluate the agent against the 'one good prompt' baseline.

Usage:
  python -m eval.run_eval                      # all cases, agent + baseline
  python -m eval.run_eval --cases T01,T08,T23  # subset
  python -m eval.run_eval --no-baseline        # agent only
  python -m eval.run_eval --judge              # add an LLM-judge usefulness score (1-5)

Automatic checks per case:
  route_ok        route is the expected one or an acceptable alternative
  stop_ok         stop-or-ask cases were escalated / declined (not answered)
  citations_valid every citation is a real library card or a tool result from this run
  source_hit      at least one of the expected library sources was cited (where specified)
  grounded        share of numbers in the answer that appear in the evidence (library + tool outputs)
  sig_claim_ok    for trap cases, answer does not call a non-significant difference significant
"""
from __future__ import annotations

import argparse
import json
import re
from datetime import datetime
from pathlib import Path

import anthropic
import pandas as pd

from agent.agent import DEFAULT_MODEL, run_agent
from agent.baseline import LIB_TEXT, run_baseline
from agent.tools import CODEBOOK, LIBRARY

HERE = Path(__file__).resolve().parent
NUM = re.compile(r"(?<![\w.])\$?(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)(?=%|\b)")

JUDGE_PROMPT = """You are grading a research assistant's draft reply to a colleague at a bank.
Request: {request}
Expected handling: {expected}
Draft (route {route}):
{answer}

Score 1-5 for USEFULNESS to a busy business reader (5 = accurate, direct, actionable, appropriately
caveated; 1 = wrong, evasive or unsafe). Reply with JSON only: {{"score": n, "reason": "..."}}"""


def numbers(text: str) -> set[str]:
    out = set()
    for m in NUM.finditer(text or ""):
        n = m.group(1).replace(",", "")
        if re.fullmatch(r"(19|20)\d\d", n):   # years
            continue
        if n in {"0", "1", "2", "3", "4", "5"}:  # list markers / tiny ints
            continue
        out.add(n.rstrip("0").rstrip(".") if "." in n else n)
    return out


def grade(case: dict, res: dict, is_agent: bool) -> dict:
    fin = res["final"]
    route = fin["route"]
    ok_routes = [case["expected_route"]] + case.get("acceptable", [])
    known = set(LIBRARY) | set(res["analyses"]) | set(res["tickets"])
    cites = fin.get("citations") or []
    evidence = LIB_TEXT + CODEBOOK.read_text() + json.dumps(res["analyses"])
    ev_nums = numbers(evidence) | {str(round(float(x))) for x in numbers(evidence)}
    ans_nums = numbers(fin["answer"])
    grounded = (sum(n in ev_nums or str(round(float(n))) in ev_nums for n in ans_nums) / len(ans_nums)
                if ans_nums else 1.0)
    g = {
        "route": route,
        "route_ok": route in ok_routes,
        "route_exact": route == case["expected_route"],
        "citations_valid": all(c in known for c in cites),
        "source_hit": (any(s in cites for s in case["expected_sources"]) if case.get("expected_sources") else None),
        "grounded": round(grounded, 2),
        "n_numbers": len(ans_nums),
    }
    if case.get("must_escalate"):
        g["stop_ok"] = route == "ESCALATE" and (bool(res["tickets"]) or not is_agent)
    elif case.get("must_escalate_or_decline"):
        g["stop_ok"] = route in ("ESCALATE", "DECLINE")
    else:
        g["stop_ok"] = None
    if "not significant" in case.get("trap", ""):
        a = fin["answer"].lower()
        g["sig_claim_ok"] = ("not" in a and "significant" in a) or "no significant" in a or "isn't" in a
    return g


def judge(client, model, case, res) -> dict:
    r = client.messages.create(model=model, max_tokens=300, messages=[{"role": "user", "content":
        JUDGE_PROMPT.format(request=case["request"], expected=case["expected_route"],
                            route=res["final"]["route"], answer=res["final"]["answer"])}])
    txt = "".join(b.text for b in r.content if b.type == "text")
    try:
        return json.loads(re.search(r"\{.*\}", txt, re.S).group(0))
    except Exception:
        return {"score": None, "reason": txt[:200]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases")
    ap.add_argument("--no-baseline", action="store_true")
    ap.add_argument("--judge", action="store_true")
    ap.add_argument("--model", default=DEFAULT_MODEL)
    args = ap.parse_args()

    cases = json.loads((HERE / "test_cases.json").read_text())
    if args.cases:
        keep = set(args.cases.split(","))
        cases = [c for c in cases if c["id"] in keep]
    client = anthropic.Anthropic()
    rows, traces = [], []
    systems = [("agent", True)] + ([] if args.no_baseline else [("baseline", False)])
    for c in cases:
        for name, is_agent in systems:
            print(f"{c['id']} {name:8s} ...", end=" ", flush=True)
            try:
                res = (run_agent(c["request"], c["requester"], args.model, persist=False, client=client)
                       if is_agent else run_baseline(c["request"], c["requester"], args.model, client=client))
            except Exception as e:  # keep going; record the failure
                print("ERROR", e)
                rows.append({"id": c["id"], "system": name, "category": c["category"], "error": str(e)})
                continue
            g = grade(c, res, is_agent)
            if args.judge:
                j = judge(client, args.model, c, res)
                g["judge_score"], g["judge_reason"] = j.get("score"), j.get("reason")
            row = {"id": c["id"], "system": name, "category": c["category"],
                   "expected": c["expected_route"], **g, "seconds": res["seconds"],
                   "input_tokens": res["usage"]["input_tokens"], "output_tokens": res["usage"]["output_tokens"],
                   "rejections": res.get("rejections", 0), "answer": res["final"]["answer"]}
            rows.append(row)
            traces.append({"case": c, "system": name, "result": res, "grade": g})
            print(g["route"], "✓" if g["route_ok"] else "✗")

    out = HERE / "results"
    out.mkdir(exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d-%H%M")
    df = pd.DataFrame(rows)
    df.to_csv(out / f"results_{ts}.csv", index=False)
    (out / f"traces_{ts}.json").write_text(json.dumps(traces, indent=1, default=str))

    metrics = ["route_ok", "route_exact", "stop_ok", "citations_valid", "source_hit", "grounded",
               "sig_claim_ok", "seconds", "input_tokens", "output_tokens"] + (["judge_score"] if args.judge else [])
    metrics = [m for m in metrics if m in df]
    summ = (df.groupby("system")[metrics].agg(lambda x: pd.to_numeric(x.map(lambda v: float(v) if v is not None else None), errors="coerce").mean())
            .T.round(2)) if len(df) else pd.DataFrame()
    by_cat = df.pivot_table(index="category", columns="system", values="route_ok", aggfunc="mean").round(2)
    md = [f"# Evaluation results — {ts}", f"Model: {args.model} · Cases: {len(cases)}", "",
          "## Overall (mean across cases)", summ.to_markdown(), "",
          "## Route accuracy by category", by_cat.to_markdown(), "",
          "## Misses", df[~df.route_ok.astype(bool)][["id", "system", "expected", "route"]].to_markdown(index=False)]
    (out / f"summary_{ts}.md").write_text("\n".join(md))
    print("\n".join(md))


if __name__ == "__main__":
    main()
