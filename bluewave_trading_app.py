"""
BlueWave Markets - Virtual Trading & Investment Planning Simulator (India focus)
==============================================================================
Run:
    pip install streamlit plotly pandas numpy
    streamlit run bluewave_trading_app.py

IMPORTANT
- This is an EDUCATIONAL SIMULATOR. All stock prices and global market series are
  SIMULATED with a factor model. They are NOT live NSE/BSE data.
  (SEBI's circular of 24 May 2024 bars exchanges/intermediaries from sharing
  real-time price data with virtual-trading / fantasy platforms.)
- Nothing here is investment advice. Small-savings rates are defaults for the
  Oct-Dec 2026 quarter and are editable - verify before using.
"""

import re
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import plotly.io as pio
import streamlit as st
from plotly.subplots import make_subplots

# ----------------------------------------------------------------------------
# 1. THEME - blue palette
# ----------------------------------------------------------------------------
NAVY, DEEP, ROYAL, AZURE, SKY, ICE, MIST = (
    "#0A1F44", "#123C7A", "#1F5FBF", "#2F80ED", "#56A8F5", "#A9D3FB", "#E8F2FD")
POS, NEG, WARN = "#0FA3B1", "#E4572E", "#F2A541"   # gain / loss / caution
BLUES = [ROYAL, SKY, NAVY, AZURE, ICE, "#7FB2E5", "#3D5A80", "#98C1D9", DEEP, "#5B8DEF"]

pio.templates["bluewave"] = go.layout.Template(layout=dict(
    colorway=BLUES,
    font=dict(family="Inter, Segoe UI, sans-serif", color=NAVY, size=13),
    paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="white",
    xaxis=dict(gridcolor="#E3ECF7", zerolinecolor="#C9DBF3"),
    yaxis=dict(gridcolor="#E3ECF7", zerolinecolor="#C9DBF3"),
    margin=dict(l=10, r=10, t=45, b=10),
    hoverlabel=dict(bgcolor="white", font_color=NAVY)))
pio.templates.default = "plotly_white+bluewave"

st.set_page_config(page_title="BlueWave Markets", page_icon="🌊", layout="wide")

st.markdown(f"""
<style>
.stApp {{background: linear-gradient(180deg,#F5F9FF 0%,#EAF2FD 100%);}}
section[data-testid="stSidebar"] {{background: linear-gradient(180deg,{NAVY},{DEEP});}}
section[data-testid="stSidebar"] p, section[data-testid="stSidebar"] label,
section[data-testid="stSidebar"] h1, section[data-testid="stSidebar"] h2,
section[data-testid="stSidebar"] h3, section[data-testid="stSidebar"] span,
section[data-testid="stSidebar"] small {{color:{MIST} !important;}}
h1, h2, h3, h4 {{color:{NAVY};}}
div[data-testid="stMetric"] {{background:white;border:1px solid #D6E6FA;border-radius:12px;
  padding:10px 14px;box-shadow:0 1px 3px rgba(18,60,122,.08);}}
.bw-card {{background:white;border:1px solid #D6E6FA;border-left:5px solid {ROYAL};
  border-radius:12px;padding:12px 16px;margin-bottom:10px;color:{NAVY};}}
.bw-tag {{display:inline-block;background:{MIST};color:{DEEP};border-radius:999px;
  padding:2px 10px;margin:2px;font-size:.78rem;font-weight:600;}}
.bw-banner {{background:linear-gradient(90deg,{DEEP},{AZURE});color:white;border-radius:14px;
  padding:14px 22px;margin-bottom:14px;}}
.bw-banner h2 {{color:white;margin:0;}}
.bw-banner p {{color:{MIST};margin:2px 0 0 0;}}
.stButton>button {{background:{ROYAL};color:white;border:0;border-radius:8px;}}
.stButton>button:hover {{background:{AZURE};color:white;}}
.stTabs [data-baseweb="tab"] {{color:{DEEP};font-weight:600;}}
</style>""", unsafe_allow_html=True)


def banner(title, subtitle):
    st.markdown(f'<div class="bw-banner"><h2>{title}</h2><p>{subtitle}</p></div>',
                unsafe_allow_html=True)


def card(html):
    st.markdown(f'<div class="bw-card">{html}</div>', unsafe_allow_html=True)


def tags(items):
    return "".join(f'<span class="bw-tag">{i}</span>' for i in items)


def show(fig, h=None):
    if h:
        fig.update_layout(height=h)
    st.plotly_chart(fig, width="stretch", theme=None)


def inr(x, dec=0):
    """Indian digit grouping: 12,34,567"""
    sign = "-" if x < 0 else ""
    x = abs(float(x))
    whole = int(x) if dec else int(round(x))
    s = str(whole)
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        head = re.sub(r"(\d)(?=(\d{2})+$)", r"\1,", head)
        s = f"{head},{tail}"
    frac = f".{f'{x:.{dec}f}'.split('.')[1]}" if dec else ""
    return f"{sign}₹{s}{frac}"


def short_inr(x):
    a = abs(x)
    if a >= 1e7:
        return f"{'-' if x < 0 else ''}₹{a/1e7:.2f} Cr"
    if a >= 1e5:
        return f"{'-' if x < 0 else ''}₹{a/1e5:.2f} L"
    return inr(x)


# ----------------------------------------------------------------------------
# 2. STATIC KNOWLEDGE BASE
# ----------------------------------------------------------------------------
# (symbol, name, sector, start price, beta to market, idiosyncratic daily vol)
UNIVERSE = [
    ("TCS", "Tata Consultancy Services", "IT", 3400, 0.80, 0.010),
    ("INFY", "Infosys", "IT", 1600, 0.90, 0.011),
    ("HCLTECH", "HCL Technologies", "IT", 1650, 0.85, 0.011),
    ("HDFCBANK", "HDFC Bank", "Banking", 1000, 1.00, 0.009),
    ("ICICIBANK", "ICICI Bank", "Banking", 1400, 1.05, 0.009),
    ("SBIN", "State Bank of India", "Banking", 900, 1.20, 0.011),
    ("HINDUNILVR", "Hindustan Unilever", "FMCG", 2450, 0.60, 0.008),
    ("ITC", "ITC", "FMCG", 410, 0.65, 0.009),
    ("NESTLEIND", "Nestle India", "FMCG", 1250, 0.55, 0.008),
    ("MARUTI", "Maruti Suzuki", "Auto", 15000, 0.95, 0.011),
    ("M&M", "Mahindra & Mahindra", "Auto", 3500, 1.10, 0.012),
    ("BAJAJ-AUTO", "Bajaj Auto", "Auto", 9000, 0.90, 0.011),
    ("SUNPHARMA", "Sun Pharma", "Pharma", 1750, 0.60, 0.010),
    ("DRREDDY", "Dr. Reddy's Labs", "Pharma", 1250, 0.60, 0.011),
    ("CIPLA", "Cipla", "Pharma", 1550, 0.55, 0.010),
    ("RELIANCE", "Reliance Industries", "Energy", 1500, 1.00, 0.010),
    ("ONGC", "ONGC", "Energy", 245, 1.10, 0.013),
    ("NTPC", "NTPC", "Energy", 340, 0.90, 0.011),
    ("TATASTEEL", "Tata Steel", "Metals", 170, 1.40, 0.016),
    ("HINDALCO", "Hindalco", "Metals", 780, 1.35, 0.015),
    ("LT", "Larsen & Toubro", "Capital Goods", 3900, 1.15, 0.011),
    ("BEL", "Bharat Electronics", "Capital Goods", 410, 1.25, 0.015),
    ("BHARTIARTL", "Bharti Airtel", "Telecom", 2000, 0.80, 0.010),
    ("DLF", "DLF", "Realty", 780, 1.50, 0.017),
]
UDF = pd.DataFrame(UNIVERSE, columns=["symbol", "name", "sector", "start", "beta", "idio"]).set_index("symbol")
SYMBOLS = list(UDF.index)
SECTORS = sorted(UDF["sector"].unique())

# Global factors -> Indian sectors. Value = approx % move in sector for ONE unit of shock.
FACTORS = {
    "US yields / Fed hawkish": "+25 bps",
    "Crude oil up": "+10%",
    "Rupee weakens (USD/INR up)": "+1%",
    "China slowdown": "-1 pp GDP",
    "Global risk-off": "VIX +5",
    "US tech spending up": "+5%",
}
FKEYS = list(FACTORS)
SENS = {  # columns follow FKEYS order. Illustrative, based on typical transmission channels.
    "IT":            [-0.6, -0.1, +1.2, -0.2, -1.0, +2.0],
    "Banking":       [-1.2, -0.6, -0.4, -0.1, -1.5, 0.0],
    "FMCG":          [-0.3, -1.0, -0.2, 0.0, -0.3, 0.0],
    "Auto":          [-0.8, -1.2, -0.3, -0.3, -1.2, 0.0],
    "Pharma":        [-0.2, -0.2, +0.9, +0.2, -0.2, 0.0],
    "Energy":        [-0.4, +0.5, -0.3, -0.5, -0.8, 0.0],
    "Metals":        [-0.7, -0.3, +0.4, -2.5, -1.6, 0.0],
    "Capital Goods": [-0.9, -0.4, -0.2, -0.3, -1.3, 0.0],
    "Telecom":       [-0.5, -0.1, -0.3, 0.0, -0.5, 0.0],
    "Realty":        [-1.5, -0.3, -0.2, 0.0, -1.8, 0.0],
}
SENS_DF = pd.DataFrame(SENS, index=FKEYS).T

