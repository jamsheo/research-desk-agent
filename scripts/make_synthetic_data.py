"""Generate the SYNTHETIC 'Canadian Consumer Finance Pulse' tracker — MDS edition.

Schema now covers:
  - Kantar MDS brand equity: Meaningful (meets needs, emotional), Different (unique, innovative),
    Salient (top of mind, consideration)
  - Imagery drivers sourced from published research: relational trust, structural trust,
    fees/value, digital experience, financial health support, community, accessibility
  - Financial wellness: money stress, financial confidence, emergency fund
  - Relationship: client vs non-client, primary bank, NPS, switch intent

Every record is invented. No real respondents. Brands are fictional.
Planted signals give the agent real patterns, noise, and small-base traps.

Run:  python scripts/make_synthetic_data.py
"""
from pathlib import Path
import numpy as np
import pandas as pd

rng = np.random.default_rng(865)
OUT = Path(__file__).resolve().parents[1] / "data" / "pulse_survey.csv"

WAVES = ["2025Q1", "2025Q2", "2025Q3", "2025Q4", "2026Q1", "2026Q2", "2026Q3", "2026Q4"]
N_PER_WAVE = 1200

REGIONS = (["BC", "Prairies", "Ontario", "Quebec", "Atlantic", "Territories"],
           [0.135, 0.18, 0.385, 0.225, 0.07, 0.005])
AGES    = (["18-24", "25-34", "35-44", "45-54", "55-64", "65+"],
           [0.10, 0.17, 0.17, 0.16, 0.17, 0.23])
GENDERS = (["Woman", "Man", "Another gender"], [0.505, 0.485, 0.01])
INCOMES = (["<$40K", "$40-80K", "$80-120K", "$120K+", "Prefer not to say"],
           [0.20, 0.30, 0.22, 0.20, 0.08])
HOUSING = (["Own with mortgage", "Own outright", "Rent", "Other"],
           [0.33, 0.27, 0.34, 0.06])
BANKS   = ["Rideau Bank", "Dominion Financial", "Confederation Trust",
           "Lakeshore Credit Union", "Bright (digital bank)", "Other"]

# ── Wave-level macro context ───────────────────────────────────────────────────
# Sentiment dip in 2025Q2 (trade shock), gradual recovery.
WAVE_MOOD = dict(zip(WAVES, [0.0, -0.35, -0.25, -0.15, -0.05, 0.0, 0.10, 0.15]))

# ── Bank brand profiles — shape MDS + driver latent scores ────────────────────
# Keys: meaningful, different, structural_trust, relational_trust,
#       digital, value, community, accessibility
# Values are additive shifts on a standard-normal latent before scaling to 1-5.
BANK_PROFILES = {
    "Rideau Bank": {          # large incumbent (RBC-like); outage hits 2026Q2
        "meaningful": 0.10, "different": -0.30, "structural_trust": 0.15,
        "relational_trust": -0.10, "digital": -0.15, "value": -0.05,
        "community": -0.10, "accessibility": 0.20,
    },
    "Dominion Financial": {   # large incumbent (TD-like), strong personal service
        "meaningful": 0.15, "different": 0.05, "structural_trust": 0.10,
        "relational_trust": 0.55, "digital": -0.30, "value": 0.10,
        "community": 0.45, "accessibility": 0.35,
    },
    "Confederation Trust": {  # conservative institutional trust leader (CIBC/Scotia-like)
        "meaningful": 0.20, "different": -0.40, "structural_trust": 0.65,
        "relational_trust": -0.20, "digital": 0.00, "value": -0.30,
        "community": -0.15, "accessibility": 0.15,
    },
    "Lakeshore Credit Union": {  # member-owned, community champion (Meridian-like)
        "meaningful": 0.25, "different": 0.35, "structural_trust": 0.40,
        "relational_trust": 0.70, "digital": -0.50, "value": 0.40,
        "community": 0.80, "accessibility": 0.20,
    },
    "Bright (digital bank)": {   # fintech challenger: digital-first, no branches (Wealthsimple-like)
        "meaningful": -0.05, "different": 0.80, "structural_trust": -0.45,
        "relational_trust": -0.55, "digital": 0.95, "value": 0.50,
        "community": -0.40, "accessibility": -0.70,
    },
    "Other": {
        "meaningful": 0.00, "different": 0.00, "structural_trust": 0.00,
        "relational_trust": 0.00, "digital": 0.00, "value": 0.00,
        "community": 0.00, "accessibility": 0.00,
    },
}


def pick(spec, n):
    return rng.choice(spec[0], size=n, p=spec[1])


def logistic(x):
    return 1 / (1 + np.exp(-x))


def scale5(latent, center=3.1, spread=0.75):
    """Map a latent normal to 1-5 Likert, clipped."""
    return np.clip(np.round(center + spread * latent), 1, 5).astype(int)


rows = []
rid = 100000

