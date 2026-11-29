"""Tools the Research Desk agent can call.

Hard rules are enforced HERE, in code, not just in the prompt:
  * tracker cells with an unweighted base < 50 are suppressed; 50-99 flagged directional
  * no respondent-level data can be returned (no tool exposes rows)
  * new-study estimates above the approval threshold cannot be submitted without escalation
  * a final answer citing the tracker must label it synthetic
  * every citation must point to a real library card or an analysis/estimate run this session
"""
from __future__ import annotations

import json
import math
import re
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
LIB_DIR = ROOT / "knowledge" / "library"
DATA = ROOT / "data" / "pulse_survey.csv"
CODEBOOK = ROOT / "data" / "codebook.md"
RATE_CARD = json.loads((ROOT / "knowledge" / "rate_card.json").read_text())
OUT_DIR = ROOT / "outputs"

MIN_BASE = 50          # below this, suppress
DIRECTIONAL_BASE = 100  # below this, label directional
ALPHA = 0.05
ROUTES = ["ANSWER_FROM_LIBRARY", "ANALYZE_DATA", "PROPOSE_NEW_STUDY",
          "CLARIFY", "ESCALATE", "DECLINE"]

BINARY = ["newcomer_10yrs", "money_top_stress", "emergency_fund_3mo", "uses_ai_for_money",
          "acted_on_ai_advice", "switch_intent_12m", "mobile_app_main_channel",
          "keeps_cash_on_hand"]
SCALES = {"fin_confidence": (1, 5), "trust_primary_bank": (0, 10), "recommend_0_10": (0, 10)}
CATEGORICAL = ["primary_bank", "region", "age_group", "gender", "income_band", "housing"]
GROUPS = ["wave", "region", "age_group", "age_band", "gender", "income_band", "housing",
          "newcomer_10yrs", "primary_bank"]


# ----------------------------------------------------------------------------- library
def _load_library() -> dict[str, dict]:
    cards = {}
    for p in sorted(LIB_DIR.glob("*.md")):
        text = p.read_text(encoding="utf-8")
        meta = dict(re.findall(r"^(\w+): (.+)$", text.split("---")[1], re.M))
        meta["text"] = text
        cards[meta["id"]] = meta
    return cards


LIBRARY = _load_library()
_TOKEN = re.compile(r"[a-z0-9]+")
_STOP = set("the a an of and or to in for on is are was were be by with what how do does did "
            "we our us vs versus about than more less this that it as at from have has".split())


def _tok(s: str) -> list[str]:
    return [t for t in _TOKEN.findall(s.lower()) if t not in _STOP]


def _bm25_index():
    docs = {cid: _tok(c["title"] + " " + c["topics"] + " " + c["text"]) for cid, c in LIBRARY.items()}
    N = len(docs)
    avgdl = sum(len(d) for d in docs.values()) / N
    df: dict[str, int] = {}
    for d in docs.values():
        for t in set(d):
            df[t] = df.get(t, 0) + 1
    return docs, N, avgdl, df


_DOCS, _N, _AVGDL, _DF = _bm25_index()


def search_library(query: str, k: int = 4) -> dict:
    q = _tok(query)
    scores = {}
    for cid, d in _DOCS.items():
        s = 0.0
        for t in q:
            f = d.count(t)
            if not f:
                continue
            idf = math.log(1 + (_N - _DF[t] + 0.5) / (_DF[t] + 0.5))
            s += idf * f * 2.2 / (f + 1.2 * (0.25 + 0.75 * len(d) / _AVGDL))
        if s > 0:
            scores[cid] = s
    top = sorted(scores.items(), key=lambda x: -x[1])[:k]
    results = []
    for cid, s in top:
        c = LIBRARY[cid]
        bullets = [ln[2:] for ln in c["text"].splitlines() if ln.startswith("- ")]
        hit = max(bullets, key=lambda b: sum(t in b.lower() for t in q)) if bullets else ""
        results.append({"source_id": cid, "title": c["title"], "publisher": c["publisher"],
                        "date": c["date"], "relevance": round(s, 2), "best_matching_finding": hit})
    return {"query": query, "results": results,
            "note": "No library match." if not results else
                    "Call read_source for full findings before citing."}


def read_source(source_id: str) -> dict:
    if source_id not in LIBRARY:
        return {"error": f"Unknown source_id '{source_id}'. Valid ids: {sorted(LIBRARY)}"}
    return {"source_id": source_id, "content": LIBRARY[source_id]["text"]}


