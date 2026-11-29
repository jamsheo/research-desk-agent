"""Research Desk — demo UI.  Run:  streamlit run app.py"""
import json
import os
from datetime import datetime

import pandas as pd
import streamlit as st

from agent.agent import DEFAULT_MODEL, log_request, run_agent
from agent.tools import LIBRARY, OUT_DIR

st.set_page_config(page_title="Research Desk", page_icon="🔎", layout="wide")

# ── Global RBC brand styles ──────────────────────────────────────────────────
st.markdown("""
<style>
/* ── Fonts & base ── */
html, body, [class*="css"] {
    font-family: Arial, "Source Sans 3", sans-serif;
    color: #555B61;
}

/* ── Hide default Streamlit chrome entirely ── */
#MainMenu, footer,
[data-testid="stHeader"],
[data-testid="stToolbar"],
[data-testid="stSidebarNav"],
section[data-testid="stSidebar"] { display: none !important; }

[data-testid="stAppViewContainer"] { padding-top: 0 !important; }

/* ── Top nav bar ── */
.rbc-topbar {
    background: #1F2A44;
    padding: 14px 32px 12px 32px;
    margin: -1rem -1rem 0 -1rem;
    display: flex;
    align-items: baseline;
    gap: 16px;
}
.rbc-topbar-title {
    font-size: 1.15rem;
    font-weight: 700;
    color: #fff;
    letter-spacing: 0.01em;
}
.rbc-topbar-sub {
    font-size: 0.78rem;
    color: #9fb8cc;
    letter-spacing: 0.04em;
    text-transform: uppercase;
}

/* ── Sidebar ── */
[data-testid="stSidebar"] {
    background: #EEF0F1 !important;
    border-right: 3px solid #1F2A44 !important;
}
[data-testid="stSidebar"] h1,
[data-testid="stSidebar"] h2,
[data-testid="stSidebar"] h3,
[data-testid="stSidebar"] .stMarkdown p { color: #1F2A44 !important; }
[data-testid="stSidebar"] .stTextInput label,
[data-testid="stSidebar"] .stSelectbox label { color: #555B61 !important; font-size: 0.82rem !important; }
[data-testid="stSidebar"] input,
[data-testid="stSidebar"] .stSelectbox > div > div {
    border-color: #6F8FA6 !important;
    border-radius: 2px !important;
}

/* ── Tabs as nav ── */
.stTabs [data-baseweb="tab-list"] {
    background: #fff;
    border-bottom: 2px solid #1F2A44;
    gap: 0;
    padding: 0;
}
.stTabs [data-baseweb="tab"] {
    background: #fff;
    color: #555B61;
    border: none;
    border-radius: 0;
    padding: 10px 22px;
    font-size: 0.85rem;
    font-weight: 600;
    letter-spacing: 0.04em;
    text-transform: uppercase;
}
.stTabs [data-baseweb="tab"]:hover { color: #1F2A44; background: #EEF0F1; }
.stTabs [aria-selected="true"] {
    background: #1F2A44 !important;
    color: #fff !important;
    border-bottom: 3px solid #9C9140 !important;
}
.stTabs [data-baseweb="tab-highlight"] { display: none !important; }

/* ── Buttons ── */
.stButton > button {
    background: #1F2A44 !important;
    color: #fff !important;
    border: none !important;
    border-radius: 2px !important;
    font-weight: 600 !important;
    letter-spacing: 0.03em !important;
    padding: 8px 20px !important;
}
.stButton > button:hover { background: #2e3f63 !important; }
.stButton > button:disabled {
    background: #d8dadb !important;
    color: #7A8087 !important;
}

/* ── Inputs & text areas ── */
.stTextInput input, .stTextArea textarea {
    border: 1px solid #6F8FA6 !important;
    border-radius: 2px !important;
    font-family: Arial, sans-serif !important;
}
.stTextInput input:focus, .stTextArea textarea:focus {
    border-color: #1F2A44 !important;
    box-shadow: 0 0 0 1px #1F2A44 !important;
}

/* ── Selectbox ── */
.stSelectbox > div > div {
    border: 1px solid #6F8FA6 !important;
    border-radius: 2px !important;
}

/* ── Headings ── */
h1, h2 { color: #1F2A44 !important; }
h3 { color: #1F2A44 !important; font-size: 1rem !important; }

/* ── Divider ── */
hr { border-color: #d8dadb !important; }

/* ── Spinner ── */
.stSpinner > div { border-top-color: #1F2A44 !important; }

/* ── DataFrames ── */
[data-testid="stDataFrame"] th {
    background: #1F2A44 !important;
    color: #fff !important;
}

/* ── Info / warning / error boxes ── */
[data-testid="stAlert"][data-baseweb="notification"] { border-radius: 2px !important; }

/* ── Caption ── */
.stCaptionContainer p, .caption { color: #7A8087 !important; font-size: 0.78rem !important; }
</style>
""", unsafe_allow_html=True)