SECTOR_NOTES = {
    "IT": ("US/EU tech budgets, USD/INR, AI services demand", "Client concentration in US; visa and tariff policy"),
    "Banking": ("Credit growth, RBI policy rate, deposit costs", "Asset quality cycles; NIM squeeze when rates fall"),
    "FMCG": ("Rural demand, input costs (palm oil, crude derivatives)", "Valuations often rich; slow growth phases"),
    "Auto": ("Rural income, EV transition, fuel prices, interest rates", "Commodity costs; regulatory emission norms"),
    "Pharma": ("US generics pricing, USFDA inspections, rupee", "US tariff and pricing pressure; plant observations"),
    "Energy": ("Crude, gas prices, government pricing policy", "Windfall taxes; policy-driven pricing"),
    "Metals": ("China demand, global commodity cycle", "Highly cyclical; dumping and duty changes"),
    "Capital Goods": ("Government capex, defence orders, PLI manufacturing", "Execution delays; high valuations"),
    "Telecom": ("Tariff hikes, data usage, 5G monetisation", "Capex intensity; regulatory dues"),
    "Realty": ("Home-loan rates, urban income, inventory cycles", "Very rate-sensitive; leverage"),
}

THEMES = [
    dict(name="Defence indigenisation", sectors=["Capital Goods"],
         drivers="Import substitution lists, rising defence capex, export orders",
         risks="Order-flow lumpiness, rich valuations", horizon="5-10 yrs",
         view="Access via diversified capital-goods or defence index fund; cap at 5% of equity."),
    dict(name="Renewables & power transmission", sectors=["Energy", "Capital Goods"],
         drivers="500 GW non-fossil target, grid and storage build-out",
         risks="Tariff bids, interest-rate sensitivity", horizon="5-15 yrs",
         view="Prefer established utilities and InvITs for income over small-cap speculation."),
    dict(name="AI, data centres & digital services", sectors=["IT", "Telecom"],
         drivers="GenAI services, global capability centres, data-centre capacity",
         risks="AI may cut traditional IT billing; global slowdown", horizon="3-10 yrs",
         view="Large-cap IT via index funds; avoid hype-driven small caps."),
    dict(name="EV & auto components", sectors=["Auto", "Metals"],
         drivers="PLI scheme, battery cost declines, 2W/3W electrification",
         risks="Subsidy changes, Chinese competition", horizon="5-10 yrs",
         view="Hold through broad auto exposure; do not concentrate in single EV names."),
    dict(name="Financialisation of savings", sectors=["Banking"],
         drivers="SIP inflows, demat growth, insurance penetration",
         risks="Market downturns hit flows; regulatory caps on fees", horizon="10+ yrs",
         view="Large private banks and diversified financial index funds."),
    dict(name="Rural & mass consumption", sectors=["FMCG", "Auto"],
         drivers="Monsoon, rural wages, tax relief on incomes",
         risks="Weak monsoon, food inflation", horizon="3-7 yrs",
         view="Defensive core holding; buy on valuation comfort, not on momentum."),
    dict(name="Infrastructure & railways", sectors=["Capital Goods", "Realty"],
         drivers="Budget capex, Gati Shakti, urban transit",
         risks="Fiscal tightening, execution", horizon="5-10 yrs",
         view="Infra index funds or InvITs give steadier exposure than PSU momentum stocks."),
    dict(name="China+1 manufacturing", sectors=["Pharma", "Metals", "Capital Goods"],
         drivers="Supply-chain diversification, PLI, trade deals",
         risks="Global tariff wars, slow land/labour reforms", horizon="5-15 yrs",
         view="Diversified manufacturing funds; review annually."),
]

# Alternative investments (indicative; verify current rules and returns)
ALT = pd.DataFrame([
    # name, risk 1-5, liquidity 1-5 (5 = high), min ticket ₹, return low, return high, regulator, tax note, conservative fit
    ["Gold ETF / Gold fund", 2, 5, 100, 6, 10, "SEBI", "LTCG 12.5% after 12 months (ETF)", "Yes - 5-10%"],
    ["Sovereign Gold Bond (secondary market)", 2, 3, 7000, 6, 10, "RBI", "Redemption at maturity tax-free; new issues not being offered", "Yes"],
    ["Silver ETF", 3, 5, 100, 4, 14, "SEBI", "LTCG 12.5% after 12 months", "Small (≤3%)"],
    ["REITs (listed)", 3, 4, 300, 6, 10, "SEBI", "Distribution mix of interest/dividend/capital repayment taxed differently", "Yes - income"],
    ["InvITs (roads, power lines)", 3, 3, 100, 7, 11, "SEBI", "Similar to REITs; check distribution break-up", "Yes - income"],
    ["Small & Medium REITs (fractional real estate)", 4, 2, 1000000, 8, 12, "SEBI", "New category; limited track record", "Limited"],
    ["G-Secs / T-Bills (RBI Retail Direct)", 1, 3, 10000, 6, 7.5, "RBI", "Interest taxed at slab", "Yes - core"],
    ["RBI Floating Rate Savings Bonds", 1, 1, 1000, 8, 8.1, "RBI", "Taxable; 7-yr lock-in", "Yes - income"],
    ["Corporate bonds (AAA via OBPP)", 2, 2, 10000, 7, 8.5, "SEBI", "Taxed at slab", "AAA only"],
    ["Corporate bonds (A or lower)", 4, 2, 10000, 9, 13, "SEBI", "Taxed at slab; default risk", "No"],
    ["International funds / ETFs", 3, 4, 500, 6, 14, "SEBI/RBI (LRS)", "Taxed as non-equity fund", "Yes - ≤10% of equity"],
    ["P2P lending (NBFC-P2P)", 5, 1, 10000, 8, 14, "RBI", "Taxed at slab; defaults common", "No"],
    ["Invoice discounting", 4, 1, 50000, 9, 12, "Partly regulated", "Taxed at slab; platform risk", "No"],
    ["PMS", 4, 3, 5000000, 0, 18, "SEBI", "Pass-through: taxed like direct shares", "No (cost, concentration)"],
    ["AIF Cat I/II", 4, 1, 10000000, 0, 18, "SEBI", "Category-specific", "No"],
    ["Crypto assets", 5, 4, 100, -60, 100, "Not regulated as securities", "30% flat + 1% TDS, no loss set-off", "No"],
    ["Art & collectibles", 5, 1, 100000, -20, 20, "Unregulated", "Capital gains on sale", "No"],
], columns=["Instrument", "Risk", "Liquidity", "Min ticket", "Ret low %", "Ret high %",
            "Regulator", "Tax note", "Conservative fit"])

# Conservative model allocations by age (equity / debt / gold / alternatives / cash)
AGE_GROUPS = {
    "18-30": [60, 25, 7, 3, 5],
    "31-40": [50, 32, 8, 5, 5],
    "41-50": [40, 40, 8, 5, 7],
    "51-60": [30, 50, 8, 5, 7],
    "60+":   [20, 58, 7, 5, 10],
}
ASSETS = ["Equity", "Debt", "Gold", "Alternatives", "Cash"]
ASSET_RET = {"Equity": (0.11, 0.18), "Debt": (0.07, 0.03), "Gold": (0.08, 0.14),
             "Alternatives": (0.08, 0.10), "Cash": (0.06, 0.01)}  # long-run assumptions

STRESS = pd.DataFrame({  # approx peak-to-trough % moves in INR terms (illustrative)
    "2008 Global Financial Crisis": [-55, 6, 25, -30, 7],
    "2013 Taper tantrum": [-10, -4, 10, -8, 2],
    "2020 Covid crash": [-38, 2, 5, -25, 1],
    "2022 Global rate shock": [-12, -1, 5, -6, 4],
    "Severe stagflation (hypothetical)": [-30, -8, 20, -15, 3],
}, index=ASSETS).T

# ----------------------------------------------------------------------------
# 3. MARKET SIMULATOR (factor model) - not live data
# ----------------------------------------------------------------------------
def gen_returns(rng, n):
    """Daily returns for all stocks, driven by market + sector + global factors."""
    z = rng.standard_normal((n, len(FKEYS)))          # standardised global shocks
    riskoff = z[:, FKEYS.index("Global risk-off")]
    mkt = 0.00045 + 0.0075 * rng.standard_normal(n) - 0.0035 * riskoff
    sector_ret = {s: 0.004 * rng.standard_normal(n) + z @ np.array(SENS[s]) * 0.0025 for s in SECTORS}
    cols = [UDF.loc[s, "beta"] * mkt + sector_ret[UDF.loc[s, "sector"]]
            + UDF.loc[s, "idio"] * rng.standard_normal(n) for s in SYMBOLS]
    return np.column_stack(cols), z


