"""
BlueWave - Virtual Trading with LIVE Yahoo Finance data
=======================================================
Team: Aditi Gupta, Prerna Gupta, Vaishali Sarangi, Kavita Srivastava,
      Rutuja Somvanshi, Ranveer Goel

Run:
    pip install streamlit plotly pandas numpy yfinance
    streamlit run bluewave_trading_app.py

Notes
- Market data comes live from Yahoo Finance through the `yfinance` library.
  Yahoo quotes for NSE/BSE can be delayed by a few minutes. Yahoo data is meant
  for personal / educational use.
- Virtual accounts are saved as JSON files in ./bluewave_accounts/.
- On first run the app writes ./.streamlit/config.toml to force a light theme
  (black text on white). Restart the app once after the first run.
- Educational project. Not investment advice.
"""

import json
import re
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from io import StringIO
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import plotly.io as pio
import streamlit as st
import yfinance as yf
from plotly.subplots import make_subplots

# ----------------------------------------------------------------------------
# 0. FORCE LIGHT THEME (so text is always black on white)
# ----------------------------------------------------------------------------
_CFG = Path.cwd() / ".streamlit" / "config.toml"
if not _CFG.exists():
    try:
        _CFG.parent.mkdir(exist_ok=True)
        _CFG.write_text('[theme]\nbase = "light"\nprimaryColor = "#1F5FBF"\n'
                        'backgroundColor = "#FFFFFF"\nsecondaryBackgroundColor = "#EAF2FD"\n'
                        'textColor = "#000000"\n')
    except Exception:
        pass

# ----------------------------------------------------------------------------
# 1. THEME - blue palette, black text
# ----------------------------------------------------------------------------
NAVY, DEEP, ROYAL, AZURE, SKY, ICE, MIST = (
    "#0A1F44", "#123C7A", "#1F5FBF", "#2F80ED", "#56A8F5", "#A9D3FB", "#E8F2FD")
POS, NEG = "#0F9D58", "#D93025"
BLUES = [ROYAL, SKY, NAVY, AZURE, ICE, "#7FB2E5", "#3D5A80", "#98C1D9", DEEP, "#5B8DEF"]
TEAM = ["Aditi Gupta", "Prerna Gupta", "Vaishali Sarangi", "Kavita Srivastava",
        "Rutuja Somvanshi", "Ranveer Goel"]

pio.templates["bluewave"] = go.layout.Template(layout=dict(
    colorway=BLUES, font=dict(family="Inter, Segoe UI, sans-serif", color="#000000", size=13),
    paper_bgcolor="white", plot_bgcolor="white",
    xaxis=dict(gridcolor="#E3ECF7", zerolinecolor="#C9DBF3"),
    yaxis=dict(gridcolor="#E3ECF7", zerolinecolor="#C9DBF3"),
    margin=dict(l=10, r=10, t=45, b=10), hoverlabel=dict(bgcolor="white", font_color="#000")))
pio.templates.default = "plotly_white+bluewave"

st.set_page_config(page_title="BlueWave", page_icon="🌊", layout="wide")

st.markdown(f"""
<style>
.stApp {{background:#FFFFFF;}}
.stApp, .stApp p, .stApp li, .stApp label, .stApp span, .stApp h1, .stApp h2, .stApp h3,
.stApp h4, .stApp h5, .stApp small, .stApp td, .stApp th, .stApp div[data-testid="stMarkdownContainer"],
.stApp div[data-testid="stCaptionContainer"], div[data-testid="stMetricLabel"] *,
div[data-testid="stMetricValue"], div[data-testid="stMetricValue"] * {{color:#000000 !important;}}
div[data-testid="stCaptionContainer"] * {{color:#333333 !important;}}
input, textarea, div[data-baseweb="input"], div[data-baseweb="input"] *, div[data-baseweb="select"] > div,
div[data-baseweb="select"] *, div[data-baseweb="textarea"] {{background:#FFFFFF !important;color:#000 !important;}}
div[data-baseweb="popover"] *, ul[role="listbox"], ul[role="listbox"] * {{background:#FFFFFF !important;color:#000 !important;}}
div[data-testid="stExpander"] details, div[data-testid="stExpander"] summary {{background:#FFFFFF !important;}}
section[data-testid="stSidebar"] {{background: linear-gradient(180deg,{NAVY},{DEEP});}}
section[data-testid="stSidebar"] p, section[data-testid="stSidebar"] label, section[data-testid="stSidebar"] span,
section[data-testid="stSidebar"] h1, section[data-testid="stSidebar"] h2, section[data-testid="stSidebar"] h3,
section[data-testid="stSidebar"] small, section[data-testid="stSidebar"] div[data-testid="stCaptionContainer"] *
{{color:#FFFFFF !important;}}
section[data-testid="stSidebar"] input, section[data-testid="stSidebar"] div[data-baseweb="input"] *
{{color:#000 !important;}}
div[data-testid="stMetricValue"] > div {{font-size:1.45rem !important;}}
div[data-testid="stMetric"] {{background:#FFFFFF;border:1px solid #CFE0F7;border-radius:12px;padding:10px 14px;}}
.bw-top {{font-size:2.1rem;font-weight:800;color:{DEEP} !important;letter-spacing:.5px;margin:-30px 0 6px 0;}}
.bw-top span {{color:{DEEP} !important;}}
.bw-banner {{background:#FFFFFF;border:1px solid #CFE0F7;border-left:6px solid {ROYAL};border-radius:0;
  padding:12px 20px;margin-bottom:14px;}}
.bw-banner h2 {{margin:0;color:#000 !important;}}
.bw-banner p {{margin:2px 0 0 0;color:#222 !important;}}
.bw-card {{background:#FFFFFF;border:1px solid #CFE0F7;border-radius:12px;padding:12px 16px;margin-bottom:10px;}}
.bw-tag {{display:inline-block;background:{MIST};color:{DEEP} !important;border-radius:999px;padding:2px 10px;
  margin:2px;font-size:.78rem;font-weight:600;}}
.bw-member {{background:{MIST};border:1px solid #CFE0F7;border-radius:12px;padding:14px;text-align:center;
  font-weight:600;font-size:1.05rem;}}
.stButton>button, .stDownloadButton>button {{background:{ROYAL};border:0;border-radius:8px;}}
.stButton>button p, .stButton>button span, .stButton>button div {{color:#FFFFFF !important;}}
.stButton>button:hover {{background:{AZURE};}}
.stTabs [data-baseweb="tab"] p {{color:{DEEP} !important;font-weight:600;}}
</style>""", unsafe_allow_html=True)

st.markdown('<div class="bw-top"><span>🌊 BlueWave</span></div>', unsafe_allow_html=True)


def banner(title, subtitle):
    st.markdown(f'<div class="bw-banner"><h2>{title}</h2><p>{subtitle}</p></div>', unsafe_allow_html=True)


def card(html):
    st.markdown(f'<div class="bw-card">{html}</div>', unsafe_allow_html=True)


def tags(items):
    return "".join(f'<span class="bw-tag">{i}</span>' for i in items)


def show(fig, h=None):
    if h:
        fig.update_layout(height=h)
    st.plotly_chart(fig, width="stretch", theme=None)


def inr(x, dec=0):
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return "—"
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
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return "—"
    a, sg = abs(x), "-" if x < 0 else ""
    if a >= 1e7:
        return f"{sg}₹{a/1e7:.2f} Cr"
    if a >= 1e5:
        return f"{sg}₹{a/1e5:.2f} L"
    return inr(x)


# ----------------------------------------------------------------------------
# 2. REFERENCE LISTS (tickers only - all prices come live from Yahoo)
# ----------------------------------------------------------------------------
NIFTY50 = {
    "RELIANCE.NS": ("Reliance Industries", "Energy"), "ONGC.NS": ("ONGC", "Energy"),
    "COALINDIA.NS": ("Coal India", "Energy"), "NTPC.NS": ("NTPC", "Power"), "POWERGRID.NS": ("Power Grid", "Power"),
    "TCS.NS": ("TCS", "IT"), "INFY.NS": ("Infosys", "IT"), "HCLTECH.NS": ("HCL Technologies", "IT"),
    "WIPRO.NS": ("Wipro", "IT"), "TECHM.NS": ("Tech Mahindra", "IT"),
    "HDFCBANK.NS": ("HDFC Bank", "Banking"), "ICICIBANK.NS": ("ICICI Bank", "Banking"),
    "SBIN.NS": ("State Bank of India", "Banking"), "KOTAKBANK.NS": ("Kotak Mahindra Bank", "Banking"),
    "AXISBANK.NS": ("Axis Bank", "Banking"),
    "BAJFINANCE.NS": ("Bajaj Finance", "Financials"), "BAJAJFINSV.NS": ("Bajaj Finserv", "Financials"),
    "SHRIRAMFIN.NS": ("Shriram Finance", "Financials"), "JIOFIN.NS": ("Jio Financial Services", "Financials"),
    "HDFCLIFE.NS": ("HDFC Life", "Financials"), "SBILIFE.NS": ("SBI Life", "Financials"),
    "HINDUNILVR.NS": ("Hindustan Unilever", "FMCG"), "ITC.NS": ("ITC", "FMCG"),
    "NESTLEIND.NS": ("Nestle India", "FMCG"), "TATACONSUM.NS": ("Tata Consumer", "FMCG"),
    "MARUTI.NS": ("Maruti Suzuki", "Auto"), "M&M.NS": ("Mahindra & Mahindra", "Auto"),
    "BAJAJ-AUTO.NS": ("Bajaj Auto", "Auto"), "EICHERMOT.NS": ("Eicher Motors", "Auto"),
    "TMPV.NS": ("Tata Motors Passenger Vehicles", "Auto"),
    "SUNPHARMA.NS": ("Sun Pharma", "Pharma & Health"), "DRREDDY.NS": ("Dr. Reddy's", "Pharma & Health"),
    "CIPLA.NS": ("Cipla", "Pharma & Health"), "APOLLOHOSP.NS": ("Apollo Hospitals", "Pharma & Health"),
    "MAXHEALTH.NS": ("Max Healthcare", "Pharma & Health"),
    "TATASTEEL.NS": ("Tata Steel", "Metals"), "JSWSTEEL.NS": ("JSW Steel", "Metals"),
    "HINDALCO.NS": ("Hindalco", "Metals"),
    "ULTRACEMCO.NS": ("UltraTech Cement", "Materials"), "GRASIM.NS": ("Grasim", "Materials"),
    "ASIANPAINT.NS": ("Asian Paints", "Consumer"), "TITAN.NS": ("Titan", "Consumer"),
    "TRENT.NS": ("Trent", "Consumer"), "ETERNAL.NS": ("Eternal (Zomato)", "Consumer"),
    "INDIGO.NS": ("InterGlobe Aviation", "Consumer"),
    "LT.NS": ("Larsen & Toubro", "Infra & Capital Goods"), "BEL.NS": ("Bharat Electronics", "Infra & Capital Goods"),
    "ADANIENT.NS": ("Adani Enterprises", "Infra & Capital Goods"),
    "ADANIPORTS.NS": ("Adani Ports", "Infra & Capital Goods"),
    "BHARTIARTL.NS": ("Bharti Airtel", "Telecom"),
}
INDICES = {"Nifty 50": "^NSEI", "Sensex": "^BSESN", "Bank Nifty": "^NSEBANK", "India VIX": "^INDIAVIX",
           "USD/INR": "INR=X", "Gold (USD)": "GC=F", "Brent (USD)": "BZ=F"}