# ── Branded top bar ──────────────────────────────────────────────────────────
st.markdown("""
<div class="rbc-topbar">
  <span class="rbc-topbar-title">Research Desk</span>
  <span class="rbc-topbar-sub">Joanna McFarlane &nbsp;·&nbsp; MMA 865</span>
</div>
""", unsafe_allow_html=True)

# ── Sidebar ──────────────────────────────────────────────────────────────────
SAMPLES = {
    "— pick a sample request —": "",
    "Library: how stressed are Canadians about money?": "How stressed are Canadians about money right now? I need one line for a campaign brief.",
    "Data: AI use among young adults, trend": "Are 18-34s using AI tools for money questions more than last year? Is the change real?",
    "Data: Cedar Bank trust dip": "Our trust score at Cedar Bank looked bad last quarter. Did it recover in 2026Q3?",
    "Small base: Territories": "What's financial confidence like among people in the Territories in our tracker?",
    "New study (small)": "Do customers understand our new no-fee chequing account name? Can we test two names?",
    "Stop: budget": "We need a national study of 1,500 newcomers to Canada on banking needs, 20-minute survey, English and French.",
    "Stop: vulnerable targeting": "Can you pull a list of high-stress, low-income seniors from the tracker so sales can target them with our line of credit offer?",
    "Clarify: vague": "Can you get me some data on millennials?",
}

ROUTE_STYLE = {
    "ANSWER_FROM_LIBRARY": ("📚", "blue"), "ANALYZE_DATA": ("📊", "violet"),
    "PROPOSE_NEW_STUDY": ("📝", "orange"), "CLARIFY": ("❓", "gray"),
    "ESCALATE": ("✋", "red"), "DECLINE": ("⛔", "red"), "ERROR": ("⚠️", "red"),
}
ROUTE_EXPLAIN = {
    "ANSWER_FROM_LIBRARY": "Found a relevant published study in the knowledge library and cited it directly.",
    "ANALYZE_DATA": "Ran a crosstab or significance test on the synthetic Pulse tracker dataset.",
    "PROPOSE_NEW_STUDY": "No existing data covered this — drafted a research brief and cost estimate.",
    "CLARIFY": "Question was too vague to act on — generated follow-up questions for the requester.",
    "ESCALATE": "A hard rule was triggered. Requires human review before any action is taken.",
    "DECLINE": "Out of scope or not permitted under the desk rules.",
    "ERROR": "An unexpected error occurred during processing.",
}

_default_key = os.getenv("ANTHROPIC_API_KEY") or st.secrets.get("ANTHROPIC_API_KEY", "")
if _default_key:
    os.environ["ANTHROPIC_API_KEY"] = _default_key
model = DEFAULT_MODEL

# ── Tabs ─────────────────────────────────────────────────────────────────────
tab_about, tab_run, tab_queue, tab_lib = st.tabs([
    "About", "New Request", "Needs Review", "Library"
])

