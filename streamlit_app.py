import json
from collections import defaultdict
from datetime import date, datetime

import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from build_info import app_revision
from model import MAX_MONEY, MODEL_YEARS, build_df, optimal_ladder
from pdf_report import ReportError, build_client_pdf

# --- BRANDING & STYLES ---
PRIMARY_RED = "#CC0700"
ACCENT_BLUE = "#1E88E5"
ACCENT_GREEN = "#2E7D32"
LEGACY_GRAY = "#374151"
MODEL_VERSION = "remaining-needs-v3"

st.set_page_config(page_title="Life Policy Pilot | Gap Analysis Pro", layout="wide")

# Custom CSS
st.markdown(
    f"""
    <style>
    /* Keep native sidebar and metric surfaces paired with Streamlit's theme text. */
    .stMetric {{ padding: 15px; border-radius: 10px; border: 1px solid #e2e8f0; border-top: 5px solid {PRIMARY_RED}; }}
    /* Follow Streamlit's color-scheme, not the operating system preference. */
    [data-testid="stSidebar"] [role="tab"][aria-selected="true"] p,
    [data-testid="stSidebar"] [data-testid="stSliderThumbValue"] p {{
        color: light-dark(currentColor, #ff8585);
    }}
    /* Restore contrast for secondary text without changing the dark palette. */
    [data-testid="stSliderTickBar"] p,
    [data-testid="stMetricDelta"] p {{
        color: light-dark(#3e5265, currentColor);
    }}
    /* Plotly sets SVG fills inline. Only override its muted light-theme gray
       and the blue annotation text, never traces, legend swatches or markers. */
    [data-testid="stPlotlyChart"] text[style*="fill: rgb(128, 132, 149)"] {{
        fill: light-dark(#3e5265, #808495) !important;
    }}
    [data-testid="stPlotlyChart"] text.annotation-text[style*="fill: rgb(30, 136, 229)"] {{
        fill: light-dark(#145a88, {ACCENT_BLUE}) !important;
    }}
    /* App header: flags at the corners, title + CTA beside each other */
    .app-header {{ display:grid; grid-template-columns:auto minmax(0,1fr) auto auto; align-items:center; gap:16px; margin:0.2rem 0 0.4rem 0; }}
    .app-header h1 {{ margin:0; font-size:clamp(1.3rem, 3.6vw, 2.25rem); font-weight:700; line-height:1.4; letter-spacing:-0.02em; color:inherit; font-family:inherit; }}
    .app-header .flag {{ height:42px; width:auto; border-radius:3px; box-shadow:0 1px 3px rgba(0,0,0,0.2); }}
    .app-header .spacer {{ display:none; }}
    .app-header a.app-cta {{ background:{PRIMARY_RED}; color:#ffffff !important; text-decoration:none !important; font-size:0.95rem; font-weight:600; padding:0.5rem 1.1rem; border-radius:0.5rem; white-space:nowrap; box-shadow:0 1px 2px rgba(0,0,0,0.15); }}
    /* Phones: flags stay at the corners, title and CTA stack centered below */
    @media (max-width: 700px) {{
        .app-header {{ display:grid; grid-template-columns:1fr 1fr; gap:10px; }}
        .app-header .flag {{ height:34px; }}
        .app-header .flag:first-child {{ grid-column:1; grid-row:1; justify-self:start; }}
        .app-header .flag:last-child {{ grid-column:2; grid-row:1; justify-self:end; }}
        .app-header .spacer {{ display:none; }}
        .app-header > .title-wrap {{ grid-column:1 / -1; grid-row:2; width:100%; text-align:center; }}
        .app-header > .title-wrap h1 {{ font-size:1.55rem; overflow-wrap:anywhere; }}
        .app-header .app-cta {{ grid-column:1 / -1; grid-row:3; justify-self:center; font-size:1rem; padding:0.65rem 1.4rem; }}
    }}
    </style>
    """,
    unsafe_allow_html=True,
)