SECTOR_IDX = {"Bank": "^NSEBANK", "IT": "^CNXIT", "FMCG": "^CNXFMCG", "Auto": "^CNXAUTO",
              "Pharma": "^CNXPHARMA", "Energy": "^CNXENERGY", "Metal": "^CNXMETAL", "Realty": "^CNXREALTY",
              "Infra": "^CNXINFRA", "PSU Bank": "^CNXPSUBANK", "Media": "^CNXMEDIA",
              "Financial Services": "NIFTY_FIN_SERVICE.NS"}
GLOBAL = {"S&P 500": "^GSPC", "Nasdaq": "^IXIC", "FTSE 100": "^FTSE", "Nikkei 225": "^N225",
          "Hang Seng": "^HSI", "Shanghai": "000001.SS", "US 10Y yield": "^TNX", "US VIX": "^VIX",
          "Brent crude": "BZ=F", "Gold": "GC=F", "USD/INR": "INR=X", "Dollar index": "DX-Y.NYB"}
FACTORS = {"S&P 500": "^GSPC", "Brent crude": "BZ=F", "USD/INR": "INR=X", "US 10Y yield": "^TNX",
           "Shanghai": "000001.SS", "US VIX": "^VIX"}
LISTED_ALTS = {"GOLDBEES.NS": "Gold ETF (Nippon)", "SILVERBEES.NS": "Silver ETF (Nippon)",
               "EMBASSY.NS": "Embassy Office Parks REIT", "MINDSPACE.NS": "Mindspace REIT",
               "BIRET.NS": "Brookfield India REIT", "NXST.NS": "Nexus Select Trust REIT",
               "PGINVIT.NS": "PowerGrid InvIT", "MON100.NS": "Nasdaq 100 ETF (Motilal)",
               "LIQUIDBEES.NS": "Liquid ETF", "GILT5YBEES.NS": "5-yr G-Sec ETF"}

THEMES = [
    dict(name="Defence & capital goods", idx=["Infra"], view="Diversified capital-goods exposure; cap at 5% of equity."),
    dict(name="Banking & credit growth", idx=["Bank", "Financial Services"], view="Large private banks / index ETF."),
    dict(name="AI & digital services", idx=["IT"], view="Large-cap IT via index ETF; avoid hype small caps."),
    dict(name="Rural & mass consumption", idx=["FMCG", "Auto"], view="Defensive core; buy on valuation comfort."),
    dict(name="Energy transition & power", idx=["Energy"], view="Established utilities and InvITs for income."),
    dict(name="Metals & China cycle", idx=["Metal"], view="Cyclical - only small, tactical positions."),
    dict(name="Real estate & housing", idx=["Realty"], view="Rate-sensitive; REITs are the steadier route."),
    dict(name="PSU re-rating", idx=["PSU Bank"], view="Volatile; keep below 5% for conservative investors."),
]

# ----------------------------------------------------------------------------
# 3. LIVE DATA LAYER (Yahoo Finance via yfinance)
# ----------------------------------------------------------------------------
def _naive(idx):
    return idx.tz_localize(None) if getattr(idx, "tz", None) is not None else idx


@st.cache_data(ttl=20, show_spinner=False)
def quote(sym):
    """Live last price, previous close, change %, currency."""
    try:
        t = yf.Ticker(sym)
        fi = t.fast_info
        last, prev = float(fi.last_price), float(fi.previous_close)
        cur = fi.currency or "INR"
        if not np.isfinite(last):
            raise ValueError
    except Exception:
        try:
            h = yf.Ticker(sym).history(period="5d")
            last, prev, cur = float(h.Close.iloc[-1]), float(h.Close.iloc[-2]), "INR"
        except Exception:
            return None
    return dict(last=last, prev=prev, chg=(last / prev - 1) * 100 if prev else 0.0, currency=cur)


@st.cache_data(ttl=120, show_spinner=False)
def history(sym, period="1y", interval="1d"):
    try:
        df = yf.Ticker(sym).history(period=period, interval=interval, auto_adjust=True)
        df.index = _naive(df.index)
        return df
    except Exception:
        return pd.DataFrame()


@st.cache_data(ttl=600, show_spinner=False)
def closes(symbols, period="1y", interval="1d"):
    """Batch close prices for a tuple of tickers -> DataFrame (columns = tickers)."""
    symbols = tuple(symbols)
    try:
        df = yf.download(list(symbols), period=period, interval=interval, auto_adjust=True,
                         progress=False, group_by="column", threads=True)
    except Exception:
        return pd.DataFrame()
    if df is None or df.empty:
        return pd.DataFrame()
    if isinstance(df.columns, pd.MultiIndex):
        c = df["Close"]
    else:
        c = df[["Close"]].rename(columns={"Close": symbols[0]})
    c.index = _naive(c.index)
    return c.dropna(how="all", axis=1).ffill()


@st.cache_data(ttl=3600, show_spinner=False)
def info(sym):
    try:
        return yf.Ticker(sym).info or {}
    except Exception:
        return {}


def infos(symbols):
    with ThreadPoolExecutor(max_workers=8) as ex:
        return dict(zip(symbols, ex.map(info, symbols)))


@st.cache_data(ttl=3600, show_spinner=False)
def quarterly(sym):
    try:
        q = yf.Ticker(sym).quarterly_income_stmt
        rows = [r for r in ["Total Revenue", "Net Income"] if r in q.index]
        return q.loc[rows].T.sort_index() if rows else pd.DataFrame()
    except Exception:
        return pd.DataFrame()


def _parse_news(items):
    out = []
    for it in items or []:
        c = it.get("content", it) if isinstance(it, dict) else {}
        title = c.get("title")
        if not title:
            continue
        link = (c.get("canonicalUrl") or {}).get("url") or (c.get("clickThroughUrl") or {}).get("url") or c.get("link")
        pub = (c.get("provider") or {}).get("displayName") or c.get("publisher") or ""
        d = c.get("pubDate") or c.get("providerPublishTime")
        if isinstance(d, (int, float)):
            d = datetime.fromtimestamp(d).isoformat()
        out.append(dict(title=title, link=link, publisher=pub, date=str(d or "")[:16].replace("T", " ")))
    return out


@st.cache_data(ttl=600, show_spinner=False)
def news(sym):
    try:
        return _parse_news(yf.Ticker(sym).news)
    except Exception:
        return []


@st.cache_data(ttl=600, show_spinner=False)
def news_search(q):
    try:
        return _parse_news(yf.Search(q, max_results=1, news_count=12).news)
    except Exception:
        return []


@st.cache_data(ttl=3600, show_spinner=False)
def search(q):
    try:
        res = yf.Search(q, max_results=12, news_count=0).quotes
    except Exception:
        return []
    return [dict(symbol=r["symbol"], name=r.get("longname") or r.get("shortname") or r["symbol"],
                 exchange=r.get("exchDisp") or r.get("exchange", ""), type=r.get("quoteType", ""))
            for r in res if r.get("symbol")]


@st.cache_data(ttl=86400, show_spinner=False)
def nse_equity_list():
    """Full NSE equity list (2,000+ companies) from NSE's public CSV. Empty if unreachable."""
    try:
        req = urllib.request.Request("https://archives.nseindia.com/content/equities/EQUITY_L.csv",
                                     headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=10) as r:
            df = pd.read_csv(StringIO(r.read().decode("utf-8", "ignore")))
        df.columns = [c.strip() for c in df.columns]
        return {f"{s.strip()}.NS": n.strip() for s, n in zip(df["SYMBOL"], df["NAME OF COMPANY"])}
    except Exception:
        return {}


def fx_inr(cur):
    """Live conversion rate from a quote currency to INR."""
    if cur in (None, "INR"):
        return 1.0
    div = 100.0 if cur in ("GBp", "GBX", "ZAc", "ILA") else 1.0
    base = {"GBp": "GBP", "GBX": "GBP", "ZAc": "ZAR", "ILA": "ILS"}.get(cur, cur)
    q = quote(f"{base}INR=X")
    return q["last"] / div if q else float("nan")


def market_status():
    now = datetime.now(ZoneInfo("Asia/Kolkata"))
    is_open = now.weekday() < 5 and (9, 15) <= (now.hour, now.minute) < (15, 30)
    return is_open, now


def window_ret(df, n):
    n = min(n, len(df) - 1)
    return (df.iloc[-1] / df.iloc[-1 - n] - 1) * 100


def rsi(series, n=14):
    d = series.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn.replace(0, np.nan))


def div_yield(i):
    v = i.get("trailingAnnualDividendYield")
    if v is None and i.get("dividendYield") is not None:
        v = i["dividendYield"] / 100        # Yahoo now reports dividendYield in percent
    return v


# ----------------------------------------------------------------------------
# 4. VIRTUAL ACCOUNT (saved to disk)
# ----------------------------------------------------------------------------
DATA_DIR = Path.cwd() / "bluewave_accounts"
PROFILES = ["Very conservative", "Conservative", "Moderate", "Growth", "Aggressive"]
LIMITS = {"Very conservative": (5, 20), "Conservative": (8, 25), "Moderate": (10, 30),
          "Growth": (15, 35), "Aggressive": (20, 40)}        # max % per stock, per sector
ss = st.session_state


def new_account(capital=10_00_000.0):
    return dict(cash=float(capital), start=float(capital), holdings={}, txns=[], realized=0.0,
                orders=[], profile=None, watch=["^NSEI", "RELIANCE.NS", "TCS.NS", "HDFCBANK.NS"],
                created=datetime.now().isoformat(timespec="seconds"))


def acct_file(name):
    return DATA_DIR / f"{re.sub(r'[^a-z0-9_-]', '_', name.strip().lower()) or 'demo'}.json"


def load_account(name):
    f = acct_file(name)
    if f.exists():
        try:
            return json.loads(f.read_text())
        except Exception:
            pass
    return new_account()