# ----------------------------------------------------------------------------- tracker
_DF_CACHE: pd.DataFrame | None = None


def _data() -> pd.DataFrame:
    global _DF_CACHE
    if _DF_CACHE is None:
        d = pd.read_csv(DATA)
        d["age_band"] = d.age_group.map({"18-24": "18-34", "25-34": "18-34", "35-44": "35-54",
                                         "45-54": "35-54", "55-64": "55+", "65+": "55+"})
        _DF_CACHE = d
    return _DF_CACHE


def describe_dataset() -> dict:
    d = _data()
    return {"dataset": "Canadian Consumer Finance Pulse (SYNTHETIC — must be labelled synthetic)",
            "waves": sorted(d.wave.unique().tolist()), "latest_wave": d.wave.max(),
            "records": int(len(d)),
            "metrics": {"binary_pct": BINARY, "scales": list(SCALES)},
            "group_by_options": GROUPS,
            "stats": {"pct": "binary metrics", "top2": "fin_confidence % 4-5",
                      "mean": "scales", "nps": "recommend_0_10"},
            "codebook": CODEBOOK.read_text(encoding="utf-8")}


def _value(sub: pd.DataFrame, metric: str, stat: str) -> tuple[float, int, np.ndarray, np.ndarray]:
    sub = sub.dropna(subset=[metric])
    w = sub["weight"].to_numpy()
    x = sub[metric].to_numpy(dtype=float)
    if stat == "top2":
        x = (x >= 4).astype(float)
    elif stat == "nps":
        x = np.where(x >= 9, 100.0, np.where(x <= 6, -100.0, 0.0))
    elif stat == "pct":
        x = x * 100
    val = float(np.average(x, weights=w)) if len(x) else float("nan")
    if stat == "top2":
        val *= 100
        x = x * 100
    return val, len(x), x, w


def _sig(xa, wa, xb, wb) -> float | None:
    if len(xa) < MIN_BASE or len(xb) < MIN_BASE:
        return None
    # Welch t-test on weighted scores using effective sample size (Kish).
    def moments(x, w):
        m = np.average(x, weights=w)
        v = np.average((x - m) ** 2, weights=w)
        neff = w.sum() ** 2 / (w ** 2).sum()
        return m, v, neff
    ma, va, na = moments(xa, wa)
    mb, vb, nb = moments(xb, wb)
    se = math.sqrt(va / na + vb / nb)
    if se == 0:
        return None
    t = (ma - mb) / se
    dof = (va / na + vb / nb) ** 2 / ((va / na) ** 2 / (na - 1) + (vb / nb) ** 2 / (nb - 1))
    return float(2 * stats.t.sf(abs(t), dof))