# --- SIDEBAR: GUIDED INPUTS ---
# Preset scenarios let new users see a sensible starting point in one click.
PRESETS = {
    "Custom (default)": {},
    "Young family with mortgage": {
        "mortgage": 350000,
        "mtg_rate": 6.25,
        "mtg_years": 30,
        "other_debt": 15000,
        "debt_years": 4,
        "income_req": 90000,
        "income_years": 20,
        "childcare_annual": 18000,
        "childcare_years": 6,
        "college_total": 120000,
        "college_start": 14,
        "college_years": 4,
        "final_expenses": 25000,
        "liquid_assets": 40000,
        "existing_life": 100000,
        "existing_life_type": "Term (expires)",
        "existing_life_years": 20,
        "act1": True,
        "amt1": 300000,
        "type1": "Term",
        "prem1": 420,
        "term1": 20,
        "act2": True,
        "amt2": 200000,
        "type2": "Term",
        "prem2": 180,
        "term2": 30,
        "act3": False,
        "amt3": 0,
        "type3": "Term",
        "prem3": 0,
        "term3": 20,
    },
    "Empty nester": {
        "mortgage": 80000,
        "mtg_rate": 4.5,
        "mtg_years": 10,
        "other_debt": 5000,
        "debt_years": 2,
        "income_req": 40000,
        "income_years": 5,
        "childcare_annual": 0,
        "childcare_years": 0,
        "college_total": 0,
        "college_start": 0,
        "college_years": 0,
        "final_expenses": 25000,
        "liquid_assets": 200000,
        "existing_life": 75000,
        "existing_life_type": "Permanent (modeled through year 40)",
        "existing_life_years": 41,
        "act1": True,
        "amt1": 150000,
        "type1": "Term",
        "prem1": 220,
        "term1": 10,
        "act2": False,
        "amt2": 0,
        "type2": "Term",
        "prem2": 0,
        "term2": 20,
        "act3": False,
        "amt3": 0,
        "type3": "Term",
        "prem3": 0,
        "term3": 20,
    },
    "Sole breadwinner": {
        "mortgage": 300000,
        "mtg_rate": 5.75,
        "mtg_years": 25,
        "other_debt": 20000,
        "debt_years": 5,
        "income_req": 120000,
        "income_years": 25,
        "childcare_annual": 20000,
        "childcare_years": 8,
        "college_total": 150000,
        "college_start": 12,
        "college_years": 4,
        "final_expenses": 20000,
        "liquid_assets": 25000,
        "existing_life": 50000,
        "existing_life_type": "Term (expires)",
        "existing_life_years": 10,
        "act1": True,
        "amt1": 500000,
        "type1": "Term",
        "prem1": 550,
        "term1": 25,
        "act2": True,
        "amt2": 250000,
        "type2": "Term",
        "prem2": 220,
        "term2": 30,
        "act3": False,
        "amt3": 0,
        "type3": "Term",
        "prem3": 0,
        "term3": 20,
    },
}

DEFAULTS = {
    "preset": "Custom (default)",
    "income_req": 75000,
    "income_years": 15,
    "childcare_annual": 15000,
    "childcare_years": 5,
    "college_total": 100000,
    "college_start": 13,
    "college_years": 4,
    "final_expenses": 20000,
    "mortgage": 400000,
    "mtg_years": 20,
    "other_debt": 25000,
    "liquid_assets": 50000,
    "existing_life": 100000,
    "mtg_rate": 6.0,
    "debt_years": 5,
    "existing_life_type": "Term (expires)",
    "existing_life_years": 10,
    "real_rate_pct": 0.0,
}
for slot in range(1, 4):
    DEFAULTS.update(
        {
            f"act{slot}": slot == 1,
            f"amt{slot}": 250000 if slot == 1 else 0,
            f"type{slot}": "Term",
            f"prem{slot}": 350 if slot == 1 else 0,
            f"term{slot}": 20,
        }
    )
for key, value in DEFAULTS.items():
    st.session_state.setdefault(key, value)


def reset_session():
    for key in list(st.session_state):
        del st.session_state[key]
    for key, value in DEFAULTS.items():
        st.session_state[key] = value


def auto_build_ladder():
    # Runs before the rerun, so it reads the gap from the last render, which matches the
    # inputs the user is looking at. The model does not price policies.
    gap = st.session_state.get("ladder_gap")
    if not gap:
        st.session_state["ladder_note"] = (
            "error",
            "Enter the family's numbers first, then build the ladder.",
        )
        return
    try:
        ladder, _excess = optimal_ladder(gap)
    except ValueError as exc:
        st.session_state["ladder_note"] = ("error", str(exc))
        return
    for slot, rung in enumerate(ladder, start=1):
        amt = int(rung["amt"])
        st.session_state[f"act{slot}"] = amt > 0
        st.session_state[f"amt{slot}"] = amt
        st.session_state[f"prem{slot}"] = None if amt > 0 else 0
        if rung["term"] > MODEL_YEARS:
            st.session_state[f"type{slot}"] = "Permanent (whole life)"
        else:
            st.session_state[f"type{slot}"] = "Term"
            st.session_state[f"term{slot}"] = rung["term"]
    st.session_state.pop("pdf_bytes", None)
    st.session_state["ladder_note"] = (
        "success",
        (
            "Ladder built to minimize extra modeled coverage over 40 years, not cost. "
            "Prior premiums were cleared. Enter a new annual cost assumption or "
            "carrier quote for every included policy to view results. "
            "This is an illustration, not an insurance recommendation."
        ),
    )