def save_account():
    try:
        DATA_DIR.mkdir(exist_ok=True)
        acct_file(ss.acct_name).write_text(json.dumps(ss.acct, default=str, indent=1))
    except Exception as e:
        st.toast(f"Could not save account: {e}")


def profile():
    return ss.acct.get("profile") or "Conservative"


def charges(value_inr):
    """Approx. delivery charges: brokerage + STT + exchange + GST + stamp duty (~0.12%)."""
    return round(value_inr * 0.0012, 2)


def name_of(sym):
    if sym in NIFTY50:
        return NIFTY50[sym][0]
    return nse_equity_list().get(sym) or info(sym).get("shortName") or sym


def sector_of(sym):
    if sym in NIFTY50:
        return NIFTY50[sym][1]
    return info(sym).get("sector") or "Other"


def execute(sym, side, qty, price, currency, note="Market order"):
    A = ss.acct
    rate = fx_inr(currency)
    if not np.isfinite(rate):
        return False, f"No live FX rate for {currency}."
    value = qty * price * rate
    fee = charges(value)
    if side == "BUY":
        if value + fee > A["cash"]:
            return False, f"Not enough virtual cash. Need {inr(value + fee)}, have {inr(A['cash'])}."
        h = A["holdings"].get(sym, {"qty": 0, "avg_inr": 0.0, "currency": currency, "sl": None,
                                    "name": name_of(sym), "sector": sector_of(sym)})
        h["avg_inr"] = (h["qty"] * h["avg_inr"] + value + fee) / (h["qty"] + qty)
        h["qty"] += qty
        A["holdings"][sym] = h
        A["cash"] -= value + fee
        pnl = 0.0
    else:
        h = A["holdings"].get(sym)
        if not h or h["qty"] < qty:
            return False, "You do not hold that many shares."
        pnl = value - fee - h["avg_inr"] * qty
        A["realized"] += pnl
        A["cash"] += value - fee
        h["qty"] -= qty
        if h["qty"] == 0:
            del A["holdings"][sym]
    A["txns"].append(dict(time=datetime.now().strftime("%Y-%m-%d %H:%M"), symbol=sym, side=side, qty=qty,
                          price=round(price, 2), currency=currency, value_inr=round(value, 2),
                          charges=fee, realized_pnl=round(pnl, 2), note=note))
    save_account()
    return True, f"{side} {qty} × {sym} @ {price:,.2f} {currency} done (charges {inr(fee, 2)})."


def process_orders():
    """Fill pending limit orders and stop-losses at live prices."""
    A, msgs = ss.acct, []
    for o in list(A["orders"]):
        q = quote(o["symbol"])
        if not q:
            continue
        hit = (o["side"] == "BUY" and q["last"] <= o["limit"]) or (o["side"] == "SELL" and q["last"] >= o["limit"])
        if hit:
            ok, m = execute(o["symbol"], o["side"], o["qty"], q["last"], q["currency"], note="Limit order")
            A["orders"].remove(o)
            msgs.append(m if ok else f"Limit order failed: {m}")
    for sym, h in list(A["holdings"].items()):
        if h.get("sl"):
            q = quote(sym)
            if q and q["last"] <= h["sl"]:
                ok, m = execute(sym, "SELL", h["qty"], q["last"], q["currency"], note="Stop-loss")
                msgs.append("Stop-loss triggered: " + m)
    if msgs:
        save_account()
    return msgs


def holdings_table():
    rows = []
    for s, h in ss.acct["holdings"].items():
        q = quote(s)
        last = q["last"] if q else np.nan
        val = h["qty"] * last * fx_inr(h["currency"])
        rows.append(dict(Symbol=s, Name=h.get("name", s), Sector=h.get("sector", "Other"), Qty=h["qty"],
                         **{"Avg cost ₹": round(h["avg_inr"], 2), "LTP": round(last, 2), "Cur": h["currency"],
                            "Day %": round(q["chg"], 2) if q else np.nan, "Value ₹": round(val),
                            "P&L ₹": round(val - h["avg_inr"] * h["qty"]),
                            "P&L %": round((val / (h["avg_inr"] * h["qty"]) - 1) * 100, 2),
                            "Stop-loss": h.get("sl")}))
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------------
# 5. NAVIGATION
# ----------------------------------------------------------------------------
PAGES = ["🏠 Home", "💹 Trading Desk", "🧭 Portfolio Advisor", "📊 Sector Analysis", "📈 Market Trends",
         "🌍 Global News → India", "💎 Alternative Investments", "🏖️ Retirement Planner",
         "🛡️ Risk Map", "ℹ️ About"]
if "nav" not in ss:
    ss.nav = PAGES[0]


def go_to(p):
    ss.nav = p


with st.sidebar:
    st.markdown("## 🌊 BlueWave")
    name = st.text_input("Investor name (your virtual account)", value=ss.get("acct_name", "demo"))
    if ss.get("acct_name") != name:
        ss.acct_name = name
        ss.acct = load_account(name)
    page = st.radio("Navigate", PAGES, key="nav", label_visibility="collapsed")
    st.divider()
    is_open, now = market_status()
    st.markdown(f"**NSE:** {'🟢 Open' if is_open else '🔴 Closed'} · {now:%d %b %H:%M} IST")
    st.markdown(f"**Cash:** {short_inr(ss.acct['cash'])}")
    st.markdown(f"**Risk profile:** {profile()}")
    if st.button("🔄 Refresh live data"):
        st.cache_data.clear()
        st.rerun()
    st.caption("Live data: Yahoo Finance (may be delayed a few minutes).")

for m in process_orders():
    st.toast(m)


def market_strip(auto=True):
    @st.fragment(run_every=30 if auto else None)
    def _strip():
        cols = st.columns(len(INDICES))
        for c, (lbl, t) in zip(cols, INDICES.items()):
            q = quote(t)
            if q:
                v = q["last"]
                c.metric(lbl, f"{v:,.0f}" if v >= 1000 else f"{v:,.2f}", f"{q['chg']:+.2f}%")
            else:
                c.metric(lbl, "—")
    _strip()


# ----------------------------------------------------------------------------
# 6. PAGES
# ----------------------------------------------------------------------------
def page_home():
    banner("Welcome to BlueWave", "Virtual trading with live market data, portfolio advice by risk profile, "
           "and planning tools - all in one place.")
    st.subheader("Our team")
    cols = st.columns(3)
    for i, m in enumerate(TEAM):
        cols[i % 3].markdown(f'<div class="bw-member">👤 {m}</div><br>', unsafe_allow_html=True)
    st.subheader("Live market")
    market_strip()
    st.subheader("Explore the app")
    desc = {
        "💹 Trading Desk": "Buy and sell any Yahoo-listed stock with virtual money at live prices. Company profile and key ratios.",
        "🧭 Portfolio Advisor": "Answer 7 questions. Get a portfolio built for your risk profile and invest it in one click.",
        "📊 Sector Analysis": "Live NSE sector indices: returns, ranking, risk vs return.",
        "📈 Market Trends": "Theme momentum, trend scanner and technical indicators.",
        "🌍 Global News → India": "Live world news and how global markets move Indian sectors.",
        "💎 Alternative Investments": "Gold, REITs, InvITs, G-Secs and more - with live prices.",
        "🏖️ Retirement Planner": "Corpus needed, SIP required and a fixed-income plan.",
        "🛡️ Risk Map": "Risk register, portfolio health checks and stress tests.",
        "ℹ️ About": "Data sources, limits and disclaimer.",
    }
    cols = st.columns(3)
    for i, (p, d) in enumerate(desc.items()):
        with cols[i % 3]:
            card(f"<b>{p}</b><br><small>{d}</small>")
            st.button(f"Open {p.split(' ', 1)[1]}", key=f"go_{i}", on_click=go_to, args=(p,), width="stretch")


def ratio_rows(i):
    """Key investor ratios with plain-English meaning and a conservative check."""
    spec = [
        ("Valuation", "P/E (trailing)", "trailingPE", "x", "Price paid for ₹1 of last year's profit. Lower = cheaper.", lambda v: 0 < v < 25),
        ("Valuation", "P/E (forward)", "forwardPE", "x", "Same, using next year's expected profit.", lambda v: 0 < v < 22),
        ("Valuation", "Price / Book", "priceToBook", "x", "Price vs net assets. Below 3-4 is moderate for most sectors.", lambda v: 0 < v < 4),
        ("Valuation", "EV / EBITDA", "enterpriseToEbitda", "x", "Whole-company value vs operating cash profit. Below 15-18 is fair.", lambda v: 0 < v < 18),
        ("Valuation", "Price / Sales", "priceToSalesTrailing12Months", "x", "Price vs yearly revenue.", lambda v: v < 5),
        ("Profitability", "Return on equity (ROE)", "returnOnEquity", "%", "Profit earned on shareholders' money. Above 15% is strong.", lambda v: v > 0.15),
        ("Profitability", "Return on assets (ROA)", "returnOnAssets", "%", "Profit on all assets. Above 5% is good (banks: above 1%).", lambda v: v > 0.05),
        ("Profitability", "Operating margin", "operatingMargins", "%", "Profit from core business per ₹100 of sales.", lambda v: v > 0.15),
        ("Profitability", "Net profit margin", "profitMargins", "%", "Final profit per ₹100 of sales.", lambda v: v > 0.10),
        ("Financial health", "Debt / Equity", "debtToEquity", "de", "Borrowing vs own capital. Below 1 is safer. (Not useful for banks.)", lambda v: v < 100),
        ("Financial health", "Current ratio", "currentRatio", "x", "Short-term assets vs short-term bills. Above 1.2 is comfortable.", lambda v: v > 1.2),
        ("Growth", "Revenue growth (YoY)", "revenueGrowth", "%", "Sales growth vs same quarter last year.", lambda v: v > 0.08),
        ("Growth", "Earnings growth (YoY)", "earningsGrowth", "%", "Profit growth vs same quarter last year.", lambda v: v > 0.08),
        ("Dividends", "Dividend yield", "_divy", "%", "Yearly cash dividend as % of price.", lambda v: v > 0.01),
        ("Dividends", "Payout ratio", "payoutRatio", "%", "Share of profit paid out. 20-70% is healthy.", lambda v: 0.2 <= v <= 0.7),
        ("Risk", "Beta", "beta", "x", "Movement vs market. Below 1 = less volatile than market.", lambda v: v < 1),
    ]
    rows = []
    for grp, label, key, unit, meaning, ok in spec:
        v = div_yield(i) if key == "_divy" else i.get(key)
        if v is None or (isinstance(v, float) and not np.isfinite(v)):
            rows.append([grp, label, "n/a", meaning, ""])
            continue
        txt = f"{v*100:.1f}%" if unit == "%" else f"{v/100:.2f}" if unit == "de" else f"{v:.2f}"
        rows.append([grp, label, txt, meaning, "✅" if ok(v) else "⚠️"])
    return pd.DataFrame(rows, columns=["Group", "Ratio", "Value", "What it means", "Conservative check"])