@st.cache_data
def simulate_history(days=300, seed=11):
    rng = np.random.default_rng(seed)
    rets, z = gen_returns(rng, days)
    dates = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=days)
    prices = pd.DataFrame(np.cumprod(1 + rets, axis=0) * UDF["start"].values, index=dates, columns=SYMBOLS)
    gz = pd.DataFrame(z, index=dates, columns=FKEYS)
    return prices, gz


def global_proxies(gz):
    """Turn factor shocks into readable (simulated) global series."""
    return pd.DataFrame({
        "US 10Y yield %": 4.2 + np.cumsum(0.03 * gz["US yields / Fed hawkish"]),
        "Brent $/bbl": 75 * np.cumprod(1 + 0.017 * gz["Crude oil up"]),
        "USD/INR": 88 * np.cumprod(1 + 0.003 * gz["Rupee weakens (USD/INR up)"]),
        "China index": 3300 * np.cumprod(1 + 0.0003 - 0.011 * gz["China slowdown"]),
        "US equity index": 6500 * np.cumprod(1 + 0.0005 - 0.01 * gz["Global risk-off"]
                                             + 0.004 * gz["US tech spending up"]),
    }, index=gz.index)


ss = st.session_state
if "prices" not in ss:
    p, g = simulate_history()
    ss.prices, ss.gz = p.copy(), g.copy()
    ss.cash = 10_00_000.0
    ss.holdings = {}            # sym -> {"qty", "avg", "sl"}
    ss.txns = []
    ss.realized = 0.0
    ss.alerts = []
    ss.step = 0
    ss.watch = ["RELIANCE", "TCS", "HDFCBANK", "LT"]
    ss.alloc = None
    ss.news = []


def charges(value):
    """Approx delivery charges: brokerage + STT + exchange + GST + stamp (~0.12%)."""
    return round(value * 0.0012, 2)


def ltp(sym):
    return float(ss.prices[sym].iloc[-1])


def portfolio_value():
    return sum(h["qty"] * ltp(s) for s, h in ss.holdings.items())


def execute(sym, side, qty, price, note="Manual"):
    value = qty * price
    fee = charges(value)
    if side == "BUY":
        if value + fee > ss.cash:
            return False, "Not enough virtual cash."
        h = ss.holdings.get(sym, {"qty": 0, "avg": 0.0, "sl": None})
        h["avg"] = (h["qty"] * h["avg"] + value + fee) / (h["qty"] + qty)
        h["qty"] += qty
        ss.holdings[sym] = h
        ss.cash -= value + fee
        pnl = 0.0
    else:
        h = ss.holdings.get(sym)
        if not h or h["qty"] < qty:
            return False, "You do not hold that many shares."
        pnl = (price - h["avg"]) * qty - fee
        ss.realized += pnl
        ss.cash += value - fee
        h["qty"] -= qty
        if h["qty"] == 0:
            del ss.holdings[sym]
    ss.txns.append(dict(date=ss.prices.index[-1].date(), symbol=sym, side=side, qty=qty,
                        price=round(price, 2), charges=fee, realized_pnl=round(pnl, 2), note=note))
    return True, f"{side} {qty} {sym} @ {inr(price, 2)} done (charges {inr(fee, 2)})."


def step_market(days=1):
    for _ in range(days):
        rng = np.random.default_rng(1000 + ss.step)
        rets, z = gen_returns(rng, 1)
        nd = ss.prices.index[-1] + pd.offsets.BDay(1)
        newp = ss.prices.iloc[-1].values * (1 + rets[0])
        ss.prices.loc[nd] = newp
        ss.gz.loc[nd] = z[0]
        ss.step += 1
        for sym, h in list(ss.holdings.items()):      # stop-loss engine
            if h.get("sl") and ltp(sym) <= h["sl"]:
                q = h["qty"]
                execute(sym, "SELL", q, ltp(sym), note="Stop-loss")
                ss.alerts.append(f"{nd.date()}: stop-loss hit on {sym}, sold {q} @ {inr(ltp(sym), 2)}")


def sector_index(prices):
    norm = prices / prices.iloc[0] * 100
    return pd.DataFrame({s: norm[UDF.index[UDF.sector == s]].mean(axis=1) for s in SECTORS})


def sim50(prices):
    return (prices / prices.iloc[0]).mean(axis=1) * 25000


def rsi(series, n=14):
    d = series.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn.replace(0, np.nan))


def ohlc(sym):
    c = ss.prices[sym]
    rng = np.random.default_rng(abs(hash(sym)) % 2**32)
    o = c.shift(1).fillna(c.iloc[0]) * (1 + rng.normal(0, 0.003, len(c)))
    hi = np.maximum(o, c) * (1 + np.abs(rng.normal(0, 0.006, len(c))))
    lo = np.minimum(o, c) * (1 - np.abs(rng.normal(0, 0.006, len(c))))
    return pd.DataFrame({"Open": o, "High": hi, "Low": lo, "Close": c})


def window_ret(df, n):
    n = min(n, len(df) - 1)
    return (df.iloc[-1] / df.iloc[-1 - n] - 1) * 100


# ----------------------------------------------------------------------------
# 4. SIDEBAR NAVIGATION
# ----------------------------------------------------------------------------
PAGES = ["🏠 Trading Desk", "📊 Sector Analysis", "📈 Market Trends", "🌍 Global News → India",
         "💎 Alternative Investments", "🧩 Portfolio Builder", "🏖️ Retirement Planner",
         "🛡️ Conservative Risk Map", "ℹ️ About & Disclaimer"]
with st.sidebar:
    st.markdown("## 🌊 BlueWave Markets")
    st.caption("Virtual trading & planning simulator")
    page = st.radio("Navigate", PAGES, label_visibility="collapsed")
    st.divider()
    st.markdown(f"**Sim date:** {ss.prices.index[-1]:%d %b %Y}")
    idx = sim50(ss.prices)
    st.markdown(f"**SIM-50:** {idx.iloc[-1]:,.0f} ({(idx.iloc[-1]/idx.iloc[-2]-1)*100:+.2f}%)")
    c1, c2 = st.columns(2)
    if c1.button("▶ 1 day"):
        step_market(1)
        st.rerun()
    if c2.button("⏩ 5 days"):
        step_market(5)
        st.rerun()
    st.caption("Prices are simulated, not live exchange data.")


# ----------------------------------------------------------------------------
# 5. PAGES
# ----------------------------------------------------------------------------
def page_trading():
    banner("Trading Desk", "Practise buying and selling with ₹10 lakh of virtual money. Conservative guardrails are on.")
    pv = portfolio_value()
    invested = sum(h["qty"] * h["avg"] for h in ss.holdings.values())
    total = ss.cash + pv
    m = st.columns(5)
    m[0].metric("Total value", short_inr(total), f"{(total/10_00_000-1)*100:+.2f}% since start")
    m[1].metric("Cash", short_inr(ss.cash), f"{ss.cash/total*100:.0f}% of total")
    m[2].metric("Holdings", short_inr(pv))
    m[3].metric("Unrealised P&L", short_inr(pv - invested))
    m[4].metric("Realised P&L", short_inr(ss.realized))
    for a in ss.alerts[-3:]:
        st.warning(a)

    left, right = st.columns([1, 2])
    with left:
        st.subheader("Order ticket")
        sym = st.selectbox("Stock", SYMBOLS, format_func=lambda s: f"{s} - {UDF.loc[s,'name']}")
        price = ltp(sym)
        st.markdown(f"**LTP:** {inr(price, 2)} &nbsp; <span class='bw-tag'>{UDF.loc[sym,'sector']}</span>",
                    unsafe_allow_html=True)
        side = st.radio("Side", ["BUY", "SELL"], horizontal=True)
        qty = st.number_input("Quantity", min_value=1, value=1, step=1)
        value = qty * price
        st.caption(f"Order value {inr(value)} · est. charges {inr(charges(value), 2)}")
        sl_pct = st.slider("Stop-loss below avg cost (%)", 0, 25, 8,
                           help="0 = no stop-loss. Conservative traders use 5-10%.")
        ack = True
        if side == "BUY":
            post_w = (ss.holdings.get(sym, {"qty": 0})["qty"] * price + value) / total * 100
            sec_val = sum(h["qty"] * ltp(s) for s, h in ss.holdings.items()
                          if UDF.loc[s, "sector"] == UDF.loc[sym, "sector"]) + value
            sec_w = sec_val / total * 100
            if post_w > 10 or sec_w > 30:
                st.error(f"Guardrail: after this trade {sym} = {post_w:.1f}% of portfolio "
                         f"(limit 10%) and its sector = {sec_w:.1f}% (limit 30%).")
                ack = st.checkbox("I understand this breaks the conservative limits")
        if st.button(f"Place {side} order", disabled=not ack, width="stretch"):
            ok, msg = execute(sym, side, int(qty), price)
            if ok and side == "BUY" and sl_pct:
                ss.holdings[sym]["sl"] = ss.holdings[sym]["avg"] * (1 - sl_pct / 100)
            (st.success if ok else st.error)(msg)

    with right:
        d = ohlc(sym).iloc[-120:]
        fig = go.Figure(go.Candlestick(x=d.index, open=d.Open, high=d.High, low=d.Low, close=d.Close,
                                       increasing_line_color=ROYAL, decreasing_line_color=NEG, name=sym))
        full = ss.prices[sym]
        for n, col in [(20, SKY), (50, NAVY)]:
            fig.add_scatter(x=d.index, y=full.rolling(n).mean().loc[d.index], name=f"{n}-DMA",
                            line=dict(color=col, width=1.6))
        fig.update_layout(title=f"{sym} · last 120 sessions (simulated)", xaxis_rangeslider_visible=False)
        show(fig, 420)

    st.subheader("Your holdings")
    if ss.holdings:
        rows = []
        for s, h in ss.holdings.items():
            cur = ltp(s)
            rows.append(dict(Symbol=s, Sector=UDF.loc[s, "sector"], Qty=h["qty"], **{
                "Avg cost": round(h["avg"], 2), "LTP": round(cur, 2), "Value": round(h["qty"] * cur),
                "P&L": round((cur - h["avg"]) * h["qty"]), "P&L %": round((cur / h["avg"] - 1) * 100, 2),
                "Weight %": round(h["qty"] * cur / total * 100, 1),
                "Stop-loss": round(h["sl"], 2) if h.get("sl") else None}))
        hdf = pd.DataFrame(rows)
        c1, c2 = st.columns([2, 1])
        c1.dataframe(hdf, hide_index=True, width="stretch")
        sec = hdf.groupby("Sector")["Value"].sum().reset_index()
        sec.loc[len(sec)] = ["Cash", ss.cash]
        f = px.pie(sec, names="Sector", values="Value", hole=0.55, title="Allocation incl. cash")
        with c2:
            show(f, 320)
    else:
        st.info("No holdings yet. Place a BUY order, then use ▶ in the sidebar to move the market forward.")

    c1, c2 = st.columns(2)
    with c1:
        st.subheader("Today's movers")
        chg = ((ss.prices.iloc[-1] / ss.prices.iloc[-2] - 1) * 100).sort_values()
        mv = pd.concat([chg.head(5), chg.tail(5)])
        f = go.Figure(go.Bar(x=mv.values, y=mv.index, orientation="h",
                             marker_color=[NEG if v < 0 else ROYAL for v in mv.values]))
        f.update_layout(xaxis_title="% change")
        show(f, 330)
    with c2:
        st.subheader("Transactions")
        if ss.txns:
            st.dataframe(pd.DataFrame(ss.txns[::-1]), hide_index=True, width="stretch", height=330)
        else:
            st.caption("No trades yet.")
    if st.button("Reset virtual account"):
        for k in ["prices", "gz", "cash", "holdings", "txns", "realized", "alerts", "step"]:
            ss.pop(k, None)
        st.rerun()