with st.sidebar:
    st.header("📝 Your situation")
    st.caption("Answer the questions in order — or start from a preset.")

    # Old links are deliberately not loaded: URLs are inappropriate for client data.
    if "scenario" in st.query_params:
        del st.query_params["scenario"]
        st.info("Financial scenarios can no longer be loaded from shared URLs.")

    # Apply presets through an on_change callback (Streamlit's sanctioned way to set widget
    # state) — direct assignment here surfaces a visible framework warning banner per widget.
    def _apply_preset():
        chosen = st.session_state.get("preset")
        if chosen and chosen != "Custom (default)":
            for k, v in PRESETS[chosen].items():
                st.session_state[k] = v

    st.selectbox(
        "Start from a preset (optional)",
        list(PRESETS),
        key="preset",
        on_change=_apply_preset,
        help="Pick a realistic starting point, then adjust any numbers below.",
    )

    st.caption(
        "Use hypothetical or de-identified values. Do not enter client identifiers or health information."
    )

    tab_family, tab_money, tab_coverage, tab_advanced = st.tabs(
        ["1 · Family", "2 · Money & debts", "3 · Coverage", "4 · Advanced"]
    )

    with tab_family:
        income_req = st.number_input(
            "Yearly income your family would need",
            min_value=0,
            max_value=MAX_MONEY,
            value=None,
            step=5000,
            key="income_req",
            help="Annual living budget after the mortgage and other debts are paid. Exclude childcare, college and final expenses entered separately. Deduct surviving-family income before entering this figure.",
        )
        income_years = st.slider(
            "How many years it must last",
            0,
            30,
            key="income_years",
            help="Often until the kids are independent or your spouse retires.",
        )
        childcare_annual = st.number_input(
            "Childcare cost per year",
            min_value=0,
            max_value=MAX_MONEY,
            value=None,
            step=1000,
            key="childcare_annual",
            help="What childcare costs today, per year.",
        )
        childcare_years = st.slider(
            "Years of childcare needed",
            0,
            15,
            key="childcare_years",
            help="How many more years you expect to pay for childcare.",
        )
        college_total = st.number_input(
            "Total college fund for the kids",
            min_value=0,
            max_value=MAX_MONEY,
            value=None,
            step=5000,
            key="college_total",
            help="The total you want set aside for college across all kids.",
        )
        college_start = st.slider(
            "Years until college starts",
            0,
            25,
            key="college_start",
            help="Years from now until the first tuition payment is due.",
        )
        college_years = st.slider(
            "Years of college to cover",
            0,
            8,
            key="college_years",
            help="How many years of tuition this fund covers.",
        )
        final_expenses = st.number_input(
            "Funeral / final expenses",
            min_value=0,
            max_value=MAX_MONEY,
            value=None,
            step=1000,
            key="final_expenses",
            help="One-time costs like funeral, probate, and final medical bills.",
        )

    with tab_money:
        mortgage = st.number_input(
            "Money still owed on your mortgage",
            min_value=0,
            max_value=MAX_MONEY,
            value=None,
            step=10000,
            key="mortgage",
            help="What you still owe on your home today. Leave blank if you have no mortgage.",
        )
        mtg_years = st.slider(
            "Years left on your mortgage",
            1,
            30,
            key="mtg_years",
            help="How many years remain on your mortgage.",
        )
        other_debt = st.number_input(
            "Other debts (car, cards, loans)",
            min_value=0,
            max_value=MAX_MONEY,
            value=None,
            step=5000,
            key="other_debt",
            help="Car loans, credit cards, personal loans — anything you owe besides the mortgage.",
        )
        liquid_assets = st.number_input(
            "Cash, savings & investments",
            min_value=0,
            max_value=MAX_MONEY,
            value=None,
            step=5000,
            key="liquid_assets",
            help="Money that could be used right away to cover expenses.",
        )

    with tab_coverage:
        existing_life = st.number_input(
            "Life insurance you already own",
            min_value=0,
            max_value=MAX_MONEY,
            value=None,
            step=10000,
            key="existing_life",
            help="The death benefit of life insurance you already have.",
        )
        st.markdown("**🪜 Your proposed policies**")
        policies = []
        policy_widgets = []
        for i in range(1, 4):
            with st.expander(f"Policy #{i}", expanded=(i == 1)):
                p_active = st.checkbox(
                    "Include this policy?",
                    key=f"act{i}",
                    help="Untick to leave this slot empty.",
                )
                p_amt = st.number_input(
                    "Amount it pays out ($)",
                    min_value=0,
                    max_value=MAX_MONEY,
                    value=None,
                    step=10000,
                    key=f"amt{i}",
                    help="The death benefit this policy pays out.",
                )
                p_type = st.selectbox(
                    "Kind of policy",
                    ["Term", "Permanent (whole life)"],
                    key=f"type{i}",
                    help="Term coverage is modeled until expiry. Permanent coverage is modeled through year 40, assuming the policy remains in force.",
                )
                p_prem = st.number_input(
                    "Cost per year ($)",
                    min_value=0,
                    max_value=1_000_000,
                    value=None,
                    step=50,
                    key=f"prem{i}",
                    help="Enter an illustrative annual cost or a carrier quote for this exact policy amount and term. The tool does not estimate premiums.",
                )
                if "Term" in p_type:
                    p_term = st.selectbox(
                        "How long it lasts (years)",
                        [10, 15, 20, 25, 30],
                        key=f"term{i}",
                        help="How many years the term policy stays in force.",
                    )
                else:
                    p_term = MODEL_YEARS + 1  # Permanent: outlives the model window
                policy_widgets.append(
                    {
                        "active": p_active,
                        "amt": p_amt,
                        "type": p_type,
                        "prem": p_prem,
                        "term": p_term,
                    }
                )
                if p_active:
                    policies.append({"amt": p_amt, "term": p_term, "prem": p_prem})
        st.button(
            "🪜 Auto-build illustrative ladder",
            key="auto_ladder",
            width="stretch",
            on_click=auto_build_ladder,
            help="Models coverage with the least extra death-benefit dollar-years across available term slots. Does not optimize cost or suitability; clears previous premiums.",
        )
        ladder_note = st.session_state.pop("ladder_note", None)
        if ladder_note:
            kind, text = ladder_note
            if kind == "success":
                st.success(text)
            else:
                st.error(text)

    with tab_advanced:
        real_rate_pct = st.slider(
            "Inflation-adjusted return (%)",
            0.0,
            10.0,
            step=0.25,
            key="real_rate_pct",
            help="Optional. Discounts future income and college costs to today's dollars. At 0 nothing is discounted. Use a realistic net real return, after inflation and fees.",
        )
        mtg_rate = st.number_input(
            "Your mortgage interest rate (%)",
            value=None,
            min_value=0.0,
            max_value=25.0,
            step=0.125,
            format="%.3f",
            key="mtg_rate",
            help="Used to calculate the real remaining mortgage balance over time. Check your statement. Leave blank if you have no mortgage.",
        )
        debt_years = st.slider(
            "Years until those debts are paid off",
            1,
            15,
            key="debt_years",
            help="How many years until your other debts are fully paid off.",
        )
        existing_life_type = st.selectbox(
            "What kind of policy is it?",
            ["Term (expires)", "Permanent (modeled through year 40)"],
            key="existing_life_type",
            help="Term coverage is modeled until its expiry; permanent coverage is assumed in force through year 40, subject to policy terms.",
        )
        if existing_life_type.startswith("Term"):
            if st.session_state["existing_life_years"] > MODEL_YEARS:
                st.session_state["existing_life_years"] = 10
            existing_life_years = st.slider(
                "Years left on that policy",
                1,
                MODEL_YEARS,
                key="existing_life_years",
                help="Remaining years until the scheduled term expiration. Choose Permanent if it is a permanent policy.",
            )
        else:
            existing_life_years = (
                MODEL_YEARS + 1
            )  # Permanent: outlives the model window