def company_panel(sym):
    i = info(sym)
    if not i:
        st.info("Company details are not available from Yahoo for this symbol.")
        return
    st.subheader(f"About {i.get('longName') or i.get('shortName') or sym}")
    c1, c2 = st.columns([3, 2])
    with c1:
        st.markdown(tags([x for x in [i.get("sector"), i.get("industry"), i.get("country"),
                                      i.get("exchange"), i.get("currency")] if x]), unsafe_allow_html=True)
        st.write(i.get("longBusinessSummary") or "No description available.")
        if i.get("website"):
            st.markdown(f"Website: [{i['website']}]({i['website']})")
    with c2:
        cur = i.get("currency", "")
        facts = {
            "Market cap": (short_inr(i["marketCap"] * fx_inr(cur)) if i.get("marketCap") else "n/a"),
            "52-week range": f"{i.get('fiftyTwoWeekLow', 'n/a')} - {i.get('fiftyTwoWeekHigh', 'n/a')} {cur}",
            "EPS (trailing)": i.get("trailingEps", "n/a"),
            "Book value / share": i.get("bookValue", "n/a"),
            "Analyst target (mean)": i.get("targetMeanPrice", "n/a"),
            "Analyst view": str(i.get("recommendationKey", "n/a")).replace("_", " ").title(),
            "Employees": f"{i['fullTimeEmployees']:,}" if i.get("fullTimeEmployees") else "n/a",
        }
        st.dataframe(pd.DataFrame(facts.items(), columns=["Fact", "Value"]).astype(str), hide_index=True, width="stretch")
    rr = ratio_rows(i)
    st.markdown("**Key ratios for investors**")
    st.dataframe(rr, hide_index=True, width="stretch")
    rated = rr[rr["Conservative check"] != ""]
    if len(rated):
        share = (rated["Conservative check"] == "✅").mean()
        verdict = "Strong" if share >= 0.7 else "Mixed" if share >= 0.45 else "Weak"
        st.markdown(f"**Conservative scorecard:** {verdict} - passes {int(share*len(rated))} of {len(rated)} checks. "
                    "Use this to shortlist, then read the annual report.")
    q = quarterly(sym)
    if not q.empty:
        f = go.Figure([go.Bar(x=q.index.astype(str), y=q[c] / 1e7 * (fx_inr(cur) if cur != "INR" else 1), name=c,
                              marker_color=col) for c, col in zip(q.columns, [ROYAL, SKY])])
        f.update_layout(title="Quarterly results (₹ crore)", barmode="group")
        show(f, 320)
    nws = news(sym)
    if nws:
        st.markdown("**Latest news**")
        for n in nws[:6]:
            st.markdown(f"- [{n['title']}]({n['link']}) · *{n['publisher']} {n['date']}*")


def page_trading():
    banner("Trading Desk", f"Trade with virtual money at live Yahoo Finance prices. Guardrails follow your "
           f"risk profile: {profile()} (max {LIMITS[profile()][0]}% per stock, {LIMITS[profile()][1]}% per sector).")
    A = ss.acct
    auto = st.toggle("Auto-refresh live prices every 30 s", value=True)
    market_strip(auto)
    is_open, _ = market_status()
    if not is_open:
        st.info("NSE is closed now. Market orders fill at the last traded price; limit orders wait for live prices.")

    hdf = holdings_table()
    pv = float(hdf["Value ₹"].sum()) if len(hdf) else 0.0
    invested = float((hdf["Avg cost ₹"] * hdf["Qty"]).sum()) if len(hdf) else 0.0
    total = A["cash"] + pv
    m = st.columns(5)
    m[0].metric("Total value", short_inr(total), f"{(total/A['start']-1)*100:+.2f}% since start")
    m[1].metric("Cash", short_inr(A["cash"]))
    m[2].metric("Holdings", short_inr(pv))
    m[3].metric("Unrealised P&L", short_inr(pv - invested))
    m[4].metric("Realised P&L", short_inr(A["realized"]))

    st.subheader("Find a company")
    t1, t2 = st.tabs(["Indian stocks (NSE list)", "Search all of Yahoo Finance"])
    with t1:
        full = nse_equity_list()
        universe = {**{k: v[0] for k, v in NIFTY50.items()}, **full}
        if not full:
            st.caption("Full NSE list not reachable right now - showing Nifty 50. Use the search tab for any other company.")
        opts = list(universe)
        cur = ss.get("sel", "RELIANCE.NS")
        st.selectbox(f"Choose from {len(opts):,} companies (type to search)", opts,
                     index=opts.index(cur) if cur in opts else 0, key="pick",
                     format_func=lambda s: f"{universe[s]} ({s})",
                     on_change=lambda: ss.update(sel=ss.pick))
    with t2:
        qtxt = st.text_input("Company name or ticker (e.g. Apple, Tata Power, 500325.BO, MSFT)")
        if qtxt:
            res = search(qtxt)
            if res:
                labels = [f"{r['name']} · {r['symbol']} · {r['exchange']} · {r['type']}" for r in res]
                k = st.radio("Results", range(len(res)), format_func=lambda j: labels[j])
                if st.button("Select from search"):
                    ss.sel = res[k]["symbol"]
            else:
                st.warning("No match on Yahoo Finance.")
    sym = ss.get("sel", "RELIANCE.NS")

    q = quote(sym)
    if not q:
        st.error(f"No live price for {sym} from Yahoo Finance. Try another symbol.")
        return
    left, right = st.columns([1, 2])
    with left:
        st.subheader("Order ticket")
        st.markdown(f"**{name_of(sym)}** ({sym})")
        st.metric("Live price", f"{q['last']:,.2f} {q['currency']}", f"{q['chg']:+.2f}% today")
        rate = fx_inr(q["currency"])
        if q["currency"] != "INR":
            st.caption(f"1 {q['currency']} = ₹{rate:,.2f} (live). Value is converted to ₹ from your wallet.")
        side = st.radio("Side", ["BUY", "SELL"], horizontal=True)
        otype = st.radio("Order type", ["Market", "Limit"], horizontal=True)
        mode = st.radio("Enter", ["Quantity", "Amount (₹)"], horizontal=True)
        if mode == "Quantity":
            qty = int(st.number_input("Quantity", min_value=1, value=1, step=1))
        else:
            amt = st.number_input("Amount ₹", min_value=100.0, value=10_000.0, step=1000.0)
            qty = int(amt // (q["last"] * rate)) if rate else 0
            st.caption(f"= {qty} shares")
        limit = None
        if otype == "Limit":
            limit = st.number_input(f"Limit price ({q['currency']})", min_value=0.01, value=round(q["last"], 2))
        sl_pct = st.slider("Stop-loss below buy price (%)", 0, 25, 8 if profile() in PROFILES[:2] else 10,
                           help="0 = none. Sells automatically if the live price falls this much.")
        value = qty * (limit or q["last"]) * rate
        st.caption(f"Order value {inr(value)} · est. charges {inr(charges(value), 2)}")
        ack = True
        if side == "BUY" and qty > 0:
            smax, secmax = LIMITS[profile()]
            held = hdf.loc[hdf.Symbol == sym, "Value ₹"].sum() if len(hdf) else 0
            sec = sector_of(sym)
            sec_held = hdf.loc[hdf.Sector == sec, "Value ₹"].sum() if len(hdf) else 0
            w_stock, w_sec = (held + value) / total * 100, (sec_held + value) / total * 100
            beta = info(sym).get("beta")
            if w_stock > smax or w_sec > secmax:
                st.error(f"Guardrail: {sym} would be {w_stock:.1f}% of portfolio (limit {smax}%), "
                         f"{sec} sector {w_sec:.1f}% (limit {secmax}%).")
                ack = st.checkbox("I understand this breaks my risk limits")
            if beta and beta > 1.2 and profile() in PROFILES[:2]:
                st.warning(f"Beta {beta:.2f}: this stock moves more than the market - unusual for a {profile().lower()} investor.")
        if st.button(f"Place {otype.lower()} {side} order", disabled=not ack or qty < 1, width="stretch"):
            if otype == "Market":
                ok, msg = execute(sym, side, qty, q["last"], q["currency"])
                if ok and side == "BUY" and sl_pct:
                    ss.acct["holdings"][sym]["sl"] = round(q["last"] * (1 - sl_pct / 100), 2)
                    save_account()
                (st.success if ok else st.error)(msg)
            else:
                A["orders"].append(dict(id=datetime.now().strftime("%H%M%S%f"), symbol=sym, side=side,
                                        qty=qty, limit=limit, created=datetime.now().strftime("%Y-%m-%d %H:%M")))
                save_account()
                st.success(f"Limit {side} {qty} {sym} @ {limit} placed. It fills when the live price reaches it.")
    with right:
        per = st.radio("Period", ["1D", "5D", "1M", "6M", "1Y", "5Y"], index=4, horizontal=True)
        p, iv = {"1D": ("1d", "5m"), "5D": ("5d", "15m"), "1M": ("1mo", "1d"), "6M": ("6mo", "1d"),
                 "1Y": ("1y", "1d"), "5Y": ("5y", "1wk")}[per]
        d = history(sym, p, iv)
        if d.empty:
            st.warning("No chart data from Yahoo.")
        else:
            f = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.78, 0.22], vertical_spacing=0.03)
            f.add_candlestick(x=d.index, open=d.Open, high=d.High, low=d.Low, close=d.Close, name=sym,
                              increasing_line_color=ROYAL, decreasing_line_color=NEG, row=1, col=1)
            if iv in ("1d", "1wk"):
                for n, col in [(20, SKY), (50, NAVY)]:
                    f.add_scatter(x=d.index, y=d.Close.rolling(n).mean(), name=f"{n}-period avg",
                                  line=dict(color=col, width=1.4), row=1, col=1)
            f.add_bar(x=d.index, y=d.Volume, marker_color=ICE, name="Volume", row=2, col=1)
            f.update_layout(title=f"{sym} · {per} (live from Yahoo)", xaxis_rangeslider_visible=False,
                            showlegend=False)
            show(f, 470)

    st.subheader("Your holdings (live)")
    if len(hdf):
        c1, c2 = st.columns([2, 1])
        c1.dataframe(hdf, hide_index=True, width="stretch")
        sec = hdf.groupby("Sector")["Value ₹"].sum().reset_index()
        sec.loc[len(sec)] = ["Cash", A["cash"]]
        with c2:
            show(px.pie(sec, names="Sector", values="Value ₹", hole=0.55, title="Allocation incl. cash"), 330)
        sell_sym = st.selectbox("Quick sell all of", hdf.Symbol)
        if st.button("Sell entire position"):
            qq = quote(sell_sym)
            ok, msg = execute(sell_sym, "SELL", int(A["holdings"][sell_sym]["qty"]), qq["last"], qq["currency"])
            (st.success if ok else st.error)(msg)
            st.rerun()
    else:
        st.info("No holdings yet. Place a BUY order above, or use Portfolio Advisor to invest a full plan.")
    if A["orders"]:
        st.subheader("Open limit orders")
        st.dataframe(pd.DataFrame(A["orders"]), hide_index=True, width="stretch")
        if st.button("Cancel all open orders"):
            A["orders"] = []
            save_account()
            st.rerun()
    if A["txns"]:
        with st.expander("Transaction history"):
            st.dataframe(pd.DataFrame(A["txns"][::-1]), hide_index=True, width="stretch")
    with st.expander("Reset virtual account"):
        cap = st.number_input("Starting virtual capital (₹)", 10_000, 10_00_00_000, 10_00_000, step=50_000)
        if st.button("Reset account"):
            ss.acct = new_account(cap)
            save_account()
            st.rerun()

    st.divider()
    company_panel(sym)