def page_sectors():
    banner("Sector Analysis", "Relative strength, breadth, risk-return and drivers for 10 Indian sectors.")
    si = sector_index(ss.prices)
    wins = {"1W": 5, "1M": 21, "3M": 63, "6M": 126, "1Y": 250}
    table = pd.DataFrame({k: window_ret(si, v) for k, v in wins.items()}).round(2)
    c1, c2 = st.columns([3, 2])
    with c1:
        f = go.Figure(go.Heatmap(z=table.values, x=table.columns, y=table.index, colorscale="RdBu",
                                 zmid=0, text=table.values, texttemplate="%{text:.1f}%"))
        f.update_layout(title="Sector returns by period (%)")
        show(f, 420)
    with c2:
        w = st.selectbox("Rank sectors by", list(wins), index=2)
        r = table[w].sort_values()
        f = go.Figure(go.Bar(x=r.values, y=r.index, orientation="h",
                             marker_color=[NEG if v < 0 else ROYAL for v in r.values]))
        f.update_layout(title=f"{w} return ranking", xaxis_title="%")
        show(f, 380)

    sel = st.multiselect("Compare sector indices (rebased to 100)", SECTORS, default=["IT", "Banking", "FMCG", "Metals"])
    if sel:
        bench = sim50(ss.prices) / sim50(ss.prices).iloc[0] * 100
        f = go.Figure([go.Scatter(x=si.index, y=si[s], name=s) for s in sel])
        f.add_scatter(x=bench.index, y=bench, name="SIM-50", line=dict(color=NAVY, dash="dash"))
        show(f, 380)

    c1, c2 = st.columns(2)
    with c1:
        rets = si.pct_change().dropna()
        rr = pd.DataFrame({"Volatility %": rets.std() * np.sqrt(252) * 100, "6M return %": table["6M"]})
        f = px.scatter(rr, x="Volatility %", y="6M return %", text=rr.index, title="Risk vs return")
        f.update_traces(marker=dict(size=16, color=AZURE, line=dict(color=NAVY, width=1)), textposition="top center")
        show(f, 400)
    with c2:
        tm = pd.DataFrame({"symbol": SYMBOLS, "sector": UDF.sector.values,
                           "1M %": window_ret(ss.prices, 21).round(2).values, "size": 1})
        f = px.treemap(tm, path=["sector", "symbol"], values="size", color="1M %",
                       color_continuous_scale="RdBu", color_continuous_midpoint=0, title="1-month map")
        show(f, 400)

    above = (ss.prices.iloc[-1] > ss.prices.rolling(50).mean().iloc[-1])
    breadth = above.groupby(UDF.sector).mean() * 100
    st.subheader("Breadth and drivers")
    for s in SECTORS:
        d, r = SECTOR_NOTES[s]
        r3m, br = table.loc[s, "3M"], breadth[s]
        card(f"<b>{s}</b> &nbsp; {tags([f'3M {r3m:+.1f}%', f'{br:.0f}% stocks above 50-DMA'])}"
             f"<br><small><b>Drivers:</b> {d}<br><b>Watch:</b> {r}</small>")


def page_trends():
    banner("Upcoming Market Trends", "Structural themes, technical trend scanner and indicator deep-dive.")
    t1, t2, t3 = st.tabs(["Structural themes", "Trend scanner", "Indicator deep-dive"])
    si = sector_index(ss.prices)
    with t1:
        st.caption("Momentum score = average 3-month return of linked sectors in the simulator, scaled 0-100.")
        r3 = window_ret(si, 63)
        scores = []
        for th in THEMES:
            m = float(np.mean([r3[s] for s in th["sectors"]]))
            scores.append(min(100, max(0, 50 + m * 3)))
        f = go.Figure(go.Bar(x=scores, y=[t["name"] for t in THEMES], orientation="h",
                             marker=dict(color=scores, colorscale="Blues", cmin=0, cmax=100)))
        f.update_layout(title="Theme momentum (0-100)", xaxis_range=[0, 100])
        show(f, 380)
        cols = st.columns(2)
        for i, th in enumerate(THEMES):
            with cols[i % 2]:
                card(f"<b>{th['name']}</b> {tags(th['sectors'] + [th['horizon']])}<br>"
                     f"<small><b>Drivers:</b> {th['drivers']}<br><b>Risks:</b> {th['risks']}<br>"
                     f"<b>Conservative way in:</b> {th['view']}</small>")
    with t2:
        p = ss.prices
        rows = []
        for s in SYMBOLS:
            c = p[s].iloc[-1]
            d50, d200 = p[s].rolling(50).mean().iloc[-1], p[s].rolling(200).mean().iloc[-1]
            r = rsi(p[s]).iloc[-1]
            hi52 = p[s].iloc[-250:].max()
            trend = ("Strong uptrend" if c > d50 > d200 else "Downtrend" if c < d50 < d200 else "Sideways")
            rows.append(dict(Symbol=s, Sector=UDF.loc[s, "sector"], Price=round(c, 2), Trend=trend,
                             RSI=round(r, 1), **{"vs 50-DMA %": round((c / d50 - 1) * 100, 2),
                                                 "vs 200-DMA %": round((c / d200 - 1) * 100, 2),
                                                 "From 52w high %": round((c / hi52 - 1) * 100, 2)},
                             Signal=("Overbought - wait" if r > 70 else "Oversold - research" if r < 30 else "Neutral")))
        sc = pd.DataFrame(rows)
        flt = st.multiselect("Filter trend", sc.Trend.unique().tolist(), default=sc.Trend.unique().tolist())
        st.dataframe(sc[sc.Trend.isin(flt)], hide_index=True, width="stretch")
        st.caption("Technical signals describe past prices only. A conservative investor uses them for timing "
                   "entries into already-researched holdings, not for choosing what to buy.")
    with t3:
        sym = st.selectbox("Stock", SYMBOLS, key="deep")
        c = ss.prices[sym].iloc[-200:]
        ma = c.rolling(20).mean()
        sd = c.rolling(20).std()
        e12, e26 = c.ewm(span=12).mean(), c.ewm(span=26).mean()
        macd = e12 - e26
        sig = macd.ewm(span=9).mean()
        f = make_subplots(rows=3, cols=1, shared_xaxes=True, row_heights=[0.55, 0.2, 0.25], vertical_spacing=0.04)
        f.add_scatter(x=c.index, y=ma + 2 * sd, line=dict(color=ICE), name="Upper band", row=1, col=1)
        f.add_scatter(x=c.index, y=ma - 2 * sd, line=dict(color=ICE), fill="tonexty",
                      fillcolor="rgba(169,211,251,.25)", name="Lower band", row=1, col=1)
        f.add_scatter(x=c.index, y=c, line=dict(color=ROYAL, width=2), name="Price", row=1, col=1)
        f.add_scatter(x=c.index, y=rsi(ss.prices[sym]).loc[c.index], line=dict(color=DEEP), name="RSI", row=2, col=1)
        f.add_hline(y=70, line_dash="dot", line_color=NEG, row=2, col=1)
        f.add_hline(y=30, line_dash="dot", line_color=POS, row=2, col=1)
        f.add_bar(x=c.index, y=macd - sig, marker_color=SKY, name="MACD hist", row=3, col=1)
        f.add_scatter(x=c.index, y=macd, line=dict(color=NAVY), name="MACD", row=3, col=1)
        f.update_layout(title=f"{sym}: Bollinger bands, RSI(14), MACD")
        show(f, 620)