try:
    df = build_df(
        mortgage,
        mtg_rate,
        mtg_years,
        other_debt,
        debt_years,
        income_req,
        income_years,
        college_total,
        college_start,
        college_years,
        childcare_annual,
        childcare_years,
        final_expenses,
        liquid_assets,
        existing_life,
        existing_life_years,
        policies,
        real_rate_pct=real_rate_pct,
    )
except ValueError as exc:
    st.session_state.pop(
        "ladder_gap", None
    )  # Never build a ladder from inputs no longer shown.
    st.session_state.pop("pdf_bytes", None)
    st.error(str(exc))  # Validators include only field names, never input values.
    st.stop()

st.session_state["ladder_gap"] = [float(g) for g in df["Gap"]]

# --- WORST-YEAR SHORTFALL & RUNG DROP-OFFS (drive the headline card, chart markers, and summary) ---
shortfall = (df["Gap"] - df["Total Coverage"]).clip(lower=0)
worst_idx = int(shortfall.idxmax())
worst_shortfall = float(shortfall.iloc[worst_idx])
worst_year = int(df["Year"].iloc[worst_idx])

# Group rung expiries by year so same-year drops get a single label.
drop_groups = defaultdict(list)
for _i, _w in enumerate(policy_widgets, start=1):
    if _w["active"] and _w["term"] <= MODEL_YEARS:
        drop_groups[_w["term"]].append((_i, _w["amt"]))


def snapshot_inputs():
    return {
        "mortgage": mortgage,
        "mtg_rate": mtg_rate,
        "mtg_years": mtg_years,
        "other_debt": other_debt,
        "debt_years": debt_years,
        "income_req": income_req,
        "income_years": income_years,
        "college_total": college_total,
        "college_start": college_start,
        "college_years": college_years,
        "childcare_annual": childcare_annual,
        "childcare_years": childcare_years,
        "final_expenses": final_expenses,
        "liquid_assets": liquid_assets,
        "existing_life": existing_life,
        "existing_life_type": existing_life_type,
        "existing_life_years": existing_life_years,
        "policies": policy_widgets,
        "real_rate_pct": real_rate_pct,
    }


def df_from_snapshot(snap):
    kw = {
        k: v
        for k, v in snap.items()
        if k
        in (
            "mortgage",
            "mtg_rate",
            "mtg_years",
            "other_debt",
            "debt_years",
            "income_req",
            "income_years",
            "college_total",
            "college_start",
            "college_years",
            "childcare_annual",
            "childcare_years",
            "final_expenses",
            "liquid_assets",
            "existing_life",
            "existing_life_years",
            "real_rate_pct",
        )
    }
    saved_policies = [
        {"amt": p["amt"], "term": p["term"], "prem": p["prem"]}
        for p in snap.get("policies", [])
        if p.get("active")
    ]
    return build_df(policies=saved_policies, **kw)


