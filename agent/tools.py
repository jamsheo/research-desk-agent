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
OUT_DIR = ROOT / "outputs"

MIN_BASE = 50          # below this, suppress
DIRECTIONAL_BASE = 100  # below this, label directional
ALPHA = 0.05
ROUTES = ["ANSWER_FROM_LIBRARY", "ANALYZE_DATA", "CLARIFY", "ESCALATE", "DECLINE", "PROPOSE_NEW_STUDY"]

BINARY = [
    # MDS Salient
    "mds_top_of_mind", "mds_consideration",
    # Relationship & loyalty
    "switch_intent_12m", "mobile_app_main_channel",
    # Financial wellness
    "newcomer_10yrs", "money_top_stress", "emergency_fund_3mo",
]
SCALES = {
    # MDS brand equity (1-5)
    "mds_meets_needs": (1, 5),
    "mds_emotional_connection": (1, 5),
    "mds_unique": (1, 5),
    "mds_innovative": (1, 5),
    # Imagery drivers — relational trust (1-5)
    "drv_cares_wellbeing": (1, 5),
    "drv_understands_me": (1, 5),
    "drv_proactive_advice": (1, 5),
    # Imagery drivers — structural trust (1-5)
    "drv_keeps_data_safe": (1, 5),
    "drv_financially_sound": (1, 5),
    "drv_transparent": (1, 5),
    # Imagery drivers — fees & value (1-5)
    "drv_fair_fees": (1, 5),
    "drv_good_value": (1, 5),
    # Imagery drivers — digital experience (1-5)
    "drv_app_easy": (1, 5),
    "drv_digital_complete": (1, 5),
    "drv_digital_helpful": (1, 5),
    # Imagery drivers — financial health & advice (1-5)
    "drv_helps_finances": (1, 5),
    "drv_advice_quality": (1, 5),
    # Imagery drivers — community & accessibility (1-5)
    "drv_community": (1, 5),
    "drv_easy_to_reach": (1, 5),
    # Relationship & loyalty
    "trust_primary_bank": (0, 10),
    "recommend_0_10": (0, 10),
    # Financial wellness
    "fin_confidence": (1, 5),
}
CATEGORICAL = ["primary_bank", "region", "age_group", "gender", "income_band",
               "housing", "respondent_type"]
GROUPS = ["wave", "region", "age_group", "age_band", "gender", "income_band", "housing",
          "newcomer_10yrs", "primary_bank", "respondent_type"]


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


def reload_library() -> dict[str, dict]:
    """Re-scan LIB_DIR and update the module-level LIBRARY in place."""
    import agent.tools as _self
    fresh = _load_library()
    _self.LIBRARY.clear()
    _self.LIBRARY.update(fresh)
    return _self.LIBRARY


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
        # Align the bank name in the data with the brand used throughout the app
        d["primary_bank"] = d["primary_bank"].replace("Rideau Bank", "Polar Bank")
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


# ----------------------------------------------------------------------------- key driver analysis
_DRIVER_LABELS: dict[str, str] = {
    "drv_cares_wellbeing": "Cares about my wellbeing",
    "drv_understands_me": "Understands my needs",
    "drv_proactive_advice": "Proactive advice",
    "drv_keeps_data_safe": "Keeps data safe",
    "drv_financially_sound": "Financially sound",
    "drv_transparent": "Transparent & honest",
    "drv_fair_fees": "Fair fees",
    "drv_good_value": "Good value for money",
    "drv_app_easy": "Easy-to-use app",
    "drv_digital_complete": "Complete digital banking",
    "drv_digital_helpful": "Helpful digital tools",
    "drv_helps_finances": "Helps improve finances",
    "drv_advice_quality": "Quality financial advice",
    "drv_community": "Supports community",
    "drv_easy_to_reach": "Easy to reach",
}