# ---------------------------- Portfolio Advisor -----------------------------
QUIZ = [
    ("Your age", ["Under 30", "30-40", "41-50", "51-60", "Above 60"], [4, 3, 2, 1, 0]),
    ("When will you need most of this money?", ["Within 1 year", "1-3 years", "3-5 years", "5-10 years", "10+ years"], [0, 1, 2, 3, 4]),
    ("Your income is", ["Irregular / none", "Somewhat stable", "Stable salary or pension", "Stable and growing"], [0, 1, 3, 4]),
    ("If your portfolio fell 20% in a month, you would", ["Sell everything", "Sell some", "Wait", "Buy more"], [0, 1, 3, 4]),
    ("Your investing experience", ["None", "FDs / PPF only", "Mutual funds", "Stocks for 3+ years"], [0, 1, 2, 4]),
    ("Do you have 6 months of expenses saved as an emergency fund?", ["No", "Partly", "Yes"], [0, 1, 3]),
    ("Main goal", ["Protect my money", "Regular income", "Balanced growth", "Maximum growth"], [0, 1, 3, 4]),
]
ALLOC = {  # equity / debt / gold / international / REIT / cash  (%)
    "Very conservative": [15, 55, 10, 0, 5, 15],
    "Conservative": [30, 45, 10, 5, 5, 5],
    "Moderate": [50, 30, 8, 7, 5, 0],
    "Growth": [65, 17, 7, 8, 3, 0],
    "Aggressive": [80, 5, 5, 10, 0, 0],
}
CLASSES = ["Equity", "Debt", "Gold", "International", "REIT", "Cash"]
VEHICLE = {"Debt": "GILT5YBEES.NS", "Gold": "GOLDBEES.NS", "International": "MON100.NS",
           "REIT": "EMBASSY.NS", "Cash": "LIQUIDBEES.NS"}
STOCK_SHARE = {"Very conservative": 0.0, "Conservative": 0.3, "Moderate": 0.4, "Growth": 0.5, "Aggressive": 0.6}


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def screen_nifty50():
    """Score Nifty 50 stocks on live Yahoo fundamentals + 1-year volatility."""
    syms = list(NIFTY50)
    inf = infos(syms)
    px_ = closes(tuple(syms), "1y")
    vol = px_.pct_change().std() * np.sqrt(252) if not px_.empty else pd.Series(dtype=float)
    rows = []
    for s in syms:
        i = inf.get(s, {})
        rows.append(dict(symbol=s, name=NIFTY50[s][0], sector=NIFTY50[s][1], beta=i.get("beta"),
                         roe=i.get("returnOnEquity"), de=i.get("debtToEquity"), pe=i.get("trailingPE"),
                         dy=div_yield(i), margin=i.get("profitMargins"), egrowth=i.get("earningsGrowth"),
                         rgrowth=i.get("revenueGrowth"), vol=vol.get(s, np.nan)))
    return pd.DataFrame(rows)


def score_stocks(df, prof):
    d = df.copy()
    safe = (d.beta.fillna(1) < 0.9).astype(int) + (d.roe.fillna(0) > 0.15).astype(int) \
        + ((d.de.fillna(50) < 60) | d.sector.isin(["Banking", "Financials"])).astype(int) \
        + (d.dy.fillna(0) > 0.01).astype(int) + (d.pe.fillna(99).between(0, 35)).astype(int) \
        + (d.vol.fillna(0.3) < 0.25).astype(int)
    growth = (d.egrowth.fillna(0) > 0.10).astype(int) + (d.rgrowth.fillna(0) > 0.10).astype(int) \
        + (d.roe.fillna(0) > 0.18).astype(int) + (d.margin.fillna(0) > 0.12).astype(int)
    wg = {"Very conservative": 0.0, "Conservative": 0.2, "Moderate": 0.5, "Growth": 0.8, "Aggressive": 1.0}[prof]
    d["score"] = (1 - wg) * safe / 6 * 10 + wg * growth / 4 * 10
    d = d.sort_values("score", ascending=False)
    picks, per_sec = [], {}
    for _, r in d.iterrows():           # max 2 stocks per sector for diversification
        if per_sec.get(r.sector, 0) < 2:
            picks.append(r)
            per_sec[r.sector] = per_sec.get(r.sector, 0) + 1
        if len(picks) == 8:
            break
    return pd.DataFrame(picks)