# --- DASHBOARD HEADER ---
st.markdown(
    """
    <div class="app-header">
        <img src="data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHdpZHRoPSI4MCIgaGVpZ2h0PSI1NCI+PHBhdGggZmlsbD0id2hpdGUiIGQ9Ik0wIDBoODB2NTRIMHoiLz48cGF0aCBmaWxsPSIjYmYwZDNlIiBkPSJNMCAyN2g4MHYyN0gweiIvPjxwYXRoIGZpbGw9IiMwMDIwNWIiIGQ9Ik0wIDBoMjd2NTRIMHoiLz48cGF0aCBmaWxsPSJ3aGl0ZSIgZD0ibTEzLjUgMTUgMyA4aDhsLTYuNSA1IDIuNSA4LTctNS03IDUgMi41LThMMi41IDIzaDh6Ii8+PC9zdmc+" alt="Texas flag" class="flag">
        <div class="title-wrap"><h1>🛡️ Life Insurance Gap Analysis</h1></div>
        <a class="app-cta" href="https://lifeinsurancebrokeradvocate.com/contact" target="_blank" rel="noopener noreferrer">Get a Quote ↗</a>
        <span class="spacer"></span>
        <img src="data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHdpZHRoPSI4MCIgaGVpZ2h0PSI1NCI+PHBhdGggZmlsbD0id2hpdGUiIGQ9Ik0wIDBoODB2NTRIMHoiLz48cGF0aCBzdHJva2U9IiNiZjBkM2UiIHN0cm9rZS13aWR0aD0iNCIgZD0iTTAgMmg4ME0wIDEwaDgwTTAgMThoODBNMCAyNmg4ME0wIDM0aDgwTTAgNDJoODBNMCA1MGg4MCIvPjxwYXRoIGZpbGw9IiMwMDIwNWIiIGQ9Ik0wIDBoMzR2MzBIMHoiLz48cGF0aCBmaWxsPSJ3aGl0ZSIgZD0iTTUgNWgydjJINXptOCAwaDJ2MmgtMnptOCAwaDJ2MmgtMnptOCAwaDJ2MmgtMnpNNSAxM2gydjJINXptOCAwaDJ2MmgtMnptOCAwaDJ2MmgtMnptOCAwaDJ2MmgtMnpNNSAyMWgydjJINXptOCAwaDJ2MmgtMnptOCAwaDJ2MmgtMnptOCAwaDJ2MmgtMnoiLz48L3N2Zz4=" alt="American flag" class="flag">
    </div>
    """,
    unsafe_allow_html=True,
)
if real_rate_pct > 0:
    income_note = (
        f"remaining income and college are discounted to today’s dollars at a {real_rate_pct:g}% "
        "inflation-adjusted return, childcare is funded in full, and no inflation or taxes are assumed"
    )
else:
    income_note = "remaining income, childcare and tuition are funded in full in today’s dollars; no inflation, investment return or taxes are assumed"
st.caption(
    f"Planning assumptions: {income_note}. Assets stay constant. All policies start today and are assumed in force until expiry. Premiums are user-entered cost assumptions or quotes, not underwriting estimates. This illustration is not a quote, approval, guarantee of coverage or suitability recommendation."
)
st.markdown(
    f'<span id="app-build" data-revision="{app_revision()}" hidden></span>',
    unsafe_allow_html=True,
)

annual_rolloff = df["Premium"].iloc[0] - df["Premium"].iloc[-1]

# #9 — the takeaway leads: worst-year shortfall first, context cards after
if worst_shortfall > 0:
    worst_delta = "today" if worst_year == 0 else f"in year {worst_year}"
else:
    worst_delta = "no shortfall"
m1, m2, m3, m4 = st.columns(4)
m1.metric(
    "Worst-Year Shortfall",
    f"${worst_shortfall:,.0f}",
    delta=worst_delta,
    delta_color="off",
)
m2.metric("Current Insurance Gap", f"${df['Gap'][0]:,.0f}")
m3.metric("New Ladder Coverage", f"${df['Total Coverage'][0]:,.0f}")
m4.metric(
    "Annual Premium Roll-Off",
    f"${annual_rolloff:,.0f}/yr",
    delta="As terms expire",
    delta_color="off",
)
st.caption(
    "💡 Roll-off is the annual premium you stop paying once terms expire inside the model window — it is not a savings comparison against one large policy."
)

# --- SCENARIO TOOLS: save, compare, share ---
tool1, tool2, tool3 = st.columns(3)
with tool1:
    if st.button(
        "📌 Save this scenario",
        key="save_scenario",
        width="stretch",
        help="Remember these numbers so you can compare them against another option.",
    ):
        st.session_state["saved_scenario"] = snapshot_inputs()
        st.session_state["saved_at"] = datetime.now().strftime("%H:%M")
        st.toast(f"Scenario saved at {st.session_state['saved_at']}")
with tool2:
    st.button(
        "🧹 Clear this session",
        key="clear_session",
        width="stretch",
        on_click=reset_session,
        help="Discard scenario inputs and prepared reports.",
    )
# Read the saved snapshot after the handlers above so the toggle appears on the same run as the save.
saved = st.session_state.get("saved_scenario")
with tool3:
    if saved is not None:
        compare_on = st.toggle(
            "Compare with saved",
            key="compare_toggle",
            help="Overlay the saved scenario on the chart and compare the numbers.",
        )
    else:
        compare_on = False
        st.caption("Save a scenario to compare two options.")

# --- VISUALIZER ---
fig = go.Figure()