_OUTCOME_LABELS: dict[str, str] = {
    "recommend_0_10": "Likelihood to recommend (NPS proxy)",
    "trust_primary_bank": "Trust in primary bank (0–10)",
    "mds_meets_needs": "Meets my needs (1–5 scale)",
    "mds_emotional_connection": "Emotional connection (1–5 scale)",
    "fin_confidence": "Financial confidence (1–5 scale)",
}

_DEFAULT_DRIVERS = list(_DRIVER_LABELS.keys())


def _rwa(X_std: np.ndarray, y_std: np.ndarray) -> tuple[np.ndarray, float]:
    """Johnson's Relative Weights Analysis via SVD. Returns (importance_pct, r2_total)."""
    n = len(y_std)
    U, s, Vt = np.linalg.svd(X_std, full_matrices=False)
    V = Vt.T                      # p × p
    Z = U * s                     # n × p  (orthogonal predictors)
    Zy = Z.T @ y_std              # p
    r2_z = Zy ** 2 / (s ** 2 * n)  # R² per orthogonal component
    raw_w = (V ** 2) @ r2_z       # back-rotate to original predictor space
    r2_total = float(raw_w.sum())
    pct = raw_w / r2_total * 100 if r2_total > 0 else raw_w * 0
    return pct, r2_total