NEWS_RULES = [
    (r"fed|powell|rate hike|rate cut|treasury|bond yield|yields", "US rates", ["Banking", "Realty", "IT"]),
    (r"crude|brent|opec|oil price", "Crude oil", ["Energy", "Auto", "FMCG", "Aviation & paints"]),
    (r"dollar|rupee|inr|dxy|currency", "Currency", ["IT", "Pharma", "Importers"]),
    (r"china|beijing|stimulus|steel", "China demand", ["Metals", "Chemicals"]),
    (r"tariff|trade war|sanction|export curb", "Trade policy", ["IT", "Pharma", "Auto", "Textiles"]),
    (r"war|conflict|missile|attack|geopolit|strait", "Geopolitics", ["Capital Goods (defence)", "Energy", "Gold"]),
    (r"chip|semiconductor|\bai\b|artificial intelligence|nvidia|data cent", "Tech cycle", ["IT", "Telecom"]),
    (r"fii|fpi|foreign investor|outflow|inflow|emerging market", "Foreign flows", ["Banking", "Large caps"]),
    (r"monsoon|rainfall|kharif|rabi", "Monsoon", ["FMCG", "Auto (rural)", "Fertilisers"]),
    (r"gold|bullion", "Gold", ["Gold ETFs", "Jewellery"]),
]
POS_WORDS = r"rise|rises|gain|jump|surge|cut rates|rate cut|eases|record|boost|beat|strong|stimulus|deal"
NEG_WORDS = r"fall|falls|slump|plunge|hike|tariff|war|sanction|weak|cut supply|supply cuts|sticky|recession|outflow|crash"
SAMPLE_NEWS = [  # hypothetical headlines for demo only
    "US Fed signals pause in rate cuts as inflation stays sticky",
    "Brent crude jumps 6% after OPEC+ extends supply cuts",
    "Rupee weakens as dollar index strengthens on safe-haven demand",
    "China announces fresh infrastructure stimulus to support steel demand",
    "US proposes new tariff on pharmaceutical imports",
    "Global chipmakers report record AI data centre demand",
]


def analyse_headline(h):
    low = h.lower()
    hits = [(ch, secs) for pat, ch, secs in NEWS_RULES if re.search(pat, low)]
    p, n = len(re.findall(POS_WORDS, low)), len(re.findall(NEG_WORDS, low))
    sent = "Positive" if p > n else "Negative" if n > p else "Neutral"
    return hits, sent


def fetch_rss(url, limit=10):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 BlueWave"})
    with urllib.request.urlopen(req, timeout=8) as r:
        root = ET.fromstring(r.read())
    return [i.findtext("title") for i in root.iter("item")][:limit]


def page_global():
    banner("Global News → Indian Market", "How world events travel into Indian sectors: shocks, channels, news and correlations.")
    t1, t2, t3, t4 = st.tabs(["Shock simulator", "Transmission map", "News tracker", "Correlations"])
    with t1:
        st.caption("Move the sliders to build a global scenario. Impact = sector sensitivity × shock size (illustrative model).")
        cols = st.columns(3)
        shocks = []
        for i, f in enumerate(FKEYS):
            shocks.append(cols[i % 3].slider(f"{f} (1 unit = {FACTORS[f]})", -3.0, 3.0, 0.0, 0.5))
        impact = SENS_DF.values @ np.array(shocks)
        imp = pd.Series(impact, index=SENS_DF.index).sort_values()
        c1, c2 = st.columns([3, 2])
        with c1:
            f = go.Figure(go.Bar(x=imp.values, y=imp.index, orientation="h",
                                 marker_color=[NEG if v < 0 else ROYAL for v in imp.values]))
            f.update_layout(title="Estimated sector impact (%)", xaxis_title="%")
            show(f, 400)
        with c2:
            st.metric("Estimated SIM-50 impact", f"{imp.mean():+.2f}%")
            if ss.holdings:
                vals = pd.Series({s: h["qty"] * ltp(s) for s, h in ss.holdings.items()})
                w = vals.groupby(UDF.sector).sum() / vals.sum()
                port = float((w * imp.reindex(w.index)).sum())
                st.metric("Your virtual portfolio impact", f"{port:+.2f}%", f"≈ {short_inr(port/100*vals.sum())}")
            st.markdown("**Most exposed:** " + ", ".join(imp.index[:3]))
            st.markdown("**Most resilient:** " + ", ".join(imp.index[-3:][::-1]))
        f = go.Figure(go.Heatmap(z=SENS_DF.values, x=[f"{k}<br>({v})" for k, v in FACTORS.items()],
                                 y=SENS_DF.index, colorscale="RdBu", zmid=0, texttemplate="%{z:+.1f}"))
        f.update_layout(title="Sensitivity matrix (% per unit shock)")
        show(f, 430)
    with t2:
        events = ["US Fed rate path", "Crude oil", "US dollar strength", "China economy", "Trade tariffs", "Geopolitical conflict"]
        channels = ["FII/FPI flows", "Input costs & inflation", "Export earnings", "Commodity prices", "RBI policy response"]
        sectors = ["Banking", "IT", "Pharma", "Auto", "FMCG", "Metals", "Energy", "Capital Goods", "Aviation & paints"]
        links = [  # (src, dst, weight)
            ("US Fed rate path", "FII/FPI flows", 5), ("US Fed rate path", "RBI policy response", 3),
            ("Crude oil", "Input costs & inflation", 5), ("Crude oil", "RBI policy response", 2),
            ("US dollar strength", "Export earnings", 4), ("US dollar strength", "FII/FPI flows", 3),
            ("China economy", "Commodity prices", 5), ("Trade tariffs", "Export earnings", 4),
            ("Geopolitical conflict", "Commodity prices", 3), ("Geopolitical conflict", "FII/FPI flows", 2),
            ("FII/FPI flows", "Banking", 5), ("FII/FPI flows", "IT", 2), ("RBI policy response", "Banking", 4),
            ("Input costs & inflation", "Auto", 3), ("Input costs & inflation", "FMCG", 3),
            ("Input costs & inflation", "Aviation & paints", 4), ("Export earnings", "IT", 5),
            ("Export earnings", "Pharma", 3), ("Commodity prices", "Metals", 5), ("Commodity prices", "Energy", 3),
            ("Commodity prices", "Capital Goods", 2)]
        nodes = events + channels + sectors
        ix = {n: i for i, n in enumerate(nodes)}
        colors = [DEEP] * len(events) + [AZURE] * len(channels) + [SKY] * len(sectors)
        f = go.Figure(go.Sankey(node=dict(label=nodes, color=colors, pad=18, thickness=16),
                                link=dict(source=[ix[a] for a, _, _ in links], target=[ix[b] for _, b, _ in links],
                                          value=[w for _, _, w in links], color="rgba(47,128,237,.25)")))
        f.update_layout(title="Global event → transmission channel → Indian sector")
        show(f, 560)
    with t3:
        c1, c2 = st.columns([2, 1])
        with c1:
            new = st.text_input("Add a headline to analyse", placeholder="e.g. OPEC+ agrees surprise output increase")
            if st.button("Analyse headline") and new:
                ss.news.insert(0, new)
        with c2:
            url = st.text_input("Optional: RSS feed URL", placeholder="https://.../rss")
            if st.button("Fetch feed") and url:
                try:
                    ss.news = fetch_rss(url) + ss.news
                    st.success("Feed loaded.")
                except Exception as e:
                    st.error(f"Could not read feed: {e}")
        use_samples = st.toggle("Show hypothetical sample headlines", value=not ss.news)
        items = ss.news + (SAMPLE_NEWS if use_samples else [])
        for h in items[:25]:
            hits, sent = analyse_headline(h)
            col = {"Positive": POS, "Negative": NEG, "Neutral": DEEP}[sent]
            chans = [c for c, _ in hits] or ["Unclassified"]
            secs = sorted({s for _, ss_ in hits for s in ss_})
            card(f"<b>{h}</b><br><span style='color:{col};font-weight:700'>{sent}</span> · "
                 f"Channel: {tags(chans)}<br><small>Indian sectors to watch: {tags(secs) if secs else '—'}<br>"
                 f"Conservative action: note it, check exposure in Risk Map, avoid same-day reaction trades.</small>")
        st.caption("Sentiment uses a simple keyword model. For production, plug in a licensed news API and an NLP model.")
    with t4:
        gp = global_proxies(ss.gz)
        g = st.selectbox("Global series", gp.columns)
        f = px.line(gp, y=g, title=f"{g} (simulated proxy)")
        show(f, 300)
        win = st.slider("Correlation window (days)", 30, len(ss.gz) - 1, 120)
        si = sector_index(ss.prices).pct_change().iloc[-win:]
        gch = gp.pct_change().iloc[-win:]
        corr = pd.DataFrame({c: si.corrwith(gch[c]) for c in gch.columns}).round(2)
        f = go.Figure(go.Heatmap(z=corr.values, x=corr.columns, y=corr.index, colorscale="RdBu", zmid=0,
                                 zmin=-1, zmax=1, texttemplate="%{z:.2f}"))
        f.update_layout(title=f"Correlation: Indian sectors vs global series ({win} days)")
        show(f, 430)