# The "Net Gap" Area (The Target)
fig.add_trace(
    go.Scatter(
        x=df["Year"],
        y=df["Gap"],
        name="Required Insurance (Gap)",
        fill="tozeroy",
        mode="none",
        fillcolor="#D1D5DB",
    )
)

# The Proposed Ladder (The Solution)
fig.add_trace(
    go.Scatter(
        x=df["Year"],
        y=df["Total Coverage"],
        name="Proposed Policy Ladder",
        line={"color": PRIMARY_RED, "width": 5, "shape": "hv"},
        mode="lines",
    )
)

saved_df = None
if compare_on and saved is not None:
    saved_df = df_from_snapshot(saved)
    fig.add_trace(
        go.Scatter(
            x=saved_df["Year"],
            y=saved_df["Gap"],
            name="Saved: Required (Gap)",
            line={"color": ACCENT_BLUE, "width": 2, "dash": "dot"},
        )
    )
    fig.add_trace(
        go.Scatter(
            x=saved_df["Year"],
            y=saved_df["Total Coverage"],
            name="Saved: Ladder",
            line={"color": ACCENT_GREEN, "width": 2, "dash": "dot", "shape": "hv"},
        )
    )

# #8 — worst-year shortfall marker: where the ladder falls furthest below the need
if worst_shortfall > 0:
    _worst_label = "today" if worst_year == 0 else f"in year {worst_year}"
    fig.add_trace(
        go.Scatter(
            x=[worst_year],
            y=[float(df["Gap"].iloc[worst_idx])],
            mode="markers",
            marker={
                "symbol": "star",
                "size": 18,
                "color": ACCENT_BLUE,
                "line": {"color": "#ffffff", "width": 1.5},
            },
            name="Biggest shortfall",
            hovertemplate=f"Biggest shortfall: ${worst_shortfall:,.0f} {_worst_label}<extra></extra>",
        )
    )
    fig.add_annotation(
        x=worst_year,
        y=float(df["Gap"].iloc[worst_idx]),
        text=f"Biggest shortfall ${worst_shortfall:,.0f} {_worst_label}",
        showarrow=True,
        arrowhead=2,
        ax=60,
        ay=-55,
        font={"color": ACCENT_BLUE, "size": 12},
        bgcolor="rgba(255,255,255,0.9)",
        bordercolor=ACCENT_BLUE,
        borderwidth=1,
    )

# #8 — rung drop-off markers: dashed line + label where each rung expires
for _term_yr in sorted(drop_groups):
    _entries = drop_groups[_term_yr]
    _total = sum(a for _, a in _entries)
    _nums = ", ".join(str(n) for n, _ in _entries)
    # Layout shape (not add_vline, which is a silent no-op in Plotly 7): full-height dashed line at the rung's expiry year.
    fig.add_shape(
        type="line",
        x0=_term_yr,
        x1=_term_yr,
        y0=0,
        y1=1,
        yref="paper",
        line={"dash": "dash", "color": "#9CA3AF", "width": 1},
    )
    fig.add_annotation(
        x=_term_yr,
        y=float(df["Total Coverage"].iloc[_term_yr - 1]),
        text=f"Rung {_nums} ends — ${_total:,.0f}",
        yanchor="bottom",
        yshift=6,
        showarrow=False,
        font={"size": 11, "color": LEGACY_GRAY},
        bgcolor="rgba(255,255,255,0.9)",
        bordercolor="#D1D5DB",
        borderwidth=1,
    )

fig.update_layout(
    hovermode="x unified",
    height=600,
    legend={
        "orientation": "h",
        "yanchor": "bottom",
        "y": 1.02,
        "xanchor": "right",
        "x": 1,
    },
    yaxis={"title": "Dollar Amount ($)", "gridcolor": "#f0f0f0"},
    xaxis={"title": "Years into Future", "range": [0, MODEL_YEARS]},
)

st.plotly_chart(fig, width="stretch")

if saved_df is not None:
    diff0 = int(df["Gap"][0] - saved_df["Gap"][0])
    # Escape $ as \\$ so Streamlit's markdown doesn't parse the amounts as LaTeX math.
    st.caption(
        f"🔁 vs. saved scenario — today's gap differs by **\\${diff0:+,.0f}** "
        f"(saved: \\${saved_df['Gap'][0]:,.0f}, current: \\${df['Gap'][0]:,.0f})."
    )

# --- 0% VS 5% COMPARISON: the same plan at both discount rates, side by side on a shared dollar scale ---
rate_views = []
for _rate in (0.0, 5.0):
    _rdf = build_df(
        mortgage,
        mtg_rate,
        mtg_years,
        other_debt,
        debt_years,
        income_req,
        income_years,
        college_total,
        college_start,
        college_years,
        childcare_annual,
        childcare_years,
        final_expenses,
        liquid_assets,
        existing_life,
        existing_life_years,
        policies,
        real_rate_pct=_rate,
    )
    _peak = float((_rdf["Gap"] - _rdf["Total Coverage"]).clip(lower=0).max())
    rate_views.append((_rate, _rdf, _peak))