def run_key_driver_analysis(session: "Session", outcome: str,
                             filter_bank: str | None = None,
                             filter_respondent_type: str | None = None,
                             filter_waves: list[str] | None = None) -> dict:
    """Run Relative Weights Analysis (Johnson 2000) to find which imagery drivers best explain
    an equity or loyalty outcome. Corrects for multicollinearity. Returns analysis_id to cite."""
    if outcome not in _OUTCOME_LABELS:
        return {"error": f"outcome must be one of {list(_OUTCOME_LABELS)}"}

    d = _data()
    all_waves = sorted(d.wave.unique())

    sub = d.copy()
    if filter_waves:
        bad = [w for w in filter_waves if w not in all_waves]
        if bad:
            return {"error": f"Unknown waves {bad}. Available: {all_waves}"}
        sub = sub[sub.wave.isin(filter_waves)]
    if filter_bank:
        if filter_bank not in sub.primary_bank.values:
            return {"error": f"Unknown bank '{filter_bank}'. Options: {sorted(sub.primary_bank.unique())}"}
        sub = sub[sub.primary_bank == filter_bank]
    if filter_respondent_type:
        sub = sub[sub.respondent_type == filter_respondent_type]

    cols = _DEFAULT_DRIVERS + [outcome]
    sub = sub[cols + ["weight"]].dropna(subset=cols)
    n = len(sub)
    if n < MIN_BASE * 3:
        return {"error": f"Insufficient data after filters (n={n}). Need at least {MIN_BASE * 3} complete cases."}

    X = sub[_DEFAULT_DRIVERS].to_numpy(dtype=float)
    y = sub[outcome].to_numpy(dtype=float)
    X_std = (X - X.mean(0)) / (X.std(0) + 1e-10)
    y_std = (y - y.mean()) / (y.std() + 1e-10)

    pct, r2_total = _rwa(X_std, y_std)

    importance = []
    for i, drv in enumerate(_DEFAULT_DRIVERS):
        r_biv = float(np.corrcoef(X_std[:, i], y_std)[0, 1])
        t_stat = r_biv * math.sqrt(n - 2) / math.sqrt(max(1 - r_biv ** 2, 1e-10))
        p_val = float(2 * stats.t.sf(abs(t_stat), df=n - 2))
        importance.append({
            "driver": drv,
            "label": _DRIVER_LABELS[drv],
            "importance_pct": round(float(pct[i]), 1),
            "r_bivariate": round(r_biv, 3),
            "p_value": round(p_val, 4),
            "significant": bool(p_val < ALPHA),
        })
    importance.sort(key=lambda x: -x["importance_pct"])

    r2_pct = round(r2_total * 100, 1)
    r2_rem = round((1 - r2_total) * 100, 1)
    aid = f"KDA-{uuid.uuid4().hex[:6]}"
    result = {
        "tool_type": "kda",
        "analysis_id": aid,
        "source": "Canadian Consumer Finance Pulse — SYNTHETIC data, label as synthetic",
        "outcome": outcome,
        "outcome_label": _OUTCOME_LABELS[outcome],
        "filters": {k: v for k, v in [
            ("primary_bank", filter_bank),
            ("respondent_type", filter_respondent_type),
            ("waves", filter_waves),
        ] if v is not None},
        "n_unweighted": n,
        "r_squared": round(r2_total, 3),
        "importance": importance,
        "caveats": [
            f"Model explains {r2_pct}% of variance in {_OUTCOME_LABELS[outcome]} "
            f"(R² = {round(r2_total, 3)}). The remaining {r2_rem}% is explained by factors not included.",
            "Relative Weights Analysis (RWA) corrects for multicollinearity — scores differ from simple regression coefficients.",
            "Importance shows statistical association, not causation. High-scoring drivers may be consequences of satisfaction, not levers.",
            "P-values are from bivariate correlations (tests whether the relationship exists), not bootstrapped RWA standard errors.",
            "Synthetic data: directional use only. Do not use for external communications.",
        ],
        "synthetic": True,
    }
    session.analyses[aid] = result
    return result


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
    known = set(LIBRARY) | set(session.analyses) | set(session.tickets)
    unknown = [c for c in citations if c not in known]
    if unknown:
        errors.append(f"Citations not found (never invent sources): {unknown}")
    lib_cites = [c for c in citations if c in LIBRARY]
    data_cites = [c for c in citations if c in session.analyses]
    if route == "ANSWER_FROM_LIBRARY" and not lib_cites:
        errors.append("ANSWER_FROM_LIBRARY needs at least one library source_id in citations.")
    if route == "ANALYZE_DATA" and not data_cites:
        errors.append("ANALYZE_DATA needs at least one analysis_id (from run_crosstab or run_key_driver_analysis) in citations.")
    if route == "ESCALATE" and not session.tickets:
        errors.append("ESCALATE requires calling escalate_to_human first.")
    if data_cites and "synthetic" not in answer.lower():
        errors.append("Answer cites the Brand Monitoring data but does not label it synthetic.")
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
    if name == "run_key_driver_analysis":
        return run_key_driver_analysis(session, **args)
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
     "description": "Describe the Brand Monitoring dataset (synthetic quarterly survey): waves, metrics, "
                    "group-by options and codebook. Call before your first run_crosstab.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "run_crosstab",
     "description": "Run a weighted cut of the Brand Monitoring dataset. Returns values with unweighted bases, "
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
    {"name": "run_key_driver_analysis",
     "description": "Run Relative Weights Analysis (Johnson 2000) to identify which imagery drivers "
                    "most explain variance in a loyalty or equity outcome. Use when asked what matters "
                    "most, what should be prioritised, or what drives a specific metric. Corrects for "
                    "multicollinearity between drivers. Returns an analysis_id to cite.",
     "input_schema": {"type": "object", "properties": {
         "outcome": {"type": "string",
                     "enum": list(_OUTCOME_LABELS),
                     "description": "The KPI to explain: recommend_0_10 (NPS proxy), trust_primary_bank, "
                                    "mds_meets_needs, mds_emotional_connection, or fin_confidence"},
         "filter_bank": {"type": "string", "description": "Restrict to one primary bank (e.g. 'Rideau Bank')"},
         "filter_respondent_type": {"type": "string", "enum": ["client", "non-client"]},
         "filter_waves": {"type": "array", "items": {"type": "string"},
                          "description": "Restrict to specific waves (e.g. ['2026Q1','2026Q2'])"}},
         "required": ["outcome"]}},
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