def page_advisor():
    banner("Portfolio Advisor", "Answer 7 questions. BlueWave builds a portfolio for your risk profile using live "
           "Yahoo data, then you can invest it with virtual money.")
    score = 0
    with st.form("quiz"):
        cols = st.columns(2)
        for k, (qn, opts, pts) in enumerate(QUIZ):
            a = cols[k % 2].radio(qn, opts, index=min(2, len(opts) - 1), key=f"q{k}")
            score += pts[opts.index(a)]
        submitted = st.form_submit_button("Find my risk profile")
    if submitted or ss.acct.get("profile"):
        if submitted:
            maxs = sum(max(p) for _, _, p in QUIZ)
            pct = score / maxs
            prof = PROFILES[min(4, int(pct * 5))]
            if ss.get("q5") == "No":            # no emergency fund -> step down
                prof = PROFILES[max(0, PROFILES.index(prof) - 1)]
            ss.acct["profile"] = prof
            save_account()
        prof = ss.acct["profile"]
        override = st.select_slider("Your risk profile (you can adjust it)", PROFILES, value=prof)
        if override != prof:
            ss.acct["profile"] = prof = override
            save_account()
        st.markdown(f"### Your profile: **{prof}**")
        why = {
            "Very conservative": "Capital safety first. Mostly government bonds, cash and gold; very little equity.",
            "Conservative": "Steady growth with low swings. Debt-heavy, with quality large-cap equity.",
            "Moderate": "Balance of growth and stability. Equity and debt roughly balanced.",
            "Growth": "Long horizon, can handle swings. Equity-led with some debt cushion.",
            "Aggressive": "Long horizon and high tolerance for loss. Mostly equity.",
        }[prof]
        st.write(why)
        if ss.get("q5") in ("No", "Partly"):
            st.warning("First build a 6-month emergency fund in a savings account or liquid fund. "
                       "We moved you one step more conservative.")

        alloc = dict(zip(CLASSES, ALLOC[prof]))
        amount = st.number_input("Amount to invest from your virtual cash (₹)", 10_000.0,
                                 max(10_000.0, float(ss.acct["cash"])), min(5_00_000.0, max(10_000.0, float(ss.acct["cash"]))),
                                 step=10_000.0)
        with st.spinner("Screening Nifty 50 on live fundamentals (first time takes ~30 s)..."):
            scr = screen_nifty50()
        picks = score_stocks(scr, prof)
        eq_stock = alloc["Equity"] * STOCK_SHARE[prof]
        rows = []
        if alloc["Equity"] - eq_stock > 0:
            rows.append(("Equity", "NIFTYBEES.NS", "Nifty 50 ETF", alloc["Equity"] - eq_stock,
                         "Low-cost core: 50 largest Indian companies"))
        for _, r in picks.iterrows():
            if eq_stock <= 0:
                break
            why_s = []
            if r.beta is not None and r.beta < 0.9:
                why_s.append(f"low beta {r.beta:.2f}")
            if r.roe and r.roe > 0.15:
                why_s.append(f"ROE {r.roe*100:.0f}%")
            if r.dy and r.dy > 0.01:
                why_s.append(f"dividend {r.dy*100:.1f}%")
            if r.egrowth and r.egrowth > 0.1:
                why_s.append(f"profit growth {r.egrowth*100:.0f}%")
            rows.append(("Equity", r.symbol, r["name"], eq_stock / len(picks),
                         f"Score {r.score:.1f}/10: " + (", ".join(why_s) or "balanced metrics")))
        for c in ["Debt", "Gold", "International", "REIT", "Cash"]:
            if alloc[c] > 0:
                rows.append((c, VEHICLE[c], LISTED_ALTS.get(VEHICLE[c], VEHICLE[c]), alloc[c],
                             {"Debt": "Government bonds: stability", "Gold": "Hedge against crises and rupee fall",
                              "International": "US tech diversification", "REIT": "Rental income from offices",
                              "Cash": "Liquidity for opportunities"}[c]))
        plan = pd.DataFrame(rows, columns=["Class", "Symbol", "Instrument", "Weight %", "Why"])
        live = [quote(s) for s in plan.Symbol]
        plan["Live price"] = [q["last"] if q else np.nan for q in live]
        plan["Amount ₹"] = plan["Weight %"] / 100 * amount
        plan["Qty"] = (plan["Amount ₹"] // plan["Live price"]).fillna(0).astype(int)
        hist = closes(tuple(plan.Symbol), "1y")
        plan["1Y return %"] = [round(window_ret(hist[s].dropna(), 250), 1) if s in hist and hist[s].notna().sum() > 2
                               else np.nan for s in plan.Symbol]

        c1, c2 = st.columns([1, 2])
        with c1:
            f = go.Figure(go.Pie(labels=list(alloc), values=list(alloc.values()), hole=0.55,
                                 marker=dict(colors=[ROYAL, NAVY, "#C9A227", AZURE, SKY, ICE])))
            f.update_layout(title="Asset allocation")
            show(f, 360)
        with c2:
            st.dataframe(plan.round(2), hide_index=True, width="stretch")
            st.caption("Debt here uses a listed G-Sec ETF so it can be traded virtually. In real life, PPF, EPF and "
                       "bank FDs also fill the debt part.")
        if st.button(f"💹 Invest this plan with {short_inr(amount)} virtual money", width="stretch"):
            done, fails = 0, []
            for _, r in plan.iterrows():
                q = quote(r.Symbol)
                if r.Qty > 0 and q:
                    ok, m = execute(r.Symbol, "BUY", int(r.Qty), q["last"], q["currency"], note=f"Advisor plan ({prof})")
                    if ok:
                        done += 1
                        ss.acct["holdings"][r.Symbol]["sl"] = None if r.Class != "Equity" else round(q["last"] * 0.88, 2)
                    else:
                        fails.append(m)
            save_account()
            st.success(f"Bought {done} instruments. See them on the Trading Desk.")
            for m in fails:
                st.error(m)

        st.subheader("What could this plan do? (based on 5 years of live history)")
        hist5 = closes(tuple(plan.Symbol), "5y")
        if not hist5.empty:
            mret = hist5.resample("ME").last().pct_change().iloc[1:]
            mret = mret.fillna(mret.mean()).fillna(0)
            w = plan.groupby("Symbol")["Weight %"].sum().reindex(mret.columns).fillna(0).values / 100
            port = mret.values @ w
            c = st.columns(3)
            years = c[0].slider("Years", 1, 30, 10)
            sip = c[1].number_input("Monthly SIP added (₹)", 0, 10_00_000, 10_000, step=1000)
            rng = np.random.default_rng(7)
            sims = rng.choice(port, size=(1000, years * 12), replace=True)
            vals = np.full(1000, amount)
            path = [vals.copy()]
            for mth in range(years * 12):
                vals = vals * (1 + sims[:, mth]) + sip
                if (mth + 1) % 12 == 0:
                    path.append(vals.copy())
            path = np.array(path)
            pc = np.percentile(path, [10, 50, 90], axis=1)
            x = list(range(years + 1))
            f = go.Figure()
            f.add_scatter(x=x, y=pc[2], line=dict(color=ICE), name="Good case (90th pct)")
            f.add_scatter(x=x, y=pc[0], line=dict(color=ICE), fill="tonexty", fillcolor="rgba(86,168,245,.2)",
                          name="Poor case (10th pct)")
            f.add_scatter(x=x, y=pc[1], line=dict(color=ROYAL, width=3), name="Median")
            f.update_layout(title="Projected value - resampled from real monthly returns", xaxis_title="Years", yaxis_title="₹")
            show(f, 400)
            c[2].metric("Median value", short_inr(pc[1][-1]), f"invested {short_inr(amount + sip*12*years)}", delta_color="off")
            st.caption(f"Historical: average {port.mean()*1200:.1f}% a year, worst month {port.min()*100:.1f}%. "
                       "Past returns do not guarantee future returns.")


# ------------------------------- Other pages --------------------------------
def page_sectors():
    banner("Sector Analysis", "Live NSE sector indices from Yahoo Finance.")
    c = closes(tuple(SECTOR_IDX.values()) + ("^NSEI",), "1y")
    if c.empty:
        st.error("Could not load sector data from Yahoo.")
        return
    inv = {v: k for k, v in SECTOR_IDX.items()}
    inv["^NSEI"] = "Nifty 50"
    c = c.rename(columns=inv)
    wins = {"1D": 1, "1W": 5, "1M": 21, "3M": 63, "6M": 126, "1Y": 250}
    table = pd.DataFrame({k: window_ret(c, v) for k, v in wins.items()}).round(2)
    c1, c2 = st.columns([3, 2])
    with c1:
        f = go.Figure(go.Heatmap(z=table.values, x=table.columns, y=table.index, colorscale="RdBu", zmid=0,
                                 texttemplate="%{z:.1f}%"))
        f.update_layout(title="Sector returns (%)")
        show(f, 470)
    with c2:
        w = st.selectbox("Rank by", list(wins), index=3)
        r = table[w].sort_values()
        f = go.Figure(go.Bar(x=r.values, y=r.index, orientation="h",
                             marker_color=[NEG if v < 0 else ROYAL for v in r.values]))
        f.update_layout(title=f"{w} ranking", xaxis_title="%")
        show(f, 430)
    sel = st.multiselect("Compare (rebased to 100)", list(c.columns), default=["Nifty 50", "Bank", "IT", "FMCG"])
    if sel:
        n = c[sel] / c[sel].bfill().iloc[0] * 100
        show(px.line(n, title="Relative performance"), 380)
    rets = c.pct_change().dropna()
    rr = pd.DataFrame({"Volatility %": rets.std() * np.sqrt(252) * 100, "1Y return %": table["1Y"]})
    f = px.scatter(rr, x="Volatility %", y="1Y return %", text=rr.index, title="Risk vs return (1 year)")
    f.update_traces(marker=dict(size=15, color=AZURE), textposition="top center")
    show(f, 420)
    st.subheader("Nifty 50 stocks by sector (1-month return)")
    n50 = closes(tuple(NIFTY50), "3mo")
    if not n50.empty:
        r1 = window_ret(n50, 21)
        tm = pd.DataFrame({"symbol": r1.index, "sector": [NIFTY50[s][1] for s in r1.index],
                           "1M %": r1.round(2).values, "size": 1})
        show(px.treemap(tm, path=["sector", "symbol"], values="size", color="1M %",
                        color_continuous_scale="RdBu", color_continuous_midpoint=0), 480)


def page_trends():
    banner("Market Trends", "Theme momentum, trend scanner and indicators - all on live data.")
    t1, t2, t3 = st.tabs(["Theme momentum", "Trend scanner (Nifty 50)", "Indicator deep-dive"])
    with t1:
        c = closes(tuple(SECTOR_IDX.values()), "1y").rename(columns={v: k for k, v in SECTOR_IDX.items()})
        if c.empty:
            st.error("No data.")
        else:
            r3 = window_ret(c, 63)
            sc = [float(np.nanmean([r3.get(i, np.nan) for i in th["idx"]])) for th in THEMES]
            f = go.Figure(go.Bar(x=sc, y=[t["name"] for t in THEMES], orientation="h",
                                 marker_color=[NEG if v < 0 else ROYAL for v in sc]))
            f.update_layout(title="3-month return of linked sector indices (%)")
            show(f, 380)
            for th, s in zip(THEMES, sc):
                card(f"<b>{th['name']}</b> {tags(th['idx'] + [f'3M {s:+.1f}%'])}<br>"
                     f"<small>Conservative way in: {th['view']}</small>")
    with t2:
        p = closes(tuple(NIFTY50), "1y")
        if p.empty:
            st.error("No data.")
        else:
            rows = []
            for s in p.columns:
                x = p[s].dropna()
                if len(x) < 60:
                    continue
                cl, d50, d200 = x.iloc[-1], x.rolling(50).mean().iloc[-1], x.rolling(min(200, len(x))).mean().iloc[-1]
                r = rsi(x).iloc[-1]
                trend = "Uptrend" if cl > d50 > d200 else "Downtrend" if cl < d50 < d200 else "Sideways"
                rows.append(dict(Symbol=s, Name=NIFTY50[s][0], Price=round(cl, 2), Trend=trend, RSI=round(r, 1),
                                 **{"vs 50-DMA %": round((cl / d50 - 1) * 100, 2),
                                    "vs 200-DMA %": round((cl / d200 - 1) * 100, 2),
                                    "From 52w high %": round((cl / x.max() - 1) * 100, 2)},
                                 Signal="Overbought - wait" if r > 70 else "Oversold - research" if r < 30 else "Neutral"))
            sc = pd.DataFrame(rows)
            flt = st.multiselect("Trend", sc.Trend.unique().tolist(), default=sc.Trend.unique().tolist())
            st.dataframe(sc[sc.Trend.isin(flt)], hide_index=True, width="stretch")
            st.caption("Technical signals describe past prices. Use them for timing, not for choosing what to buy.")
    with t3:
        sym = st.text_input("Yahoo symbol", value=ss.get("sel", "RELIANCE.NS"))
        d = history(sym, "1y", "1d")
        if d.empty:
            st.warning("No data for that symbol.")
        else:
            c = d.Close
            ma, sd = c.rolling(20).mean(), c.rolling(20).std()
            macd = c.ewm(span=12).mean() - c.ewm(span=26).mean()
            sig = macd.ewm(span=9).mean()
            f = make_subplots(rows=3, cols=1, shared_xaxes=True, row_heights=[0.55, 0.2, 0.25], vertical_spacing=0.04)
            f.add_scatter(x=c.index, y=ma + 2 * sd, line=dict(color=ICE), name="Upper band", row=1, col=1)
            f.add_scatter(x=c.index, y=ma - 2 * sd, line=dict(color=ICE), fill="tonexty",
                          fillcolor="rgba(169,211,251,.25)", name="Lower band", row=1, col=1)
            f.add_scatter(x=c.index, y=c, line=dict(color=ROYAL, width=2), name="Price", row=1, col=1)
            f.add_scatter(x=c.index, y=rsi(c), line=dict(color=DEEP), name="RSI", row=2, col=1)
            f.add_hline(y=70, line_dash="dot", line_color=NEG, row=2, col=1)
            f.add_hline(y=30, line_dash="dot", line_color=POS, row=2, col=1)
            f.add_bar(x=c.index, y=macd - sig, marker_color=SKY, name="MACD hist", row=3, col=1)
            f.add_scatter(x=c.index, y=macd, line=dict(color=NAVY), name="MACD", row=3, col=1)
            f.update_layout(title=f"{sym}: Bollinger bands, RSI(14), MACD")
            show(f, 620)


NEWS_RULES = [
    (r"fed|powell|rate hike|rate cut|treasury|yield", "US rates", ["Banking", "Realty", "IT"]),
    (r"crude|brent|opec|oil", "Crude oil", ["Energy", "Auto", "FMCG", "Aviation & paints"]),
    (r"dollar|rupee|inr|currency", "Currency", ["IT", "Pharma", "Importers"]),
    (r"china|beijing|stimulus|steel", "China demand", ["Metals", "Chemicals"]),
    (r"tariff|trade war|trade deal|sanction|export", "Trade policy", ["IT", "Pharma", "Auto", "Textiles"]),
    (r"war|conflict|missile|attack|geopolit", "Geopolitics", ["Defence", "Energy", "Gold"]),
    (r"chip|semiconductor|\bai\b|nvidia|data cent", "Tech cycle", ["IT", "Telecom"]),
    (r"fii|fpi|foreign investor|outflow|inflow|emerging market", "Foreign flows", ["Banking", "Large caps"]),
    (r"rbi|repo|inflation|cpi|gdp", "India macro", ["Banking", "Realty", "Auto"]),
    (r"gold|bullion", "Gold", ["Gold ETFs", "Jewellery"]),
]
POS_W = r"rise|rises|gain|jump|surge|rally|cut rates|rate cut|eases|record high|boost|beat|strong|deal"
NEG_W = r"fall|falls|slump|plunge|drop|hike|tariff|war|sanction|weak|sticky|recession|outflow|crash|tumble"


def analyse(h):
    low = h.lower()
    hits = [(ch, secs) for pat, ch, secs in NEWS_RULES if re.search(pat, low)]
    p, n = len(re.findall(POS_W, low)), len(re.findall(NEG_W, low))
    return hits, "Positive" if p > n else "Negative" if n > p else "Neutral"


def page_global():
    banner("Global News → Indian Market", "Live world markets, live news, and measured links to Indian sectors.")
    t1, t2, t3, t4 = st.tabs(["World markets", "Live news tracker", "Shock simulator", "Correlations"])
    g = closes(tuple(GLOBAL.values()), "2y").rename(columns={v: k for k, v in GLOBAL.items()})
    s = closes(tuple(SECTOR_IDX.values()) + ("^NSEI",), "2y").rename(
        columns={**{v: k for k, v in SECTOR_IDX.items()}, "^NSEI": "Nifty 50"})
    with t1:
        cols = st.columns(4)
        for k, (lbl, t) in enumerate(GLOBAL.items()):
            q = quote(t)
            cols[k % 4].metric(lbl, f"{q['last']:,.2f}" if q else "—", f"{q['chg']:+.2f}%" if q else None)
        if not g.empty:
            pick = st.multiselect("Chart (rebased to 100, 1 year)", list(g.columns), default=["S&P 500", "Brent crude", "USD/INR"])
            if pick:
                gg = g[pick].iloc[-250:]
                show(px.line(gg / gg.bfill().iloc[0] * 100), 360)
    with t2:
        items = []
        for t in ["^NSEI", "^GSPC", "BZ=F", "INR=X", "GC=F"]:
            items += news(t)
        items += news_search("India stock market") + news_search("global markets")
        seen, uniq = set(), []
        for n in items:
            if n["title"] not in seen:
                seen.add(n["title"])
                uniq.append(n)
        extra = st.text_input("Add your own headline to analyse")
        if extra:
            uniq.insert(0, dict(title=extra, link=None, publisher="You", date=""))
        if not uniq:
            st.warning("No live news returned by Yahoo right now.")
        for n in uniq[:30]:
            hits, sent = analyse(n["title"])
            col = {"Positive": POS, "Negative": NEG, "Neutral": DEEP}[sent]
            secs = sorted({x for _, sl in hits for x in sl})
            title = f"<a href='{n['link']}' target='_blank'>{n['title']}</a>" if n["link"] else n["title"]
            card(f"<b>{title}</b><br><small>{n['publisher']} {n['date']}</small><br>"
                 f"<span style='color:{col} !important;font-weight:700'>{sent}</span> · "
                 f"Channel: {tags([c for c, _ in hits] or ['Unclassified'])}<br>"
                 f"<small>Indian sectors to watch: {tags(secs) if secs else '—'}</small>")
        st.caption("Sentiment uses a keyword model. News from Yahoo Finance; links open the publisher.")
    with t3:
        if g.empty or s.empty:
            st.error("Not enough live data.")
        else:
            wk_g = g[list(FACTORS)].resample("W-FRI").last()
            fx = wk_g.pct_change() * 100
            fx["US 10Y yield"] = wk_g["US 10Y yield"].diff() * 100       # in basis points
            wk_s = s.resample("W-FRI").last().pct_change() * 100
            df = pd.concat([wk_s, fx], axis=1).dropna()
            X = np.column_stack([np.ones(len(df)), df[list(FACTORS)].values])
            betas, r2 = {}, {}
            for sec in wk_s.columns:
                y = df[sec].values
                b, *_ = np.linalg.lstsq(X, y, rcond=None)
                betas[sec] = b[1:]
                r2[sec] = 1 - ((y - X @ b) ** 2).sum() / ((y - y.mean()) ** 2).sum()
            B = pd.DataFrame(betas, index=list(FACTORS)).T
            st.caption(f"Sensitivities estimated live from {len(df)} weeks of Yahoo data (regression). "
                       "Units: % sector move per 1% factor move (US 10Y: per 1 bp).")
            cols = st.columns(3)
            rng_ = {"S&P 500": 20, "Brent crude": 40, "USD/INR": 10, "US 10Y yield": 100, "Shanghai": 20, "US VIX": 100}
            unit = {"US 10Y yield": "bps"}
            shocks = np.array([cols[k % 3].slider(f"{f} ({unit.get(f, '%')})", -float(rng_[f]), float(rng_[f]), 0.0)
                               for k, f in enumerate(FACTORS)])
            imp = pd.Series(B.values @ shocks, index=B.index).sort_values()
            f = go.Figure(go.Bar(x=imp.values, y=imp.index, orientation="h",
                                 marker_color=[NEG if v < 0 else ROYAL for v in imp.values]))
            f.update_layout(title="Estimated impact on Indian sectors (%)")
            show(f, 420)
            if ss.acct["holdings"]:
                st.caption("Your portfolio impact ≈ Nifty 50 impact × your equity share: "
                           f"{imp.get('Nifty 50', 0):+.2f}%")
            f = go.Figure(go.Heatmap(z=B.values, x=B.columns, y=B.index, colorscale="RdBu", zmid=0, texttemplate="%{z:.2f}"))
            f.update_layout(title="Live sensitivity matrix")
            show(f, 450)
            st.dataframe(pd.Series(r2, name="R² (share of moves explained)").round(2).to_frame().T, width="stretch")
    with t4:
        if not g.empty and not s.empty:
            win = st.slider("Window (weeks)", 12, 100, 52)
            a = s.resample("W-FRI").last().pct_change().iloc[-win:]
            b = g.resample("W-FRI").last().pct_change().iloc[-win:]
            corr = pd.DataFrame({c: a.corrwith(b[c]) for c in b.columns}).round(2)
            f = go.Figure(go.Heatmap(z=corr.values, x=corr.columns, y=corr.index, colorscale="RdBu", zmid=0,
                                     zmin=-1, zmax=1, texttemplate="%{z:.2f}"))
            f.update_layout(title=f"Weekly correlation: Indian sectors vs global markets ({win} weeks)")
            show(f, 480)


ALT = pd.DataFrame([
    ["Gold ETF / Gold fund", 2, 5, 100, "SEBI", "LTCG 12.5% after 12 months", "Yes - 5-10%"],
    ["Sovereign Gold Bond (secondary market)", 2, 3, 7000, "RBI", "Tax-free at maturity; no new issues", "Yes"],
    ["Silver ETF", 3, 5, 100, "SEBI", "LTCG 12.5% after 12 months", "Small (≤3%)"],
    ["REITs", 3, 4, 300, "SEBI", "Distribution break-up taxed differently", "Yes - income"],
    ["InvITs", 3, 3, 100, "SEBI", "Similar to REITs", "Yes - income"],
    ["G-Secs / T-Bills (RBI Retail Direct)", 1, 3, 10000, "RBI", "Interest taxed at slab", "Yes - core"],
    ["RBI Floating Rate Savings Bonds", 1, 1, 1000, "RBI", "Taxable; 7-year lock-in", "Yes - income"],
    ["Corporate bonds (AAA)", 2, 2, 10000, "SEBI", "Taxed at slab", "AAA only"],
    ["International ETFs", 3, 4, 500, "SEBI/RBI", "Taxed as non-equity fund", "≤10% of equity"],
    ["P2P lending", 5, 1, 10000, "RBI", "Taxed at slab; defaults common", "No"],
    ["Crypto assets", 5, 4, 100, "Not a regulated security", "30% + 1% TDS", "No"],
], columns=["Instrument", "Risk (1-5)", "Liquidity (1-5)", "Min ticket ₹", "Regulator", "Tax note", "Conservative fit"])


def page_alts():
    banner("Alternative Investments", "Listed alternatives with live prices, plus a comparison guide.")
    c = closes(tuple(LISTED_ALTS), "1y")
    rows = []
    for s_, n_ in LISTED_ALTS.items():
        q = quote(s_)
        x = c[s_].dropna() if s_ in c else pd.Series(dtype=float)
        rows.append(dict(Symbol=s_, Instrument=n_, **{"Live price ₹": q["last"] if q else np.nan,
                         "Day %": q["chg"] if q else np.nan,
                         "1Y return %": (x.iloc[-1] / x.iloc[0] - 1) * 100 if len(x) > 2 else np.nan,
                         "Volatility %": x.pct_change().std() * np.sqrt(252) * 100 if len(x) > 2 else np.nan}))
    live = pd.DataFrame(rows).round(2)
    st.dataframe(live, hide_index=True, width="stretch")
    ok = live.dropna(subset=["1Y return %", "Volatility %"])
    if len(ok):
        f = px.scatter(ok, x="Volatility %", y="1Y return %", text="Instrument", title="Live risk vs return (1 year)")
        f.update_traces(marker=dict(size=14, color=ROYAL), textposition="top center")
        show(f, 420)
    st.caption("You can buy any of these on the Trading Desk with virtual money.")
    st.subheader("Comparison guide")
    st.dataframe(ALT, hide_index=True, width="stretch")
    card("<b>Conservative rule:</b> keep alternatives at 5-15% of the portfolio. Prefer regulated, listed, liquid "
         "options (gold ETFs, REITs, InvITs, G-Secs). Avoid 'fixed high return' platforms.")


def fv_sip_unit(years, r, step):
    rm, total, amt = (1 + r) ** (1 / 12) - 1, 0.0, 1.0
    for y in range(years):
        for mth in range(12):
            total += amt * (1 + rm) ** ((years - y) * 12 - mth)
        amt *= 1 + step
    return total


def page_retirement():
    banner("Retirement Planner", "Corpus needed, SIP to build it, and a fixed-income plan. Small-savings rates "
           "are Oct-Dec 2026 defaults (editable) - they are not on Yahoo.")
    c = st.columns(4)
    age = c[0].number_input("Current age", 18, 70, 35)
    ret_age = c[1].number_input("Retirement age", age + 1, 75, max(age + 1, 60))
    life = c[2].number_input("Plan till age", ret_age + 1, 100, 85)
    exp = c[3].number_input("Monthly expenses today (₹)", 5000, 10_00_000, 50_000, step=5000)
    c = st.columns(5)
    infl = c[0].slider("Inflation %", 3.0, 9.0, 6.0, 0.5) / 100
    pre = c[1].slider("Return before retirement %", 6.0, 13.0, 10.0, 0.5) / 100
    post = c[2].slider("Return after retirement %", 5.0, 10.0, 7.5, 0.5) / 100
    saved = c[3].number_input("Existing savings (₹)", 0, 50_00_00_000, 5_00_000, step=50_000)
    step = c[4].slider("SIP step-up %/yr", 0, 15, 5) / 100
    buf = st.slider("Safety buffer %", 0, 40, 20) / 100
    yrs, n = ret_age - age, life - ret_age
    e = exp * 12 * (1 + infl) ** yrs
    pv = e * n if abs(post - infl) < 1e-9 else e * (1 - ((1 + infl) / (1 + post)) ** n) / (post - infl) * (1 + post)
    corpus = pv * (1 + buf)
    fvs = saved * (1 + pre) ** yrs
    sip = max(0, corpus - fvs) / fv_sip_unit(yrs, pre, step)
    m = st.columns(4)
    m[0].metric("Monthly expense at retirement", short_inr(e / 12))
    m[1].metric("Corpus needed", short_inr(corpus))
    m[2].metric("Savings will grow to", short_inr(fvs))
    m[3].metric("Starting SIP needed", short_inr(sip))
    st.subheader("Fixed-income plan")
    R = dict(SCSS=8.2, POMIS=7.4, FRSB=8.05, FD=7.0, ANN=6.8, SWP=7.0, REIT=6.5, GROW=10.0)
    with st.expander("Edit rates"):
        rc = st.columns(4)
        for k_, key in enumerate(list(R)):
            R[key] = rc[k_ % 4].number_input(f"{key} %", 0.0, 15.0, R[key], 0.05)
    joint = st.checkbox("Spouse also eligible (doubles SCSS cap; POMIS joint)", value=True)
    caps = {"SCSS": 30_00_000 * (2 if joint else 1), "POMIS": 15_00_000 if joint else 9_00_000}
    use = st.number_input("Corpus to deploy (₹)", 0, 100_00_00_000, int(round(corpus, -5)), step=1_00_000)
    names = [("SCSS", "SCSS"), ("POMIS", "POMIS"), ("FRSB", "RBI FRSB"), ("FD", "Bank FD"), ("ANN", "Annuity"),
             ("SWP", "Debt SWP"), ("REIT", "REIT/InvIT"), ("GROW", "Growth bucket")]
    dflt = [20, 5, 15, 10, 10, 20, 5, 15]
    cols = st.columns(8)
    split = {k: cols[i].number_input(l, 0, 100, dflt[i], key=f"sp{k}") for i, (k, l) in enumerate(names)}
    if sum(split.values()) != 100:
        st.warning(f"Split adds to {sum(split.values())}%. Make it 100%.")
    rows, extra = [], 0.0
    for k, l in names:
        a = use * split[k] / 100
        if k in caps and a > caps[k]:
            extra += a - caps[k]
            a = caps[k]
        rows.append([l, a, R[k]])
    rows[3][1] += extra
    if extra:
        st.info(f"{short_inr(extra)} above SCSS/POMIS limits moved to Bank FD.")
    inc = pd.DataFrame(rows, columns=["Source", "Amount", "Rate %"])
    inc["Monthly income"] = np.where(inc.Source == "Growth bucket", 0, inc.Amount * inc["Rate %"] / 1200)
    got, need = inc["Monthly income"].sum(), e / 12
    c1, c2 = st.columns([3, 2])
    with c1:
        f = go.Figure(go.Bar(x=inc.Source, y=inc["Monthly income"], marker_color=BLUES[:8],
                             text=[short_inr(v) for v in inc["Monthly income"]], textposition="outside"))
        f.update_layout(title="Monthly income by source (year 1)")
        show(f, 380)
    with c2:
        st.metric("Fixed monthly income", short_inr(got))
        st.metric("Monthly need", short_inr(need))
        st.metric("Surplus / gap", short_inr(got - need))
    wr = (inc.Amount * inc["Rate %"] / 100).sum() / max(inc.Amount.sum(), 1)
    bal, w, xs, ys = float(use), e, [], []
    for y in range(n + 1):
        xs.append(ret_age + y)
        ys.append(max(bal, 0))
        bal = (bal - w) * (1 + wr)
        w *= 1 + infl
    f = go.Figure(go.Scatter(x=xs, y=ys, fill="tozeroy", line=dict(color=ROYAL)))
    f.update_layout(title=f"Corpus balance (blended return {wr*100:.2f}%)", xaxis_title="Age")
    show(f, 340)
    end = next((xs[i] for i, b in enumerate(ys) if b <= 0), None)
    (st.error(f"Money runs out around age {end}.") if end else st.success(f"Money lasts beyond age {life}."))


def page_risk():
    banner("Risk Map", f"Risk register, live portfolio health checks and stress tests. Profile: {profile()}.")
    t1, t2, t3 = st.tabs(["Risk register", "Portfolio health (live)", "Stress tests"])
    with t1:
        risks = pd.DataFrame([
            ["Equity market crash", 3, 5, "Asset allocation; rebalance yearly"],
            ["Inflation", 4, 4, "Keep some equity and gold"],
            ["Interest-rate fall", 3, 3, "Lock SCSS/FRSB; ladder FDs"],
            ["Credit default", 2, 4, "Only AAA / government bonds"],
            ["Liquidity crunch", 2, 3, "6-month emergency fund"],
            ["Outliving money", 3, 5, "Annuity slice + growth bucket"],
            ["Concentration", 3, 4, "Stock and sector caps"],
            ["Rupee depreciation", 3, 2, "Gold, ≤10% international"],
            ["Panic selling", 4, 4, "Written plan, automatic SIPs"],
            ["Fraud / unregulated apps", 2, 5, "Only SEBI/RBI-registered entities"],
        ], columns=["Risk", "Likelihood", "Impact", "Control"])
        f = go.Figure()
        f.add_heatmap(z=[[l * i for l in range(1, 6)] for i in range(1, 6)], x=list(range(1, 6)), y=list(range(1, 6)),
                      showscale=False, opacity=0.55, colorscale=[[0, MIST], [0.5, SKY], [1, NEG]])
        j = np.random.default_rng(1).uniform(-0.3, 0.3, (2, len(risks)))
        f.add_scatter(x=risks.Likelihood + j[0], y=risks.Impact + j[1], mode="markers+text", text=risks.Risk,
                      textposition="top center", marker=dict(size=11, color=NAVY), textfont=dict(color="#000"))
        f.update_layout(title="Likelihood × impact", xaxis_title="Likelihood", yaxis_title="Impact")
        show(f, 520)
        st.dataframe(risks, hide_index=True, width="stretch")
    with t2:
        hdf = holdings_table()
        if hdf.empty:
            st.info("Buy something on the Trading Desk or Portfolio Advisor first.")
        else:
            total = hdf["Value ₹"].sum() + ss.acct["cash"]
            w = hdf.set_index("Symbol")["Value ₹"] / total
            secw = hdf.groupby("Sector")["Value ₹"].sum() / total
            px_ = closes(tuple(hdf.Symbol) + ("^NSEI",), "1y")
            r = px_.pct_change().dropna(how="all").fillna(0)
            ww = (hdf.set_index("Symbol")["Value ₹"] / hdf["Value ₹"].sum()).reindex(r.columns).fillna(0)
            port = (r.drop(columns="^NSEI", errors="ignore") * ww.drop("^NSEI", errors="ignore")).sum(axis=1)
            mk = r.get("^NSEI", port)
            beta = np.cov(port, mk)[0, 1] / mk.var() if mk.var() else np.nan
            curve = (1 + port).cumprod()
            m = st.columns(4)
            m[0].metric("Annual volatility", f"{port.std()*np.sqrt(252)*100:.1f}%")
            m[1].metric("Beta vs Nifty", f"{beta:.2f}")
            m[2].metric("Max drawdown (1Y)", f"{((curve/curve.cummax())-1).min()*100:.1f}%")
            m[3].metric("1-day 95% VaR", short_inr(-np.percentile(port, 5) * hdf['Value ₹'].sum()))
            smax, secmax = LIMITS[profile()]
            checks = pd.DataFrame([
                [f"Largest stock ≤ {smax}%", f"{w.max()*100:.1f}%", w.max() * 100 <= smax],
                [f"Largest sector ≤ {secmax}%", f"{secw.max()*100:.1f}% ({secw.idxmax()})", secw.max() * 100 <= secmax],
                ["Cash ≥ 5%", f"{ss.acct['cash']/total*100:.1f}%", ss.acct["cash"] / total >= 0.05],
                ["At least 8 holdings", str(len(hdf)), len(hdf) >= 8],
                ["Beta ≤ 1.0", f"{beta:.2f}", beta <= 1.0],
            ], columns=["Rule", "Yours", "Pass"])
            checks["Pass"] = checks["Pass"].map({True: "✅ Pass", False: "⚠️ Review"})
            st.dataframe(checks, hide_index=True, width="stretch")
    with t3:
        prof = profile()
        alloc = dict(zip(CLASSES, ALLOC[prof]))
        stress = pd.DataFrame({"2008 crisis": [-55, 6, 25, -40, -30, 7], "2013 taper tantrum": [-10, -4, 10, 5, -8, 2],
                               "2020 Covid crash": [-38, 2, 5, -30, -25, 1], "2022 rate shock": [-12, -1, 5, -30, -6, 4]},
                              index=CLASSES).T
        res = stress.values @ np.array([alloc[c] / 100 for c in CLASSES])
        f = go.Figure([go.Bar(name=f"{prof} plan", x=stress.index, y=res, marker_color=ROYAL),
                       go.Bar(name="100% equity", x=stress.index, y=stress["Equity"], marker_color=ICE)])
        f.update_layout(barmode="group", title="Approximate fall in each crisis (%)")
        show(f, 400)
        st.caption("Approximate peak-to-trough moves in INR terms. Illustrative.")


def page_about():
    banner("About BlueWave", "Team project - virtual trading and investment planning.")
    st.markdown("**Team:** " + ", ".join(TEAM))
    st.markdown("""
- **Live data:** Yahoo Finance via the `yfinance` library (prices, charts, company profiles, ratios, news).
  NSE/BSE quotes on Yahoo can be delayed by a few minutes. Yahoo data is for personal and educational use.
- **Company list:** the full NSE equity list (from NSE's public file) plus a search box covering every
  symbol on Yahoo Finance (NSE `.NS`, BSE `.BO`, US, and other exchanges).
- **Virtual money only:** no real orders are placed. Accounts are saved in `bluewave_accounts/`.
- **Not investment advice.** Portfolio suggestions are rule-based examples for learning.
  Speak to a SEBI-registered investment adviser before investing real money.
""")


ROUTES = dict(zip(PAGES, [page_home, page_trading, page_advisor, page_sectors, page_trends, page_global,
                          page_alts, page_retirement, page_risk, page_about]))
ROUTES[page]()