cmp_titles = [
    f"{_r:g}% (no discounting)" if _r == 0 else f"{_r:g}% inflation-adjusted return"
    for _r, _, _ in rate_views
]
cmp_fig = make_subplots(
    rows=1,
    cols=2,
    shared_yaxes=True,
    horizontal_spacing=0.05,
    subplot_titles=[
        f"{t} · peak net shortfall ${p:,.0f}"
        for t, (_, _, p) in zip(cmp_titles, rate_views)
    ],
)
for _col, (_r, _rdf, _p) in enumerate(rate_views, start=1):
    cmp_fig.add_trace(
        go.Scatter(
            x=_rdf["Year"],
            y=_rdf["Gap"],
            name="Required Insurance (Gap)",
            fill="tozeroy",
            mode="none",
            fillcolor="#D1D5DB",
            showlegend=_col == 1,
        ),
        row=1,
        col=_col,
    )
    cmp_fig.add_trace(
        go.Scatter(
            x=_rdf["Year"],
            y=_rdf["Total Coverage"],
            name="Proposed Policy Ladder",
            line={"color": PRIMARY_RED, "width": 4, "shape": "hv"},
            mode="lines",
            showlegend=_col == 1,
        ),
        row=1,
        col=_col,
    )
cmp_fig.update_layout(
    hovermode="x unified",
    height=420,
    margin={"t": 90},
    legend={
        "orientation": "h",
        "yanchor": "bottom",
        "y": 1.08,
        "xanchor": "right",
        "x": 1,
    },
)
cmp_fig.update_yaxes(title_text="Dollar Amount ($)", gridcolor="#f0f0f0", col=1)
cmp_fig.update_xaxes(title_text="Years into Future", range=[0, MODEL_YEARS])
st.plotly_chart(cmp_fig, width="stretch")
st.caption(
    "Same policies, same inputs; only the discount rate changes. Discounting future income and college "
    "lowers their present value, so the 5% gap is smaller. Both charts share one dollar scale."
)

# --- #11 WHAT IS LADDERING? ---
_rolloff_note = (
    (
        f" With your current plan, for example, that trims **${int(annual_rolloff):,.0f} a year** "
        "as each rung expires."
    )
    if annual_rolloff > 0
    else ""
)
with st.expander("❓ What is laddering?"):
    st.markdown(
        "Instead of buying one big 30-year term policy, laddering splits your coverage into two or three "
        "smaller policies with different term lengths — for example 10, 20, and 30 years. Each rung covers "
        "you while a major obligation is still unpaid (the mortgage, income replacement, college), then "
        "expires once that obligation is gone. Premiums depend on the carrier, term, amount, and underwriting class. "
        "Compare actual quotes before judging costs or savings." + _rolloff_note
    )

# --- #7 PLAIN-LANGUAGE SUMMARY ---
_comp_labels = {
    "Mortgage": "your mortgage is still large",
    "Debt": "your other debts aren't paid off yet",
    "Income": "income replacement is still needed",
    "Childcare": "childcare is still a cost",
    "College": "college costs are still ahead",
    "Final Expenses": "final expenses still apply",
}
_row = df.iloc[worst_idx]
_dominant = max(_comp_labels, key=lambda c: _row[c])

_sum = []
_today_gap = int(df["Gap"][0])
_sum.append(
    f"Estimated additional coverage need under these assumptions is <b>${_today_gap:,.0f}</b>, with <b>${int(df['Total Coverage'][0]):,.0f}</b> of proposed coverage."
)
if worst_shortfall > 0:
    _when = "today" if worst_year == 0 else f"in year {worst_year}"
    _sum.append(
        f"The largest remaining shortfall is <b>${worst_shortfall:,.0f} {_when}</b>, when {_comp_labels[_dominant]}."
    )
    uncovered = df.loc[shortfall > 0, "Year"]
    _last = int(uncovered.max())
    _sum.append(
        f"The last modeled shortfall occurs in year <b>{_last}</b>. Compare the full timeline and obtain individual carrier quotes; eligibility and cost depend on underwriting and policy terms."
    )
else:
    _sum.append(
        "Your proposed ladder covers the modeled need in every year if the policies remain in force."
    )
if annual_rolloff > 0:
    _sum.append(
        f"As terms expire, annual premiums fall by <b>${annual_rolloff:,.0f}/yr</b> within the model window."
    )
if saved_df is not None:
    _d = _today_gap - int(saved_df["Gap"][0])
    if _d > 0:
        _sum.append(
            f"Compared with your saved scenario, today's gap is <b>${_d:,.0f} higher</b> (saved: ${int(saved_df['Gap'][0]):,.0f})."
        )
    elif _d < 0:
        _sum.append(
            f"Compared with your saved scenario, today's gap is <b>${-_d:,.0f} lower</b> (saved: ${int(saved_df['Gap'][0]):,.0f})."
        )
    else:
        _sum.append(
            "Compared with your saved scenario, today's gap is <b>unchanged</b>."
        )
st.markdown(
    f"""<div style="background:var(--secondary-background-color, transparent); color:inherit; border-left:5px solid {ACCENT_BLUE}; padding:0.85rem 1.1rem; border-radius:6px; margin:0.7rem 0;">
<b>In plain English:</b> {" ".join(_sum)}
</div>""",
    unsafe_allow_html=True,
)