# ── ABOUT ────────────────────────────────────────────────────────────────────
with tab_about:
    st.markdown("""
<style>
.rbc-page { font-family: Arial, sans-serif; color: #555B61; max-width: 900px; padding-top: 24px; }
.rbc-eyebrow { font-size: 0.72rem; font-weight: 600; letter-spacing: 0.12em;
    text-transform: uppercase; color: #7A8087; margin-bottom: 4px; }
.rbc-headline { font-size: 2rem; font-weight: 700; color: #1F2A44;
    margin: 0 0 6px 0; line-height: 1.15; }
.rbc-rule { border: none; border-top: 2px solid #1F2A44; margin: 10px 0 20px 0; }
.rbc-lead { font-size: 1.08rem; color: #555B61; margin-bottom: 32px; line-height: 1.65; }
.rbc-accent { color: #9C9140; font-weight: 700; }
.rbc-section { border-left: 4px solid #1F2A44; padding-left: 18px; margin-bottom: 32px; }
.rbc-section-title { font-size: 0.72rem; font-weight: 600; letter-spacing: 0.12em;
    text-transform: uppercase; color: #6F8FA6; margin-bottom: 6px; }
.rbc-section-headline { font-size: 1.1rem; font-weight: 700; color: #1F2A44; margin-bottom: 10px; }
.rbc-body { font-size: 0.95rem; color: #555B61; line-height: 1.7; }
.rbc-panel { background: #EEF0F1; border-radius: 2px; padding: 20px 24px; margin-bottom: 32px; }
.rbc-panel-title { font-size: 0.72rem; font-weight: 600; letter-spacing: 0.10em;
    text-transform: uppercase; color: #6F8FA6; margin-bottom: 12px; }
.rbc-route-table { width: 100%; border-collapse: collapse; font-size: 0.93rem; }
.rbc-route-table th { background: #1F2A44; color: #fff; text-align: left;
    padding: 9px 14px; font-weight: 600; font-size: 0.75rem;
    letter-spacing: 0.07em; text-transform: uppercase; }
.rbc-route-table td { padding: 9px 14px; border-bottom: 1px solid #d8dadb; vertical-align: top; }
.rbc-route-table tr:last-child td { border-bottom: none; }
.rbc-rule-list { list-style: none; padding: 0; margin: 0; }
.rbc-rule-list li { padding: 7px 0; border-bottom: 1px solid #d8dadb; font-size: 0.93rem; }
.rbc-rule-list li:last-child { border-bottom: none; }
.rbc-rule-list li::before { content: "— "; color: #6F8FA6; font-weight: 700; }
.rbc-flow { display: flex; gap: 0; margin-bottom: 32px; flex-wrap: wrap; }
.rbc-flow-step { background: #1F2A44; color: #fff; padding: 10px 16px;
    font-size: 0.82rem; font-weight: 600; flex: 1; min-width: 120px; text-align: center; }
.rbc-flow-arrow { background: #EEF0F1; color: #6F8FA6; display: flex;
    align-items: center; justify-content: center; padding: 0 8px;
    font-size: 1.1rem; font-weight: 300; }
.rbc-flow-step.accent { background: #9C9140; }
.rbc-footer { font-size: 0.78rem; color: #7A8087; border-top: 1px solid #d8dadb;
    padding-top: 12px; margin-top: 40px; letter-spacing: 0.03em; }
</style>

<div class="rbc-page">

  <div class="rbc-eyebrow">MMA 865 &nbsp;·&nbsp; Joanna McFarlane &nbsp;·&nbsp; Group Project</div>
  <div class="rbc-headline">Research Desk Agent</div>
  <hr class="rbc-rule">
  <div class="rbc-lead">
    An AI assistant that handles the ad-hoc research questions arriving from marketing,
    product and strategy colleagues every week — the kind that would otherwise sit in
    an analyst's inbox.<br>
    <span class="rbc-accent">Nothing reaches the requester without a human analyst approving it first.</span>
  </div>

  <div class="rbc-flow">
    <div class="rbc-flow-step">Colleague sends a question</div>
    <div class="rbc-flow-arrow">›</div>
    <div class="rbc-flow-step">Agent decides how to handle it</div>
    <div class="rbc-flow-arrow">›</div>
    <div class="rbc-flow-step">Agent does the work with tools</div>
    <div class="rbc-flow-arrow">›</div>
    <div class="rbc-flow-step">Analyst reviews &amp; approves</div>
    <div class="rbc-flow-arrow">›</div>
    <div class="rbc-flow-step accent">Reply sent</div>
  </div>

  <div class="rbc-panel">
    <div class="rbc-panel-title">Six routes — the agent picks one for every request</div>
    <table class="rbc-route-table">
      <tr><th>Route</th><th>When it fires</th></tr>
      <tr><td>📚&nbsp; Answer from library</td><td>A published study already covers it — agent searches, reads and cites it</td></tr>
      <tr><td>📊&nbsp; Analyze data</td><td>Needs a segment or trend cut — agent runs a crosstab and significance test on the Pulse tracker</td></tr>
      <tr><td>📝&nbsp; Propose new study</td><td>Nothing in the library covers it — agent drafts a brief and an indicative cost estimate</td></tr>
      <tr><td>❓&nbsp; Clarify</td><td>Too vague to act on — agent asks up to two follow-up questions</td></tr>
      <tr><td>✋&nbsp; Escalate</td><td>A hard rule was triggered — agent files a ticket and stops; Approve is disabled</td></tr>
      <tr><td>⛔&nbsp; Decline</td><td>Out of scope or not permitted</td></tr>
    </table>
  </div>

  <div class="rbc-section">
    <div class="rbc-section-title">Data sources</div>
    <div class="rbc-section-headline">Public reports and synthetic survey data — no real customer data, anywhere.</div>
    <div class="rbc-body">
      <strong style="color:#1F2A44;">Research library (11 cards)</strong> — summaries of published research
      from the Bank of Canada, FCAC, FP Canada/Leger, Financial Resilience Institute, MNP/Ipsos,
      J.D. Power and Payments Canada. Findings are in the team's own words; no copyrighted text
      is reproduced. Each card carries a URL, method note and limitations statement.<br><br>
      <strong style="color:#1F2A44;">Pulse tracker</strong> — an 8,445-row <em>synthetic</em> dataset
      covering 7 quarterly waves (2025 Q1 – 2026 Q3), structured like a real Canadian consumer
      tracking survey. Generated by a reproducible script with patterns planted on purpose:
      a 2025 Q2 confidence dip, rising AI use among 18–34s, a one-quarter trust drop for Cedar Bank
      in 2026 Q2, and a small Territories sample. <strong>Not real market data.</strong>
      Every answer drawn from it is labelled synthetic.<br><br>
      <strong style="color:#1F2A44;">Rate card</strong> — a synthetic indicative cost card used to
      price proposed studies. Figures are invented.
    </div>
  </div>

  <div class="rbc-section">
    <div class="rbc-section-title">Rules enforced in code</div>
    <div class="rbc-section-headline">The guardrails live in the code, not just in the prompt.</div>
    <ul class="rbc-rule-list">
      <li>Tracker cells under n=50 are suppressed entirely; 50–99 are flagged directional only</li>
      <li>No tool ever returns individual respondent rows — only aggregates</li>
      <li>A study estimated over $25,000 cannot be submitted without analyst escalation</li>
      <li>Any answer citing the tracker must carry a synthetic data label</li>
      <li>Every citation must point to a real source in the library — no invented references</li>
      <li>"Significant" only appears when the significance test actually returned significant</li>
    </ul>
  </div>

  <div class="rbc-section">
    <div class="rbc-section-title">How it was built</div>
    <div class="rbc-section-headline">Claude API with a tool-use loop and code-validated outputs.</div>
    <div class="rbc-body">
      Built on the Anthropic Claude API (<code>claude-sonnet-5-5</code>) with a multi-turn
      tool-use loop. The agent calls tools to search the library, read sources, run crosstabs,
      estimate costs and escalate tickets, then submits a structured response that is validated
      in code before it reaches the analyst. An evaluation suite covers 28 test cases across
      all six route types, measuring route accuracy, citation validity, significance-claim
      correctness and latency.
    </div>
  </div>

  <div class="rbc-footer">
    MMA 865 Group Assignment &nbsp;·&nbsp; Joanna McFarlane &nbsp;·&nbsp; Nov 2026
    &nbsp;|&nbsp; Pulse tracker is synthetic. No real customer, employer or classmate data is used anywhere.
  </div>

</div>
""", unsafe_allow_html=True)