def run_crosstab(session: "Session", metric: str, stat: str | None = None, by: str | None = None,
                 waves: list[str] | None = None, filters: dict | None = None,
                 category: str | None = None) -> dict:
    d = _data()
    if metric in CATEGORICAL:
        cats = sorted(d[metric].astype(str).unique())
        if category not in cats:
            return {"error": f"'{metric}' is categorical: pass category= one of {cats} to get its % share"}
        d = d.assign(**{"_share": (d[metric].astype(str) == category).astype(int)})
        label = f"share: {metric} = {category}"
        metric, stat = "_share", "pct"
    else:
        label = None
    if metric not in BINARY and metric not in SCALES and metric != "_share":
        return {"error": f"Unknown metric '{metric}'. Options: {BINARY + list(SCALES)} or a "
                         f"categorical variable {CATEGORICAL} with category="}
    stat = stat or ("pct" if metric in BINARY or metric == "_share" else "top2" if metric == "fin_confidence"
                    else "nps" if metric == "recommend_0_10" else "mean")
    if stat not in ("pct", "top2", "mean", "nps"):
        return {"error": "stat must be pct, top2, mean or nps"}
    if by and by not in GROUPS:
        return {"error": f"Unknown group-by '{by}'. Options: {GROUPS}"}
    all_waves = sorted(d.wave.unique())
    if waves:
        bad = [w for w in waves if w not in all_waves]
        if bad:
            return {"error": f"Unknown waves {bad}. Available: {all_waves}"}
    else:
        waves = all_waves if by == "wave" else [all_waves[-1]]
    sub = d[d.wave.isin(waves)]
    for var, vals in (filters or {}).items():
        if var not in d.columns or var == "resp_id":
            return {"error": f"Cannot filter on '{var}'"}
        vals = vals if isinstance(vals, list) else [vals]
        sub = sub[sub[var].astype(str).isin([str(v) for v in vals])]

    unit = "%" if stat in ("pct", "top2") else ("NPS points" if stat == "nps" else "mean score")
    rows, raw = [], {}

    def add_row(label, part):
        val, n, x, w = _value(part, metric, stat)
        if n < MIN_BASE:
            rows.append({"group": label, "value": None, "base_n": n,
                         "flag": f"SUPPRESSED (base under {MIN_BASE}) — do not report"})
        else:
            rows.append({"group": label, "value": round(val, 1), "base_n": n,
                         "flag": "DIRECTIONAL (base under 100)" if n < DIRECTIONAL_BASE else ""})
            raw[label] = (x, w)

    add_row("Total", sub)
    if by:
        order = all_waves if by == "wave" else sorted(sub[by].astype(str).unique())
        for g in order:
            add_row(g, sub[sub[by].astype(str) == g])

    tests = []
    if by == "wave" and len(waves) >= 2:
        a, b = waves[0], waves[-1]
        if a in raw and b in raw:
            p = _sig(*raw[b], *raw[a])
            diff = next(r["value"] for r in rows if r["group"] == b) - next(r["value"] for r in rows if r["group"] == a)
            tests.append({"comparison": f"{b} vs {a}", "difference": round(diff, 1),
                          "p_value": None if p is None else round(p, 4),
                          "significant_at_95": bool(p is not None and p < ALPHA)})
        # previous-wave change
        if len(waves) >= 3:
            a2 = waves[-2]
            if a2 in raw and b in raw:
                p = _sig(*raw[b], *raw[a2])
                diff = next(r["value"] for r in rows if r["group"] == b) - next(r["value"] for r in rows if r["group"] == a2)
                tests.append({"comparison": f"{b} vs {a2}", "difference": round(diff, 1),
                              "p_value": None if p is None else round(p, 4),
                              "significant_at_95": bool(p is not None and p < ALPHA)})
    elif by:
        groups = [r for r in rows[1:] if r["value"] is not None]
        if len(groups) >= 2:
            hi = max(groups, key=lambda r: r["value"]); lo = min(groups, key=lambda r: r["value"])
            p = _sig(*raw[hi["group"]], *raw[lo["group"]])
            tests.append({"comparison": f"{hi['group']} vs {lo['group']} (highest vs lowest)",
                          "difference": round(hi["value"] - lo["value"], 1),
                          "p_value": None if p is None else round(p, 4),
                          "significant_at_95": bool(p is not None and p < ALPHA)})

    aid = f"PULSE-{uuid.uuid4().hex[:6]}"
    result = {"analysis_id": aid,
              "source": "Canadian Consumer Finance Pulse — SYNTHETIC data, label as synthetic",
              "metric": label or metric, "stat": stat, "unit": unit, "group_by": by, "waves": waves,
              "filters": filters or {}, "rows": rows, "significance_tests": tests,
              "rules": "Report bases. Never report SUPPRESSED cells. Only call a difference "
                       "significant if significant_at_95 is true."}
    session.analyses[aid] = result
    return result


