"""Write the research library cards (public sources, summarised in our own words).

Each card records publisher, date, method, URL, key findings and limitations.
Figures were checked against the linked public pages in November 2026.
Run: python scripts/build_library.py
"""
from pathlib import Path

LIB = Path(__file__).resolve().parents[1] / "knowledge" / "library"

CARDS = [
 dict(id="boc-csce-2026q3", title="Canadian Survey of Consumer Expectations — Q3 2026",
  publisher="Bank of Canada", date="2026-10-19",
  url="https://www.bankofcanada.ca/2026/10/canadian-survey-of-consumer-expectations-third-quarter-of-2026/",
  method="Quarterly online panel of Canadian consumers, fielded Aug 5–27, 2026, with follow-up phone interviews Aug 24–Sep 4. Data also published by age, region, income and education.",
  topics="consumer confidence, financial health, inflation expectations, spending intentions, labour market, AI at work, tariffs",
  findings=[
   "The overall CSCE indicator edged up in Q3 2026, mostly because consumers rated their financial health better.",
   "Spending intentions slipped again and stayed below the survey's long-run average; high prices remain the main barrier to spending.",
   "Long-term (5-year) inflation expectations rose to roughly match elevated short-term expectations; respondents surveyed after Canada–US trade talks broke down reported higher expectations.",
   "Views of the labour market improved modestly but remain below the survey average.",
   "This wave added questions on which AI tools workers use and how much time they save.",
  ],
  limits="Most fieldwork took place before the late-August trade breakdown. Topline report; detailed tables needed for sub-group cuts."),
 dict(id="boc-csce-2025q3", title="Canadian Survey of Consumer Expectations — Q3 2025",
  publisher="Bank of Canada", date="2025-10-20",
  url="https://www.bankofcanada.ca/?p=248814",
  method="Quarterly online panel of Canadian consumers.",
  topics="tariffs, buy Canadian, financial health, spending plans, consumer confidence",
  findings=[
   "Tariffs and trade tensions were still weighing on spending plans and perceived financial health.",
   "The CSCE indicator rose modestly from its recent low; Canadians became less pessimistic about their finances.",
   "Many respondents wanted to prioritise Canadian goods and Canadian vacations, but about three-quarters would not pay more than an extra 10% for a made-in-Canada product.",
   "A large share named tariffs as the biggest factor affecting the Bank of Canada's ability to control inflation.",
  ],
  limits="One year older than the Q3 2026 wave; useful as a comparison point."),
 dict(id="boc-mop-2025", title="2025 Methods-of-Payment Survey Report: Cash in an Increasingly Digital and Mobile Economy",
  publisher="Bank of Canada (Staff Analytical Paper 2026-36; Felt, Pacouloute, Welte)", date="2026-08",
  url="https://www.bankofcanada.ca/2026/08/staff-analytical-paper-2026-36/",
  method="Annual Methods-of-Payment survey of Canadian adults on cash management and payment behaviour.",
  topics="cash, payments, contactless, mobile payments, digital wallets",
  findings=[
   "More than three in four adults said they keep cash on hand in 2025.",
   "Attitudes to cash are positive and stable; most Canadians do not plan to stop using it.",
   "Contactless card payments dominate in-person payments, and use of mobile devices to pay is growing — signs that cash use patterns may be shifting.",
  ],
  limits="Card summary is based on the report landing page; detailed shares and age splits are in the full PDF."),
 dict(id="paycan-cpmt-2025", title="Canadian Payment Methods and Trends Report 2025 (12th edition)",
  publisher="Payments Canada", date="2025-10-02",
  url="https://www.payments.ca/insights/research/canada-reaches-122-trillion-payment-transactions-2024-credit-cards-accounting-1-3",
  method="Analysis of 22.5 billion retail payment transactions made in Canada in 2024, plus consumer research.",
  topics="payments, credit cards, digital payments, real-time payments, e-commerce",
  findings=[
   "Canadians made 22.5 billion retail payments worth $12.2 trillion in 2024 (both up about 3% year over year).",
   "Digital payments were 86% of payment volume and 77% of value; credit cards accounted for about one in three transactions.",
   "E-commerce was about 6% of total retail sales in 2024.",
   "Nearly half (49%) of people find real-time payments appealing and 36% say they would likely switch to them, citing speed and convenience.",
  ],
  limits="Transaction data describe 2024; consumer attitude questions are separate from the transaction totals."),
 dict(id="fpcanada-fsi-2026", title="FP Canada Financial Stress Index 2026",
  publisher="FP Canada (fieldwork by Leger)", date="2026-03-10",
  url="https://fpcanada.ca/2025-financial-stress-index",
  method="Online survey of 2,010 Canadians via Leger's panel, Jan 6–13, 2026. Ninth annual edition.",
  topics="financial stress, money worries, financial planning, advice, housing costs, inflation, life stage",
  findings=[
   "Money is the leading source of stress for 43% of Canadians, ahead of health (21%), relationships (17%) and work (15%).",
   "People who get professional help with their finances are more hopeful about their financial future than those who don't (60% vs 48%), the widest gap in three years.",
   "Those working with a planner are less likely to report losing sleep over money (41% vs 55%).",
   "Concern about rising housing prices rose from 20% (2023) to 25% (2026), while inflation concern eased from 63% to 55%.",
   "More Canadians report taking action to manage financial stress than a year earlier (up from 82%).",
  ],
  limits="Sponsor has an interest in the value of financial planning; online panel."),
 dict(id="mnp-cdi-2026q2", title="MNP Consumer Debt Index — June 2026 (Wave 37) and October 2026 update",
  publisher="MNP LTD (fieldwork by Ipsos)", date="2026-07-13",
  url="https://mnpdebt.ca/CDI",
  method="Quarterly Ipsos online survey of 2,000 Canadians 18+ (June wave: June 11–16, 2026; credibility interval ±2.7 pts).",
  topics="debt, insolvency risk, month-end cash, financial confidence, side hustles, job insecurity, Gen Z",
  findings=[
   "The index rose 4 points to 91 in June 2026, a modest improvement amid continued cost pressure.",
   "Net personal debt ratings rose to 22 (+4) after March 2026 posted the lowest March reading in the index's history; 40% describe their debt situation as excellent.",
   "Almost half report being close to financial insolvency, pointing to a widening financial divide.",
   "In October 2026 the index rose another 4 points to 95, still below historical levels; 55% of working Canadians worry about job mobility, and nearly half (47%) have tried to earn extra income through side work.",
  ],
  limits="Sponsor is an insolvency firm; index is a composite of attitudinal questions."),
 dict(id="jdp-retail-2026", title="J.D. Power 2026 Canada Retail Banking Satisfaction Study",
  publisher="J.D. Power", date="2026-10-15",
  url="https://www.wealthprofessional.ca/news/industry-news/fintech-threat-grows-as-younger-canadians-weigh-leaving-big-banks/393785",
  method="14,038 retail banking customers in two waves (Jan–Feb and Jul–Aug 2026). Satisfaction on a 1,000-point scale across seven factors including trust, people, offerings, digital and saving time/money.",
  topics="bank satisfaction, switching, Gen Z, millennials, fintech, AI in banking, trust, fees",
  findings=[
   "Overall Big 5 satisfaction rose 3 points. RBC scored highest among the Big 5 (619); midsize banks scored higher, led by Tangerine (676) and ATB Financial (650).",
   "17% of Gen Z and Gen Y customers say they will probably or definitely switch primary bank within 12 months — a five-year high. Most leading reasons relate to fees, rates and competitor promotions.",
   "Fintechs hold only about 5% of the retail market but capture a disproportionate share of switchers (J.D. Power commentary).",
   "Where customers want AI: fraud prevention and data security (31%), avoiding service charges (24%), optimising rewards (20%), personal financial advice (12%).",
   "Only 12% fully understand how their bank uses AI, and 17% are completely comfortable with it.",
  ],
  limits="Customers of 10 large and midsize banks only; secondary write-up of a syndicated study."),
 dict(id="jdp-advice-2026", title="J.D. Power 2026 Canada Financial Health Support and Advice Satisfaction Study",
  publisher="J.D. Power", date="2026-06-25",
  url="https://www.bnnbloomberg.ca/press-releases/2026/06/25/financially-stressed-canadians-expect-banks-to-provide-guidance-but-turn-to-ai-for-advice-jd-power-finds/",
  method="Banking support n=5,833 and credit card support n=5,593 customers; advice segment n=2,845 who received advice in past 12 months. Fieldwork Jan–Mar 2026.",
  topics="AI for financial advice, financial vulnerability, advice from banks, financial health support",
  findings=[
   "64% of Canadians used AI tools in the past year, and 41% used AI to look for information about their personal finances.",
   "Of those who got financial advice from AI, 73% acted on it.",
   "52% of Canadians are classed as financially vulnerable or stressed.",
   "Top topics people want from their bank: investing (32%), cutting fees (29%), retirement (27%), tips to improve their situation (24%).",
   "61% face barriers to using bank support; the biggest is not knowing it exists.",
  ],
  limits="Press release; no age breakdown for AI use published."),
 dict(id="fcac-cfcs-2024-advice", title="FCAC Spotlight: Canadians' use of financial advice (2024 Canadian Financial Capability Survey)",
  publisher="Financial Consumer Agency of Canada", date="2025-11-17",
  url="https://www.canada.ca/en/financial-consumer-agency/news/2025/11/survey-findings-offer-glimpse-into-how-canadians-seek-financial-advice.html",
  method="Nationally representative survey of 7,963 adults, Feb 14–Mar 22, 2024 (online plus phone for hard-to-reach groups); weighted by region, gender, income, education and age.",
  topics="financial advice, financial literacy, young adults, social media, financial capability",
  findings=[
   "35% of Canadians sought financial advice in the past 12 months; 76% of them used free sources.",
   "Friends and family were the most common source, followed by banks, investment firms, insurers and professional advisors.",
   "Adults 18–34 were more likely than older adults to seek advice and leaned on informal sources: 57% turned to family or friends, 18% used social media (about twice the older group), and only 20% consulted a professional advisor.",
   "Lower-income Canadians, those with high school or less, and people affected by disability were least likely to seek advice.",
  ],
  limits="Fieldwork early 2024; AI-based advice flagged as an emerging risk but not measured."),
 dict(id="fri-resilience-2026", title="Financial Resilience Institute — Financial Health and Resilience Index (Feb 2026)",
  publisher="Financial Resilience Institute with FP Canada", date="2026-06-29",
  url="https://www.newswire.ca/news-releases/new-research-confirms-financial-planning-strengthens-household-financial-resilience-891915353.html",
  method="National Financial Well-Being Study, representative sample of 5,429 adult Canadians, February 2026 (16th index release).",
  topics="financial vulnerability, financial resilience, financial planning, income",
  findings=[
   "74% of Canadians were experiencing some level of financial vulnerability in February 2026.",
   "Financial vulnerability shows up across all household income levels, not only lower-income households.",
   "Households working with a financial planner showed better resilience outcomes (the report's central finding).",
  ],
  limits="Definition of 'vulnerability' is the Institute's own composite; co-published with a planning body."),
 dict(id="jdp-digital-2026", title="J.D. Power 2026 Canada Digital Banking and Credit Card App Satisfaction Studies",
  publisher="J.D. Power", date="2026-06-04",
  url="https://www.businesswire.com/news/home/20260604233033/en/",
  method="10,167 retail bank and credit card customers, Jan–Mar 2026; 1,000-point scale.",
  topics="mobile banking app, online banking, digital experience, AI in apps",
  findings=[
   "Satisfaction with banking apps averages 678, banking websites 668 and credit card apps 674.",
   "Core digital experience is strong, though the study notes friction around AI features.",
  ],
  limits="Press release summary only."),
]

TEMPLATE = """---
id: {id}
title: {title}
publisher: {publisher}
date: {date}
url: {url}
type: public
topics: {topics}
---
# {title}

**Publisher:** {publisher} · **Published:** {date}
**Source:** {url}
**Method:** {method}

## Key findings (summarised)
{bullets}

## Limitations
{limits}
"""

LIB.mkdir(parents=True, exist_ok=True)
for c in CARDS:
    c = dict(c, bullets="\n".join(f"- {f}" for f in c["findings"]))
    (LIB / f"{c['id']}.md").write_text(TEMPLATE.format(**c), encoding="utf-8")
print(f"Wrote {len(CARDS)} cards to {LIB}")