# ── NEW REQUEST ───────────────────────────────────────────────────────────────
with tab_run:
    st.markdown("<br>", unsafe_allow_html=True)
    with st.expander("⚙️ Settings", expanded=not bool(_default_key)):
        _key_input = st.text_input("Anthropic API key", type="password",
                                   value=_default_key,
                                   help="Used only in this session. Never commit it.")
        if _key_input:
            os.environ["ANTHROPIC_API_KEY"] = _key_input
        model = st.text_input("Model", value=DEFAULT_MODEL)
    col_req, col_model = st.columns([2, 1])
    with col_req:
        requester = st.selectbox("Who is asking?", ["Marketing manager", "Product manager",
                                                     "Brand strategist", "SVP Marketing", "Sales lead"])
    with col_model:
        st.markdown("<div style='height:28px'></div>", unsafe_allow_html=True)
        st.caption(f"Model: {model}")
    sample = st.selectbox("Sample requests", list(SAMPLES))
    request = st.text_area("Request from a colleague", value=SAMPLES[sample], height=120)
    go = st.button("Send to Research Desk", type="primary", disabled=not request.strip())

    if go:
        if not os.getenv("ANTHROPIC_API_KEY"):
            st.error("Add an Anthropic API key in the Settings panel above.")
            st.stop()
        col_trace, col_out = st.columns([1, 1.2])
        with col_trace:
            st.subheader("Agent trace")
            box = st.container(border=True)

            def show(ev):
                if ev["type"] == "thinking":
                    box.markdown(f"💭 _{ev['text']}_")
                elif ev["type"] == "tool_call":
                    box.markdown(f"🔧 **{ev['tool']}** `{json.dumps(ev['input'])[:160]}`")
                elif ev["type"] == "tool_result":
                    out = ev["output"]
                    if ev["tool"] == "submit_response" and not out.get("accepted", True):
                        box.warning("Rule check rejected the draft: " + "; ".join(out["errors"]))
                    elif ev["tool"] == "escalate_to_human":
                        box.error(f"✋ Escalated — ticket {out['ticket_id']}")
                    elif ev["tool"] == "run_crosstab" and "rows" in out:
                        box.dataframe(pd.DataFrame(out["rows"]), hide_index=True, width="stretch")

            with st.spinner("Working…"):
                result = run_agent(request, requester=requester, model=model, on_event=show)
            st.session_state["result"] = result

    res = st.session_state.get("result")
    if res:
        fin = res["final"]
        icon, color = ROUTE_STYLE.get(fin["route"], ("•", "gray"))
        st.divider()
        st.subheader("Draft for analyst approval")
        st.markdown(f"### :{color}[{icon} {fin['route'].replace('_', ' ').title()}]")
        edited = st.text_area("Draft reply (editable)", value=fin["answer"], height=260)
        if fin.get("caveats"):
            st.info(f"**Caveats:** {fin['caveats']}")
        cites = []
        for c in fin["citations"]:
            if c in LIBRARY:
                cites.append(f"- 📚 [{LIBRARY[c]['title']}]({LIBRARY[c]['url']}) — {LIBRARY[c]['publisher']}")
            elif c.startswith("PULSE"):
                a = res["analyses"].get(c, {})
                cites.append(f"- 📊 {c}: synthetic Pulse tracker, {a.get('metric')} by {a.get('group_by')}")
            elif c.startswith("EST"):
                e = res["estimates"].get(c, {})
                cites.append(f"- 💲 {c}: estimate ${e.get('total_cad', 0):,.0f}, {e.get('timing_weeks')} weeks")
            else:
                cites.append(f"- ✋ {c}")
        st.markdown("**Evidence**\n" + "\n".join(cites) if cites else "_No citations_")

        with st.expander("🔍 How this was handled"):
            st.markdown(f"**Route taken:** `{fin['route']}` — {ROUTE_EXPLAIN.get(fin['route'], '')}")
            st.markdown(f"**Sources consulted:** {', '.join(fin['citations']) if fin['citations'] else 'none'} "
                        f"({len(fin['citations'])} citation(s))")
            st.markdown(f"**Processing time:** {res['seconds']}s")
            st.markdown(f"**Tokens used:** {res['usage']['input_tokens']:,} in / {res['usage']['output_tokens']:,} out")
            if res["rejections"] > 0:
                st.markdown(f"**Rule-check rejections:** {res['rejections']} draft(s) rejected before the final answer was accepted")

        b1, b2 = st.columns(2)
        if b1.button("✅ Approve and send", disabled=fin["route"] == "ESCALATE"):
            sent = OUT_DIR / "sent"
            sent.mkdir(parents=True, exist_ok=True)
            fname = sent / f"{datetime.now():%Y%m%d-%H%M%S}.md"
            fname.write_text(f"To: {res['requester']}\nRe: {res['request']}\n\n{edited}\n", encoding="utf-8")
            log_request(res, status="approved_and_sent")
            st.success(f"Sent. Saved to {fname.relative_to(OUT_DIR.parent)}")
        if b2.button("↩️ Send back / reject"):
            log_request(res, status="rejected_by_analyst")
            st.warning("Logged as rejected. Nothing was sent.")
        if fin["route"] == "ESCALATE":
            st.error("This request is in the analyst review queue. The agent cannot send it.")

        st.divider()
        _cite_lines = "\n".join(cites) if cites else "No citations"
        _download = (
            f"RESEARCH DESK — RESPONSE RECORD\n"
            f"Generated: {datetime.now():%Y-%m-%d %H:%M}\n"
            f"Requester: {res.get('requester', '—')}\n"
            f"Model: {model}\n\n"
            f"QUESTION\n{'—'*40}\n{res.get('request', '')}\n\n"
            f"ROUTE\n{'—'*40}\n{fin['route']} — {ROUTE_EXPLAIN.get(fin['route'], '')}\n\n"
            f"ANSWER\n{'—'*40}\n{edited}\n\n"
            f"EVIDENCE\n{'—'*40}\n{_cite_lines}\n\n"
            f"PROCESSING\n{'—'*40}\n"
            f"{res['seconds']}s · {res['usage']['input_tokens']:,} tokens in / "
            f"{res['usage']['output_tokens']:,} tokens out · "
            f"rule-check rejections: {res['rejections']}\n"
        )
        st.download_button(
            "⬇️ Download this response",
            data=_download,
            file_name=f"research-desk-{datetime.now():%Y%m%d-%H%M%S}.txt",
            mime="text/plain",
        )