# --- INSIGHTS ---
life_expiry_note = (
    f" — but it **expires in year {existing_life_years}**"
    if existing_life_years <= MODEL_YEARS
    else ""
)
# Escape $ as \\$ so Streamlit's markdown doesn't parse the amounts as LaTeX math.
insight_md = f"💡 **Planning Insight:** Your family has **\\${liquid_assets:,.0f}** in liquid resources plus **\\${existing_life:,.0f}** of existing life coverage{life_expiry_note}. The modeled additional coverage gap is **\\${df['Gap'][0]:,.0f}** today. Compare the full timeline before selecting policy amounts and durations."
st.info(insight_md)

if df["Total Coverage"][0] < df["Gap"][0]:
    st.warning(
        f"⚠️ **Coverage Shortfall:** Your proposed ladder is currently **${df['Gap'][0] - df['Total Coverage'][0]:,.0f}** below your calculated need."
    )

# --- CLIENT EXPORTS ---
export = (
    df.rename(
        columns={
            "Year": "Year",
            "Mortgage": "Mortgage Balance ($)",
            "Debt": "Other Debt ($)",
            "Income": "Income Replacement ($)",
            "Childcare": "Childcare ($)",
            "College": "College ($)",
            "Final Expenses": "Final Expenses ($)",
            "Total Liabilities": "Total Liabilities ($)",
            "Existing Resources": "Existing Resources ($)",
            "Gap": "Net Gap - Required Insurance ($)",
            "Total Coverage": "Proposed Ladder Coverage ($)",
            "Premium": "Annual Premium ($)",
        }
    )
    .round(0)
    .astype("int64")
)
insight_plain = insight_md.replace("💡 ", "").replace("**", "").replace("\\$", "$")

# One prepared report per session, invalidated by any change or date rollover.
report_key = json.dumps(
    [MODEL_VERSION, snapshot_inputs(), date.today().isoformat()], sort_keys=True
)
if st.session_state.get("report_key") != report_key:
    st.session_state.pop("pdf_bytes", None)
    st.session_state["report_key"] = report_key

# #10 — collapsible in-app table: the same data as the CSV, with the worst year highlighted
with st.expander("📊 View the year-by-year table (same data as the CSV)"):
    if worst_shortfall > 0:
        st.caption(
            f"The highlighted row — year {worst_year} — is where the plan falls furthest short (${worst_shortfall:,.0f})."
        )
    st.dataframe(
        export.style.apply(
            lambda row: (
                ["background-color: #FEE2E2; color: #1F2937;"] * len(row)
                if worst_shortfall > 0 and row["Year"] == worst_year
                else [""] * len(row)
            ),
            axis=1,
        ),
        width="stretch",
        height=430,
    )

csv_col, pdf_col = st.columns(2)
with csv_col:
    st.download_button(
        "📄 Download year-by-year table (CSV)",
        data=export.to_csv(index=False).encode("utf-8"),
        file_name=f"gap_analysis_{date.today():%Y-%m-%d}.csv",
        mime="text/csv",
        key="csv_export",
        on_click="ignore",
        help="Full year-by-year breakdown of needs vs. coverage, ready for client meetings.",
    )
with pdf_col:
    if st.button("Prepare PDF report", key="prepare_pdf", width="stretch"):
        try:
            with st.spinner("Preparing report…"):
                st.session_state["pdf_bytes"] = build_client_pdf(
                    export,
                    float(df["Gap"].iloc[0]),
                    float(df["Total Coverage"].iloc[0]),
                    float(annual_rolloff),
                    insight_plain,
                    real_rate_pct=float(real_rate_pct),
                )
        except ReportError:
            st.error("The report could not be prepared. Please try again shortly.")
    if "pdf_bytes" in st.session_state:
        st.download_button(
            "📕 Download PDF report",
            data=st.session_state["pdf_bytes"],
            file_name=f"gap_analysis_report_{date.today():%Y-%m-%d}.pdf",
            mime="application/pdf",
            key="pdf_export",
            on_click="ignore",
        )
    st.caption(
        "Downloads contain the financial values you entered. Keep them in secure storage."
    )

# --- BOTTOM CTA ---
gap_today = int(df["Gap"][0])
if gap_today > 0:
    cta_prompt = f"Based on the inputs, the estimated additional coverage gap today is <b>${gap_today:,.0f}</b>. Actual eligibility, coverage and premiums depend on underwriting and policy terms."
else:
    cta_prompt = "The inputs show no modeled shortfall today. Review the full timeline; this estimate does not establish suitability or approval."
st.markdown(
    f"""
    <div style="text-align:center; margin:1.6rem 0 0.4rem 0;">
        <p style="margin:0 0 0.6rem 0; color:inherit; font-size:1.05rem;">{cta_prompt}</p>
        <a href="https://lifeinsurancebrokeradvocate.com/contact" target="_blank" rel="noopener noreferrer"
           style="background:{PRIMARY_RED}; color:#ffffff; text-decoration:none; font-size:1.05rem; font-weight:600;
                  padding:0.7rem 2rem; border-radius:0.5rem; white-space:nowrap; box-shadow:0 1px 3px rgba(0,0,0,0.2);">
            Get a Quote ↗
        </a>
    </div>
    """,
    unsafe_allow_html=True,
)