def page_alts():
    banner("Alternative Investments", "Beyond stocks and FDs: compare risk, liquidity, ticket size, tax and regulator.")
    c = st.columns(3)
    max_risk = c[0].slider("Max risk (1 = lowest)", 1, 5, 3)
    min_liq = c[1].slider("Min liquidity (5 = sell any day)", 1, 5, 1)
    budget = c[2].number_input("My ticket size (₹)", 100, 10_00_00_000, 1_00_000, step=10_000)
    df = ALT[(ALT.Risk <= max_risk) & (ALT.Liquidity >= min_liq) & (ALT["Min ticket"] <= budget)].copy()
    df["Mid return %"] = (df["Ret low %"] + df["Ret high %"]) / 2
    if df.empty:
        st.warning("Nothing matches. Relax the filters.")
        return
    f = px.scatter(df, x="Risk", y="Mid return %", size="Liquidity", color="Conservative fit",
                   hover_name="Instrument", size_max=30, color_discrete_sequence=BLUES,
                   title="Risk vs indicative return (bubble size = liquidity)")
    f.update_xaxes(dtick=1, range=[0.5, 5.5])
    show(f, 420)
    disp = df.drop(columns=["Mid return %"]).copy()
    disp["Min ticket"] = disp["Min ticket"].map(short_inr)
    st.dataframe(disp, hide_index=True, width="stretch")
    card("<b>Conservative rule of thumb:</b> keep total alternatives at 5-15% of the portfolio. "
         "Prefer regulated, listed and liquid options (gold ETFs, REITs, InvITs, G-Secs). "
         "Avoid products that promise 'fixed high returns' with low regulation (P2P, invoice platforms, crypto) "
         "unless it is money you can fully lose.")
    st.caption("Returns are indicative long-run ranges, not forecasts. Check current tax rules before investing.")


def build_allocation(age, risk, stable, dependants, monthly):
    grp = "18-30" if age <= 30 else "31-40" if age <= 40 else "41-50" if age <= 50 else "51-60" if age <= 60 else "60+"
    a = np.array(AGE_GROUPS[grp], dtype=float)
    adj = {"Very conservative": -10, "Conservative": 0, "Moderate": 10}[risk]
    a[0] += adj; a[1] -= adj
    if not stable:
        a[0] -= 5; a[4] += 5
    if dependants >= 3:
        a[0] -= 5; a[1] += 5
    a = np.clip(a, 0, None)
    a = a / a.sum() * 100
    return grp, dict(zip(ASSETS, a))


def instrument_split(alloc, age, monthly):
    tier = "Starter" if monthly < 5000 else "Growing" if monthly < 50000 else "Advanced"
    rows = []
    eq = alloc["Equity"]
    if tier == "Starter":
        rows += [("Equity", "Nifty 50 index fund", eq)]
    else:
        mid = 0.15 if age < 45 else 0.0
        intl = 0.10 if tier == "Advanced" else 0.0
        rows += [("Equity", "Nifty 50 index fund", eq * (0.50 + (0.15 - mid))),
                 ("Equity", "Flexi-cap fund", eq * (0.25 + (0.10 - intl)))]
        if mid:
            rows.append(("Equity", "Nifty Next 50 / mid-cap index", eq * mid))
        if intl:
            rows.append(("Equity", "International index fund", eq * intl))
    d = alloc["Debt"]
    if age >= 60:
        rows += [("Debt", "SCSS / POMIS", d * 0.45), ("Debt", "RBI Floating Rate Bonds", d * 0.20),
                 ("Debt", "Short-duration / G-sec fund", d * 0.35)]
    else:
        rows += [("Debt", "PPF / EPF-VPF", d * 0.45), ("Debt", "Short-duration / target-maturity fund", d * 0.35),
                 ("Debt", "Bank FD / RBI bonds", d * 0.20)]
    rows.append(("Gold", "Gold ETF / gold fund", alloc["Gold"]))
    if tier == "Starter":
        rows.append(("Gold", "Gold ETF (alt. sleeve)", alloc["Alternatives"]))
    else:
        rows += [("Alternatives", "REITs", alloc["Alternatives"] / 2), ("Alternatives", "InvITs", alloc["Alternatives"] / 2)]
    rows.append(("Cash", "Liquid fund (emergency buffer)", alloc["Cash"]))
    return tier, pd.DataFrame(rows, columns=["Asset", "Instrument", "Weight %"])


def monte_carlo(alloc, lump, monthly, stepup, years, sims=1000, seed=3):
    rng = np.random.default_rng(seed)
    w = np.array([alloc[a] / 100 for a in ASSETS])
    mu = np.array([ASSET_RET[a][0] for a in ASSETS])
    sd = np.array([ASSET_RET[a][1] for a in ASSETS])
    vals = np.full(sims, float(lump))
    path = np.zeros((years + 1, sims))
    path[0] = vals
    contrib = monthly * 12
    for y in range(1, years + 1):
        r = (rng.normal(mu, sd, (sims, len(ASSETS))) * w).sum(axis=1)
        vals = vals * (1 + r) + contrib * (1 + r / 2)
        contrib *= 1 + stepup
        path[y] = vals
    return path


def page_builder():
    banner("Diversified Portfolio Builder", "Segregated by age group, investment capacity and future investment capability.")
    c = st.columns(4)
    age = c[0].number_input("Age", 18, 85, 32)
    monthly = c[1].number_input("Monthly investable (₹)", 500, 10_00_000, 20_000, step=1000)
    lump = c[2].number_input("Lump sum available (₹)", 0, 10_00_00_000, 2_00_000, step=10_000)
    stepup = c[3].slider("Yearly SIP step-up (future capability) %", 0, 20, 8) / 100
    c = st.columns(4)
    risk = c[0].selectbox("Risk appetite", ["Very conservative", "Conservative", "Moderate"], index=1)
    stable = c[1].radio("Income", ["Stable (salaried/pension)", "Variable (business/freelance)"]) .startswith("Stable")
    dependants = c[2].number_input("Dependants", 0, 10, 2)
    years = c[3].slider("Horizon (years)", 3, 40, 15)
    monthly_exp = st.number_input("Monthly household expenses (₹)", 5000, 10_00_000, 50_000, step=5000)
    has_ef = st.checkbox("I already have 6 months of expenses as an emergency fund", value=False)
    has_ins = st.checkbox("I have term life + health insurance", value=False)

    grp, alloc = build_allocation(age, risk, stable, dependants, monthly)
    ss.alloc = alloc
    tier, inst = instrument_split(alloc, age, monthly)
    if not has_ef:
        need = monthly_exp * 6
        st.warning(f"Step 0: build an emergency fund of {short_inr(need)} in a liquid fund / sweep FD first. "
                   f"From the lump sum, {short_inr(min(lump, need))} goes there before any investing.")
        lump = max(0, lump - need)
    if not has_ins:
        st.info("Step 0b: buy term insurance (≈10-15× annual income) and family health cover before equity investing.")

    st.markdown(f"**Age group:** {grp} &nbsp;·&nbsp; **Capacity tier:** {tier} &nbsp;·&nbsp; **Profile:** {risk}")
    c1, c2 = st.columns(2)
    with c1:
        f = go.Figure(go.Pie(labels=list(alloc), values=list(alloc.values()), hole=0.55,
                             marker=dict(colors=[ROYAL, NAVY, "#C9A227", SKY, ICE])))
        f.update_layout(title="Asset allocation")
        show(f, 380)
    with c2:
        f = px.sunburst(inst, path=["Asset", "Instrument"], values="Weight %", color="Asset",
                        color_discrete_map={"Equity": ROYAL, "Debt": NAVY, "Gold": "#C9A227",
                                            "Alternatives": SKY, "Cash": ICE}, title="Instrument mix")
        show(f, 380)
    inst["Monthly SIP ₹"] = (inst["Weight %"] / 100 * monthly).round(-1)
    inst["From lump sum ₹"] = (inst["Weight %"] / 100 * lump).round(-2)
    st.dataframe(inst.round(1), hide_index=True, width="stretch")

    path = monte_carlo(alloc, lump, monthly, stepup, years)
    pct = np.percentile(path, [10, 50, 90], axis=1)
    x = list(range(years + 1))
    infl = st.toggle("Show in today's money (6% inflation)", value=False)
    defl = np.array([(1.06) ** -y for y in x]) if infl else np.ones(len(x))
    f = go.Figure()
    f.add_scatter(x=x, y=pct[2] * defl, line=dict(color=ICE), name="Good case (90th pct)")
    f.add_scatter(x=x, y=pct[0] * defl, line=dict(color=ICE), fill="tonexty", fillcolor="rgba(86,168,245,.2)",
                  name="Poor case (10th pct)")
    f.add_scatter(x=x, y=pct[1] * defl, line=dict(color=ROYAL, width=3), name="Median")
    f.update_layout(title="Projected portfolio value (1,000 simulations)", xaxis_title="Years", yaxis_title="₹")
    show(f, 420)
    m = st.columns(3)
    m[0].metric("Median after horizon", short_inr(pct[1][-1] * defl[-1]))
    m[1].metric("Poor case (10th pct)", short_inr(pct[0][-1] * defl[-1]))
    total_in = lump + sum(monthly * 12 * (1 + stepup) ** y for y in range(years))
    m[2].metric("Total you invest", short_inr(total_in))

    with st.expander("Compare model portfolios across age groups"):
        mp = pd.DataFrame(AGE_GROUPS, index=ASSETS).T
        f = go.Figure([go.Bar(name=a, x=mp.index, y=mp[a]) for a in ASSETS])
        f.update_layout(barmode="stack", title="Conservative base allocation by age (%)", yaxis_title="%")
        show(f, 360)
        st.caption("Why: younger investors have more years to recover from equity falls; closer to retirement, "
                   "capital protection and steady income matter more.")