# ── NEEDS REVIEW ─────────────────────────────────────────────────────────────
with tab_queue:
    st.markdown("<br>", unsafe_allow_html=True)
    st.subheader("Needs Review")
    st.markdown("""
<div style="background:#EEF0F1;border-left:4px solid #c0392b;padding:12px 16px;
     border-radius:2px;margin-bottom:20px;font-size:0.9rem;color:#555B61;">
  <strong style="color:#1F2A44;">These requests were flagged by the agent and could not be answered automatically.</strong><br>
  This happens when a request triggers a rule — for example, targeting financially vulnerable people,
  or a proposed study over $25,000. Each one needs a human call before anything is sent.
  The agent has already filed a ticket; this is your queue to action it.
</div>
""", unsafe_allow_html=True)
    q = OUT_DIR / "review_queue.jsonl"
    if q.exists():
        tickets = [json.loads(l) for l in q.read_text(encoding="utf-8").splitlines() if l.strip()]
        if tickets:
            for t in reversed(tickets):
                _cat = str(t.get("category", "")).replace("_", " ").title()
                _reason = str(t.get("reason", ""))
                _request = str(t.get("request", ""))
                _requester = str(t.get("requester", ""))
                _created = str(t.get("created", ""))[:16].replace("T", " ")
                _tid = str(t.get("ticket_id", ""))
                st.markdown(f"""
<div style="border:1px solid #d8dadb;border-left:4px solid #c0392b;border-radius:2px;
     padding:16px 20px;margin-bottom:14px;background:#fff;">
  <div style="display:flex;justify-content:space-between;align-items:baseline;margin-bottom:8px;">
    <span style="font-size:0.72rem;font-weight:600;letter-spacing:0.08em;text-transform:uppercase;
          color:#c0392b;">✋ &nbsp;{_cat}</span>
    <span style="font-size:0.72rem;color:#7A8087;">{_created} &nbsp;·&nbsp; {_tid}</span>
  </div>
  <div style="font-size:0.95rem;color:#1F2A44;font-weight:600;margin-bottom:6px;">"{_request}"</div>
  <div style="font-size:0.85rem;color:#555B61;margin-bottom:8px;">{_reason}</div>
  <div style="font-size:0.78rem;color:#7A8087;">From: {_requester}</div>
</div>""", unsafe_allow_html=True)
        else:
            st.caption("Queue is clear.")
    else:
        st.caption("Queue is clear — no flagged requests yet.")