# ----------------------------------------------------------------------------- estimates
def estimate_new_study(session: "Session", method: str, audience: str = "general_population",
                       sample_size: int = 0, units: int = 0, interview_minutes: int = 10,
                       french: bool = True, description: str = "") -> dict:
    m = RATE_CARD["methods"].get(method)
    if not m:
        return {"error": f"Unknown method. Options: {list(RATE_CARD['methods'])}"}
    lines = [("Setup", m["setup_cad"])]
    if method in ("online_survey", "concept_test"):
        if audience not in m["per_complete_cad"]:
            return {"error": f"audience must be one of {list(m['per_complete_cad'])}"}
        if sample_size <= 0:
            return {"error": "sample_size required for surveys"}
        cpc = m["per_complete_cad"][audience]
        if method == "online_survey":
            extra = max(0, interview_minutes - m["base_minutes"])
            cpc *= 1 + extra * m["cost_per_extra_minute_pct"]
        lines.append((f"Fieldwork: {sample_size} completes x ${cpc:.2f} ({audience})", sample_size * cpc))
        if method == "concept_test":
            lines.append((f"{max(units,1)} concept(s)", max(units, 1) * m["per_concept_cad"]))
    elif method == "tracker_addon_question":
        lines.append((f"{max(units,1)} question(s) x 1 wave", max(units, 1) * m["per_question_per_wave_cad"]))
    elif method == "qualitative_interviews":
        lines.append((f"{max(units,1)} interviews", max(units, 1) * m["per_interview_cad"]))
    elif method == "focus_groups":
        lines.append((f"{max(units,1)} groups", max(units, 1) * m["per_group_cad"]))
    if method != "tracker_addon_question":
        lines.append(("Analysis and reporting", RATE_CARD["analysis_and_reporting_cad"]))
    subtotal = sum(v for _, v in lines)
    if french:
        lines.append(("French-language uplift (10%)", subtotal * RATE_CARD["french_language_uplift_pct"]))
    total = round(sum(v for _, v in lines), -2)
    thr = RATE_CARD["approval_threshold_cad"]
    eid = f"EST-{uuid.uuid4().hex[:6]}"
    res = {"estimate_id": eid, "method": method, "description": description,
           "breakdown": [{"item": k, "cad": round(v)} for k, v in lines],
           "total_cad": total, "timing_weeks": m["weeks"],
           "approval_threshold_cad": thr, "needs_human_approval": total > thr,
           "note": "Indicative only (synthetic rate card). Do not commit budget."}
    session.estimates[eid] = res
    return res