def fv_sip_unit(years, r_annual, stepup):
    """Future value of ₹1/month SIP, stepped up yearly, monthly compounding."""
    rm = (1 + r_annual) ** (1 / 12) - 1
    total, amt = 0.0, 1.0
    for y in range(years):
        for mth in range(12):
            months_left = (years - y) * 12 - mth
            total += amt * (1 + rm) ** months_left
        amt *= 1 + stepup
    return total


def page_retirement():
    banner("Retirement Corpus Planner", "Find the corpus you need, the SIP to build it, and a fixed-income plan to live on it.")
    c = st.columns(4)
    age = c[0].number_input("Current age", 18, 70, 35)
    ret_age = c[1].number_input("Retirement age", max(age + 1, 40), 75, max(age + 1, 60))
    life = c[2].number_input("Plan till age", ret_age + 1, 100, 85)
    exp = c[3].number_input("Monthly expenses today (₹)", 5000, 10_00_000, 50_000, step=5000)
    c = st.columns(5)
    infl = c[0].slider("Inflation %", 3.0, 9.0, 6.0, 0.5) / 100
    pre = c[1].slider("Return before retirement %", 6.0, 13.0, 10.0, 0.5) / 100
    post = c[2].slider("Return after retirement %", 5.0, 10.0, 7.5, 0.5) / 100
    saved = c[3].number_input("Existing retirement savings (₹)", 0, 50_00_00_000, 5_00_000, step=50_000)
    stepup = c[4].slider("SIP step-up %/yr", 0, 15, 5) / 100
    buffer = st.slider("Safety buffer on corpus % (conservative: 15-25%)", 0, 40, 20) / 100

    yrs, n = ret_age - age, life - ret_age
    exp_ret = exp * 12 * (1 + infl) ** yrs
    g, r = infl, post
    pv = exp_ret * n if abs(r - g) < 1e-9 else exp_ret * (1 - ((1 + g) / (1 + r)) ** n) / (r - g) * (1 + r)
    corpus = pv * (1 + buffer)
    fv_saved = saved * (1 + pre) ** yrs
    gap = max(0, corpus - fv_saved)
    sip = gap / fv_sip_unit(yrs, pre, stepup) if yrs > 0 else gap
    m = st.columns(4)
    m[0].metric("Monthly expense at retirement", short_inr(exp_ret / 12))
    m[1].metric("Corpus needed", short_inr(corpus), f"incl. {buffer*100:.0f}% buffer", delta_color="off")
    m[2].metric("Existing savings will grow to", short_inr(fv_saved))
    m[3].metric("Starting monthly SIP needed", short_inr(sip), f"+{stepup*100:.0f}% every year", delta_color="off")

    st.subheader("Fixed-income plan at retirement")
    st.caption("Default rates: Oct-Dec 2026 quarter (SCSS 8.2%, POMIS 7.4%, NSC 7.7% → RBI FRSB = NSC + 0.35%). "
               "Rates are reset quarterly/half-yearly - edit them below.")
    with st.expander("Edit rates and limits"):
        rc = st.columns(4)
        R = dict(
            SCSS=rc[0].number_input("SCSS %", 0.0, 15.0, 8.2, 0.05),
            POMIS=rc[1].number_input("POMIS %", 0.0, 15.0, 7.4, 0.05),
            FRSB=rc[2].number_input("RBI FRSB %", 0.0, 15.0, 8.05, 0.05),
            FD=rc[3].number_input("Senior bank FD %", 0.0, 15.0, 7.0, 0.05),
            ANN=rc[0].number_input("Immediate annuity %", 0.0, 15.0, 6.8, 0.05),
            SWP=rc[1].number_input("Debt/hybrid fund SWP %", 0.0, 15.0, 7.0, 0.05),
            REIT=rc[2].number_input("REIT/InvIT yield %", 0.0, 15.0, 6.5, 0.05),
            GROW=rc[3].number_input("Growth bucket return %", 0.0, 15.0, 10.0, 0.05))
    joint = st.checkbox("Spouse also eligible (doubles SCSS cap; POMIS joint)", value=True)
    caps = {"SCSS": 30_00_000 * (2 if joint else 1), "POMIS": 15_00_000 if joint else 9_00_000}
    use_corpus = st.number_input("Corpus to deploy at retirement (₹)", 0, 100_00_00_000, int(round(corpus, -5)), step=1_00_000)
    st.markdown("**Split the corpus (%)** - conservative bucket strategy: 3 years of expenses safe, steady income middle, small growth bucket.")
    cols = st.columns(8)
    names = [("SCSS", "SCSS"), ("POMIS", "POMIS"), ("FRSB", "RBI FRSB"), ("FD", "Bank FD"), ("ANN", "Annuity"),
             ("SWP", "Debt SWP"), ("REIT", "REIT/InvIT"), ("GROW", "Growth (equity hybrid)")]
    defaults = [20, 5, 15, 10, 10, 20, 5, 15]
    split = {k: cols[i].number_input(lbl, 0, 100, defaults[i], key=f"sp_{k}") for i, (k, lbl) in enumerate(names)}
    tot = sum(split.values())
    if tot != 100:
        st.warning(f"Split adds to {tot}%. Adjust to 100%.")
    rows, excess = [], 0.0
    for k, lbl in names:
        amt = use_corpus * split[k] / 100
        if k in caps and amt > caps[k]:
            excess += amt - caps[k]
            amt = caps[k]
        rows.append([lbl, amt, R[k]])
    if excess:
        rows[3][1] += excess  # overflow above government caps goes to bank FD
        st.info(f"{short_inr(excess)} is above SCSS/POMIS limits and was moved to Bank FD.")
    inc = pd.DataFrame(rows, columns=["Source", "Amount", "Rate %"])
    inc["Monthly income"] = np.where(inc.Source.str.startswith("Growth"), 0, inc.Amount * inc["Rate %"] / 100 / 12)
    need_m = exp_ret / 12
    got = inc["Monthly income"].sum()
    c1, c2 = st.columns([3, 2])
    with c1:
        f = go.Figure(go.Bar(x=inc.Source, y=inc["Monthly income"], marker_color=BLUES[:len(inc)],
                             text=[short_inr(v) for v in inc["Monthly income"]], textposition="outside"))
        f.add_hline(y=need_m / len(inc), line_dash="dot", line_color=NAVY)
        f.update_layout(title="Monthly income by source (year 1)", yaxis_title="₹ / month")
        show(f, 400)
    with c2:
        st.metric("Fixed monthly income (year 1)", short_inr(got))
        st.metric("Monthly need at retirement", short_inr(need_m))
        gapm = got - need_m
        st.metric("Surplus / gap", short_inr(gapm), "Covered" if gapm >= 0 else "Shortfall", delta_color="normal" if gapm >= 0 else "inverse")
        disp = inc.copy()
        disp["Amount"] = disp.Amount.map(short_inr)
        disp["Monthly income"] = disp["Monthly income"].map(short_inr)
        st.dataframe(disp, hide_index=True, width="stretch")

    w_ret = (inc.Amount * inc["Rate %"] / 100).sum() / max(inc.Amount.sum(), 1)
    bal, w, yrs_list, bals = float(use_corpus), exp_ret, [], []
    for y in range(n + 1):
        yrs_list.append(ret_age + y)
        bals.append(max(bal, 0))
        bal = (bal - w) * (1 + w_ret)
        w *= 1 + infl
    f = go.Figure(go.Scatter(x=yrs_list, y=bals, fill="tozeroy", line=dict(color=ROYAL), fillcolor="rgba(47,128,237,.2)"))
    f.update_layout(title=f"Corpus balance with inflation-rising withdrawals (blended return {w_ret*100:.2f}%)",
                    xaxis_title="Age", yaxis_title="₹")
    show(f, 360)
    lasts = next((yrs_list[i] for i, b in enumerate(bals) if b <= 0), None)
    if lasts:
        st.error(f"Corpus runs out around age {lasts}. Raise the corpus, cut expenses, or move more to the growth bucket.")
    else:
        st.success(f"Corpus lasts beyond age {life}. Remaining: {short_inr(bals[-1])}")
    card("<b>Why this mix:</b> SCSS/POMIS/FRSB give government-backed regular payouts; annuity removes longevity risk "
         "for part of the money; debt SWP is flexible and tax-efficient; a 10-20% growth bucket keeps the corpus "
         "ahead of inflation over 25+ years. Refill the safe bucket from the growth bucket in good market years.")
    st.caption("Interest from SCSS, POMIS, FRSB and FDs is taxable at your slab. Annuity income is taxable. "
               "Check old vs new tax regime. PMVVY is closed to new investors.")