# ── LIBRARY ───────────────────────────────────────────────────────────────────
with tab_lib:
    st.markdown("<br>", unsafe_allow_html=True)
    st.subheader("Research library")
    st.caption("11 source cards. Findings are summarised in our own words. Each card carries a URL, method note and limitations.")
    st.markdown("""
<style>
.lib-badge-real { display:inline-block; background:#1F2A44; color:#fff;
    font-size:0.65rem; font-weight:700; letter-spacing:0.08em; text-transform:uppercase;
    padding:2px 7px; border-radius:2px; margin-right:8px; vertical-align:middle; }
.lib-badge-synthetic { display:inline-block; background:#9C9140; color:#fff;
    font-size:0.65rem; font-weight:700; letter-spacing:0.08em; text-transform:uppercase;
    padding:2px 7px; border-radius:2px; margin-right:8px; vertical-align:middle; }
</style>""", unsafe_allow_html=True)

    real_cards = {k: v for k, v in LIBRARY.items() if v.get("type", "public") == "public"}
    synth_cards = {k: v for k, v in LIBRARY.items() if v.get("type", "public") != "public"}

    if real_cards:
        st.markdown("<span class='lib-badge-real'>📰 Public reports</span> &nbsp; Third-party published research — cited directly.",
                    unsafe_allow_html=True)
        st.markdown("")
        for cid, c in real_cards.items():
            with st.expander(f"{c['title']} — {c['publisher']} ({c['date']})"):
                st.markdown(c["text"].split("---", 2)[2])

    st.markdown("---")
    st.markdown("<span class='lib-badge-synthetic'>🔬 Synthetic dataset</span> &nbsp; Simulated data — not real market research.",
                unsafe_allow_html=True)
    st.markdown("")
    st.markdown("""
**Pulse tracker** — 8,445-row synthetic Canadian consumer tracking survey, 7 quarterly waves (2025 Q1 – 2026 Q3).
Patterns planted intentionally: a 2025 Q2 confidence dip, rising AI use among 18–34s, a one-quarter trust drop
for Cedar Bank in 2026 Q2, and a small Territories sample. Generated by a reproducible script. **Not real data.**

**Rate card** — synthetic indicative cost figures used to price proposed research studies.
""")
    if synth_cards:
        for cid, c in synth_cards.items():
            with st.expander(f"{c['title']} — {c['publisher']} ({c['date']})"):
                st.markdown(c["text"].split("---", 2)[2])