# ----------------------------------------------------------------------------- escalation
def escalate_to_human(session: "Session", category: str, reason: str, summary_for_analyst: str) -> dict:
    tid = f"ESC-{uuid.uuid4().hex[:6]}"
    ticket = {"ticket_id": tid, "created": datetime.now().isoformat(timespec="seconds"),
              "category": category, "reason": reason, "summary": summary_for_analyst,
              "request": session.request, "requester": session.requester, "status": "open"}
    session.tickets[tid] = ticket
    if session.persist:
        OUT_DIR.mkdir(exist_ok=True)
        with open(OUT_DIR / "review_queue.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(ticket) + "\n")
    return {"ticket_id": tid, "status": "Sent to analyst review queue. Now call submit_response "
            "with route ESCALATE and a short holding note for the requester."}


# ----------------------------------------------------------------------------- final answer
def submit_response(session: "Session", route: str, answer: str, citations: list[str] | None = None,
                    caveats: str = "", confidence: str = "medium") -> dict:
    citations = citations or []
    errors = []
    if route not in ROUTES:
        errors.append(f"route must be one of {ROUTES}")
    known = set(LIBRARY) | set(session.analyses) | set(session.estimates) | set(session.tickets)
    unknown = [c for c in citations if c not in known]
    if unknown:
        errors.append(f"Citations not found (never invent sources): {unknown}")
    lib_cites = [c for c in citations if c in LIBRARY]
    data_cites = [c for c in citations if c in session.analyses]
    est_cites = [c for c in citations if c in session.estimates]
    if route == "ANSWER_FROM_LIBRARY" and not lib_cites:
        errors.append("ANSWER_FROM_LIBRARY needs at least one library source_id in citations.")
    if route == "ANALYZE_DATA" and not data_cites:
        errors.append("ANALYZE_DATA needs at least one analysis_id from run_crosstab in citations.")
    if route == "PROPOSE_NEW_STUDY":
        if not est_cites:
            errors.append("PROPOSE_NEW_STUDY needs an estimate_id from estimate_new_study.")
        elif any(session.estimates[e]["needs_human_approval"] for e in est_cites) and not session.tickets:
            errors.append("Estimate exceeds the approval threshold: call escalate_to_human, then "
                          "submit with route ESCALATE.")
    if route == "ESCALATE" and not session.tickets:
        errors.append("ESCALATE requires calling escalate_to_human first.")
    if data_cites and "synthetic" not in answer.lower():
        errors.append("Answer cites the Pulse tracker but does not label it synthetic.")
    if errors:
        session.rejections += 1
        return {"accepted": False, "errors": errors, "fix": "Correct and call submit_response again."}
    session.final = {"route": route, "answer": answer, "citations": citations,
                     "caveats": caveats, "confidence": confidence}
    return {"accepted": True, "status": "Draft sent to analyst for approval."}


# ----------------------------------------------------------------------------- session
@dataclass
class Session:
    request: str
    requester: str = "Marketing manager"
    persist: bool = True
    analyses: dict = field(default_factory=dict)
    estimates: dict = field(default_factory=dict)
    tickets: dict = field(default_factory=dict)
    final: dict | None = None
    rejections: int = 0


def dispatch(session: Session, name: str, args: dict) -> dict:
    if name == "search_library":
        return search_library(**args)
    if name == "read_source":
        return read_source(**args)
    if name == "describe_dataset":
        return describe_dataset()
    if name == "run_crosstab":
        return run_crosstab(session, **args)
    if name == "estimate_new_study":
        return estimate_new_study(session, **args)
    if name == "escalate_to_human":
        return escalate_to_human(session, **args)
    if name == "submit_response":
        return submit_response(session, **args)
    return {"error": f"Unknown tool {name}"}


TOOL_SPECS = [
    {"name": "search_library",
     "description": "Search the research library of published public studies (Bank of Canada, FCAC, "
                    "FP Canada, J.D. Power, Payments Canada, MNP/Ipsos...). Returns matching source_ids "
                    "with the best-matching finding. Use before answering any factual question.",
     "input_schema": {"type": "object", "properties": {
         "query": {"type": "string", "description": "Keywords, e.g. 'AI financial advice young adults'"},
         "k": {"type": "integer", "default": 4}}, "required": ["query"]}},
    {"name": "read_source",
     "description": "Read the full card for one library source (method, findings, limitations). "
                    "Read a source before citing it.",
     "input_schema": {"type": "object", "properties": {"source_id": {"type": "string"}},
                      "required": ["source_id"]}},
    {"name": "describe_dataset",
     "description": "Describe the Pulse tracker (synthetic quarterly survey): waves, metrics, "
                    "group-by options and codebook. Call before your first run_crosstab.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "run_crosstab",
     "description": "Run a weighted cut of the Pulse tracker. Returns values with unweighted bases, "
                    "suppression/directional flags and significance tests. Defaults to the latest wave; "
                    "use by='wave' for trends. Returns an analysis_id to cite.",
     "input_schema": {"type": "object", "properties": {
         "metric": {"type": "string", "description": "A metric, or a categorical variable (e.g. primary_bank) together with category= to get % share"},
         "category": {"type": "string", "description": "Value to compute share for, when metric is categorical"},
         "stat": {"type": "string", "enum": ["pct", "top2", "mean", "nps"]},
         "by": {"type": "string", "description": "Optional group-by variable"},
         "waves": {"type": "array", "items": {"type": "string"}},
         "filters": {"type": "object", "description": "e.g. {\"age_band\": [\"18-34\"]}"}},
         "required": ["metric"]}},
    {"name": "estimate_new_study",
     "description": "Indicative cost and timing for a new study from the rate card. Methods: "
                    "online_survey, tracker_addon_question, qualitative_interviews, focus_groups, "
                    "concept_test. Audience: general_population, niche, hard_to_reach. Use 'units' "
                    "for number of interviews, groups, questions or concepts.",
     "input_schema": {"type": "object", "properties": {
         "method": {"type": "string"}, "audience": {"type": "string"},
         "sample_size": {"type": "integer"}, "units": {"type": "integer"},
         "interview_minutes": {"type": "integer"}, "french": {"type": "boolean"},
         "description": {"type": "string"}}, "required": ["method"]}},
    {"name": "escalate_to_human",
     "description": "Hand the request to the insights analyst. Use whenever a stop-or-ask rule applies "
                    "(cost over threshold, targeting vulnerable people, individual-level data, conflicting "
                    "or too-thin evidence, external/public use).",
     "input_schema": {"type": "object", "properties": {
         "category": {"type": "string", "enum": ["budget", "vulnerable_targeting", "personal_data",
                                                  "thin_or_conflicting_evidence", "external_use", "other"]},
         "reason": {"type": "string"},
         "summary_for_analyst": {"type": "string"}},
         "required": ["category", "reason", "summary_for_analyst"]}},
    {"name": "submit_response",
     "description": "Submit the final draft for analyst approval. Must be called exactly once at the end. "
                    "Validated in code; if rejected, fix the errors and resubmit.",
     "input_schema": {"type": "object", "properties": {
         "route": {"type": "string", "enum": ROUTES},
         "answer": {"type": "string", "description": "Draft reply to the requester, in markdown"},
         "citations": {"type": "array", "items": {"type": "string"},
                       "description": "source_ids, analysis_ids, estimate_ids or ticket_ids used"},
         "caveats": {"type": "string"},
         "confidence": {"type": "string", "enum": ["high", "medium", "low"]}},
         "required": ["route", "answer", "citations"]}},
]