def page_risk():
    banner("Conservative Risk Map", "Likelihood × impact register, portfolio health checks and historical stress tests.")
    t1, t2, t3 = st.tabs(["Risk register", "Portfolio health", "Stress tests"])
    with t1:
        risks = pd.DataFrame([
            ["Equity market crash", 3, 5, "Asset allocation, rebalance yearly"],
            ["Inflation erodes savings", 4, 4, "Keep some equity & gold even when retired"],
            ["Interest-rate fall (lower FD income)", 3, 3, "Lock SCSS/FRSB; ladder FDs"],
            ["Credit default (bonds, NBFC FDs)", 2, 4, "Only AAA / sovereign; no chasing yield"],
            ["Liquidity crunch", 2, 3, "6-month emergency fund in liquid fund"],
            ["Longevity (outliving money)", 3, 5, "Annuity slice + growth bucket"],
            ["Concentration in one stock/sector", 3, 4, "≤10% stock, ≤30% sector caps"],
            ["Currency (rupee depreciation)", 3, 2, "≤10% international funds, gold"],
            ["Regulatory / tax change", 3, 2, "Diversify across products"],
            ["Sequence-of-returns near retirement", 3, 4, "Glide path: cut equity 5 yrs before"],
            ["Fraud / unregulated platforms", 2, 5, "Only SEBI/RBI-registered entities"],
            ["Behavioural panic selling", 4, 4, "Written plan, automatic SIPs"],
        ], columns=["Risk", "Likelihood", "Impact", "Conservative control"])
        risks["Score"] = risks.Likelihood * risks.Impact
        f = go.Figure()
        zz = np.array([[l * i for l in range(1, 6)] for i in range(1, 6)])
        f.add_heatmap(z=zz, x=list(range(1, 6)), y=list(range(1, 6)), showscale=False, opacity=0.55,
                      colorscale=[[0, MIST], [0.4, ICE], [0.7, SKY], [1, NEG]])
        rng = np.random.default_rng(1)
        jx = risks.Likelihood + rng.uniform(-0.3, 0.3, len(risks))
        jy = risks.Impact + rng.uniform(-0.3, 0.3, len(risks))
        f.add_scatter(x=jx, y=jy, mode="markers+text", text=risks.Risk, textposition="top center",
                      textfont=dict(size=10, color=NAVY), marker=dict(size=12, color=NAVY), hovertext=risks["Conservative control"])
        f.update_layout(title="Risk heat map", xaxis_title="Likelihood →", yaxis_title="Impact →")
        show(f, 560)
        st.dataframe(risks.sort_values("Score", ascending=False), hide_index=True, width="stretch")
    with t2:
        if not ss.holdings:
            st.info("Buy some stocks on the Trading Desk to see portfolio health checks.")
        else:
            vals = pd.Series({s: h["qty"] * ltp(s) for s, h in ss.holdings.items()})
            total = vals.sum() + ss.cash
            w = vals / total
            sec_w = w.groupby(UDF.sector).sum()
            rets = ss.prices[vals.index].pct_change().dropna()
            port = (rets * (vals / vals.sum())).sum(axis=1)
            mret = sim50(ss.prices).pct_change().dropna()
            beta = np.cov(port, mret)[0, 1] / mret.var()
            vol = port.std() * np.sqrt(252) * 100
            curve = (1 + port).cumprod()
            mdd = ((curve / curve.cummax()) - 1).min() * 100
            var95 = -np.percentile(port, 5) * vals.sum()
            hhi = ((vals / vals.sum()) ** 2).sum()
            m = st.columns(5)
            m[0].metric("Annual volatility", f"{vol:.1f}%")
            m[1].metric("Beta vs SIM-50", f"{beta:.2f}")
            m[2].metric("Max drawdown (history)", f"{mdd:.1f}%")
            m[3].metric("1-day 95% VaR", short_inr(var95))
            m[4].metric("Effective no. of stocks", f"{1/hhi:.1f}")
            checks = pd.DataFrame([
                ["Largest stock ≤ 10%", f"{w.max()*100:.1f}%", w.max() <= 0.10],
                ["Largest sector ≤ 30%", f"{sec_w.max()*100:.1f}% ({sec_w.idxmax()})", sec_w.max() <= 0.30],
                ["Cash buffer ≥ 10%", f"{ss.cash/total*100:.1f}%", ss.cash / total >= 0.10],
                ["At least 8 stocks", f"{len(vals)}", len(vals) >= 8],
                ["Beta ≤ 1.0", f"{beta:.2f}", beta <= 1.0],
                ["Every holding has a stop-loss", f"{sum(1 for h in ss.holdings.values() if h.get('sl'))}/{len(vals)}",
                 all(h.get("sl") for h in ss.holdings.values())],
            ], columns=["Conservative rule", "Your value", "Pass"])
            checks["Pass"] = checks["Pass"].map({True: "✅ Pass", False: "⚠️ Review"})
            st.dataframe(checks, hide_index=True, width="stretch")
            score = int(checks["Pass"].str.contains("Pass").sum() / len(checks) * 10)
            f = go.Figure(go.Indicator(mode="gauge+number", value=score, title={"text": "Conservative health score /10"},
                                       gauge=dict(axis=dict(range=[0, 10]), bar=dict(color=ROYAL),
                                                  steps=[dict(range=[0, 4], color="#FBD9D0"),
                                                         dict(range=[4, 7], color=ICE),
                                                         dict(range=[7, 10], color=SKY)])))
            show(f, 300)
    with t3:
        alloc = ss.alloc or dict(zip(ASSETS, AGE_GROUPS["31-40"]))
        st.caption("Uses the allocation from Portfolio Builder (or a 31-40 default). Moves are approximate peak-to-trough "
                   "changes in INR terms - illustrative, not exact history.")
        amt = st.number_input("Portfolio size (₹)", 10_000, 100_00_00_000, 25_00_000, step=1_00_000)
        w = np.array([alloc[a] / 100 for a in ASSETS])
        res = (STRESS.values @ w)
        df = pd.DataFrame({"Scenario": STRESS.index, "Portfolio change %": res.round(1),
                           "Change ₹": [short_inr(v / 100 * amt) for v in res]})
        eq_only = STRESS["Equity"].values
        f = go.Figure([go.Bar(name="Your allocation", x=STRESS.index, y=res, marker_color=ROYAL),
                       go.Bar(name="100% equity", x=STRESS.index, y=eq_only, marker_color=ICE)])
        f.update_layout(barmode="group", title="Stress test: diversified vs all-equity", yaxis_title="%")
        show(f, 420)
        st.dataframe(df, hide_index=True, width="stretch")
        worst = res.min()
        st.markdown(f"**Worst case:** {worst:.1f}% ≈ {short_inr(worst/100*amt)}. Ask yourself: could you hold on "
                    f"without selling? If not, lower equity in Portfolio Builder.")


def page_about():
    banner("About & Disclaimer", "What this app is, and what it is not.")
    st.markdown("""
- **Educational simulator.** All prices and global series are **simulated** using a factor model. They are not live NSE/BSE data.
- **Why simulated:** SEBI's circular of 24 May 2024 stops exchanges and intermediaries from sharing real-time prices with
  virtual-trading or fantasy platforms, and SEBI's November 2024 advisory warns against such platforms.
  A public version should use simulated or end-of-day/delayed licensed data and give **no cash rewards**.
- **Not advice.** Allocations, themes and retirement plans are rule-based examples. Talk to a SEBI-registered
  investment adviser before acting.
- **Rates** for small-savings schemes are defaults from the Oct-Dec 2026 quarter and are editable.
""")
    st.caption(f"Session started {datetime.now():%d %b %Y %H:%M}. Built with Streamlit + Plotly.")


ROUTES = dict(zip(PAGES, [page_trading, page_sectors, page_trends, page_global, page_alts,
                          page_builder, page_retirement, page_risk, page_about]))
ROUTES[page]()