for wi, wave in enumerate(WAVES):
    n = N_PER_WAVE + int(rng.integers(-40, 41))
    df = pd.DataFrame({
        "wave": wave,
        "region": pick(REGIONS, n),
        "age_group": pick(AGES, n),
        "gender": pick(GENDERS, n),
        "income_band": pick(INCOMES, n),
        "housing": pick(HOUSING, n),
    })
    df["newcomer_10yrs"] = (rng.random(n) < 0.12).astype(int)

    # Demographic shortcuts
    young  = df.age_group.isin(["18-24", "25-34"]).to_numpy()
    senior = (df.age_group == "65+").to_numpy()
    inc_score = df.income_band.map({"<$40K": -0.8, "$40-80K": -0.2, "$80-120K": 0.3,
                                    "$120K+": 0.8, "Prefer not to say": 0.0}).to_numpy()
    renter = (df.housing == "Rent").to_numpy()
    mood   = WAVE_MOOD[wave]

    # ── respondent_type: ~15 % non-clients ──────────────────────────────────
    is_nonclient = rng.random(n) < (0.10 + 0.08 * young - 0.05 * senior)
    df["respondent_type"] = np.where(is_nonclient, "non-client", "client")

    # ── Primary bank (Polar skews young, grows over time) ───────────────────
    polar_w = 0.04 + 0.10 * young + 0.012 * wi
    base = np.array([0.27, 0.22, 0.18, 0.12, 0.0, 0.11])
    banks = []
    for pw in polar_w:
        p = base.copy(); p[4] = pw; p /= p.sum()
        banks.append(rng.choice(BANKS, p=p))
    df["primary_bank"] = banks

    # Rideau Bank outage 2026Q2 -> structural trust hit
    cedar_shock = np.where(df.primary_bank == "Rideau Bank",
                           (-1.1 if wave == "2026Q2" else 0.0), 0.0)
    is_polar = (df.primary_bank == "Bright (digital bank)").to_numpy()

    # ── Bank-level profile offsets ───────────────────────────────────────────
    bp = {dim: np.array([BANK_PROFILES[b][dim] for b in df["primary_bank"]])
          for dim in ["meaningful", "different", "structural_trust",
                      "relational_trust", "digital", "value", "community", "accessibility"]}

    # Non-client penalty: they're evaluating a bank they don't use — scores lower
    nc_pen = np.where(is_nonclient, -0.55, 0.0)

    # ── MDS: Meaningful ─────────────────────────────────────────────────────
    # meets_needs: income+ age neutral; non-clients lower
    lat_meets = bp["meaningful"] + 0.3 * inc_score - 0.1 * renter + mood * 0.3 + nc_pen
    df["mds_meets_needs"] = scale5(lat_meets + rng.normal(0, 0.9, n))

    # emotional_connection: younger lower (less established), CU + Summit higher
    lat_emo = bp["relational_trust"] * 0.5 + bp["meaningful"] * 0.4 - 0.2 * young + nc_pen
    df["mds_emotional_connection"] = scale5(lat_emo + rng.normal(0, 0.9, n), center=2.9)

    # ── MDS: Different ──────────────────────────────────────────────────────
    # unique: Polar and CU score highest
    lat_unique = bp["different"] + 0.1 * young + mood * 0.1 + nc_pen * 0.6
    df["mds_unique"] = scale5(lat_unique + rng.normal(0, 0.9, n), center=2.7)

    # innovative: Polar >> all; young more generous
    lat_innov = bp["different"] * 1.1 + bp["digital"] * 0.4 + 0.25 * young - 0.2 * senior + nc_pen * 0.5
    df["mds_innovative"] = scale5(lat_innov + rng.normal(0, 0.9, n), center=2.8)

    # ── MDS: Salient ────────────────────────────────────────────────────────
    # top_of_mind: clients almost always say yes; non-clients ~ 20 %
    p_tom = logistic(1.5 - 2.5 * is_nonclient.astype(float) + 0.3 * is_polar)
    df["mds_top_of_mind"] = (rng.random(n) < p_tom).astype(int)

    # consideration: for non-clients, would they switch to this bank?
    p_cons = logistic(-0.5 + bp["different"] * 0.4 + bp["value"] * 0.3
                      + 0.5 * young - 1.0 * (~is_nonclient).astype(float))
    df["mds_consideration"] = (rng.random(n) < p_cons).astype(int)

    # ── Imagery Drivers — Relational trust ──────────────────────────────────
    lat_rel = bp["relational_trust"] + 0.2 * inc_score + mood * 0.2 + nc_pen
    df["drv_cares_wellbeing"]  = scale5(lat_rel * 0.9 + rng.normal(0, 0.85, n), center=2.9)
    df["drv_understands_me"]   = scale5(lat_rel * 1.0 - 0.1 * young + rng.normal(0, 0.85, n), center=2.8)
    df["drv_proactive_advice"] = scale5(lat_rel * 0.8 - 0.15 * senior + rng.normal(0, 0.85, n), center=2.7)

    # ── Imagery Drivers — Structural trust ──────────────────────────────────
    lat_str = bp["structural_trust"] + cedar_shock + 0.3 * inc_score + nc_pen * 0.7
    df["drv_keeps_data_safe"]  = scale5(lat_str * 0.7 + rng.normal(0, 0.85, n), center=3.3)
    df["drv_financially_sound"]= scale5(lat_str * 1.0 + rng.normal(0, 0.85, n), center=3.2)
    df["drv_transparent"]      = scale5(lat_str * 0.6 + bp["value"] * 0.3 + rng.normal(0, 0.85, n), center=2.9)

    # ── Imagery Drivers — Fees & value ──────────────────────────────────────
    lat_val = bp["value"] - 0.2 * inc_score + mood * 0.2 + nc_pen * 0.5
    df["drv_fair_fees"]  = scale5(lat_val * 0.9 + rng.normal(0, 0.85, n), center=2.8)
    df["drv_good_value"] = scale5(lat_val * 1.0 + lat_meets * 0.2 + rng.normal(0, 0.85, n), center=3.0)

    # ── Imagery Drivers — Digital experience ────────────────────────────────
    lat_dig = bp["digital"] + 0.5 * young - 0.6 * senior + 0.05 * wi + nc_pen * 0.4
    df["drv_app_easy"]         = scale5(lat_dig * 0.9 + rng.normal(0, 0.85, n), center=3.1)
    df["drv_digital_complete"] = scale5(lat_dig * 1.0 + rng.normal(0, 0.85, n), center=3.0)
    df["drv_digital_helpful"]  = scale5(lat_dig * 0.8 + lat_rel * 0.2 + rng.normal(0, 0.85, n), center=2.9)

    # ── Imagery Drivers — Financial health & advice ──────────────────────────
    lat_hlth = lat_rel * 0.6 + bp["meaningful"] * 0.4 + nc_pen
    df["drv_helps_finances"]   = scale5(lat_hlth + rng.normal(0, 0.85, n), center=2.8)
    df["drv_advice_quality"]   = scale5(lat_hlth * 0.9 + rng.normal(0, 0.85, n), center=2.7)

    # ── Imagery Drivers — Community & accessibility ──────────────────────────
    df["drv_community"]   = scale5(bp["community"] + 0.1 * renter + nc_pen * 0.5
                                   + rng.normal(0, 0.9, n), center=2.8)
    df["drv_easy_to_reach"] = scale5(bp["accessibility"] - 0.3 * young + 0.3 * senior
                                     + nc_pen * 0.3 + rng.normal(0, 0.85, n), center=3.1)

    # ── Overall trust & NPS ─────────────────────────────────────────────────
    trust_lat = (5.5 + 1.2 * (lat_str + lat_rel) / 2 + 0.5 * lat_meets
                 + 0.3 * inc_score + mood - 1.5 * is_nonclient.astype(float))
    df["trust_primary_bank"] = np.clip(np.round(trust_lat + rng.normal(0, 1.5, n)), 0, 10).astype(int)
    df["recommend_0_10"]     = np.clip(np.round(trust_lat + rng.normal(0, 1.6, n) - 0.3), 0, 10).astype(int)

    # ── Switch intent ───────────────────────────────────────────────────────
    df["switch_intent_12m"] = (rng.random(n) < logistic(
        -2.0 + 0.9 * young - 0.25 * (trust_lat - 6.0)
        - 0.6 * senior + 1.2 * is_nonclient.astype(float)
    )).astype(int)

    # ── Mobile app as main channel ──────────────────────────────────────────
    df["mobile_app_main_channel"] = (rng.random(n) < logistic(
        0.2 + 1.2 * young - 1.4 * senior + 1.0 * is_polar + 0.05 * wi
    )).astype(int)

    # ── Financial wellness (retained) ───────────────────────────────────────
    latent_fw = 0.9 * inc_score + 0.3 * senior - 0.35 * renter - 0.2 * young + mood
    df["fin_confidence"]   = np.clip(np.round(3 + latent_fw + rng.normal(0, 1, n)), 1, 5).astype(int)
    df["money_top_stress"] = (rng.random(n) < logistic(
        -0.35 - 0.8 * inc_score + 0.5 * renter + 0.4 * young - 0.6 * senior - mood
    )).astype(int)
    df["emergency_fund_3mo"] = (rng.random(n) < logistic(
        -0.2 + 1.1 * inc_score + 0.6 * senior - 0.5 * renter + mood * 0.5
    )).astype(int)

    # ── Weight ──────────────────────────────────────────────────────────────
    df["weight"] = np.round(rng.lognormal(0, 0.25, n), 3)
    df.insert(0, "resp_id", [f"R{rid + i}" for i in range(n)])
    rid += n
    rows.append(df)

out = pd.concat(rows, ignore_index=True)
OUT.parent.mkdir(exist_ok=True)
out.to_csv(OUT, index=False)
print(f"Wrote {len(out):,} synthetic records → {OUT}")
print(f"Columns ({len(out.columns)}): {', '.join(out.columns)}")
