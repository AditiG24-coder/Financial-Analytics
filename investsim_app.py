"""
InvestSim - Learn. Invest. Compete. Improve.
============================================
A stock-market simulator: virtual money, real listed companies, real (Yahoo Finance) prices.
Team: Aditi Gupta, Prerna Gupta, Vaishali Sarangi, Kavita Srivastava, Rutuja Somvanshi, Ranveer Goel
Faculty guide: Dr. Neha Chhabra

Run locally:
    pip install -r requirements.txt
    streamlit run investsim_app.py

Notes
- Market data comes from Yahoo Finance through `yfinance` (Indian quotes may be delayed a few minutes).
- Virtual accounts are saved as JSON files in ./investsim_accounts/ (one file per investor, many portfolios each).
- On first run the app writes ./.streamlit/config.toml for a light theme. Restart once after the first run.
- Educational project. Virtual money only. Not investment advice.
"""

import json
import time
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
if not _CFG.exists() or "#1F5FBF" in _CFG.read_text(errors="ignore"):
    try:
        _CFG.parent.mkdir(exist_ok=True)
        _CFG.write_text('[theme]\nbase = "light"\nprimaryColor = "#13294B"\n'
                        'backgroundColor = "#FFFFFF"\nsecondaryBackgroundColor = "#F3F6FA"\n'
                        'textColor = "#000000"\n')
    except Exception:
        pass

# ----------------------------------------------------------------------------
# 1. THEME - navy + green (from the InvestSim logo), dark text on light surfaces
# ----------------------------------------------------------------------------
NAVY, DEEP = "#13294B", "#1C3D6E"
ROYAL, AZURE, SKY, ICE, MIST = "#1FAA59", "#16884A", "#7FCFA0", "#CDEBD8", "#EEF6F1"
POS, NEG = "#1FAA59", "#E0352B"
BLUES = [NAVY, ROYAL, "#5B7DB1", SKY, DEEP, "#9DB3D6", "#2E7D5B", "#C9D3E3", "#F2A541", "#8E6BBF"]
TEXT, MUTED, LINE = "#0F1B2D", "#4A5A70", "#E3E9F1"
TEAM = ["Aditi Gupta", "Prerna Gupta", "Vaishali Sarangi", "Kavita Srivastava",
        "Rutuja Somvanshi", "Ranveer Goel"]
TEAM_LINKS = {"Aditi Gupta": "https://www.linkedin.com/in/aditi-gupta-b31b84287/",
              "Prerna Gupta": "https://www.linkedin.com/in/prernagupta9897/",
              "Vaishali Sarangi": "https://www.linkedin.com/in/vaishalisar/",
              "Kavita Srivastava": "https://www.linkedin.com/in/kavita-srivastava-207093286/",
              "Rutuja Somvanshi": None,
              "Ranveer Goel": "https://www.linkedin.com/in/ranveer-goel-772a82176/"}
FACULTY = ("Dr. Neha Chhabra", "https://www.linkedin.com/in/neha-chhabra-roy-5a522938/")

pio.templates["investsim"] = go.layout.Template(layout=dict(
    colorway=BLUES, font=dict(family="Inter, Segoe UI, sans-serif", color=TEXT, size=13),
    paper_bgcolor="white", plot_bgcolor="white",
    xaxis=dict(gridcolor="#EEF2F7", zerolinecolor="#D5DDE8"),
    yaxis=dict(gridcolor="#EEF2F7", zerolinecolor="#D5DDE8"),
    margin=dict(l=10, r=10, t=48, b=10), hoverlabel=dict(bgcolor="white", font_color=TEXT)))
pio.templates.default = "plotly_white+investsim"

st.set_page_config(page_title="InvestSim", page_icon="📈", layout="wide")


NAVY_L, GREEN_L, RED_L = "#13294B", "#1FAA59", "#E0352B"
CYCLE = 5.0          # seconds per loop for the looping version
CANDLES = [  # (x centre, body top, body height, colour)
    (127, 188, 26, GREEN_L), (143, 170, 34, RED_L), (160, 158, 30, RED_L),
    (176, 136, 34, GREEN_L), (193, 112, 36, GREEN_L)]


def _kf(name, frames):
    body = " ".join(f"{p}%{{{css}}}" for p, css in frames)
    return f"@keyframes {name}{{{body}}}"


def logo_css():
    """CSS shared by every logo on the page (inject once)."""
    k = []
    # ring: comet travelling around the ellipse (pathLength = 360)
    k.append(_kf("isOrbit", [(0, "stroke-dashoffset:360"), (100, "stroke-dashoffset:0")]))
    # candles rise one by one (stagger encoded in the keyframes so loops stay in sync)
    for i in range(len(CANDLES)):
        a = 2 + i * 4
        k.append(_kf(f"isCandle{i}", [(0, "transform:scaleY(0);opacity:0"), (a, "transform:scaleY(0);opacity:0"),
                                      (a + 6, "transform:scaleY(1);opacity:1"), (100, "transform:scaleY(1);opacity:1")]))
    # arrows draw towards their own arrowheads (pathLength = 100)
    k.append(_kf("isDraw", [(0, "stroke-dashoffset:100"), (30, "stroke-dashoffset:100"),
                            (52, "stroke-dashoffset:0"), (100, "stroke-dashoffset:0")]))
    k.append(_kf("isHead", [(0, "opacity:0;transform:scale(.4)"), (50, "opacity:0;transform:scale(.4)"),
                            (58, "opacity:1;transform:scale(1)"), (100, "opacity:1;transform:scale(1)")]))
    k.append(_kf("isWord", [(0, "opacity:0;transform:translateY(10px)"), (55, "opacity:0;transform:translateY(10px)"),
                            (68, "opacity:1;transform:translateY(0)"), (100, "opacity:1;transform:translateY(0)")]))
    k.append(_kf("isCycle", [(0, "opacity:1"), (90, "opacity:1"), (97, "opacity:0"), (100, "opacity:0")]))
    k.append(_kf("isSplashOut", [(0, "opacity:1;visibility:visible"), (100, "opacity:0;visibility:hidden")]))
    rules = f"""
.is-logo .orbit {{stroke-dasharray:70 290;animation:isOrbit 3s linear infinite;}}
.is-logo .candle {{transform-box:fill-box;transform-origin:50% 100%;}}
.is-logo .arrow {{stroke-dasharray:100;}}
.is-logo .head {{transform-box:fill-box;transform-origin:50% 50%;}}
.is-logo .word {{transform-box:fill-box;}}
.is-loop .cyc {{animation:isCycle {CYCLE}s linear infinite;}}
.is-loop .arrow {{animation:isDraw {CYCLE}s ease-out infinite;}}
.is-loop .head {{animation:isHead {CYCLE}s ease-out infinite;}}
.is-loop .word {{animation:isWord {CYCLE}s ease-out infinite;}}
.is-once .arrow {{animation:isDraw 3.2s ease-out 1 forwards;}}
.is-once .head {{animation:isHead 3.2s ease-out 1 forwards;}}
.is-once .word {{animation:isWord 3.2s ease-out 1 forwards;}}
.is-static .arrow {{stroke-dashoffset:0;}}
.is-splash {{position:fixed;inset:0;z-index:999999;background:#FFFFFF;display:flex;align-items:center;
  justify-content:center;animation:isSplashOut .6s ease-in 4.2s forwards;pointer-events:none;}}
@media (prefers-reduced-motion: reduce) {{ .is-logo * {{animation:none !important;stroke-dashoffset:0 !important;}} }}
"""
    for i in range(len(CANDLES)):
        rules += (f".is-loop .c{i} {{animation:isCandle{i} {CYCLE}s ease-out infinite;}}\n"
                  f".is-once .c{i} {{animation:isCandle{i} 3.2s ease-out 1 forwards;}}\n")
    return "<style>" + "\n".join(k) + rules + "</style>"


def logo_svg(mode="loop", width=260, uid="a", wordmark=True):
    """mode: 'loop' (repeats), 'once' (plays once, stays), 'static' (only the ring moves)."""
    h = 380 if wordmark else 300
    clip = f"isFront{uid}"
    ring = 'cx="160" cy="150" rx="128" ry="44"'
    candles = ""
    for i, (x, top, ht, col) in enumerate(CANDLES):
        candles += (f'<g class="candle c{i}"><line x1="{x}" y1="{top-10}" x2="{x}" y2="{top+ht+10}" '
                    f'stroke="{col}" stroke-width="2.4" stroke-linecap="round"/>'
                    f'<rect x="{x-5}" y="{top}" width="10" height="{ht}" rx="1.5" fill="{col}"/></g>')
    word = (f'<text class="word" x="160" y="352" text-anchor="middle" font-family="Poppins, Segoe UI, Arial, sans-serif" '
            f'font-weight="800" font-size="56" letter-spacing="-1"><tspan fill="{NAVY_L}">Invest</tspan>'
            f'<tspan fill="{GREEN_L}">Sim</tspan></text>') if wordmark else ""
    return f"""<svg class="is-logo is-{mode}" width="{width}" viewBox="0 0 320 {h}" role="img" aria-label="InvestSim logo"
 xmlns="http://www.w3.org/2000/svg">
<defs><clipPath id="{clip}"><rect x="0" y="150" width="320" height="160"/></clipPath></defs>
<g transform="rotate(-16 160 150)">
  <ellipse {ring} fill="none" stroke="#C9D3E3" stroke-width="3" opacity=".7"/>
  <ellipse class="orbit" {ring} pathLength="360" fill="none" stroke="{GREEN_L}" stroke-width="9" stroke-linecap="round"/>
</g>
<g fill="{NAVY_L}">
  <path d="M104 38 H216 V58 Q200 58 196 66 H124 Q120 58 104 58 Z"/>
  <rect x="134" y="64" width="52" height="172"/>
  <path d="M104 262 H216 V242 Q200 242 196 234 H124 Q120 242 104 242 Z"/>
</g>
<g class="cyc">
  {candles}
  <path class="arrow" pathLength="100" d="M212 152 C 172 200, 124 226, 74 238" fill="none" stroke="{RED_L}"
   stroke-width="11" stroke-linecap="round"/>
  <polygon class="head" points="50,244 73,249 67,226" fill="{RED_L}"/>
  <path class="arrow" pathLength="100" d="M66 222 C 120 150, 190 118, 244 66" fill="none" stroke="{GREEN_L}"
   stroke-width="11" stroke-linecap="round"/>
  <polygon class="head" points="264,46 255,75 236,56" fill="{GREEN_L}"/>
  {word}
</g>
<g transform="rotate(-16 160 150)" clip-path="url(#{clip})">
  <ellipse class="orbit" {ring} pathLength="360" fill="none" stroke="{GREEN_L}" stroke-width="9" stroke-linecap="round"/>
</g>
</svg>"""


def splash_html():
    return f'<div class="is-splash">{logo_svg("once", 340, "splash")}</div>'



st.markdown(logo_css(), unsafe_allow_html=True)
st.markdown(f"""
<style>
.stApp {{background:#F7F9FC;}}
.stApp, .stApp p, .stApp li, .stApp label, .stApp span, .stApp h1, .stApp h2, .stApp h3, .stApp h4, .stApp h5,
.stApp small, .stApp td, .stApp th, .stApp div[data-testid="stMarkdownContainer"],
div[data-testid="stMetricLabel"] *, div[data-testid="stMetricValue"], div[data-testid="stMetricValue"] * {{color:{TEXT} !important;}}
div[data-testid="stCaptionContainer"], div[data-testid="stCaptionContainer"] * {{color:{MUTED} !important;}}
input, textarea, div[data-baseweb="input"], div[data-baseweb="input"] *, div[data-baseweb="select"] > div,
div[data-baseweb="select"] *, div[data-baseweb="textarea"] {{background:#FFFFFF !important;color:{TEXT} !important;}}
div[data-baseweb="popover"] *, ul[role="listbox"], ul[role="listbox"] * {{background:#FFFFFF !important;color:{TEXT} !important;}}
div[data-testid="stMultiSelectTagsContainer"] span[data-tag], div[data-baseweb="select"] [data-baseweb="tag"]
{{background:{MIST} !important;border:1px solid {ICE} !important;}}
div[data-testid="stMultiSelectTagsContainer"] span[data-tag] *, div[data-baseweb="select"] [data-baseweb="tag"] *
{{background:transparent !important;color:{NAVY} !important;fill:{NAVY} !important;}}
div[data-testid="stExpander"] details {{background:#FFFFFF !important;border:1px solid {LINE};border-radius:12px;}}
section[data-testid="stSidebar"] {{background:#FFFFFF;border-right:1px solid {LINE};}}
section[data-testid="stSidebar"] div[role="radiogroup"] label {{padding:6px 10px;border-radius:10px;margin:1px 0;}}
section[data-testid="stSidebar"] div[role="radiogroup"] label:has(input:checked) {{background:{MIST};}}
section[data-testid="stSidebar"] div[role="radiogroup"] label:has(input:checked) p {{color:{AZURE} !important;font-weight:700;}}
div[data-testid="stMetric"] {{background:#FFFFFF;border:1px solid {LINE};border-radius:14px;padding:12px 16px;
  box-shadow:0 1px 2px rgba(19,41,75,.04);}}
div[data-testid="stMetricValue"] > div {{font-size:1.4rem !important;font-weight:700;}}
.bw-banner {{margin:0 0 12px 0;padding:0 0 10px 0;border-bottom:1px solid {LINE};}}
.bw-banner h2 {{margin:0;font-size:1.55rem;color:{NAVY} !important;}}
.bw-banner p {{margin:2px 0 0 0;color:{MUTED} !important;}}
.bw-card, .is-card {{background:#FFFFFF;border:1px solid {LINE};border-radius:14px;padding:14px 18px;margin-bottom:10px;
  box-shadow:0 1px 2px rgba(19,41,75,.04);}}
.is-tile {{height:120px;overflow:hidden;}}
.is-done {{border-color:{ROYAL};background:#F3FBF6;}}
.bw-tag {{display:inline-block;background:{MIST};color:{AZURE} !important;border-radius:999px;padding:2px 10px;
  margin:2px;font-size:.78rem;font-weight:600;}}
.bw-nav {{height:120px;overflow:hidden;}}
.is-member, .bw-member {{background:#FFFFFF;border:1px solid {LINE};border-radius:12px;padding:12px;text-align:center;
  font-weight:600;color:{NAVY} !important;margin-bottom:10px;}}
.is-hero h1 {{font-size:2.2rem;margin:0 0 6px 0;color:{NAVY} !important;line-height:1.15;}}
.is-hero p {{font-size:1.05rem;color:{MUTED} !important;}}
.is-brand {{display:flex;align-items:center;gap:8px;margin:-8px 0 10px 0;}}
.is-brand span.w {{font-weight:800;font-size:1.45rem;letter-spacing:-.5px;color:{NAVY} !important;}}
.is-brand span.w b {{color:{ROYAL} !important;}}
.stButton>button, .stDownloadButton>button, .stFormSubmitButton>button {{background:{NAVY};border:0;border-radius:10px;}}
.stButton>button p, .stButton>button span, .stButton>button div, .stDownloadButton>button *, .stFormSubmitButton>button *
{{color:#FFFFFF !important;}}
.stButton>button:hover, .stDownloadButton>button:hover {{background:{AZURE};}}
.stTabs [data-baseweb="tab"] p {{color:{MUTED} !important;font-weight:600;}}
.stTabs [aria-selected="true"] p {{color:{NAVY} !important;}}
.stTabs [data-baseweb="tab-highlight"] {{background:{ROYAL} !important;transition:all .35s cubic-bezier(.2,.8,.2,1) !important;}}
/* ---------- motion: smooth, playful, never in the way ---------- */
html {{scroll-behavior:smooth;}}
@keyframes isFadeUp {{from {{opacity:0;transform:translateY(14px);}} to {{opacity:1;transform:none;}}}}
@keyframes isPop {{0% {{opacity:0;transform:scale(.94);}} 70% {{transform:scale(1.02);}} 100% {{opacity:1;transform:none;}}}}
@keyframes isShine {{0% {{background-position:0% 50%;}} 50% {{background-position:100% 50%;}} 100% {{background-position:0% 50%;}}}}
@keyframes isPulse {{0%,100% {{box-shadow:0 0 0 0 rgba(31,170,89,.35);}} 50% {{box-shadow:0 0 0 8px rgba(31,170,89,0);}}}}
@media (prefers-reduced-motion: no-preference) {{
  div[data-testid="stElementContainer"], div[data-testid="stHorizontalBlock"] {{animation:isFadeUp .45s cubic-bezier(.2,.8,.2,1) both;}}
  div[data-testid="stHorizontalBlock"] > div:nth-child(2) {{animation:isFadeUp .5s .06s cubic-bezier(.2,.8,.2,1) both;}}
  div[data-testid="stHorizontalBlock"] > div:nth-child(3) {{animation:isFadeUp .5s .12s cubic-bezier(.2,.8,.2,1) both;}}
  div[data-testid="stHorizontalBlock"] > div:nth-child(4) {{animation:isFadeUp .5s .18s cubic-bezier(.2,.8,.2,1) both;}}
  div[data-testid="stHorizontalBlock"] > div:nth-child(n+5) {{animation:isFadeUp .5s .24s cubic-bezier(.2,.8,.2,1) both;}}
  div[data-testid="stMetric"], .is-card, .bw-card, .is-member {{animation:isPop .5s cubic-bezier(.2,.8,.2,1) both;}}
  .is-hero h1 {{background:linear-gradient(90deg,{NAVY},{ROYAL},#5B7DB1,{NAVY});background-size:300% 100%;
    -webkit-background-clip:text;background-clip:text;-webkit-text-fill-color:transparent;color:transparent !important;
    animation:isShine 8s ease-in-out infinite;}}
  .stButton>button:focus-visible {{animation:isPulse 1.6s ease-out infinite;}}
}}
div[data-testid="stMetric"], .is-card, .bw-card, .is-member, div[data-testid="stExpander"] details,
div[data-testid="stPlotlyChart"] {{transition:transform .25s cubic-bezier(.2,.8,.2,1), box-shadow .25s ease, border-color .25s ease;}}
div[data-testid="stMetric"]:hover, .is-card:hover, .bw-card:hover, .is-member:hover {{transform:translateY(-4px);
  box-shadow:0 12px 28px -10px rgba(19,41,75,.28);border-color:{SKY};}}
div[data-testid="stPlotlyChart"] {{border-radius:16px;overflow:hidden;}}
div[data-testid="stPlotlyChart"]:hover {{box-shadow:0 10px 30px -14px rgba(19,41,75,.25);}}
.stButton>button, .stDownloadButton>button, .stFormSubmitButton>button {{border-radius:999px !important;
  background:linear-gradient(135deg,{NAVY} 0%,{DEEP} 60%,{AZURE} 140%) !important;background-size:180% 100% !important;
  transition:transform .18s cubic-bezier(.2,.8,.2,1), box-shadow .25s ease, background-position .4s ease !important;}}
.stButton>button:hover, .stDownloadButton>button:hover, .stFormSubmitButton>button:hover {{transform:translateY(-2px);
  background-position:100% 0 !important;box-shadow:0 10px 22px -8px rgba(31,170,89,.55);}}
.stButton>button:active, .stDownloadButton>button:active {{transform:scale(.96);}}
section[data-testid="stSidebar"] div[role="radiogroup"] label {{transition:background .25s ease, transform .2s ease, padding .2s ease;}}
section[data-testid="stSidebar"] div[role="radiogroup"] label:hover {{background:{MIST};transform:translateX(4px);}}
.stTabs [data-baseweb="tab"] {{transition:color .25s ease, transform .2s ease;}}
.stTabs [data-baseweb="tab"]:hover {{transform:translateY(-2px);}}
input, textarea, div[data-baseweb="select"] > div {{transition:box-shadow .2s ease, border-color .2s ease !important;}}
div[data-baseweb="input"]:focus-within, div[data-baseweb="select"] > div:focus-within {{box-shadow:0 0 0 3px rgba(31,170,89,.18) !important;}}
.bw-tag {{transition:transform .2s ease;}} .bw-tag:hover {{transform:scale(1.06);}}
div[data-testid="stExpander"] summary:hover {{background:{MIST} !important;}}
</style>""", unsafe_allow_html=True)


def banner(title, subtitle):
    st.markdown(f'<div class="bw-banner"><h2>{title}</h2><p>{subtitle}</p></div>', unsafe_allow_html=True)


def card(html):
    st.markdown(f'<div class="bw-card">{html}</div>', unsafe_allow_html=True)


def tags(items):
    return "".join(f'<span class="bw-tag">{i}</span>' for i in items)


def tidy(fig, h, top=96, lift_px=0):
    """Title at the very top, legend in its own row just under it, so the two never overlap."""
    plot_h = max(h - top - 40, 100)
    fig.update_layout(title=dict(y=1, yref="container", yanchor="top", pad=dict(t=12), x=0.01, xanchor="left"),
                      legend=dict(orientation="h", x=0, xanchor="left", yanchor="bottom", y=1 + (8 + lift_px) / plot_h,
                                  bgcolor="rgba(255,255,255,0)"),
                      margin=dict(t=top))
    return fig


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
BANK_STRIP = {"Bank Nifty": "^NSEBANK", "PSU Bank": "^CNXPSUBANK", "Nifty 50": "^NSEI", "India VIX": "^INDIAVIX",
              "USD/INR": "INR=X", "Brent (USD)": "BZ=F"}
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
_YF_PERIODS = ("1d", "5d", "1mo", "3mo", "6mo", "1y", "2y", "5y", "10y", "ytd", "max")


def _yf_period(period):
    """Yahoo accepts only certain periods. Map e.g. '3y' -> fetch '5y' and trim to the last 3 years."""
    if period in _YF_PERIODS:
        return period, None
    m = re.fullmatch(r"(\d+)y", str(period))
    if m:
        n = int(m.group(1))
        fetch = next((f"{v}y" for v in (1, 2, 5, 10) if v >= n), "max")
        return fetch, pd.Timestamp.today().normalize() - pd.DateOffset(years=n)
    return period, None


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
        p, cut_ = _yf_period(period)
        df = yf.Ticker(sym).history(period=p, interval=interval, auto_adjust=True)
        df.index = _naive(df.index)
        return df[df.index >= cut_] if cut_ is not None else df
    except Exception:
        return pd.DataFrame()


@st.cache_data(ttl=600, show_spinner=False)
def closes(symbols, period="1y", interval="1d"):
    """Batch close prices for a tuple of tickers -> DataFrame (columns = tickers)."""
    symbols = tuple(symbols)
    try:
        p, cut_ = _yf_period(period)
        df = yf.download(list(symbols), period=p, interval=interval, auto_adjust=True,
                         progress=False, group_by="column", threads=True)
        if cut_ is not None and df is not None and not df.empty:
            df = df[_naive(df.index) >= cut_]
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


class _NoData(Exception):
    """Raised inside cached functions so that failed Yahoo calls are NOT cached."""


@st.cache_data(ttl=3600, show_spinner=False)
def _info_yahoo(sym):
    for attempt in range(2):
        try:
            i = yf.Ticker(sym).info or {}
        except Exception:
            i = {}
        if len(i) > 5 and (i.get("longName") or i.get("shortName") or i.get("marketCap")):
            return i
        time.sleep(1.0)
    raise _NoData(sym)


def _row(df, keys):
    if df is None or getattr(df, "empty", True):
        return None
    for k in keys:
        if k in df.index:
            r = pd.to_numeric(df.loc[k], errors="coerce").dropna()
            if len(r):
                return r.sort_index(ascending=False)
    return None


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def _info_backup(sym):
    """Rebuild the key facts and ratios from financial statements, price history and fast quote data.
    Used when Yahoo's company-profile service is blocked (common on cloud servers)."""
    t = yf.Ticker(sym)
    out = {"_source": "backup"}
    try:
        fi = t.fast_info
        out.update(currency=fi.currency, marketCap=fi.market_cap, fiftyTwoWeekHigh=fi.year_high,
                   fiftyTwoWeekLow=fi.year_low)
    except Exception:
        pass
    q = quote(sym)
    price = q["last"] if q else None
    try:
        inc, bs = t.income_stmt, t.balance_sheet
    except Exception:
        inc = bs = None
    ni, rev = _row(inc, ["Net Income", "Net Income Common Stockholders"]), _row(inc, ["Total Revenue", "Operating Revenue"])
    opi = _row(inc, ["Operating Income"])
    eq = _row(bs, ["Stockholders Equity", "Common Stock Equity", "Total Equity Gross Minority Interest"])
    ta, debt = _row(bs, ["Total Assets"]), _row(bs, ["Total Debt"])
    ca, cl = _row(bs, ["Current Assets"]), _row(bs, ["Current Liabilities"])
    sh = _row(bs, ["Ordinary Shares Number", "Share Issued"])
    v = lambda r, k=0: float(r.iloc[k]) if r is not None and len(r) > k else None
    div = lambda a, b: a / b if a is not None and b not in (None, 0) else None
    out.update(returnOnEquity=div(v(ni), v(eq)), returnOnAssets=div(v(ni), v(ta)), profitMargins=div(v(ni), v(rev)),
               operatingMargins=div(v(opi), v(rev)), currentRatio=div(v(ca), v(cl)),
               revenueGrowth=div(v(rev), v(rev, 1)) - 1 if div(v(rev), v(rev, 1)) else None)
    if v(ni, 1) and v(ni, 1) > 0 and v(ni) is not None:
        out["earningsGrowth"] = v(ni) / v(ni, 1) - 1
    if debt is not None and v(eq):
        out["debtToEquity"] = v(debt) / v(eq) * 100
    eps, bvps = div(v(ni), v(sh)), div(v(eq), v(sh))
    out.update(trailingEps=eps, bookValue=bvps)
    if price:
        if eps and eps > 0:
            out["trailingPE"] = price / eps
        if bvps and bvps > 0:
            out["priceToBook"] = price / bvps
        if v(sh) and not out.get("marketCap"):
            out["marketCap"] = price * v(sh)
        if v(rev) and out.get("marketCap"):
            out["priceToSalesTrailing12Months"] = out["marketCap"] / v(rev)
    h = history(sym, "1y", "1d")
    if not h.empty:
        out.setdefault("fiftyTwoWeekHigh", float(h.High.max()))
        out.setdefault("fiftyTwoWeekLow", float(h.Low.min()))
        bench = history("^NSEI" if sym.endswith((".NS", ".BO")) else "^GSPC", "1y", "1d")
        if not bench.empty:
            r = pd.concat([h.Close.pct_change(), bench.Close.pct_change()], axis=1).dropna()
            if len(r) > 60 and r.iloc[:, 1].var() > 0:
                out["beta"] = float(np.cov(r.iloc[:, 0], r.iloc[:, 1])[0, 1] / r.iloc[:, 1].var())
    try:
        hit = next((x for x in yf.Search(sym, max_results=5, news_count=0).quotes if x.get("symbol") == sym), {})
        out.update(shortName=hit.get("shortname"), longName=hit.get("longname"),
                   sector=hit.get("sectorDisp") or hit.get("sector"), industry=hit.get("industryDisp") or hit.get("industry"),
                   exchange=hit.get("exchDisp"))
    except Exception:
        pass
    out = {k: val for k, val in out.items() if val is not None}
    if len(out) <= 2:
        raise _NoData(sym)
    return out


def info(sym):
    """Company profile + ratios. Yahoo's profile first; if blocked, a backup built from statements."""
    try:
        return _info_yahoo(sym)
    except Exception:
        pass
    try:
        return _info_backup(sym)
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


def clean_panel(df, frac=0.8, min_rows=20):
    """Line several price/return series up on common dates WITHOUT losing everything to one bad ticker.
    A column with much less data than the best column (e.g. a Yahoo index that returns only a few days)
    is dropped instead of wiping out every row. Returns (clean frame, list of dropped columns)."""
    if df is None or df.empty:
        return pd.DataFrame(), []
    df = df.replace([np.inf, -np.inf], np.nan)
    cnt = df.notna().sum()
    keep = cnt[cnt >= max(min_rows, frac * cnt.max())].index
    dropped = [c for c in df.columns if c not in keep]
    out = df[keep].dropna()
    if len(out) < min_rows and len(keep):                     # still too thin: keep the best-covered half
        best = cnt[keep].sort_values(ascending=False)
        while len(best) > 1 and len(df[best.index].dropna()) < min_rows:
            dropped.append(best.index[-1])
            best = best.iloc[:-1]
        out = df[best.index].dropna()
    return out, dropped


def factor_model(g, s, factors):
    """Weekly regression of each sector/index on global factors.
    Returns betas (rows = sectors, cols = all factors; a factor without data gets 0), R², weeks used, notes."""
    wg = g[[f for f in factors if f in g]].resample("W-FRI").last()
    fx = wg.pct_change(fill_method=None) * 100
    if "US 10Y yield" in wg:
        fx["US 10Y yield"] = wg["US 10Y yield"].diff() * 100        # basis points
    ws = s.resample("W-FRI").last().pct_change(fill_method=None) * 100
    fx_c, f_drop = clean_panel(fx, frac=0.7)
    use_f = [f for f in factors if f in fx_c]
    betas, r2, n_used, s_drop = {}, {}, 0, []
    for sec in ws.columns:
        d = pd.concat([ws[sec], fx_c[use_f]], axis=1).dropna()
        if len(d) < 20 or not use_f:
            s_drop.append(sec)
            continue
        X = np.column_stack([np.ones(len(d)), d[use_f].values])
        y = d[sec].values
        b = np.linalg.lstsq(X, y, rcond=None)[0]
        full = dict.fromkeys(factors, 0.0)
        full.update(dict(zip(use_f, b[1:])))
        betas[sec] = [full[f] for f in factors]
        r2[sec] = 1 - ((y - X @ b) ** 2).sum() / max(((y - y.mean()) ** 2).sum(), 1e-12)
        n_used = max(n_used, len(d))
    B = pd.DataFrame(betas, index=list(factors)).T
    notes = [f"no usable data for {', '.join(map(str, f_drop + [f for f in factors if f not in g]))}"] if (f_drop or any(f not in g for f in factors)) else []
    if s_drop:
        notes.append(f"skipped (too little data): {', '.join(map(str, s_drop))}")
    return B, pd.Series(r2, dtype=float), n_used, notes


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
DATA_DIR = Path.cwd() / "investsim_accounts"
PROFILES = ["Very conservative", "Conservative", "Moderate", "Growth", "Aggressive"]
LIMITS = {"Very conservative": (5, 20), "Conservative": (8, 25), "Moderate": (10, 30),
          "Growth": (15, 35), "Aggressive": (20, 40)}        # max % per stock, per sector
ss = st.session_state


def new_account(capital=10_00_000.0):
    """One portfolio."""
    return dict(cash=float(capital), start=float(capital), holdings={}, txns=[], realized=0.0,
                orders=[], profile=None, flags={}, created=datetime.now().isoformat(timespec="seconds"))


def new_user():
    return {"display": None, "group": "", "active": "Main portfolio", "portfolios": {"Main portfolio": new_account()}}


def acct_file(name):
    return DATA_DIR / f"{re.sub(r'[^a-z0-9_-]', '_', name.strip().lower()) or 'demo'}.json"


def load_user(name):
    f = acct_file(name)
    if f.exists():
        try:
            d = json.loads(f.read_text())
            if "portfolios" not in d:                       # older single-portfolio file
                d = {"display": None, "group": "", "active": "Main portfolio", "portfolios": {"Main portfolio": d}}
            return d
        except Exception:
            pass
    return new_user()


def save_account():
    try:
        ss.user["portfolios"][ss.user["active"]] = ss.acct
        DATA_DIR.mkdir(exist_ok=True)
        acct_file(ss.acct_name).write_text(json.dumps(ss.user, default=str, indent=1))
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
PAGES = ["🏦 Bank Lab", "🧭 Profile & Plan", "🔎 Discover & Trade", "💼 My Portfolio", "🧠 Coach & Compete", "ℹ️ About"]
if ss.get("nav") not in PAGES:                                  # Bank Lab is the hero landing page
    ss.nav = PAGES[0]


def go_to(p):
    ss.nav = p


def guided():
    """Guided mode shows plain-English 'What this tells you' cards; Pro / Research mode keeps pages dense."""
    return ss.get("view_mode", "Guided") == "Guided"


def explain(title, text):
    if guided():
        card(f"💡 <b>What this tells you: {title}</b><br>{text}")


def next_step(label, page, key):
    st.button(f"Next step → {label}", key=key, on_click=go_to, args=(page,), type="primary")


with st.sidebar:
    st.markdown(f'<div class="is-brand">{logo_svg("static", 46, "side", wordmark=False)}'
                '<span class="w">Invest<b>Sim</b></span></div>', unsafe_allow_html=True)
    name = st.text_input("Investor name", value=ss.get("acct_name", "demo"))
    if ss.get("acct_name") != name:
        ss.acct_name = name
        ss.user = load_user(name)
        ss.acct = ss.user["portfolios"][ss.user["active"]]
    pnames = list(ss.user["portfolios"])
    act = st.selectbox("Portfolio", pnames, index=pnames.index(ss.user["active"]))
    if act != ss.user["active"]:
        ss.user["active"] = act
        ss.acct = ss.user["portfolios"][act]
        save_account()
        st.rerun()
    with st.expander("➕ New portfolio"):
        nn = st.text_input("Name", placeholder="e.g. Long-term, High growth, Low risk")
        cap = st.number_input("Virtual money (₹)", 10_000, 10_00_00_000, 10_00_000, step=50_000, key="np_cap")
        if st.button("Create portfolio") and nn.strip() and nn.strip() not in ss.user["portfolios"]:
            ss.user["portfolios"][nn.strip()] = new_account(cap)
            ss.user["active"] = nn.strip()
            ss.acct = ss.user["portfolios"][nn.strip()]
            save_account()
            st.rerun()
    page = st.radio("Navigate", PAGES, key="nav", label_visibility="collapsed")
    st.radio("View mode", ["Guided", "Pro / Research"], key="view_mode", horizontal=True,
             help="Guided adds short plain-English explanations above complex charts. Pro / Research keeps pages dense.")
    st.divider()
    is_open, now = market_status()
    st.markdown(f"**NSE** {'🟢 open' if is_open else '🔴 closed'} · {now:%d %b, %H:%M} IST")
    st.markdown(f"**Cash** {short_inr(ss.acct['cash'])} · **Profile** {profile()}")
    if st.button("🔄 Refresh live data", width="stretch"):
        st.cache_data.clear()
        st.rerun()
    st.caption("Live data: Yahoo Finance (may be delayed a few minutes).")

for m in process_orders():
    st.toast(m)


def market_strip(auto=True, items=None):
    items = items or INDICES

    @st.fragment(run_every=30 if auto else None)
    def _strip():
        cols = st.columns(len(items))
        for c, (lbl, t) in zip(cols, items.items()):
            q = quote(t)
            if q:
                v = q["last"]
                c.metric(lbl, f"{v:,.0f}" if v >= 1000 else f"{v:,.2f}", f"{q['chg']:+.2f}%")
            else:
                c.metric(lbl, "—")
    _strip()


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


@st.cache_data(ttl=7 * 86400, show_spinner=False)
def _wiki_summary(name):
    from urllib.parse import quote as _q
    q = re.sub(r"\b(Limited|Ltd\.?|Inc\.?|Corporation|Corp\.?|PLC)\b", "", name).strip(" .,")
    hdr = {"User-Agent": "InvestSim/1.0 (education project)"}
    req = urllib.request.Request("https://en.wikipedia.org/w/api.php?action=opensearch&limit=1&namespace=0&format=json&search="
                                 + _q(q), headers=hdr)
    with urllib.request.urlopen(req, timeout=8) as r:
        hits = json.loads(r.read())[1]
    if not hits:
        raise _NoData(name)
    req = urllib.request.Request("https://en.wikipedia.org/api/rest_v1/page/summary/" + _q(hits[0].replace(" ", "_")), headers=hdr)
    with urllib.request.urlopen(req, timeout=8) as r:
        js = json.loads(r.read())
    if not js.get("extract"):
        raise _NoData(name)
    return js["extract"], js.get("content_urls", {}).get("desktop", {}).get("page", "")


def wiki_summary(name):
    try:
        return _wiki_summary(name)
    except Exception:
        return None, None


def _num_txt(v, dec=2):
    try:
        return f"{float(v):,.{dec}f}"
    except (TypeError, ValueError):
        return "n/a"


def company_panel(sym):
    i = info(sym)
    if not i:
        st.warning("Yahoo did not send company details just now. Yahoo often limits requests from cloud "
                   "servers - wait a minute and press 🔄 Refresh live data in the sidebar.")
        return
    st.subheader(f"About {i.get('longName') or i.get('shortName') or name_of(sym)}")
    if i.get("_source") == "backup":
        st.caption("Yahoo's company profile was unavailable, so these ratios were calculated from the company's "
                   "latest annual financial statements and live price. The description will appear when Yahoo responds.")
    c1, c2 = st.columns([3, 2])
    with c1:
        st.markdown(tags([x for x in [i.get("sector"), i.get("industry"), i.get("country"),
                                      i.get("exchange"), i.get("currency")] if x]), unsafe_allow_html=True)
        if i.get("longBusinessSummary"):
            st.write(i["longBusinessSummary"])
        else:
            txt, url = wiki_summary(i.get("longName") or i.get("shortName") or name_of(sym))
            if txt:
                st.write(txt)
                st.caption(f"Description from [Wikipedia]({url}) - Yahoo's profile was unavailable.")
            else:
                st.write("Description not available right now.")
        if i.get("website"):
            st.markdown(f"Website: [{i['website']}]({i['website']})")
    with c2:
        cur = i.get("currency", "")
        facts = {
            "Market cap": (short_inr(i["marketCap"] * fx_inr(cur)) if i.get("marketCap") else "n/a"),
            "52-week range": f"{_num_txt(i.get('fiftyTwoWeekLow'))} - {_num_txt(i.get('fiftyTwoWeekHigh'))} {cur}",
            "EPS (trailing)": _num_txt(i.get("trailingEps")),
            "Book value / share": _num_txt(i.get("bookValue")),
            "Analyst target (mean)": _num_txt(i.get("targetMeanPrice")),
            "Analyst view": str(i.get("recommendationKey") or "n/a").replace("_", " ").title(),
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
    st.caption(f"Virtual money, live Yahoo prices. Guardrails follow your risk profile: {profile()} "
               f"(max {LIMITS[profile()][0]}% per stock, {LIMITS[profile()][1]}% per sector).")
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
        cur = ss.get("sel", "BANKBARODA.NS")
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
    sym = ss.get("sel", "BANKBARODA.NS")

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
        ovl = st.multiselect("Moving averages (SMA = simple, EMA = exponential)", OVERLAYS,
                             default=["SMA 20", "SMA 50", "EMA 20"], key="td_ovl")
        p, iv = {"1D": ("1d", "5m"), "5D": ("5d", "15m"), "1M": ("1mo", "1d"), "6M": ("6mo", "1d"),
                 "1Y": ("1y", "1d"), "5Y": ("5y", "1wk")}[per]
        d = history(sym, p, iv)
        if d.empty:
            st.warning("No chart data from Yahoo.")
        else:
            f = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.78, 0.22], vertical_spacing=0.03)
            f.add_candlestick(x=d.index, open=d.Open, high=d.High, low=d.Low, close=d.Close, name=sym,
                              increasing_line_color=ROYAL, decreasing_line_color=NEG, row=1, col=1)
            add_overlays(f, d.Close, ovl)
            f.add_bar(x=d.index, y=d.Volume, marker_color=ICE, name="Volume", row=2, col=1)
            f.update_layout(title=dict(text=f"{sym} · {per} (live from Yahoo)", y=0.98), xaxis_rangeslider_visible=False,
                            legend=dict(orientation="h", yanchor="bottom", y=1.01, x=0), margin=dict(t=95))
            show(f, 470)

    st.divider()
    company_panel(sym)


# ---------------------------- Portfolio Advisor -----------------------------
GOALS = ["Long-term wealth", "Retirement", "House or big purchase", "Child's education", "Emergency fund",
         "Learning how markets work"]
GOAL_NOTE = {
    "Long-term wealth": "Long horizons can ride out market swings, so equity usually plays a bigger role.",
    "Retirement": "Very long horizon at first; the usual approach shifts gradually towards safer assets as the date nears.",
    "House or big purchase": "A fixed date matters: money needed within 3 years is usually kept away from volatile shares.",
    "Child's education": "A fixed date and a fixed need: many plans move money into debt in the last 2-3 years.",
    "Emergency fund": "This money must be there when needed, so it normally sits in savings or liquid funds, not shares.",
    "Learning how markets work": "Use the virtual money freely to test ideas - that is what InvestSim is for.",
}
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


def add_scores(df, prof):
    """Safety score (6 checks) and growth score (4 checks), blended by risk profile -> 0-10."""
    d = df.copy()
    safe = (d.beta.fillna(1) < 0.9).astype(int) + (d.roe.fillna(0) > 0.15).astype(int) \
        + ((d.de.fillna(50) < 60) | d.sector.isin(["Banking", "Financials", "Financial Services", "PSU Bank"])).astype(int) \
        + (d.dy.fillna(0) > 0.01).astype(int) + (d.pe.fillna(99).between(0, 35)).astype(int) \
        + (d.vol.fillna(0.3) < 0.25).astype(int)
    growth = (d.egrowth.fillna(0) > 0.10).astype(int) + (d.rgrowth.fillna(0) > 0.10).astype(int) \
        + (d.roe.fillna(0) > 0.18).astype(int) + (d.margin.fillna(0) > 0.12).astype(int)
    wg = {"Very conservative": 0.0, "Conservative": 0.2, "Moderate": 0.5, "Growth": 0.8, "Aggressive": 1.0}[prof]
    d["score"] = (1 - wg) * safe / 6 * 10 + wg * growth / 4 * 10
    return d.sort_values("score", ascending=False)


def score_stocks(df, prof):
    d = add_scores(df, prof)
    picks, per_sec = [], {}
    for _, r in d.iterrows():           # max 2 stocks per sector for diversification
        if per_sec.get(r.sector, 0) < 2:
            picks.append(r)
            per_sec[r.sector] = per_sec.get(r.sector, 0) + 1
        if len(picks) == 8:
            break
    return pd.DataFrame(picks)


def page_advisor():
    st.caption("Answer 7 questions plus your monthly surplus and main goal. InvestSim builds a portfolio for your "
               "risk profile using live Yahoo data, then you can invest it with virtual money.")
    score = 0
    with st.form("quiz"):
        cols = st.columns(2)
        for k, (qn, opts, pts) in enumerate(QUIZ):
            a = cols[k % 2].radio(qn, opts, index=min(2, len(opts) - 1), key=f"q{k}")
            score += pts[opts.index(a)]
        st.markdown("**About your money and goal**")
        g1, g2 = st.columns(2)
        sip_in = g1.number_input("Monthly investable surplus (₹)", 0, 10_00_000, int(ss.acct.get("sip", 10_000)),
                                 step=1000, help="Money left each month after expenses and EMIs that you could invest.")
        goal_in = g2.selectbox("Primary goal", GOALS, index=GOALS.index(ss.acct.get("goal", GOALS[0]))
                               if ss.acct.get("goal") in GOALS else 0)
        submitted = st.form_submit_button("Find my risk profile")
    if submitted or ss.acct.get("profile"):
        if submitted:
            maxs = sum(max(p) for _, _, p in QUIZ)
            pct = score / maxs
            prof = PROFILES[min(4, int(pct * 5))]
            if ss.get("q5") == "No":            # no emergency fund -> step down
                prof = PROFILES[max(0, PROFILES.index(prof) - 1)]
            ss.acct["profile"] = prof
            ss.acct["sip"], ss.acct["goal"] = int(sip_in), goal_in
            save_account()
        prof = ss.acct["profile"]
        override = st.select_slider("Your risk profile (you can adjust it)", PROFILES, value=prof)
        if override != prof:
            ss.acct["profile"] = prof = override
            save_account()
        st.markdown(f"### Your profile: **{prof}**")
        if ss.acct.get("goal"):
            card(f"<b>Goal:</b> {ss.acct['goal']} · <b>Monthly surplus:</b> {short_inr(ss.acct.get('sip', 0))}<br>"
                 f"<small>{GOAL_NOTE.get(ss.acct['goal'], '')}</small>")
        why = {
            "Very conservative": "Capital safety first. Mostly government bonds, cash and gold; very little equity.",
            "Conservative": "Steady growth with low swings. Debt-heavy, with quality large-cap equity.",
            "Moderate": "Balance of growth and stability. Equity and debt roughly balanced.",
            "Growth": "Long horizon, can handle swings. Equity-led with some debt cushion.",
            "Aggressive": "Long horizon and high tolerance for loss. Mostly equity.",
        }[prof]
        st.write(why)
        profile_advice(prof)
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
            st.success(f"Bought {done} instruments. See them in My Portfolio → Holdings & orders.")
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
            sip = c[1].number_input("Monthly SIP added (₹)", 0, 10_00_000, int(ss.acct.get("sip", 10_000)), step=1000,
                                    help="Starts at your monthly investable surplus from the profile questions.")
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


# --------------------- Advice by risk profile (Advisor) ---------------------
PLAYBOOK = {
    "Very conservative": dict(
        who="Retirees, goals within 1-3 years, first-time investors who cannot accept losses.",
        horizon="1-3 years", expect="6-8% a year", worst="-5% to -8% in a bad year",
        dos=["Keep 6-12 months of expenses in a liquid fund or FD.",
             "Use government-backed options: SCSS, PPF, RBI bonds, G-Sec ETF.",
             "Hold equity only through a Nifty 50 index ETF.",
             "Ladder FDs/bonds so something matures every year."],
        donts=["Small-cap or penny stocks.", "F&O, intraday trading or borrowed money.",
               "'Guaranteed high return' schemes, P2P lending, crypto.",
               "Locking all money in long lock-in products."],
        instruments=["LIQUIDBEES (cash)", "GILT5YBEES (G-Sec)", "SCSS / POMIS / PPF (offline)",
                     "GOLDBEES (about 10%)", "NIFTYBEES (up to 15%)"],
        sip="Monthly SIP mainly into debt; a small SIP into a Nifty 50 ETF.",
        rebalance="Once a year, or when equity moves ±3% from target.",
        sectors="No sector bets. If any, only defensive sectors (FMCG, Pharma) through ETFs.",
        tax="Interest is taxed at your slab rate. PPF is tax-free."),
    "Conservative": dict(
        who="Salaried people with stable income, goals 3-5 years away, low comfort with swings.",
        horizon="3-5 years", expect="7-9% a year", worst="-10% to -15% in a bad year",
        dos=["Make a Nifty 50 ETF the core of your equity.",
             "Add only a few quality large caps: high ROE, low debt, steady dividends.",
             "Put stop-losses of 8-10% on direct stocks.", "Raise your SIP 5-10% every year."],
        donts=["More than 8% in one stock or 25% in one sector.", "Chasing last year's best sector.",
               "Selling in panic during a 10% fall.", "Very high P/E momentum stocks."],
        instruments=["NIFTYBEES", "Quality large caps", "GILT5YBEES", "GOLDBEES", "EMBASSY REIT"],
        sip="SIP into a Nifty 50 ETF plus debt; step it up every year.",
        rebalance="Once a year, or when any asset moves ±5% from target.",
        sectors="Tilt towards defensives (FMCG, Pharma, Power). Use core + satellite with a 30% satellite.",
        tax="Equity held over 1 year: LTCG 12.5% above ₹1.25 lakh a year (Budget 2024 rules - verify)."),
    "Moderate": dict(
        who="Age 30-45, goals 5-10 years away, can watch a 20% fall without selling.",
        horizon="5-10 years", expect="9-11% a year", worst="-18% to -25% in a bad year",
        dos=["Keep equity and debt roughly balanced.", "Mix index ETFs with about 3 stocks per chosen sector.",
             "Read quarterly results of the stocks you own.", "Add 5-10% international equity."],
        donts=["More than 35% in one sector.", "Trying to time the market.", "Investing borrowed money."],
        instruments=["NIFTYBEES", "JUNIORBEES (Next 50)", "Sector baskets", "MON100", "GILT5YBEES", "GOLDBEES"],
        sip="50-60% of the SIP into equity, the rest into debt and gold.",
        rebalance="Every 6-12 months, or at ±5% drift.",
        sectors="Mix core sectors (Banking, IT) with defensives. Keep high-risk sectors under 10%.",
        tax="Book up to ₹1.25 lakh of long-term gains each year to use the tax-free limit."),
    "Growth": dict(
        who="Age 25-40, goals 10+ years away, stable income and some investing experience.",
        horizon="10+ years", expect="10-13% a year", worst="-25% to -35% in a bad year",
        dos=["Lead with equity, keep 15-20% debt as a cushion.", "Add some Next 50 / mid-cap exposure.",
             "Use 3-4 stocks per sector.", "Keep SIPs running in crashes - that is when units are cheap."],
        donts=["More than 50% in one sector.", "Ignoring valuations completely.", "Stopping SIPs in a crash."],
        instruments=["NIFTYBEES", "JUNIORBEES", "Quality mid caps", "MON100", "Sector baskets"],
        sip="Step up the SIP about 10% a year.",
        rebalance="Once a year.",
        sectors="Cyclicals allowed (Auto, Infra, Capital Goods) next to a smaller core.",
        tax="Avoid frequent selling: short-term gains (under 1 year) are taxed at 20%."),
    "Aggressive": dict(
        who="Under 35, 15+ year horizon, high and stable income, can see a 40% fall calmly.",
        horizon="15+ years", expect="11-15% a year (very uneven)", worst="-35% to -50% in a bad year",
        dos=["Mostly equity; sector bets are fine.", "Size positions strictly (max 20% per stock).",
             "Keep the emergency fund separate and untouched.", "Write down why you bought each stock."],
        donts=["Borrowing to invest.", "F&O as a beginner.", "Averaging down on losers without a reason."],
        instruments=["Direct stocks", "Mid/small-cap index ETFs", "Sector ETFs", "MON100"],
        sip="High equity SIP with 10-15% yearly step-up.",
        rebalance="Once a year; trim any stock above 20%.",
        sectors="High-risk sectors (Metal, Realty, PSU Bank) only as small satellites.",
        tax="Short-term gains taxed at 20% - long holding periods save tax."),
}


def profile_advice(prof):
    p = PLAYBOOK[prof]
    st.markdown("#### Advice for your profile")
    c1, c2, c3 = st.columns(3)
    with c1:
        card(f"<b>Suitable for</b><br><small>{p['who']}</small><br><br><b>Horizon:</b> {p['horizon']}<br>"
             f"<b>Typical long-run return:</b> {p['expect']}<br><b>Possible fall:</b> {p['worst']}")
    with c2:
        card("<b>✅ Do</b><ul>" + "".join(f"<li><small>{x}</small></li>" for x in p["dos"]) + "</ul>")
    with c3:
        card("<b>⛔ Avoid</b><ul>" + "".join(f"<li><small>{x}</small></li>" for x in p["donts"]) + "</ul>")
    c1, c2 = st.columns(2)
    with c1:
        card(f"<b>Where to invest</b><br>{tags(p['instruments'])}<br><br><b>SIP plan:</b> {p['sip']}<br>"
             f"<b>Rebalance:</b> {p['rebalance']}")
    with c2:
        card(f"<b>Sector approach</b><br><small>{p['sectors']}</small><br><br><b>Tax tip</b><br><small>{p['tax']}</small>")
    st.button("🧱 Build a sector portfolio (My Portfolio → Build by sector)", on_click=go_to, args=("💼 My Portfolio",))


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def profile_stats():
    """Each profile's allocation run on 5 years of live monthly prices of its ETFs."""
    veh = {"Equity": "NIFTYBEES.NS", **VEHICLE}
    c = closes(tuple(veh.values()), "5y")
    if c.empty:
        return pd.DataFrame()
    m = c.resample("ME").last().pct_change().iloc[1:]
    m = m.fillna(m.mean()).fillna(0)
    rows = []
    for prof, al in ALLOC.items():
        w = np.array([al[CLASSES.index(k)] / 100 for k in veh])
        sym = list(veh.values())
        r = m.reindex(columns=sym).fillna(0).values @ w
        roll12 = pd.Series(r).add(1).rolling(12).apply(np.prod, raw=True).sub(1)
        rows.append({"Profile": prof, "Return / yr %": round(((1 + r).prod() ** (12 / len(r)) - 1) * 100, 1),
                     "Volatility %": round(r.std() * np.sqrt(12) * 100, 1),
                     "Worst 12 months %": round(roll12.min() * 100, 1),
                     "Worst month %": round(r.min() * 100, 1)})
    return pd.DataFrame(rows)


def compare_profiles():
    st.divider()
    st.subheader("Compare all 5 risk profiles")
    mp = pd.DataFrame(ALLOC, index=CLASSES).T
    f = go.Figure([go.Bar(name=c, x=mp.index, y=mp[c], marker_color=col)
                   for c, col in zip(CLASSES, [ROYAL, NAVY, "#C9A227", AZURE, SKY, ICE])])
    f.update_layout(barmode="stack", title="Suggested allocation by profile (%)", yaxis_title="%")
    show(f, 380)
    stats = profile_stats()
    if not stats.empty:
        st.markdown("**How each profile did over the last 5 years** (live Yahoo prices of the ETFs used)")
        st.dataframe(stats, hide_index=True, width="stretch")
        st.caption("Past results only. They show the trade-off: more equity = higher return and deeper falls.")
    for prof in PROFILES:
        p = PLAYBOOK[prof]
        with st.expander(f"{prof}: {p['horizon']}, {p['expect']}"):
            st.markdown(f"**Suitable for:** {p['who']}")
            st.markdown("**Do:** " + " · ".join(p["dos"]))
            st.markdown("**Avoid:** " + " · ".join(p["donts"]))
            st.markdown("**Where to invest:** " + ", ".join(p["instruments"]))
            st.markdown(f"**SIP:** {p['sip']}  \n**Rebalance:** {p['rebalance']}  \n**Sectors:** {p['sectors']}")




# -------------------------- Sector Portfolio Builder ------------------------
# sector -> (category, sector ETF on NSE or None, liquid constituent stocks)
SECTOR_BOOK = {
    "Banking": ("Core", "BANKBEES.NS", ["HDFCBANK", "ICICIBANK", "KOTAKBANK", "AXISBANK", "SBIN", "INDUSINDBK", "FEDERALBNK", "BANKBARODA"]),
    "Financial Services": ("Core", "FINIETF.NS", ["BAJFINANCE", "BAJAJFINSV", "SHRIRAMFIN", "CHOLAFIN", "HDFCLIFE", "SBILIFE", "ICICIGI", "JIOFIN"]),
    "IT": ("Core", "ITBEES.NS", ["TCS", "INFY", "HCLTECH", "WIPRO", "TECHM", "LTIM", "PERSISTENT", "COFORGE"]),
    "FMCG": ("Defensive", "FMCGIETF.NS", ["HINDUNILVR", "ITC", "NESTLEIND", "BRITANNIA", "TATACONSUM", "DABUR", "MARICO", "GODREJCP"]),
    "Pharma & Healthcare": ("Defensive", "PHARMABEES.NS", ["SUNPHARMA", "DRREDDY", "CIPLA", "DIVISLAB", "LUPIN", "TORNTPHARM", "APOLLOHOSP", "MAXHEALTH"]),
    "Power & Utilities": ("Defensive", None, ["NTPC", "POWERGRID", "TATAPOWER", "NHPC", "JSWENERGY", "GAIL"]),
    "Telecom": ("Defensive", None, ["BHARTIARTL", "INDUSTOWER", "TATACOMM"]),
    "Auto": ("Cyclical", "AUTOBEES.NS", ["MARUTI", "M&M", "BAJAJ-AUTO", "EICHERMOT", "TMPV", "HEROMOTOCO", "TVSMOTOR", "BOSCHLTD"]),
    "Energy (Oil & Gas)": ("Cyclical", None, ["RELIANCE", "ONGC", "BPCL", "IOC", "COALINDIA", "PETRONET"]),
    "Infra & Capital Goods": ("Cyclical", "INFRABEES.NS", ["LT", "BEL", "HAL", "SIEMENS", "ABB", "CGPOWER", "BHEL"]),
    "Consumer & Retail": ("Cyclical", None, ["TITAN", "ASIANPAINT", "TRENT", "DMART", "HAVELLS", "VOLTAS", "DIXON"]),
    "Cement & Materials": ("Cyclical", None, ["ULTRACEMCO", "GRASIM", "SHREECEM", "AMBUJACEM", "PIDILITIND"]),
    "Metals": ("High risk", "METALIETF.NS", ["TATASTEEL", "JSWSTEEL", "HINDALCO", "VEDL", "SAIL", "NMDC"]),
    "Realty": ("High risk", None, ["DLF", "GODREJPROP", "OBEROIRLTY", "PRESTIGE", "LODHA", "PHOENIXLTD"]),
    "PSU Bank": ("High risk", "PSUBNKBEES.NS", ["SBIN", "BANKBARODA", "PNB", "CANBK", "UNIONBANK", "INDIANB"]),
}
NSE_IND_MAP = {"Information Technology": "IT", "Fast Moving Consumer Goods": "FMCG", "Healthcare": "Pharma & Healthcare",
               "Automobile and Auto Components": "Auto", "Oil Gas & Consumable Fuels": "Energy (Oil & Gas)",
               "Power": "Power & Utilities", "Metals & Mining": "Metals", "Realty": "Realty",
               "Capital Goods": "Infra & Capital Goods", "Construction": "Infra & Capital Goods",
               "Telecommunication": "Telecom", "Consumer Durables": "Consumer & Retail",
               "Consumer Services": "Consumer & Retail", "Construction Materials": "Cement & Materials",
               "Financial Services": "Financial Services"}
CAT_COLOR = {"Index core": DEEP, "Core": ROYAL, "Defensive": SKY, "Cyclical": NAVY, "High risk": "#E4572E"}
RULES = {  # min sectors, max % per sector, max % per high-risk sector, stocks per sector, core share, stop-loss %
    "Very conservative": dict(min_sec=5, max_sec=20, risky=0, n=0, core=0.80, sl=8),
    "Conservative": dict(min_sec=4, max_sec=25, risky=5, n=2, core=0.70, sl=10),
    "Moderate": dict(min_sec=3, max_sec=35, risky=10, n=3, core=0.50, sl=12),
    "Growth": dict(min_sec=2, max_sec=50, risky=50, n=4, core=0.30, sl=15),
    "Aggressive": dict(min_sec=1, max_sec=100, risky=100, n=5, core=0.0, sl=0),
}


@st.cache_data(ttl=86400, show_spinner=False)
def nifty500():
    """NSE's official Nifty 500 list with industry. Empty if NSE is unreachable."""
    try:
        req = urllib.request.Request("https://archives.nseindia.com/content/indices/ind_nifty500list.csv",
                                     headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=10) as r:
            df = pd.read_csv(StringIO(r.read().decode("utf-8", "ignore")))
        df.columns = [c.strip() for c in df.columns]
        return df[["Company Name", "Industry", "Symbol"]]
    except Exception:
        return pd.DataFrame()


def sector_members(sector, extended):
    syms = [f"{s}.NS" for s in SECTOR_BOOK[sector][2]]
    if extended:
        n5 = nifty500()
        if not n5.empty:
            for _, r in n5.iterrows():
                sec = NSE_IND_MAP.get(r["Industry"])
                if sec == "Financial Services" and "BANK" in str(r["Company Name"]).upper():
                    sec = "Banking"
                if sec == sector and f"{r['Symbol']}.NS" not in syms:
                    syms.append(f"{r['Symbol']}.NS")
    return syms[:20]


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def fundamentals(syms, sector):
    syms = list(syms)
    inf = infos(syms)
    px_ = closes(tuple(syms), "1y")
    vol = px_.pct_change().std() * np.sqrt(252) if not px_.empty else pd.Series(dtype=float)
    rows = []
    for s in syms:
        i = inf.get(s, {})
        if not i and s not in vol:
            continue
        rows.append(dict(symbol=s, name=i.get("shortName") or s.replace(".NS", ""), sector=sector,
                         beta=i.get("beta"), roe=i.get("returnOnEquity"), de=i.get("debtToEquity"),
                         pe=i.get("trailingPE"), dy=div_yield(i), margin=i.get("profitMargins"),
                         egrowth=i.get("earningsGrowth"), rgrowth=i.get("revenueGrowth"), vol=vol.get(s, np.nan)))
    return pd.DataFrame(rows)


def cap_weights(w, caps):
    """Scale weights to sum to <= 1 while respecting per-key caps (water-filling)."""
    w = {k: max(0.0, v) for k, v in w.items()}
    tot = sum(w.values()) or 1.0
    w = {k: v / tot for k, v in w.items()}
    for _ in range(50):
        over = [k for k in w if w[k] > caps[k] + 1e-9]
        if not over:
            break
        excess = sum(w[k] - caps[k] for k in over)
        for k in over:
            w[k] = caps[k]
        free = [k for k in w if w[k] < caps[k] - 1e-9]
        if not free:
            break
        base = sum(w[k] for k in free)
        for k in free:
            w[k] += excess * (w[k] / base if base > 0 else 1 / len(free))
    return w


def why_line(r):
    bits = []
    if pd.notna(r.get("roe")) and r["roe"] > 0.15:
        bits.append(f"ROE {r['roe']*100:.0f}%")
    if pd.notna(r.get("beta")) and r["beta"] < 0.9:
        bits.append(f"low beta {r['beta']:.2f}")
    if pd.notna(r.get("de")) and r["de"] < 60:
        bits.append("low debt")
    if pd.notna(r.get("dy")) and r["dy"] > 0.01:
        bits.append(f"dividend {r['dy']*100:.1f}%")
    if pd.notna(r.get("egrowth")) and r["egrowth"] > 0.1:
        bits.append(f"profit growth {r['egrowth']*100:.0f}%")
    if pd.notna(r.get("vol")):
        bits.append(f"volatility {r['vol']*100:.0f}%")
    return f"Score {r['score']:.1f}/10: " + (", ".join(bits) or "balanced metrics")


def sector_instruments(sector, budget, prof, extended):
    """Instruments and weights (fractions of `budget`) inside one sector."""
    R = RULES[prof]
    cat, etf, _ = SECTOR_BOOK[sector]
    out = []
    etf_ok = etf is not None and quote(etf) is not None
    if prof == "Very conservative" and etf_ok:
        return [(etf, f"{sector} ETF", "ETF", budget, "Whole sector in one low-cost fund")]
    n = R["n"] or 2
    etf_part = 0.5 if (prof == "Conservative" and etf_ok) else 0.0
    if etf_part:
        out.append((etf, f"{sector} ETF", "ETF", budget * etf_part, "Broad sector base for stability"))
    f = fundamentals(tuple(sector_members(sector, extended)), sector)
    if f.empty:
        if etf_ok and not etf_part:
            out.append((etf, f"{sector} ETF", "ETF", budget, "Stock data unavailable - using sector ETF"))
        return out
    top = add_scores(f, prof).head(n)
    rest = budget * (1 - etf_part)
    if prof in ("Very conservative", "Conservative"):
        raw = 1 / top.vol.fillna(top.vol.mean() if top.vol.notna().any() else 0.25).clip(lower=0.05)
    elif prof == "Moderate":
        iv = 1 / top.vol.fillna(0.25).clip(lower=0.05)
        raw = 0.5 * iv / iv.sum() + 0.5 / len(top)
    else:
        raw = top.score.clip(lower=0.5)
    raw = raw / raw.sum()
    for (_, r), w in zip(top.iterrows(), raw):
        out.append((r.symbol, r["name"], "Stock", rest * w, why_line(r)))
    return out


def basket_value(b):
    val, cost = 0.0, 0.0
    for it in b["items"]:
        q = quote(it["symbol"])
        held = ss.acct["holdings"].get(it["symbol"], {}).get("qty", 0)
        qty = min(it["qty"], held)
        if q:
            val += qty * q["last"] * fx_inr(q["currency"])
        cost += it["cost"]
    return val, cost


def buy_basket(rows, prof, note):
    done, fails = 0, []
    for sym, qty in rows:
        q = quote(sym)
        if qty > 0 and q:
            ok, m = execute(sym, "BUY", int(qty), q["last"], q["currency"], note=note)
            if ok:
                done += 1
                sl = RULES[prof]["sl"]
                if sl and not sym.endswith("BEES.NS") and "ETF" not in sym:
                    ss.acct["holdings"][sym]["sl"] = round(q["last"] * (1 - sl / 100), 2)
            else:
                fails.append(m)
    save_account()
    return done, fails


def page_sector_builder():
    prof = profile()
    R = RULES[prof]
    banner("Sector Portfolio Builder", f"Invest in one or many sectors - InvestSim keeps it inside your risk profile "
           f"({prof}). Live Yahoo data.")
    if not ss.acct.get("profile"):
        st.info("You have not taken the risk quiz yet, so the default 'Conservative' profile is used.")
        st.button("🧭 Take the risk quiz (Profile & Plan)", on_click=go_to, args=("🧭 Profile & Plan",))
    rt = pd.DataFrame([{**{"Profile": p}, "Min sectors": r["min_sec"], "Max per sector %": r["max_sec"],
                        "Max per high-risk sector %": r["risky"], "Stocks per sector": str(r["n"]) if r["n"] else "ETF only",
                        "Core Nifty ETF % (core+satellite)": int(r["core"] * 100)} for p, r in RULES.items()])
    with st.expander("Rules for each risk profile"):
        st.dataframe(rt, hide_index=True, width="stretch")
        st.caption("Why: all stocks in a sector tend to fall together, so spreading across sectors is the main "
                   "protection for careful investors.")

    c1, c2 = st.columns([2, 1])
    with c1:
        sel = st.multiselect("Choose sectors", list(SECTOR_BOOK), default=["Banking", "IT", "FMCG"],
                             format_func=lambda s: f"{s}  ({SECTOR_BOOK[s][0]})")
    with c2:
        amount = st.number_input("Amount to invest (₹)", 10_000.0, max(10_000.0, float(ss.acct["cash"])),
                                 min(3_00_000.0, max(10_000.0, float(ss.acct["cash"]))), step=10_000.0)
    c1, c2, c3 = st.columns(3)
    approach = c1.radio("Approach", ["Core + satellite (recommended)", "Sectors only"],
                        help="Core = Nifty 50 ETF for safety. Satellite = your chosen sectors.")
    wmode = c2.radio("Sector split", ["Let InvestSim decide (by risk)", "Set my own split"])
    extended = c3.checkbox("Also consider other Nifty 500 companies", value=False,
                           help="Adds more stocks per sector from NSE's official Nifty 500 list (slower).")
    if not sel:
        st.warning("Choose at least one sector.")
        return

    # 1) target sector weights
    if wmode == "Set my own split":
        cols = st.columns(min(len(sel), 5))
        raw = {s: cols[i % len(cols)].number_input(f"{s} %", 0, 100, int(100 / len(sel)), key=f"w_{s}") for i, s in enumerate(sel)}
    else:
        sv = closes(tuple(SECTOR_BOOK[s][1] or f"{SECTOR_BOOK[s][2][0]}.NS" for s in sel), "1y")
        vols = {}
        for s in sel:
            t = SECTOR_BOOK[s][1] or f"{SECTOR_BOOK[s][2][0]}.NS"
            vols[s] = sv[t].pct_change().std() * np.sqrt(252) if t in sv else np.nan
        if prof in ("Very conservative", "Conservative", "Moderate"):
            raw = {s: 1 / v if v and np.isfinite(v) and v > 0 else 1 / 0.25 for s, v in vols.items()}
        else:
            raw = {s: 1.0 for s in sel}
    core = R["core"] if approach.startswith("Core") else 0.0
    notes = []
    if approach == "Sectors only" and len(sel) < R["min_sec"]:
        notes.append(f"Your profile needs at least {R['min_sec']} sectors; you chose {len(sel)}.")
    override = st.checkbox("Learning mode: ignore my risk rules", value=False)
    caps = {s: (100 if override else (min(R["max_sec"], R["risky"]) if SECTOR_BOOK[s][0] == "High risk" else R["max_sec"])) / 100
            for s in sel}
    target = {s: v * (1 - core) for s, v in cap_weights(raw, {s: 1.0 for s in sel}).items()}
    capped = {s: min(target[s], caps[s]) for s in sel}
    if not override:
        free = (1 - core) - sum(capped.values())
        if free > 1e-6:      # spread the excess to sectors still under their cap
            room = {s: caps[s] - capped[s] for s in sel if caps[s] - capped[s] > 1e-9}
            if room:
                add = cap_weights({s: target[s] or 1e-6 for s in room}, {s: room[s] / free for s in room})
                for s in room:
                    capped[s] += min(room[s], add[s] * free)
        for s in sel:
            if capped[s] < target[s] - 1e-4:
                notes.append(f"{s} cut from {target[s]*100:.0f}% to {capped[s]*100:.0f}% (limit {caps[s]*100:.0f}% "
                             f"for {SECTOR_BOOK[s][0].lower()} sectors in a {prof.lower()} profile).")
        if caps and all(c == 0 for c in caps.values()):
            notes.append("All chosen sectors are high-risk, which this profile does not allow.")
    core_final = 1 - sum(capped.values())
    if core_final > core + 1e-4:
        notes.append(f"{(core_final-core)*100:.0f}% that could not go to your sectors goes to the Nifty 50 ETF core.")
    for n_ in notes:
        st.warning(n_)
    if override:
        st.error("Learning mode is on: this portfolio may be riskier than your profile.")

    # 2) instruments
    with st.spinner("Scoring companies on live fundamentals..."):
        rows = []
        if core_final > 1e-4:
            rows.append(("Core", "Index core", "NIFTYBEES.NS", "Nifty 50 ETF", "ETF", core_final, "Broad, low-cost safety core"))
        for s in sel:
            if capped[s] <= 1e-4:
                continue
            for sym, nm, typ, w, why in sector_instruments(s, capped[s], prof, extended):
                rows.append((s, SECTOR_BOOK[s][0], sym, nm, typ, w, why))
    if not rows:
        st.error("Nothing to invest in with these choices.")
        return
    plan = pd.DataFrame(rows, columns=["Sector", "Category", "Symbol", "Name", "Type", "w", "Why"])
    plan = plan.groupby(["Symbol"], as_index=False).agg(
        {"Sector": " + ".join, "Category": "first", "Name": "first", "Type": "first", "w": "sum", "Why": "first"})
    plan["Weight %"] = (plan.w * 100).round(1)
    lq = {s: quote(s) for s in plan.Symbol}
    plan["Live price"] = [lq[s]["last"] if lq[s] else np.nan for s in plan.Symbol]
    plan["Amount ₹"] = (plan.w * amount).round(0)
    plan["Qty"] = (plan["Amount ₹"] // plan["Live price"]).fillna(0).astype(int)
    plan["Invested ₹"] = (plan.Qty * plan["Live price"]).round(0)
    plan = plan.sort_values("Weight %", ascending=False)
    invested = plan["Invested ₹"].sum()

    # 3) preview
    st.subheader("Your sector portfolio (preview)")
    m = st.columns(4)
    m[0].metric("Will invest", short_inr(invested))
    m[1].metric("Left as cash", short_inr(amount - invested), help="Whole shares only - small leftovers stay in cash.")
    m[2].metric("Holdings", len(plan))
    m[3].metric("Sectors", len(sel) + (1 if core_final > 1e-4 else 0))
    zero = plan[(plan.Qty == 0) & plan["Live price"].notna()]
    if len(zero):
        st.info("Amount too small for one share of: " + ", ".join(zero.Symbol) + ". Increase the amount.")
    c1, c2 = st.columns(2)
    with c1:
        sw = {"Core (Nifty 50)": core_final, **{s: capped[s] for s in sel if capped[s] > 1e-4}}
        f = go.Figure(go.Pie(labels=list(sw), values=list(sw.values()), hole=0.55, marker=dict(colors=BLUES)))
        f.update_layout(title="By sector")
        show(f, 340)
    with c2:
        cat = plan.groupby("Category").w.sum()
        f = go.Figure(go.Bar(x=cat.index, y=cat.values * 100, marker_color=[CAT_COLOR.get(c, ROYAL) for c in cat.index]))
        f.update_layout(title="Defensive vs cyclical mix (%)", yaxis_title="%")
        show(f, 340)
    st.dataframe(plan[["Sector", "Category", "Symbol", "Name", "Type", "Weight %", "Live price", "Qty",
                       "Invested ₹", "Why"]].round(2), hide_index=True, width="stretch")

    # 4) risk check on live history
    hist = closes(tuple(plan.Symbol) + ("^NSEI",), "3y")
    if not hist.empty and "^NSEI" in hist:
        r = hist.pct_change().iloc[1:].fillna(0)
        w = plan.set_index("Symbol").w.reindex([c for c in r.columns if c != "^NSEI"]).fillna(0)
        port = r[w.index] @ (w / w.sum())
        mk = r["^NSEI"]
        beta = np.cov(port, mk)[0, 1] / mk.var() if mk.var() else np.nan
        curve, bench = (1 + port).cumprod() * 100, (1 + mk).cumprod() * 100
        st.subheader("Risk check (last 3 years, live prices)")
        m = st.columns(4)
        m[0].metric("Return vs Nifty", f"{curve.iloc[-1]-100:+.1f}%", f"Nifty {bench.iloc[-1]-100:+.1f}%", delta_color="off")
        m[1].metric("Volatility", f"{port.std()*np.sqrt(252)*100:.1f}%", f"Nifty {mk.std()*np.sqrt(252)*100:.1f}%", delta_color="off")
        m[2].metric("Worst fall", f"{((curve/curve.cummax())-1).min()*100:.1f}%",
                    f"Nifty {((bench/bench.cummax())-1).min()*100:.1f}%", delta_color="off")
        m[3].metric("Beta vs Nifty", f"{beta:.2f}")
        f = go.Figure([go.Scatter(x=curve.index, y=curve, name="Your sector portfolio", line=dict(color=ROYAL, width=2.5)),
                       go.Scatter(x=bench.index, y=bench, name="Nifty 50", line=dict(color=NAVY, dash="dash"))])
        f.update_layout(title="Backtest: ₹100 invested 3 years ago (fixed weights)")
        show(f, 380)
        if len(sel) > 1:
            sr = pd.DataFrame({s: (r[[x for x in plan[plan.Sector.str.contains(s, regex=False)].Symbol if x in r]].mean(axis=1))
                               for s in sel if capped[s] > 1e-4})
            if sr.shape[1] > 1:
                cm = sr.corr().round(2)
                f = go.Figure(go.Heatmap(z=cm.values, x=cm.columns, y=cm.index, colorscale="Blues", zmin=0, zmax=1,
                                         texttemplate="%{z:.2f}"))
                f.update_layout(title="How closely your sectors move together (1 = identical)")
                show(f, 360)
                pairs = [(a, b, cm.loc[a, b]) for i, a in enumerate(cm.index) for b in cm.columns[i + 1:] if cm.loc[a, b] > 0.8]
                for a, b, v in pairs:
                    st.warning(f"{a} and {b} move very closely ({v:.2f}). Together they add less diversification than it looks.")
        st.caption("Backtests use past prices and fixed weights. They do not predict future returns.")
        if prof in PROFILES[:2] and beta > 1.0:
            st.warning(f"Beta {beta:.2f} is above 1 - riskier than the market. Consider more defensive sectors.")

    # 5) invest
    bname = st.text_input("Basket name", value=f"{prof} - {', '.join(sel)[:40]}")
    blocked = bool(notes) and approach == "Sectors only" and len(sel) < R["min_sec"] and not override
    if blocked:
        st.error("Add more sectors, switch to 'Core + satellite', or turn on learning mode to invest.")
    if st.button(f"💹 Invest {short_inr(invested)} in this sector portfolio", disabled=blocked or invested <= 0, width="stretch"):
        done, fails = buy_basket(list(zip(plan.Symbol, plan.Qty)), prof, note=f"Sector basket: {bname}")
        n_q = quote("^NSEI")
        ss.acct.setdefault("baskets", {})[bname] = dict(
            created=datetime.now().strftime("%Y-%m-%d %H:%M"), profile=prof, nifty=n_q["last"] if n_q else None,
            items=[dict(symbol=s, qty=int(q), w=float(w), cost=float(c))
                   for s, q, w, c in zip(plan.Symbol, plan.Qty, plan.w, plan["Invested ₹"]) if q > 0])
        save_account()
        st.success(f"Bought {done} holdings and saved basket '{bname}'.")
        for m_ in fails:
            st.error(m_)

    # 6) saved baskets
    baskets = ss.acct.get("baskets", {})
    if baskets:
        st.divider()
        st.subheader("Your saved sector baskets")
        nq = quote("^NSEI")
        for bn, b in list(baskets.items()):
            val, cost = basket_value(b)
            nifty_ret = (nq["last"] / b["nifty"] - 1) * 100 if nq and b.get("nifty") else np.nan
            with st.expander(f"{bn} · value {short_inr(val)} · P&L {short_inr(val-cost)} "
                             f"({(val/cost-1)*100 if cost else 0:+.2f}%) · Nifty since start {nifty_ret:+.2f}%"):
                rows = []
                for it in b["items"]:
                    q = quote(it["symbol"])
                    held = min(it["qty"], ss.acct["holdings"].get(it["symbol"], {}).get("qty", 0))
                    v = held * q["last"] * fx_inr(q["currency"]) if q else 0
                    rows.append(dict(Symbol=it["symbol"], Qty=held, **{"Target %": round(it["w"] * 100, 1),
                                     "Value ₹": round(v)}))
                bd = pd.DataFrame(rows)
                bd["Now %"] = (bd["Value ₹"] / max(bd["Value ₹"].sum(), 1) * 100).round(1)
                bd["Drift"] = (bd["Now %"] - bd["Target %"]).round(1)
                st.dataframe(bd, hide_index=True, width="stretch")
                if (bd.Drift.abs() > 5).any():
                    st.warning("Some holdings drifted more than 5 points from target - time to rebalance "
                               "(sell a little of the winners, add to the laggards).")
                c1, c2 = st.columns([2, 1])
                sip = c1.number_input("Add money to this basket (₹)", 1000, 10_00_000, 10_000, step=1000, key=f"sip_{bn}")
                if c2.button("➕ Add (SIP)", key=f"add_{bn}"):
                    tw = sum(i["w"] for i in b["items"])
                    buys = []
                    for it in b["items"]:
                        q = quote(it["symbol"])
                        if q:
                            qty = int(sip * it["w"] / tw // (q["last"] * fx_inr(q["currency"])))
                            buys.append((it["symbol"], qty))
                    done, fails = buy_basket(buys, b["profile"], note=f"SIP: {bn}")
                    for (s_, q_) in buys:
                        for it in b["items"]:
                            if it["symbol"] == s_ and q_ > 0:
                                it["qty"] += q_
                    save_account()
                    if done:
                        st.success(f"Added to {done} holdings.")
                    else:
                        st.warning("Amount too small to buy whole shares.")
                    for m_ in fails:
                        st.error(m_)
                if st.button("Delete basket (keeps the shares)", key=f"del_{bn}"):
                    del ss.acct["baskets"][bn]
                    save_account()
                    st.rerun()


# =================== ANALYTICS: indicators, ML, ARDL, optimisation, algo trading ===================
PROJECT_BANKS = {"Bank of Baroda": "BANKBARODA.NS", "Bank of India": "BANKINDIA.NS",
                 "Punjab National Bank": "PNB.NS", "UCO Bank": "UCOBANK.NS"}
RF_RATE = 6.5  # % a year, used for Sharpe ratios (editable where shown)


def sma(s, n):
    return s.rolling(n).mean()


def ema(s, n):
    return s.ewm(span=n, adjust=False).mean()


OVERLAYS = ["SMA 20", "SMA 50", "SMA 200", "EMA 12", "EMA 20", "EMA 26", "EMA 50"]
OV_COL = {"SMA 20": SKY, "SMA 50": NAVY, "SMA 200": "#7F7F7F", "EMA 12": "#F2A541", "EMA 20": "#C9A227",
          "EMA 26": "#E4572E", "EMA 50": "#8E44AD"}


def add_overlays(fig, close, chosen, row=1, col=1):
    for o in chosen:
        kind, n = o.split()
        line = sma(close, int(n)) if kind == "SMA" else ema(close, int(n))
        fig.add_scatter(x=close.index, y=line, name=o, line=dict(color=OV_COL[o], width=1.5,
                        dash="solid" if kind == "SMA" else "dot"), row=row, col=col)


def need_libs():
    try:
        import scipy  # noqa: F401
        import sklearn  # noqa: F401
        import statsmodels  # noqa: F401
        return True
    except ImportError:
        st.error("This feature needs scikit-learn, statsmodels and scipy. Locally: pip install -r requirements.txt. "
                 "On Streamlit Cloud: add requirements.txt (from the project) to the same GitHub folder as the app "
                 "and reboot the app.")
        return False


# ------------------------------ Project bank data ------------------------------
FA_EMBEDDED = """Bank,FY,Total Assets (₹ Cr),Total Deposits (₹ Cr),Gross Advances (₹ Cr),Total Equity (₹ Cr),Net Profit (₹ Cr),ROA (%),ROE (%),NIM (%),Cost-to-Income (%),GNPA (%),NNPA (%),PCR (%),CRAR (%),CET1 (%),Loan-to-Deposit (%),LCR (%),Market Cap (₹ Cr),Annual Stock Return (%),Stock Volatility (%),Equity Beta,P/B (x),Operating Expenses (₹ Cr),Net Interest Income (₹ Cr),Non-interest Income (₹ Cr),Customer Complaints (No.),Fraud Cases (No.),Fraud Amount (₹ Cr)
Bank of Baroda,2017,719221,617257,416901,,1814.98,0.2574,4.2421,2.19,45.37,10.4054,4.72,,12.8,9.64,67.5409,128.58,39850.4,17.6531,,,0.9253,,,,48504,,
Bank of Baroda,2018,747805,607451,470939,,-1887.11,-0.2573,-4.2107,2.43,45.51,12.1163,5.49,,12.87,10.08,77.527,108.09,37645.7,-17.7219,,,0.8084,,,,1.05604e+06,,
Bank of Baroda,2019,819672,665589,516838,,1100.1,0.1404,2.1664,2.72,45.14,9.50143,3.33,,14.52,11.6,77.6513,120.69,34034.6,-9.59241,,,0.6189,,,,1.21486e+06,,
Bank of Baroda,2020,1.19994e+06,973228,754345,,927.751,0.0919,1.4153,2.72,50.13,9.32793,3.13,,13.87,10.1,77.5095,136.12,24816.3,-58.3754,,,0.3261,,,,1.77192e+06,,
Bank of Baroda,2021,1.20268e+06,995910,768113,,1547.67,0.1288,1.953,2.71,50.47,8.8405,3.09,,15.74,11.8,77.1268,128.56,38421.1,38.3754,,,0.4663,,,,1.89942e+06,,
Bank of Baroda,2022,1.34014e+06,1.0758e+06,842152,,7849.69,0.6174,9.0093,3.03,53.23,6.54611,1.72,,16.47,12.34,78.2811,128.2,57864.9,50.6073,,,0.6299,,,,863867,,
Bank of Baroda,2023,1.52588e+06,1.23468e+06,963652,,14905.2,1.0401,15.1381,3.31,50.37,3.92819,0.89,,16.73,12.83,78.0486,135.36,87549.2,51.2993,,,0.8334,,,,957938,,
Bank of Baroda,2024,1.65478e+06,1.3518e+06,1.08898e+06,,18767.4,1.1801,16.6994,3.18,47.77,3.01668,0.68,,16.68,13.02,80.5579,120.62,136911,56.3814,,,1.1437,,,,1.04442e+06,,
Bank of Baroda,2025,1.86177e+06,1.49669e+06,1.23724e+06,,20716.3,1.1782,15.5636,3.02,49.21,2.34897,0.58,,17.19,14.28,82.6652,123.17,118493,-13.452,,,0.8088,,,,534900,,
Bank of Baroda,2026,2.1015e+06,1.6759e+06,1.44046e+06,,19846.4,1.0015,12.707,2.89,53.18,1.96961,0.45,,15.82,13.16,85.9516,127,128381,8.34464,,,0.774,,,,528317,,
Bank of India,2016,616629,515722,381596,33345.7,-6204.3,-1,-18.84,2.06,48.82,13.18,7.79,51.14,12.37,,73.99,,7924.6,-49.07,,22.03,0.24,7575.9,11864.1,3655,,,
Bank of India,2017,632026,542352,393788,33629.3,-1470.1,-0.24,-4.39,2.12,44.87,13.22,6.9,61.47,12.62,7.71,72.61,110.77,14703,43.48,,3.93,0.44,8435.8,12013.4,6785.4,,,
Bank of India,2018,615184,522997,358486,36756.5,-5961.3,-0.96,-16.94,1.89,48.71,17.41,8.26,65.85,13.54,8.52,68.54,,18060.7,-25.64,,3.13,0.49,8026.7,10641.5,5838.4,,,
Bank of India,2019,630884,522555,358782,47651.9,-5426.6,-0.87,-12.86,2.43,45.21,16.93,5.61,76.95,14.86,11.71,68.66,123.52,28777.9,0.68,,29.52,0.6,8617.2,13809.2,5252.5,,,
Bank of India,2020,663019,557386,385090,45073.1,-3051,-0.47,-6.58,2.62,44.21,16,3.88,83.75,13.74,10.55,69.09,132.58,10571.9,-69.06,,0.51,0.23,9819.3,15413.6,6794.6,,,
Bank of India,2021,732790,629098,374315,49980.2,2082.8,0.3,4.38,2.34,55.06,15.12,3.35,86.24,15.55,12.16,59.5,229.78,22241.9,110.39,,-5.81,0.45,12074.2,14455.1,7474,,,
Bank of India,2022,743131,629981,456846,56521.9,3492.6,0.47,6.56,2.16,54.8,10.01,2.34,87.76,17.65,14.65,72.52,212.83,18820.2,-32.42,,0.76,0.33,12170.1,14213.1,7994.9,,,
Bank of India,2023,826036,672194,516350,60432.9,3838,0.49,6.56,2.83,51.89,7.33,1.66,89.68,16.91,14.25,76.82,181.3,30641.9,70.11,,12.67,0.51,14373.5,20512.3,7189.9,,,
Bank of India,2024,924280,740611,568878,70581.3,6564.5,0.75,10.02,2.9,51.8,4.98,1.22,90.59,17.69,14.98,76.81,153.12,62394.3,88.61,,0.56,0.88,15306.2,23330.2,6219.5,,,
Bank of India,2025,1.05642e+06,819806,669909,80725.8,9548.3,0.96,12.62,2.71,72.38,3.27,0.82,92.39,18.48,15.59,81.72,118.62,48768.2,-20.06,,-1.38,0.6,24478,24744.1,9074.2,,,
Bank of India,2026,1.17955e+06,930973,775708,89958.5,10306.3,0.92,12.08,2.44,51.4,1.98,0.56,93.57,18.01,15.05,83.32,116.33,62383.1,32.52,,2.07,0.69,18250.6,25503.2,10006.8,,,
Punjab National Bank,2017,720331,621704,441536,,1325,0.19,3.3,2.38,39.17,12.53,7.81,,11.66,7.87,71.02,143.16,31928.7,76.98,,,0.85,,,,628158,,
Punjab National Bank,2018,765830,642226,471347,,-12282,-1.6,-29.53,2.16,56.75,18.38,11.24,,9.2,5.95,73.39,111.23,26302.8,-36.42,51.6,,0.7,,,,1.35548e+06,,
Punjab National Bank,2019,774949,676030,506369,,-9975,-1.25,-23.24,2.41,47.03,15.5,6.56,,9.73,6.2,74.9,121.27,43977.8,0.21,39.6,,1.07,,,,1.99343e+06,,
Punjab National Bank,2020,830666,703846,517671,,336,0.04,0.63,2.3,44.82,14.21,5.78,,14.14,10.69,73.55,182.02,21803.9,-66.13,47.3,,0.59,,,,1.32829e+06,,
Punjab National Bank,2021,1.26063e+06,1.10633e+06,739407,,2022,0.15,3.88,2.88,47.82,14.12,5.73,,14.32,10.61,66.83,190.97,38409.2,13.29,50,,0.69,,,,1.30625e+06,,
Punjab National Bank,2022,1.3148e+06,1.14622e+06,785104,,3457,0.26,5.96,2.71,49.38,11.78,4.8,,14.5,,68.5,,38590,-4.37,,,0.64,,,,,,
Punjab National Bank,2023,1.46183e+06,1.28116e+06,884681,,2507,0.18,3.94,3.06,51.69,8.74,2.72,,15.5,11.22,69.05,162.29,51306.6,32.95,,,0.77,,,,1.35504e+06,289,1809.1
Punjab National Bank,2024,1.56184e+06,1.36971e+06,983325,,8245,0.54,11.66,3.09,53.37,5.73,0.73,,15.97,11.04,71.79,141.61,136964,166.95,36.5,,1.84,,,,1.1302e+06,7112,1803.59
Punjab National Bank,2025,1.81817e+06,1.56662e+06,1.11664e+06,,16630,0.97,19.33,2.93,54.59,3.95,0.4,,17.01,12.33,71.28,133.03,110501,-22.73,,,1.13,,,,,2920,4416
Punjab National Bank,2026,1.98589e+06,1.71113e+06,1.25856e+06,,16904,0.89,15.67,2.57,51.79,2.95,0.29,,17.74,13.62,73.55,125.76,115594,4.61,,,0.98,,,,574498,544,10551.6
UCO Bank,2017,231340,201285,131655,11603.5,-1850.67,-0.75,-14.644,1.96,50.67,17.12,8.94,61.17,10.93,7.64,65.41,,5638.42,-6.83,31.44,0.97,0.4421,3005.19,3816.78,2114.49,18991,58,688.69
UCO Bank,2018,216056,181849,123990,9825.18,-4436.37,-1.88,-32.0192,1.79,68.57,24.64,13.1,61.38,10.94,8.23,68.18,200.91,4985.62,-40.25,37.87,1.11,0.3333,2911.49,3124.72,1121,21737,74,1232.78
UCO Bank,2019,230484,197907,119573,13794.4,-4321.08,-1.84,-26.716,2.52,52.61,25,9.72,74.93,10.7,8.64,60.42,213.18,10196,-12.96,41.79,0.6,0.5863,3064.42,4311.15,1513.51,21470,99,2461.36
UCO Bank,2020,235908,193203,114961,19209.6,-2436.83,-0.96,-13.3158,2.69,39.28,16.77,5.45,85.46,11.7,8.98,59.5,187.5,8976.1,-51.86,51.62,0.45,0.4673,3127.89,5092.27,2871.21,23067,118,5384.48
UCO Bank,2021,253336,205919,118405,20006.4,167.03,0.06,0.7989,2.58,55.13,9.59,3.94,88.4,13.74,11.14,57.5,229.9,10910.2,21.55,50.81,0.35,0.4826,4754.81,5479.7,3424.17,18385,379,3336.96
UCO Bank,2022,267784,224073,129777,23593.5,929.76,0.34,4.025,2.55,49.89,7.89,2.7,91.44,13.74,10.97,57.92,217.45,14167.8,7.73,32.75,0.59,0.6005,4776.32,6472.95,3100.81,16220,114,611.53
UCO Bank,2023,300863,249338,161629,25764.5,1862.34,0.62,7.5462,2.87,55.94,4.78,1.29,94.5,16.51,13.51,64.82,191.96,29053,105.06,50.75,0.61,1.1276,5510.92,7343.13,2508.46,34146,219,1163.45
UCO Bank,2024,323691,263130,186877,27356.8,1653.74,0.56,6.2263,2.92,59.74,3.46,0.89,95.38,16.98,14.14,71.02,164.85,62410.1,114.81,51.63,1.43,2.2813,6790.06,8100.78,3265.53,103636,171,149.47
UCO Bank,2025,362481,293542,219985,31004.9,2444.99,0.76,8.3788,3.08,56.99,2.69,0.5,96.69,18.49,16.03,74.94,132.7,44766.2,-31.24,42.63,1.42,1.4438,7999.41,9630.08,4406.63,83127,139,338.74
UCO Bank,2026,395858,327563,262751,33249.2,2767.86,0.79,8.6154,3.03,52.92,2.17,0.27,97.79,18.61,16.36,80.21,121.7,28151.3,-36.3,30.86,1.23,0.8467,7227.07,10196.4,3459.63,121336,429,823.59"""
FA_KEYS = {"assets": "Total Assets (₹ Cr)", "deposits": "Total Deposits (₹ Cr)", "advances": "Gross Advances (₹ Cr)",
           "equity": "Total Equity (₹ Cr)", "profit": "Net Profit (₹ Cr)", "roa": "ROA (%)", "roe": "ROE (%)",
           "nim": "NIM (%)", "cti": "Cost-to-Income (%)", "gnpa": "GNPA (%)", "nnpa": "NNPA (%)", "pcr": "PCR (%)",
           "crar": "CRAR (%)", "cet1": "CET1 (%)", "ldr": "Loan-to-Deposit (%)", "lcr": "LCR (%)",
           "mcap": "Market Cap (₹ Cr)", "ret": "Annual Stock Return (%)", "vol": "Stock Volatility (%)",
           "beta": "Equity Beta", "pb": "P/B (x)", "opex": "Operating Expenses (₹ Cr)",
           "nii": "Net Interest Income (₹ Cr)", "nonii": "Non-interest Income (₹ Cr)",
           "complaints": "Customer Complaints (No.)", "fraud_n": "Fraud Cases (No.)", "fraud_amt": "Fraud Amount (₹ Cr)"}
FA_ALIASES = [("total assets", "assets"), ("total deposits", "deposits"), ("gross advances", "advances"),
              ("gross loans", "advances"), ("total equity", "equity"), ("net profit", "profit"),
              ("net income", "profit"), ("roa", "roa"), ("return on assets", "roa"), ("roe", "roe"),
              ("return on equity", "roe"), ("nim", "nim"), ("net interest margin", "nim"),
              ("cost-to-income", "cti"), ("gnpa", "gnpa"), ("gross npa", "gnpa"), ("nnpa", "nnpa"),
              ("net npa", "nnpa"), ("provision coverage", "pcr"), ("crar", "crar"), ("capital adequacy", "crar"),
              ("cet1", "cet1"), ("loan-to-deposit", "ldr"), ("lcr", "lcr"), ("liquidity coverage", "lcr"),
              ("market cap", "mcap"), ("annual stock return", "ret"), ("stock volatility", "vol"),
              ("annualized stock volatility", "vol"), ("equity beta", "beta"), ("p/b", "pb"),
              ("price-to-book", "pb"), ("operating expenses", "opex"), ("net interest income", "nii"),
              ("non-interest income", "nonii"), ("customer complaints", "complaints"),
              ("total customer complaints", "complaints"), ("fraud cases", "fraud_n"),
              ("reported fraud cases", "fraud_n"), ("fraud amount", "fraud_amt"), ("reported fraud amount", "fraud_amt")]


def _fa_key(label):
    s, best = str(label or "").strip().lower(), None
    for a, k in FA_ALIASES:
        if s.startswith(a) and (best is None or len(a) > len(best[0])):
            best = (a, k)
    return best[1] if best else None


def _fa_num(v):
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(str(v).replace(",", "").strip())
    except (ValueError, TypeError):
        return np.nan


def _fy_end(v):
    m = re.search(r"(\d{4})\s*[-–]\s*(\d{2,4})", str(v))
    if m:
        y2 = m.group(2)
        return int(m.group(1)[:2] + y2) if len(y2) == 2 else int(y2)
    m = re.search(r"(\d{4})", str(v))
    return int(m.group(1)) if m else None


def parse_fa_workbook(src):
    """Read the FA project template: banks stored as long tables, inside the data dictionary,
    or as a transposed variable-by-year block. Returns one tidy Bank x Fiscal-year table."""
    import openpyxl
    ws = openpyxl.load_workbook(src, data_only=True).active
    grid = [[c.value for c in row] for row in ws.iter_rows()]
    R, C = len(grid), max(len(r) for r in grid)
    cell = lambda r, c: grid[r][c] if 0 <= r < R and c < len(grid[r]) else None
    recs = []
    for r in range(R):                                   # long tables
        row = [str(x).strip() if x is not None else "" for x in grid[r]]
        if "Bank" in row and "Fiscal Year" in row:
            bi, fi = row.index("Bank"), row.index("Fiscal Year")
            cols = {c: _fa_key(row[c]) for c in range(len(row)) if _fa_key(row[c])}
            rr = r + 1
            while rr < R and cell(rr, bi) and _fy_end(cell(rr, fi)):
                rec = {"Bank": str(cell(rr, bi)).strip(), "FY": _fy_end(cell(rr, fi))}
                rec.update({k: _fa_num(cell(rr, c)) for c, k in cols.items()})
                recs.append(rec)
                rr += 1
    for r in range(R):                                   # data dictionary with values to the right
        if str(cell(r, 0)).strip() == "ID01":
            for c in range(5, C):
                if isinstance(cell(r, c), str) and _fy_end(cell(r + 1, c)):
                    rec, rr = {"Bank": cell(r, c).strip(), "FY": _fy_end(cell(r + 1, c))}, r + 2
                    while rr < R and re.match(r"^[BR]\d{2}$", str(cell(rr, 0))):
                        k = _fa_key(cell(rr, 3))
                        if k and k not in rec:
                            rec[k] = _fa_num(cell(rr, c))
                        rr += 1
                    recs.append(rec)
    for r in range(R):                                   # transposed block
        if str(cell(r, 0)).strip() == "#" and str(cell(r, 1)).strip() == "Variable":
            fyc = [c for c in range(3, C) if _fy_end(cell(r, c))]
            text = " ".join(str(x) for rr in range(r, min(R, r + 90)) for x in grid[rr] if isinstance(x, str))
            name = "UCO Bank" if "UCO" in text.upper() else "Bank (transposed block)"
            block = {c: {"Bank": name, "FY": _fy_end(cell(r, c))} for c in fyc}
            rr = r + 1
            while rr < R and (cell(rr, 1) is not None or cell(rr + 1, 1) is not None):
                k = _fa_key(cell(rr, 1))
                if k and str(cell(rr, 0) or "").strip():
                    for c in fyc:
                        block[c].setdefault(k, _fa_num(cell(rr, c)))
                rr += 1
            recs += list(block.values())
    df = pd.DataFrame(recs).rename(columns=FA_KEYS).drop_duplicates(["Bank", "FY"])
    for col in FA_KEYS.values():
        if col not in df:
            df[col] = np.nan
    return df[["Bank", "FY"] + list(FA_KEYS.values())].sort_values(["Bank", "FY"]).reset_index(drop=True)


def fa_data():
    """Uploaded file > FA template next to the app > built-in copy of the project data."""
    if ss.get("fa_upload") is not None:
        try:
            return parse_fa_workbook(ss.fa_upload), "uploaded file"
        except Exception as e:
            st.warning(f"Could not read the uploaded file ({e}). Using the built-in copy.")
    for p in sorted(Path.cwd().glob("*FA*template*.xlsx")):
        try:
            return parse_fa_workbook(p), p.name
        except Exception:
            pass
    return pd.read_csv(StringIO(FA_EMBEDDED)), "built-in copy of FA_project_template.xlsx"


def fa_features(df):
    d = df.sort_values(["Bank", "FY"]).copy()
    g = d.groupby("Bank")
    d["Asset growth (%)"] = g["Total Assets (₹ Cr)"].pct_change() * 100
    d["Advances growth (%)"] = g["Gross Advances (₹ Cr)"].pct_change() * 100
    d["Deposit growth (%)"] = g["Total Deposits (₹ Cr)"].pct_change() * 100
    d["Fiscal Year"] = d.FY.map(lambda y: f"FY{int(y)-1}-{str(int(y))[2:]}")
    return d


# ------------------------------ ML on market data ------------------------------
def tech_features(df):
    c = df.Close
    v = df["Volume"].replace(0, np.nan) if "Volume" in df else pd.Series(np.nan, index=df.index)
    f = pd.DataFrame(index=df.index)
    for n in (1, 5, 10, 20):
        f[f"Return {n}d"] = c.pct_change(n)
    for n in (10, 20, 50):
        f[f"Price vs SMA{n}"] = c / sma(c, n) - 1
    for n in (12, 26, 50):
        f[f"Price vs EMA{n}"] = c / ema(c, n) - 1
    f["EMA12 vs EMA26"] = ema(c, 12) / ema(c, 26) - 1
    f["RSI 14"] = rsi(c)
    macd = ema(c, 12) - ema(c, 26)
    f["MACD hist"] = (macd - ema(macd, 9)) / c
    f["Volatility 20d"] = c.pct_change().rolling(20).std()
    mid, sd = sma(c, 20), c.rolling(20).std()
    f["Bollinger %B"] = (c - (mid - 2 * sd)) / (4 * sd)
    f["Volume z-score"] = (v - v.rolling(20).mean()) / v.rolling(20).std()
    return f


def make_models():
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.impute import SimpleImputer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    from sklearn.tree import DecisionTreeClassifier
    return {
        "Logistic Regression": make_pipeline(SimpleImputer(strategy="median"), StandardScaler(),
                                              LogisticRegression(max_iter=2000)),
        "Decision Tree": make_pipeline(SimpleImputer(strategy="median"),
                                       DecisionTreeClassifier(max_depth=4, min_samples_leaf=20, random_state=0)),
        "Random Forest": make_pipeline(SimpleImputer(strategy="median"),
                                       RandomForestClassifier(n_estimators=200, max_depth=6, min_samples_leaf=20,
                                                              random_state=0, n_jobs=-1)),
    }


@st.cache_data(ttl=3600, show_spinner=False)
def run_ml(sym, years, horizon, test_frac):
    """Train LR / DT / RF to predict if the price is higher `horizon` days later. Chronological split."""
    from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, precision_score, recall_score, roc_auc_score, roc_curve
    from sklearn.tree import export_text
    df = history(sym, f"{years}y", "1d")
    if df.empty or len(df) < 250:
        return None
    X = tech_features(df)
    fwd = df.Close.shift(-horizon) / df.Close - 1
    data = X.assign(_y=(fwd > 0).astype(int), _fwd=fwd, _r1=df.Close.pct_change().shift(-1)).iloc[50:-horizon].dropna(subset=["_fwd"])
    n_test = int(len(data) * test_frac)
    train, test = data.iloc[:-(n_test + horizon)], data.iloc[-n_test:]       # gap = horizon, avoids leakage
    feats = list(X.columns)
    out = {"n_train": len(train), "n_test": len(test), "start_test": str(test.index[0].date()),
           "up_share": float(test._y.mean()), "metrics": [], "detail": {}}
    base = max(test._y.mean(), 1 - test._y.mean())
    bh = float((1 + test._r1.fillna(0)).prod() - 1)
    for name, m in make_models().items():
        m.fit(train[feats], train._y)
        p = m.predict_proba(test[feats])[:, 1]
        pred = (p > 0.5).astype(int)
        strat = float((1 + (pred * test._r1.fillna(0))).prod() - 1)
        fpr, tpr, _ = roc_curve(test._y, p) if test._y.nunique() > 1 else ([0, 1], [0, 1], None)
        est = m[-1]
        if hasattr(est, "feature_importances_"):
            imp = dict(zip(feats, est.feature_importances_))
        else:
            imp = dict(zip(feats, est.coef_[0]))
        out["metrics"].append(dict(Company=sym, Model=name, Accuracy=accuracy_score(test._y, pred), Baseline=base,
                                   Precision=precision_score(test._y, pred, zero_division=0),
                                   Recall=recall_score(test._y, pred, zero_division=0),
                                   F1=f1_score(test._y, pred, zero_division=0),
                                   AUC=roc_auc_score(test._y, p) if test._y.nunique() > 1 else np.nan,
                                   **{"Strategy return %": strat * 100, "Buy & hold %": bh * 100}))
        out["detail"][name] = dict(cm=confusion_matrix(test._y, pred, labels=[0, 1]).tolist(),
                                   fpr=list(map(float, fpr)), tpr=list(map(float, tpr)), imp=imp,
                                   equity=((1 + pred * test._r1.fillna(0)).cumprod()).tolist(),
                                   tree=export_text(est, feature_names=feats, max_depth=3) if name == "Decision Tree" else "")
    out["bh_equity"] = (1 + test._r1.fillna(0)).cumprod().tolist()
    out["dates"] = [str(d.date()) for d in test.index]
    return out


def ml_market_lab():
    st.markdown("Predict whether a stock's price will be **higher after N days** using technical features "
                "(returns, SMA/EMA gaps, RSI, MACD, Bollinger %B, volatility, volume). Training uses older data; "
                "testing uses the most recent period only, so the test is honest.")
    c = st.columns(4)
    uni = c[0].radio("Companies", ["4 project banks", "Nifty 50 (all 50)", "Custom symbols"])
    years = c[1].slider("Years of history", 3, 10, 5, key="ml_years")
    horizon = c[2].selectbox("Predict N days ahead", [1, 5, 20], index=1)
    test_frac = c[3].slider("Test share", 0.15, 0.4, 0.25, 0.05)
    if uni == "4 project banks":
        syms = list(PROJECT_BANKS.values())
    elif uni.startswith("Nifty"):
        syms = list(NIFTY50)
    else:
        syms = [s.strip().upper() for s in st.text_input("Yahoo symbols, comma-separated", "BANKBARODA.NS, SBIN.NS, TCS.NS").split(",") if s.strip()]
    if st.button("▶ Run the 3 models", key="ml_run") or ss.get("ml_key") == (tuple(syms), years, horizon, test_frac):
        ss.ml_key = (tuple(syms), years, horizon, test_frac)
        res, bar = {}, st.progress(0.0, "Training models...")
        for i, s in enumerate(syms):
            r = run_ml(s, years, horizon, test_frac)
            if r:
                res[s] = r
            bar.progress((i + 1) / len(syms), f"Trained {i+1}/{len(syms)}: {s}")
        bar.empty()
        if not res:
            st.error("No usable price data from Yahoo for these symbols.")
            return
        M = pd.DataFrame([m for r in res.values() for m in r["metrics"]])
        M["Edge vs baseline"] = M.Accuracy - M.Baseline
        st.subheader("Results")
        summ = M.groupby("Model")[["Accuracy", "Baseline", "Edge vs baseline", "Precision", "Recall", "F1", "AUC",
                                   "Strategy return %", "Buy & hold %"]].mean()
        summ["Beats baseline (companies)"] = M.assign(b=M["Edge vs baseline"] > 0).groupby("Model").b.sum().astype(int).astype(str) + f" / {len(res)}"
        st.dataframe(summ.round(3), width="stretch")
        f = px.bar(M, x="Company", y="Accuracy", color="Model", barmode="group", color_discrete_sequence=[ROYAL, SKY, NAVY],
                   title="Test accuracy by company (dashed line = average baseline)")
        f.add_hline(y=M.Baseline.mean(), line_dash="dash", line_color=NEG)
        show(f, 380)
        best = summ["AUC"].idxmax()
        auc, edge = summ.loc[best, "AUC"], summ.loc[best, "Edge vs baseline"]
        rf_imp = pd.DataFrame([r["detail"]["Random Forest"]["imp"] for r in res.values()]).mean().sort_values(ascending=False)
        verdict = ("close to random guessing - typical for short-term price direction, because markets price in "
                   "public information quickly" if auc < 0.55 else "a modest but real signal" if auc < 0.6
                   else "a strong signal - check it holds on other periods before trusting it")
        card(f"<b>Analysis</b><br>"
             f"• Best model by AUC: <b>{best}</b> (AUC {auc:.2f}, accuracy edge {edge*100:+.1f} pts vs always guessing the most common outcome). "
             f"This is {verdict}.<br>"
             f"• Logistic regression is the simplest and easiest to explain; the decision tree shows clear rules but "
             f"can overfit; the random forest averages many trees and is usually the most stable.<br>"
             f"• Most useful features (random forest): {', '.join(rf_imp.index[:4])}.<br>"
             f"• Strategy return = buy only when the model predicts 'up'. Compare with buy & hold over the same test period. "
             f"Costs are not included here - see Algo Trading for a costed backtest.")
        st.dataframe(M.round(3), hide_index=True, width="stretch")
        st.subheader("Detail for one company")
        pick = st.selectbox("Company", list(res), key="ml_pick")
        r = res[pick]
        st.caption(f"Train rows {r['n_train']}, test rows {r['n_test']} (from {r['start_test']}). "
                   f"Share of 'up' outcomes in test: {r['up_share']*100:.0f}%.")
        cols = st.columns(3)
        for col, (name, d) in zip(cols, r["detail"].items()):
            cm = np.array(d["cm"])
            fz = go.Figure(go.Heatmap(z=cm, x=["Pred down", "Pred up"], y=["Actual down", "Actual up"],
                                      colorscale="Blues", texttemplate="%{z}", showscale=False))
            fz.update_layout(title=name)
            with col:
                show(fz, 260)
        c1, c2 = st.columns(2)
        with c1:
            fr = go.Figure([go.Scatter(x=d["fpr"], y=d["tpr"], name=n) for n, d in r["detail"].items()])
            fr.add_scatter(x=[0, 1], y=[0, 1], line=dict(dash="dash", color="#999"), name="Random")
            fr.update_layout(title="ROC curves", xaxis_title="False positive rate", yaxis_title="True positive rate")
            show(fr, 360)
        with c2:
            fe = go.Figure([go.Scatter(x=r["dates"], y=d["equity"], name=n) for n, d in r["detail"].items()])
            fe.add_scatter(x=r["dates"], y=r["bh_equity"], name="Buy & hold", line=dict(color="#000", dash="dash"))
            fe.update_layout(title="₹1 in the test period: model signal vs buy & hold")
            show(fe, 360)
        c1, c2 = st.columns(2)
        with c1:
            imp = pd.Series(r["detail"]["Random Forest"]["imp"]).sort_values()
            show(go.Figure(go.Bar(x=imp.values, y=imp.index, orientation="h", marker_color=ROYAL)).update_layout(
                title="Random forest: feature importance"), 420)
        with c2:
            co = pd.Series(r["detail"]["Logistic Regression"]["imp"]).sort_values()
            show(go.Figure(go.Bar(x=co.values, y=co.index, orientation="h",
                                  marker_color=[NEG if v < 0 else ROYAL for v in co.values])).update_layout(
                title="Logistic regression: coefficients (scaled features)"), 420)
        with st.expander("Decision tree rules (first 3 levels)"):
            st.code(r["detail"]["Decision Tree"]["tree"])


# ------------------------------ ML on fundamentals ------------------------------
FA_FEATURES = ["ROA (%)", "ROE (%)", "NIM (%)", "Cost-to-Income (%)", "GNPA (%)", "NNPA (%)", "CRAR (%)",
               "Loan-to-Deposit (%)", "P/B (x)", "Asset growth (%)", "Advances growth (%)"]


def ml_fundamentals_lab(d):
    from sklearn.metrics import accuracy_score, f1_score
    from sklearn.tree import export_text
    st.markdown("Can this year's **bank fundamentals** predict **next year**? Data: the 4 project banks "
                "(about 40 bank-years).")
    target = st.radio("Target", ["Next year's stock return is positive", "Next year's ROA improves"], horizontal=True)
    feats = st.multiselect("Features", FA_FEATURES, default=FA_FEATURES)
    if len(feats) < 2:
        st.warning("Pick at least 2 features.")
        return
    d = d.sort_values(["Bank", "FY"]).copy()
    if target.startswith("Next year's stock"):
        d["y"] = (d.groupby("Bank")["Annual Stock Return (%)"].shift(-1) > 0).astype(float)
        nxt = d.groupby("Bank")["Annual Stock Return (%)"].shift(-1)
    else:
        nxt = d.groupby("Bank")["ROA (%)"].shift(-1)
        d["y"] = (nxt > d["ROA (%)"]).astype(float)
    d.loc[nxt.isna(), "y"] = np.nan
    train = d.dropna(subset=["y"])
    latest = d[d.y.isna()].groupby("Bank").tail(1)
    if train.y.nunique() < 2:
        st.error("Target has only one class - cannot train.")
        return
    st.caption(f"{len(train)} training rows · 'Yes' share {train.y.mean()*100:.0f}% · validation: leave-one-bank-out "
               f"(train on 3 banks, test on the 4th) and time split (train up to FY2021-22, test after).")
    rows, fitted = [], {}
    for name, m in make_models().items():
        m.set_params(**{k: v for k, v in {"decisiontreeclassifier__min_samples_leaf": 3,
                                            "randomforestclassifier__min_samples_leaf": 3}.items()
                        if k in m.get_params()})
        preds = pd.Series(index=train.index, dtype=float)
        for b in train.Bank.unique():               # leave-one-bank-out
            tr, te = train[train.Bank != b], train[train.Bank == b]
            if tr.y.nunique() < 2:
                continue
            m.fit(tr[feats], tr.y)
            preds[te.index] = m.predict(te[feats])
        ok = preds.notna()
        tr2, te2 = train[train.FY <= 2022], train[train.FY > 2022]
        acc_t = np.nan
        if tr2.y.nunique() > 1 and len(te2):
            m.fit(tr2[feats], tr2.y)
            acc_t = accuracy_score(te2.y, m.predict(te2[feats]))
        m.fit(train[feats], train.y)
        fitted[name] = m
        base = max(train.y.mean(), 1 - train.y.mean())
        rows.append({"Model": name, "Accuracy (leave-one-bank-out)": accuracy_score(train.y[ok], preds[ok]),
                     "F1 (leave-one-bank-out)": f1_score(train.y[ok], preds[ok], zero_division=0),
                     "Accuracy (time split)": acc_t, "Baseline accuracy": base})
    R = pd.DataFrame(rows).set_index("Model").round(3)
    st.dataframe(R, width="stretch")
    best = R["Accuracy (leave-one-bank-out)"].idxmax()
    c1, c2 = st.columns(2)
    with c1:
        imp = pd.Series(fitted["Random Forest"][-1].feature_importances_, index=feats).sort_values()
        show(go.Figure(go.Bar(x=imp.values, y=imp.index, orientation="h", marker_color=ROYAL)).update_layout(
            title="Random forest: what matters most"), 380)
    with c2:
        co = pd.Series(fitted["Logistic Regression"][-1].coef_[0], index=feats).sort_values()
        show(go.Figure(go.Bar(x=co.values, y=co.index, orientation="h",
                              marker_color=[NEG if v < 0 else ROYAL for v in co.values])).update_layout(
            title="Logistic regression: direction of effect"), 380)
    with st.expander("Decision tree rules"):
        st.code(export_text(fitted["Decision Tree"][-1], feature_names=feats, max_depth=3))
    if len(latest):
        P = pd.DataFrame({n: m.predict_proba(latest[feats])[:, 1] for n, m in fitted.items()}, index=latest.Bank)
        st.markdown("**Model view for the next fiscal year** - probability of 'yes', from each bank's latest year:")
        st.dataframe((P * 100).round(0).astype(int).astype(str) + "%", width="stretch")
    top = imp.index[::-1][:3]
    card(f"<b>Analysis</b><br>• Best model on unseen banks: <b>{best}</b> "
         f"({R.loc[best,'Accuracy (leave-one-bank-out)']*100:.0f}% vs baseline {R.loc[best,'Baseline accuracy']*100:.0f}%).<br>"
         f"• Strongest drivers in the random forest: {', '.join(top)}.<br>"
         f"• Logistic-regression signs show direction: positive bars raise the chance of 'yes', negative bars lower it.<br>"
         f"• With only ~40 bank-years, results are fragile - treat them as exploratory, not as a trading rule.")


# ------------------------------ ARDL ------------------------------
ARDL_REGRESSORS = {"Nifty Bank": "^NSEBANK", "Nifty 50": "^NSEI", "USD/INR": "INR=X", "Brent crude": "BZ=F",
                   "India VIX": "^INDIAVIX", "US 10Y yield": "^TNX", "Gold": "GC=F"}


def ardl_panel(d, yv, xs):
    import statsmodels.api as sm
    d = d.sort_values(["Bank", "FY"]).copy()
    g = d.groupby("Bank")
    cols = {f"{yv} (t-1)": g[yv].shift(1)}
    for x in xs:
        cols[f"{x} (t)"] = d[x]
        cols[f"{x} (t-1)"] = g[x].shift(1)
    Xd = pd.DataFrame(cols)
    Xd = pd.concat([Xd, pd.get_dummies(d.Bank, prefix="Bank", drop_first=True, dtype=float)], axis=1)
    data = pd.concat([d[yv].rename("Y"), Xd], axis=1).dropna()
    if len(data) < len(Xd.columns) + 5:
        st.warning(f"Only {len(data)} complete rows - choose fewer or fuller variables.")
        return
    res = sm.OLS(data.Y, sm.add_constant(data.drop(columns="Y"))).fit(cov_type="HC1")
    st.markdown(f"**Panel ARDL(1,1)** with bank fixed effects · {len(data)} bank-years · R² {res.rsquared:.2f} · "
                f"robust standard errors")
    tab = pd.DataFrame({"Coefficient": res.params, "Std error": res.bse, "p-value": res.pvalues}).round(4)
    st.dataframe(tab, width="stretch")
    phi = res.params[f"{yv} (t-1)"]
    lr = {x: (res.params[f"{x} (t)"] + res.params[f"{x} (t-1)"]) / (1 - phi) for x in xs}
    st.dataframe(pd.Series(lr, name="Long-run effect").round(3).to_frame(), width="stretch")
    sig = [x for x in xs if min(res.pvalues[f"{x} (t)"], res.pvalues[f"{x} (t-1)"]) < 0.1]
    card(f"<b>Analysis</b><br>• Persistence of {yv}: {phi:.2f} (share of last year's value that carries into this year).<br>"
         f"• Long-run effect = (this-year + last-year coefficient) ÷ (1 − persistence).<br>"
         f"• Significant at 10%: {', '.join(sig) if sig else 'none'}.<br>"
         f"• Small sample (4 banks × ~10 years): read as evidence of direction, not precise sizes.")


# ------------------------------ Portfolio optimisation ------------------------------
def max_feasible_return(mu, maxw):
    """Highest return reachable when no asset may exceed `maxw` (fill the best assets first)."""
    left, tot = 1.0, 0.0
    for m_ in sorted(mu, reverse=True):
        w = min(maxw, left)
        tot += w * m_
        left -= w
        if left <= 1e-12:
            break
    return tot


def optimise(mu, cov, objective, maxw, rf, target=None, vol_cap=None):
    from scipy.optimize import minimize
    n = len(mu)
    vol = lambda w: float(np.sqrt(w @ cov @ w))
    cons = [{"type": "eq", "fun": lambda w: w.sum() - 1}]
    if objective == "Target return":
        cons.append({"type": "eq", "fun": lambda w: w @ mu - target})
        fun = vol
    elif objective == "Min volatility":
        fun = vol
    elif objective == "Max return within my risk":
        cons.append({"type": "ineq", "fun": lambda w: vol_cap - vol(w)})
        fun = lambda w: -(w @ mu)
    else:
        fun = lambda w: -((w @ mu - rf) / vol(w))
    r = minimize(fun, np.full(n, 1 / n), method="SLSQP", bounds=[(0, maxw)] * n, constraints=cons,
                 options={"maxiter": 500})
    return r.x if r.success else None


VOL_CAP = {"Very conservative": 0.10, "Conservative": 0.14, "Moderate": 0.18, "Growth": 0.24, "Aggressive": 0.35}


def optimiser_lab():
    st.markdown("Find the best mix of assets using **mean-variance optimisation** (Markowitz) on live Yahoo prices.")
    if not need_libs():
        return
    opts = list(PROJECT_BANKS.values()) + [s for s in NIFTY50 if s not in PROJECT_BANKS.values()] + \
        ["NIFTYBEES.NS", "GOLDBEES.NS", "GILT5YBEES.NS", "LIQUIDBEES.NS", "MON100.NS", "EMBASSY.NS"]
    c1, c2 = st.columns([3, 1])
    assets = c1.multiselect("Assets", opts, default=list(PROJECT_BANKS.values()))
    extra = c2.text_input("Add any Yahoo symbol", placeholder="e.g. AAPL")
    if extra.strip():
        assets = assets + [extra.strip().upper()]
    c = st.columns(4)
    years = c[0].slider("Years of data / horizon", 1, 5, 3, key="opt_years")
    objective = c[1].selectbox("Objective", ["Max Sharpe ratio", "Min volatility", "Max return within my risk", "Target return"])
    rf = c[2].number_input("Risk-free rate %", 0.0, 15.0, RF_RATE, 0.25) / 100
    n = max(len(assets), 1)
    maxw = c[3].slider("Max weight per asset %", int(np.ceil(100 / n)), 100, max(int(np.ceil(100 / n)), 40)) / 100
    if len(assets) < 2:
        st.info("Choose at least 2 assets.")
        return
    px_, _gone = clean_panel(closes(tuple(assets), f"{years}y"), frac=0.8, min_rows=50)
    if _gone:
        st.caption(f"Left out (too little price history on Yahoo): {', '.join(_gone)}")
    if px_.shape[1] < 2 or len(px_) < 60:
        st.error("Not enough overlapping price history from Yahoo.")
        return
    rets = px_.pct_change().dropna()
    mu, cov = rets.mean().values * 252, rets.cov().values * 252
    names = list(px_.columns)
    target = None
    if objective == "Target return":
        target = st.slider("Target return % a year", float(mu.min() * 100), float(mu.max() * 100),
                           float(np.median(mu) * 100)) / 100
    w = optimise(mu, cov, objective, maxw, rf, target, VOL_CAP[profile()])
    if w is None:
        st.error("No portfolio meets these limits. Loosen the max weight or the target.")
        return
    stat = lambda w_: (w_ @ mu, np.sqrt(w_ @ cov @ w_), (w_ @ mu - rf) / np.sqrt(w_ @ cov @ w_))
    eq = np.full(len(mu), 1 / len(mu))
    (r_o, v_o, s_o), (r_e, v_e, s_e) = stat(w), stat(eq)
    m = st.columns(4)
    m[0].metric("Expected return / yr", f"{r_o*100:.1f}%", f"equal-weight {r_e*100:.1f}%", delta_color="off")
    m[1].metric("Volatility / yr", f"{v_o*100:.1f}%", f"equal-weight {v_e*100:.1f}%", delta_color="off")
    m[2].metric("Sharpe ratio", f"{s_o:.2f}", f"equal-weight {s_e:.2f}", delta_color="off")
    m[3].metric("Data used", f"{len(rets)} days")
    rng = np.random.default_rng(0)
    R = rng.dirichlet(np.ones(len(mu)), 3000)
    R = R[(R <= maxw + 1e-9).all(axis=1)]
    rr, vv = R @ mu, np.sqrt(np.einsum("ij,jk,ik->i", R, cov, R))
    fr = []
    wmin = optimise(mu, cov, "Min volatility", maxw, rf)
    lo = wmin @ mu if wmin is not None else mu.min()
    for t in np.linspace(lo, max_feasible_return(mu, maxw) - 1e-6, 25):
        wt = optimise(mu, cov, "Target return", maxw, rf, t)
        if wt is not None:
            fr.append((np.sqrt(wt @ cov @ wt), t))
    f = go.Figure()
    f.add_scatter(x=vv * 100, y=rr * 100, mode="markers", name="Random portfolios",
                  marker=dict(size=4, color=(rr - rf) / vv, colorscale="Blues", showscale=True, colorbar=dict(title="Sharpe")))
    if fr:
        f.add_scatter(x=[a * 100 for a, _ in fr], y=[b * 100 for _, b in fr], mode="lines", name="Efficient frontier",
                      line=dict(color=NAVY, width=3))
    f.add_scatter(x=np.sqrt(np.diag(cov)) * 100, y=mu * 100, mode="markers+text", text=names, textposition="top center",
                  name="Single assets", marker=dict(size=10, color=NEG))
    f.add_scatter(x=[v_o * 100], y=[r_o * 100], mode="markers", name="Optimal", marker=dict(size=18, symbol="star", color="#C9A227"))
    f.add_scatter(x=[v_e * 100], y=[r_e * 100], mode="markers", name="Equal weight", marker=dict(size=12, symbol="diamond", color=DEEP))
    f.update_layout(title=f"Efficient frontier ({years}-year data)", xaxis_title="Volatility % / yr", yaxis_title="Return % / yr")
    show(f, 480)
    W = pd.DataFrame({"Asset": names, "Weight %": (w * 100).round(1), "Exp. return %": (mu * 100).round(1),
                      "Volatility %": (np.sqrt(np.diag(cov)) * 100).round(1)}).sort_values("Weight %", ascending=False)
    c1, c2 = st.columns(2)
    with c1:
        st.dataframe(W, hide_index=True, width="stretch")
    with c2:
        cm = rets.corr().round(2)
        show(go.Figure(go.Heatmap(z=cm.values, x=cm.columns, y=cm.index, colorscale="Blues", texttemplate="%{z:.2f}")).update_layout(
            title="Correlation (low = better diversification)"), 340)
    yrs = np.arange(0, years + 1)
    drift = r_o - 0.5 * v_o ** 2
    med = np.exp(drift * yrs)
    lo_b, hi_b = np.exp(drift * yrs - 1.28 * v_o * np.sqrt(yrs)), np.exp(drift * yrs + 1.28 * v_o * np.sqrt(yrs))
    amt = st.number_input("Amount (₹)", 10_000.0, 10_00_00_000.0, 1_00_000.0, step=10_000.0, key="opt_amt")
    f = go.Figure([go.Scatter(x=yrs, y=hi_b * amt, line=dict(color=ICE), name="Good case (90th)"),
                   go.Scatter(x=yrs, y=lo_b * amt, line=dict(color=ICE), fill="tonexty", name="Poor case (10th)"),
                   go.Scatter(x=yrs, y=med * amt, line=dict(color=ROYAL, width=3), name="Median")])
    f.update_layout(title=f"What {short_inr(amt)} could become over {years} year(s) (if past risk/return repeat)", xaxis_title="Years")
    show(f, 340)
    top = W.iloc[0]
    card(f"<b>Analysis</b><br>• The optimiser puts most weight in <b>{top.Asset}</b> ({top['Weight %']}%).<br>"
         f"• Versus equal weights: Sharpe {s_o:.2f} vs {s_e:.2f}, volatility {v_o*100:.1f}% vs {v_e*100:.1f}%.<br>"
         f"• Optimisation trusts past returns, which change. Re-run yearly and keep a max-weight limit to avoid "
         f"betting everything on last period's winner.")
    if st.button(f"💹 Invest {short_inr(amt)} in these weights (virtual money)", key="opt_buy"):
        buys = []
        for s_, w_ in zip(names, w):
            q = quote(s_)
            if q and w_ > 0.001:
                buys.append((s_, int(amt * w_ // (q["last"] * fx_inr(q["currency"])))))
        done, fails = buy_basket(buys, profile(), note="Optimised portfolio")
        if done:
            st.success(f"Bought {done} assets.")
        else:
            st.warning("Amount too small for whole shares.")
        for m_ in fails:
            st.error(m_)


# ------------------------------ Algorithmic trading ------------------------------
NB_STRAT = "MA cross + MACD/RSI/volume filter"
STRATS = ["SMA crossover", "EMA crossover", "RSI reversal", "MACD crossover", "Bollinger reversal", "ML (Random Forest)",
          NB_STRAT]


def signals(df, strat, p, start):
    c = df.Close
    if strat == NB_STRAT:
        # Multi_ticker_Algo_Trading notebook: SMA(12/26) crossover, confirmed by MACD(12,26,9),
        # RSI(14, Wilder smoothing) and volume above 70% of its 20-day average. Hold until the opposite signal.
        nf, ns = int(p.get("fast", 12)), int(p.get("slow", 26))
        fast, slow = sma(c, nf), sma(c, ns)
        macd = ema(c, 12) - ema(c, 26)
        sig = ema(macd, 9)
        d = c.diff()
        rs_ = d.clip(lower=0).ewm(com=13, min_periods=14).mean() / (-d.clip(upper=0)).ewm(com=13, min_periods=14).mean()
        r_ = 100 - 100 / (1 + rs_)
        has_vol = "Volume" in df and df["Volume"].fillna(0).gt(0).any()
        volok = (df["Volume"] > df["Volume"].rolling(20).mean() * p.get("volx", 0.7)) if has_vol else pd.Series(True, index=c.index)
        up = (fast.shift(1) <= slow.shift(1)) & (fast > slow)
        dn = (fast.shift(1) >= slow.shift(1)) & (fast < slow)
        buy = up & (macd > sig) & (r_ < p.get("rsi_hi", 70)) & volok
        sell = dn & (macd < sig) & (r_ > p.get("rsi_lo", 30)) & volok
        s_ = pd.Series(0.0, index=c.index)
        s_[buy], s_[sell] = 1, -1
        pos = s_.replace(0, np.nan).ffill().fillna(0).eq(1).astype(int)
        lines = {f"Fast MA ({nf})": fast, f"Slow MA ({ns})": slow, "__buy": buy, "__sell": sell}
        if not has_vol:
            lines["__novol"] = pd.Series(dtype=float)
        return pos, lines
    if strat in ("SMA crossover", "EMA crossover"):
        f_ = sma if strat.startswith("SMA") else ema
        fast, slow = f_(c, p["fast"]), f_(c, p["slow"])
        return (fast > slow).astype(int), {f"{strat[:3]} {p['fast']}": fast, f"{strat[:3]} {p['slow']}": slow}
    if strat == "MACD crossover":
        mac = ema(c, 12) - ema(c, 26)
        return (mac > ema(mac, 9)).astype(int), {"EMA 12": ema(c, 12), "EMA 26": ema(c, 26)}
    if strat in ("RSI reversal", "Bollinger reversal"):
        r_ = rsi(c)
        mid, sd = sma(c, 20), c.rolling(20).std()
        pos, cur = [], 0
        for i in range(len(c)):
            if strat == "RSI reversal":
                if cur == 0 and r_.iloc[i] < p["low"]:
                    cur = 1
                elif cur == 1 and r_.iloc[i] > p["high"]:
                    cur = 0
            else:
                if cur == 0 and c.iloc[i] < mid.iloc[i] - 2 * sd.iloc[i]:
                    cur = 1
                elif cur == 1 and c.iloc[i] > mid.iloc[i]:
                    cur = 0
            pos.append(cur)
        lines = {"SMA 20": mid} if strat == "Bollinger reversal" else {}
        if strat == "Bollinger reversal":
            lines.update({"Upper band": mid + 2 * sd, "Lower band": mid - 2 * sd})
        return pd.Series(pos, index=c.index), lines
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.impute import SimpleImputer
    from sklearn.pipeline import make_pipeline
    X = tech_features(df)
    if len(X) < 150:
        raise ValueError("The ML strategy needs at least 150 observations to train")
    y = (c.shift(-1) > c).astype(int)
    tr = X.index < pd.Timestamp(start)
    if tr.sum() < 250:
        tr = np.arange(len(X)) < len(X) // 2
    m = make_pipeline(SimpleImputer(strategy="median"),
                      RandomForestClassifier(n_estimators=200, max_depth=6, min_samples_leaf=20, random_state=0, n_jobs=-1))
    m.fit(X[tr].iloc[50:-1], y[tr].iloc[50:-1])
    prob = pd.Series(m.predict_proba(X)[:, 1], index=X.index)
    pos = (prob > p["thr"]).astype(int)
    pos[tr] = 0
    return pos, {"SMA 50": sma(c, 50)}


def backtest(df, pos, start, end, capital, cost):
    c = df.Close.loc[start:end]
    pos = pos.loc[c.index]
    r = c.pct_change().fillna(0)
    held = pos.shift(1).fillna(0)                       # trade on next day's close after the signal
    turns = held.diff().abs().fillna(held.iloc[0])
    strat = held * r - turns * cost
    eq, bh = capital * (1 + strat).cumprod(), capital * (1 + r).cumprod()
    yrs = max((c.index[-1] - c.index[0]).days / 365.25, 1 / 12)
    trades, entry = [], None
    for d, h, px_ in zip(c.index, held, c):
        if h == 1 and entry is None:
            entry = (d, px_)
        elif h == 0 and entry is not None:
            trades.append(dict(Buy=str(entry[0].date()), **{"Buy price": round(entry[1], 2)}, Sell=str(d.date()),
                               **{"Sell price": round(px_, 2), "Return %": round((px_ / entry[1] - 1 - 2 * cost) * 100, 2)}))
            entry = None
    if entry is not None:
        trades.append(dict(Buy=str(entry[0].date()), **{"Buy price": round(entry[1], 2)}, Sell="still open",
                           **{"Sell price": round(c.iloc[-1], 2), "Return %": round((c.iloc[-1] / entry[1] - 1 - cost) * 100, 2)}))
    T = pd.DataFrame(trades)
    sd = strat.std() * np.sqrt(252)
    met = {"Total return %": (eq.iloc[-1] / capital - 1) * 100, "Buy & hold %": (bh.iloc[-1] / capital - 1) * 100,
           "CAGR %": ((eq.iloc[-1] / capital) ** (1 / yrs) - 1) * 100,
           "Sharpe": (strat.mean() * 252 - RF_RATE / 100) / sd if sd > 0.02 else np.nan,   # undefined if almost never invested
           "Max drawdown %": ((eq / eq.cummax()) - 1).min() * 100, "Trades": len(T),
           "Win rate %": (T["Return %"] > 0).mean() * 100 if len(T) else np.nan,
           "Time in market %": held.mean() * 100}
    return eq, bh, T, met, held


def algo_lab():
    st.markdown("Backtest a rule-based **trading algorithm** on live Yahoo data, for 1-5 years or any dates in between. "
                "Long-only (buy or stay in cash), trades at the next day's close, with costs.")
    c = st.columns(3)
    bank_opts = list(PROJECT_BANKS.values())
    sym = c[0].selectbox("Stock", bank_opts + [s for s in NIFTY50 if s not in bank_opts], key="algo_sym")
    other = c[0].text_input("…or any Yahoo symbol", key="algo_other")
    sym = other.strip().upper() or sym
    mode = c[1].radio("Period", ["Last N years", "Custom dates"], horizontal=True)
    today = pd.Timestamp.today().normalize()
    if mode == "Last N years":
        n_y = c[1].slider("Years", 1, 5, 2, key="algo_years")
        start, end = today - pd.DateOffset(years=n_y), today
    else:
        dr = c[1].date_input("From - to", value=((today - pd.DateOffset(years=3)).date(), today.date()),
                             min_value=(today - pd.DateOffset(years=5)).date(), max_value=today.date())
        start, end = (pd.Timestamp(dr[0]), pd.Timestamp(dr[1])) if isinstance(dr, (tuple, list)) and len(dr) == 2 else (today - pd.DateOffset(years=3), today)
        if (end - start).days < 90:
            st.warning("Choose at least 3 months.")
            return
    strat = c[2].selectbox("Strategy", STRATS)
    p = {}
    cc = st.columns(4)
    if "crossover" in strat and not strat.startswith("MACD"):
        p["fast"] = cc[0].number_input("Fast average (days)", 3, 100, 20 if strat.startswith("SMA") else 12)
        p["slow"] = cc[1].number_input("Slow average (days)", 10, 250, 50 if strat.startswith("SMA") else 26)
        if p["fast"] >= p["slow"]:
            st.warning("Fast average must be shorter than the slow one.")
            return
    elif strat == "RSI reversal":
        p["low"] = cc[0].number_input("Buy when RSI below", 10, 45, 30)
        p["high"] = cc[1].number_input("Sell when RSI above", 55, 90, 70)
    elif strat.startswith("ML"):
        p["thr"] = cc[0].slider("Buy if P(up) above", 0.50, 0.70, 0.55, 0.01)
    capital = cc[2].number_input("Capital (₹)", 10_000.0, 10_00_00_000.0, 1_00_000.0, step=10_000.0)
    cost = cc[3].number_input("Cost per trade %", 0.0, 1.0, 0.12, 0.01) / 100
    df = history(sym, "10y", "1d")
    if df.empty or df.loc[start:end].shape[0] < 40:
        st.error("Not enough Yahoo data for this symbol and period.")
        return
    if not need_libs() and strat.startswith("ML"):
        return
    pos, lines = signals(df, strat, p, start)
    eq, bh, T, met, held = backtest(df, pos, start, end, capital, cost)
    m = st.columns(4)
    m[0].metric("Strategy return", f"{met['Total return %']:+.1f}%", f"buy & hold {met['Buy & hold %']:+.1f}%", delta_color="off")
    m[1].metric("CAGR", f"{met['CAGR %']:+.1f}%")
    m[2].metric("Sharpe", f"{met['Sharpe']:.2f}")
    m[3].metric("Max drawdown", f"{met['Max drawdown %']:.1f}%")
    m = st.columns(4)
    m[0].metric("Trades", met["Trades"])
    m[1].metric("Win rate", f"{met['Win rate %']:.0f}%" if pd.notna(met["Win rate %"]) else "—")
    m[2].metric("Time in market", f"{met['Time in market %']:.0f}%")
    m[3].metric("Final value", short_inr(eq.iloc[-1]))
    d = df.loc[start:end]
    f = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.62, 0.38], vertical_spacing=0.05)
    f.add_scatter(x=d.index, y=d.Close, name="Price", line=dict(color=ROYAL, width=1.8), row=1, col=1)
    for k, s_ in [(k, v) for k, v in lines.items() if not k.startswith("__")]:
        f.add_scatter(x=d.index, y=s_.loc[d.index], name=k, line=dict(width=1.2, dash="dot"), row=1, col=1)
    ch = held.diff().fillna(0)
    buys, sells = ch[ch > 0].index, ch[ch < 0].index
    f.add_scatter(x=buys, y=d.Close.loc[buys], mode="markers", name="Buy", marker=dict(symbol="triangle-up", size=11, color=POS), row=1, col=1)
    f.add_scatter(x=sells, y=d.Close.loc[sells], mode="markers", name="Sell", marker=dict(symbol="triangle-down", size=11, color=NEG), row=1, col=1)
    f.add_scatter(x=eq.index, y=eq, name="Strategy ₹", line=dict(color=NAVY, width=2), row=2, col=1)
    f.add_scatter(x=bh.index, y=bh, name="Buy & hold ₹", line=dict(color="#888", dash="dash"), row=2, col=1)
    f.update_layout(title=f"{sym} · {strat} · {start.date()} to {end.date()}")
    show(f, 620)
    with st.expander(f"Trade log ({len(T)} trades)"):
        st.dataframe(T, hide_index=True, width="stretch")
    comp = []
    defaults = {NB_STRAT: {"fast": 12, "slow": 26}, "SMA crossover": {"fast": 20, "slow": 50}, "EMA crossover": {"fast": 12, "slow": 26},
                "RSI reversal": {"low": 30, "high": 70}, "MACD crossover": {}, "Bollinger reversal": {},
                "ML (Random Forest)": {"thr": 0.55}}
    for s_ in STRATS:
        try:
            ps, _ = signals(df, s_, defaults[s_] if s_ != strat else p, start)
            comp.append({"Strategy": s_, **backtest(df, ps, start, end, capital, cost)[3]})
        except Exception:
            pass
    C = pd.DataFrame(comp).set_index("Strategy").round(2)
    st.markdown("**All strategies on the same stock and period** (default settings):")
    st.dataframe(C, width="stretch")
    best = C["Sharpe"].idxmax()
    beat = int((C["Total return %"] > C["Buy & hold %"]).sum())
    card(f"<b>Analysis</b><br>• Best risk-adjusted strategy here: <b>{best}</b> (Sharpe {C.loc[best,'Sharpe']:.2f}).<br>"
         f"• {beat} of {len(C)} strategies beat buy & hold in this period. Trend rules (SMA/EMA/MACD) do well in "
         f"strong trends; reversal rules (RSI/Bollinger) do well in sideways markets.<br>"
         f"• Results depend on the period - test 1, 3 and 5 years before trusting a rule.")
    st.markdown("**Signal today**")
    now = int(pos.iloc[-1])
    have = ss.acct["holdings"].get(sym, {}).get("qty", 0)
    st.markdown(f"{strat} says: **{'BE IN THE STOCK (buy/hold)' if now else 'STAY IN CASH (sell/avoid)'}** · you hold {have} shares.")
    qty = st.number_input("Shares to buy if signal is BUY", 1, 100000, 10, key="algo_qty")
    if st.button("Apply today's signal to my virtual account", key="algo_apply"):
        q = quote(sym)
        if not q:
            st.error("No live price.")
        elif now and have == 0:
            ok, msg = execute(sym, "BUY", int(qty), q["last"], q["currency"], note=f"Algo: {strat}")
            (st.success if ok else st.error)(msg)
        elif not now and have > 0:
            ok, msg = execute(sym, "SELL", int(have), q["last"], q["currency"], note=f"Algo: {strat}")
            (st.success if ok else st.error)(msg)
        else:
            st.info("No trade needed - your position already matches the signal.")


# ------------------------------ Bank Research page ------------------------------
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
    rets = c.pct_change(fill_method=None)
    vol = rets.std() * np.sqrt(252) * 100                           # each index on its own days - one gap cannot blank the chart
    rr = pd.DataFrame({"Volatility %": vol, "1Y return %": table["1Y"]}).dropna()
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
                                 **{"SMA 20": round(sma(x, 20).iloc[-1], 2), "EMA 20": round(ema(x, 20).iloc[-1], 2),
                                    "EMA 20 vs 50": "Above (bullish)" if ema(x, 20).iloc[-1] > ema(x, 50).iloc[-1] else "Below (bearish)"},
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
        ovl_dd = st.multiselect("Moving averages", OVERLAYS, default=["SMA 50", "EMA 20"], key="dd_ovl")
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
            add_overlays(f, c, ovl_dd)
            f.add_scatter(x=c.index, y=rsi(c), line=dict(color=DEEP), name="RSI", row=2, col=1)
            f.add_hline(y=70, line_dash="dot", line_color=NEG, row=2, col=1)
            f.add_hline(y=30, line_dash="dot", line_color=POS, row=2, col=1)
            f.add_bar(x=c.index, y=macd - sig, marker_color=SKY, name="MACD hist", row=3, col=1)
            f.add_scatter(x=c.index, y=macd, line=dict(color=NAVY), name="MACD", row=3, col=1)
            f.update_layout(title=f"{sym}: Bollinger bands, RSI(14), MACD, moving averages")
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
        B, r2, nweeks, notes = (factor_model(g, s, list(FACTORS)) if not (g.empty or s.empty)
                                else (pd.DataFrame(), pd.Series(dtype=float), 0, []))
        if B.empty:
            st.error("Not enough overlapping live data to estimate sensitivities right now - try Refresh live data.")
        else:
            st.caption(f"Sensitivities estimated live from {nweeks} weeks of Yahoo data (regression). "
                       "Units: % sector move per 1% factor move (US 10Y: per 1 bp)."
                       + (" Note: " + "; ".join(notes) + "." if notes else ""))
            pick = st.selectbox("Scenario", list(SCENARIOS) + ["Build my own"], key="wm_scen")
            shock_d = dict.fromkeys(FACTORS, 0.0)
            if pick == "Build my own":
                cols = st.columns(3)
                rng_ = {"S&P 500": 20, "Brent crude": 40, "USD/INR": 10, "US 10Y yield": 100, "Shanghai": 20, "US VIX": 100}
                unit = {"US 10Y yield": "bps"}
                for k, f in enumerate(FACTORS):
                    shock_d[f] = cols[k % 3].slider(f"{f} ({unit.get(f, '%')})", -float(rng_[f]), float(rng_[f]), 0.0,
                                                    key=f"wm_{f}")
            else:
                shock_d.update(SCENARIOS[pick])
            shocks = np.array([shock_d[f] for f in FACTORS])
            if not shocks.any():
                st.info("Move at least one slider away from 0 to see the estimated impact.")
            imp = pd.Series(B.values @ shocks, index=B.index).sort_values()
            f = go.Figure(go.Bar(x=imp.values, y=imp.index, orientation="h",
                                 marker_color=[NEG if v < 0 else ROYAL for v in imp.values]))
            f.update_layout(title="Estimated impact on Indian sectors (%)")
            show(f, 420)
            if ss.acct["holdings"]:
                st.caption("Your portfolio impact ≈ Nifty 50 impact × your equity share: "
                           f"{imp.get('Nifty 50', 0):+.2f}%")
            Bd = B.copy()
            if "US 10Y yield" in Bd:                                    # per 1 bp is tiny - show per 10 bp
                Bd["US 10Y yield"] = Bd["US 10Y yield"] * 10
                Bd = Bd.rename(columns={"US 10Y yield": "US 10Y yield (per 10 bp)"})
            f = go.Figure(go.Heatmap(z=Bd.values, x=Bd.columns, y=Bd.index, colorscale="RdBu", zmid=0, texttemplate="%{z:.2f}"))
            f.update_layout(title="Live sensitivity matrix (% sector move per 1% factor move)")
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
            st.info("Buy something in Discover & Trade, or invest a plan from Profile & Plan.")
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


# ============================================================================
# INVESTSIM SCREENS: Home, Explore, Portfolio, Compete, Coach, Bank Lab, About
# ============================================================================

# ------------------------------ portfolio history & metrics ------------------------------
def _period_for_days(days):
    for p, d in (("1mo", 30), ("3mo", 90), ("6mo", 180), ("1y", 365), ("2y", 730), ("5y", 1826), ("10y", 3652)):
        if days + 10 <= d:
            return p
    return "max"


@st.cache_data(ttl=300, show_spinner=False)
def _equity_curve(txns_json, start_cash):
    """Rebuild the daily value of a portfolio from its transactions and daily closing prices."""
    tx = pd.DataFrame(json.loads(txns_json))
    if tx.empty:
        return pd.DataFrame()
    tx["date"] = pd.to_datetime(tx["time"]).dt.normalize()
    today = pd.Timestamp.today().normalize()
    start = tx.date.min()
    idx = pd.bdate_range(start, today)
    if len(idx) == 0:
        idx = pd.DatetimeIndex([start])
    syms = tuple(sorted(tx.symbol.unique()))
    px_ = closes(syms, _period_for_days((today - start).days))
    if not px_.empty:
        px_ = px_.reindex(px_.index.union(idx)).ffill().reindex(idx)
    sign = np.where(tx.side == "BUY", 1, -1)
    q = (tx.assign(sq=tx.qty * sign).pivot_table(index="date", columns="symbol", values="sq", aggfunc="sum")
         .reindex(idx).fillna(0).cumsum())
    flow = np.where(tx.side == "BUY", -(tx.value_inr + tx.charges), tx.value_inr - tx.charges)
    cash = start_cash + pd.Series(flow, index=tx.date).groupby(level=0).sum().reindex(idx).fillna(0).cumsum()
    val = cash.copy()
    for s in q.columns:
        cur = tx.loc[tx.symbol == s, "currency"].iloc[0] if "currency" in tx else "INR"
        rate = fx_inr(cur)
        if not px_.empty and s in px_ and px_[s].notna().any():
            p = px_[s].bfill()
        else:                                            # no price history: use trade prices
            p = tx[tx.symbol == s].groupby("date").price.last().reindex(idx).ffill().bfill()
        val = val + q[s] * p * (rate if np.isfinite(rate) else 1)
    return pd.DataFrame({"value": val, "cash": cash})


def equity_curve(acct):
    if not acct.get("txns"):
        return pd.DataFrame()
    return _equity_curve(json.dumps(acct["txns"], default=str), float(acct["start"]))


def perf_metrics(curve, start_cash):
    out = {"days": 0}
    if curve.empty:
        return out
    v = curve["value"]
    r = v.pct_change().dropna()
    out["days"] = len(v)
    out["total_return"] = (v.iloc[-1] / start_cash - 1) * 100
    yrs = max((v.index[-1] - v.index[0]).days / 365.25, 1 / 365)
    out["cagr"] = ((v.iloc[-1] / start_cash) ** (1 / yrs) - 1) * 100 if yrs >= 0.25 else np.nan
    out["vol"] = r.std() * np.sqrt(252) * 100 if len(r) > 5 else np.nan
    out["sharpe"] = ((r.mean() * 252 - RF_RATE / 100) / (r.std() * np.sqrt(252))) if len(r) >= 20 and r.std() > 0 else np.nan
    out["max_dd"] = ((v / v.cummax()) - 1).min() * 100
    out["cash_share"] = (curve["cash"] / v).mean() * 100
    n = closes(("^NSEI",), _period_for_days((v.index[-1] - v.index[0]).days))
    if not n.empty and "^NSEI" in n:
        nn = n["^NSEI"].reindex(n.index.union(v.index)).ffill().reindex(v.index).bfill()
        out["nifty_return"] = (nn.iloc[-1] / nn.iloc[0] - 1) * 100
        nr = nn.pct_change().dropna()
        if len(r) >= 20 and nr.var() > 0:
            al = pd.concat([r, nr], axis=1).dropna()
            out["beta"] = np.cov(al.iloc[:, 0], al.iloc[:, 1])[0, 1] / al.iloc[:, 1].var()
        out["nifty_curve"] = nn / nn.iloc[0] * start_cash
    return out


# ------------------------------ HOME ------------------------------


# ------------------------------ EXPLORE ------------------------------


# ------------------------------ PORTFOLIO ------------------------------
def holdings_panel():
    A = ss.acct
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
    if len(hdf):
        c1, c2 = st.columns([2, 1])
        c1.dataframe(hdf, hide_index=True, width="stretch")
        sec = hdf.groupby("Sector")["Value ₹"].sum().reset_index()
        sec.loc[len(sec)] = ["Cash", A["cash"]]
        with c2:
            show(px.pie(sec, names="Sector", values="Value ₹", hole=0.55, title="Allocation incl. cash"), 330)
        c1, c2 = st.columns([2, 1])
        sell_sym = c1.selectbox("Quick sell all of", hdf.Symbol)
        if c2.button("Sell entire position", width="stretch"):
            qq = quote(sell_sym)
            ok, msg = execute(sell_sym, "SELL", int(A["holdings"][sell_sym]["qty"]), qq["last"], qq["currency"])
            (st.success if ok else st.error)(msg)
            st.rerun()
    else:
        st.info("No holdings yet. Go to Discover & Trade, or invest a full plan from Profile & Plan.")
    if A["orders"]:
        st.markdown("**Open limit orders**")
        st.dataframe(pd.DataFrame(A["orders"]), hide_index=True, width="stretch")
        if st.button("Cancel all open orders"):
            A["orders"] = []
            save_account()
            st.rerun()
    if A["txns"]:
        with st.expander("Transaction history"):
            st.dataframe(pd.DataFrame(A["txns"][::-1]), hide_index=True, width="stretch")
    with st.expander("Reset this portfolio"):
        cap = st.number_input("Starting virtual capital (₹)", 10_000, 10_00_00_000, 10_00_000, step=50_000)
        if st.button("Reset portfolio"):
            prof_ = ss.acct.get("profile")
            ss.acct = new_account(cap)
            ss.acct["profile"] = prof_
            ss.user["portfolios"][ss.user["active"]] = ss.acct
            save_account()
            st.rerun()


def performance_panel():
    A = ss.acct
    curve = equity_curve(A)
    if curve.empty:
        st.info("Make your first trade to start tracking performance.")
        return
    m = perf_metrics(curve, A["start"])
    k = st.columns(4)
    k[0].metric("Total return", f"{m['total_return']:+.2f}%",
                f"Nifty {m['nifty_return']:+.2f}%" if "nifty_return" in m else None, delta_color="off")
    k[1].metric("CAGR (annualised)", f"{m['cagr']:.1f}%" if pd.notna(m.get("cagr")) else "after 3 months",
                help="Annualised return - shown once the portfolio is at least 3 months old")
    k[2].metric("Volatility (std. dev.)", f"{m['vol']:.1f}%" if pd.notna(m.get("vol")) else "—")
    k[3].metric("Sharpe ratio", f"{m['sharpe']:.2f}" if pd.notna(m.get("sharpe")) else "after 20 days",
                help=f"Return above the {RF_RATE}% risk-free rate per unit of risk")
    k = st.columns(4)
    k[0].metric("Maximum drawdown", f"{m['max_dd']:.1f}%", help="Largest fall from a peak")
    k[1].metric("Beta vs Nifty", f"{m['beta']:.2f}" if pd.notna(m.get("beta", np.nan)) else "after 20 days")
    k[2].metric("Average cash held", f"{m['cash_share']:.0f}%")
    k[3].metric("Days tracked", m["days"])
    f = go.Figure([go.Scatter(x=curve.index, y=curve["value"], name="Your portfolio", line=dict(color=ROYAL, width=2.5))])
    if "nifty_curve" in m:
        f.add_scatter(x=m["nifty_curve"].index, y=m["nifty_curve"], name="Same money in Nifty 50",
                      line=dict(color=NAVY, dash="dash"))
    bn = closes(("^NSEBANK",), _period_for_days((curve.index[-1] - curve.index[0]).days))
    bank_ret = None
    if not bn.empty and "^NSEBANK" in bn:
        bb = bn["^NSEBANK"].reindex(bn.index.union(curve.index)).ffill().reindex(curve.index).bfill()
        if bb.notna().all() and bb.iloc[0] > 0:
            f.add_scatter(x=bb.index, y=bb / bb.iloc[0] * A["start"], name="Same money in Bank Nifty",
                          line=dict(color="#8A94A6", dash="dot"))
            bank_ret = (bb.iloc[-1] / bb.iloc[0] - 1) * 100
    f.update_layout(title="Portfolio value vs Nifty 50 and Bank Nifty", yaxis_title="₹")
    show(tidy(f, 420), 420)
    if bank_ret is not None:
        st.caption(f"Over the same days: your portfolio {m['total_return']:+.2f}% · Nifty 50 "
                   f"{m.get('nifty_return', float('nan')):+.2f}% · Bank Nifty {bank_ret:+.2f}%.")
    st.caption("Values use daily closing prices (live price for today). Metrics need some history: "
               "Sharpe and beta after 20 trading days, CAGR after 3 months.")


def page_portfolio():
    banner(f"My Portfolio · {ss.user['active']}", f"Risk profile: {profile()}. Track, stress-test and rebalance what "
           "you bought. Switch or create portfolios in the sidebar.")
    t = st.tabs(["Holdings & orders", "Performance vs Nifty & Bank Nifty", "Build by sector", "Risk health & stress tests",
                 "Quick optimiser"])
    with t[0]:
        holdings_panel()
    with t[1]:
        performance_panel()
    with t[2]:
        page_sector_builder()
    with t[3]:
        page_risk()
    with t[4]:
        optimiser_lab()
    next_step("Review your decisions in Coach", "🧠 Coach & Compete", "ns_port")


def page_profile_plan():
    banner("Profile & Plan", "Turn research into a personal plan: your risk profile, monthly surplus and goal, a plan "
           "that fits, and one click to invest it with virtual money.")
    t1, t2 = st.tabs(["Risk profile & plan", "Compare profiles"])
    with t1:
        page_advisor()
    with t2:
        compare_profiles()
    next_step("Trade virtually", "🔎 Discover & Trade", "ns_plan")


def page_discover():
    banner("Discover & Trade", "Go from the banks to the wider market: research any company, read sectors and trends, "
           "follow world news, and trade with virtual money.")
    t = st.tabs(["Trade & company research", "Sector analysis", "Trends & indicators", "Global news & shock simulator",
                 "Strategy lab"])
    with t[0]:
        page_trading()
    with t[1]:
        st.markdown("**Banking first**")
        market_strip(False, {"Bank Nifty": "^NSEBANK", "PSU Bank": "^CNXPSUBANK", "Financial Services": "NIFTY_FIN_SERVICE.NS"})
        page_sectors()
    with t[2]:
        page_trends()
    with t[3]:
        page_global()
    with t[4]:
        view = st.radio("Tool", ["Algorithmic trading backtest", "ML price-direction models"], horizontal=True,
                        label_visibility="collapsed", key="disc_tool")
        if view.startswith("Algo"):
            algo_lab()
        elif need_libs():
            ml_market_lab()
    next_step("Track it in My Portfolio", "💼 My Portfolio", "ns_disc")


# ------------------------------ COMPETE ------------------------------
CHALLENGES = [
    ("first", "First trade", "Buy any stock.", 10),
    ("diverse", "Beginner investor", "Hold 5 or more stocks across at least 3 sectors.", 20),
    ("sectors", "Sector expert", "Hold stocks in 4 or more sectors.", 20),
    ("risk", "Risk manager", "Keep yearly volatility below 15% (after 20 days).", 30),
    ("long", "Long-term investor", "Hold one stock for 30 days or more.", 30),
    ("value", "Value investor", "Hold 3 stocks with P/E below 20 and P/B below 3.", 30),
    ("stops", "Disciplined trader", "Every stock you hold has a stop-loss.", 15),
    ("beat", "Beat the Nifty", "Beat the Nifty 50 since your first trade (after 30 days).", 50),
    ("lab", "Researcher", "Run an analysis in Bank Lab.", 10),
]
LEVELS = [(0, "Beginner"), (50, "Learner"), (100, "Investor"), (170, "Analyst"), (215, "Pro")]


def level_of(pts):
    return [n for p, n in LEVELS if pts >= p][-1]


def check_challenges(A, curve, m):
    h = A["holdings"]
    secs = {v.get("sector", "Other") for v in h.values()}
    first_buy = {}
    for t in A["txns"]:
        if t["side"] == "BUY":
            first_buy.setdefault(t["symbol"], t["time"])
    held_days = max([(pd.Timestamp.today() - pd.Timestamp(first_buy[s])).days for s in h if s in first_buy] or [0])
    value_n = 0
    if len(h) >= 3:
        for s in list(h)[:15]:
            i = info(s)
            if 0 < (i.get("trailingPE") or 99) < 20 and 0 < (i.get("priceToBook") or 99) < 3:
                value_n += 1
    res = {
        "first": (bool(A["txns"]), f"{len(A['txns'])} trades"),
        "diverse": (len(h) >= 5 and len(secs) >= 3, f"{len(h)} stocks, {len(secs)} sectors"),
        "sectors": (len(secs) >= 4, f"{len(secs)} sectors"),
        "risk": (m.get("days", 0) >= 20 and pd.notna(m.get("vol")) and m["vol"] < 15,
                 f"volatility {m['vol']:.1f}%" if pd.notna(m.get("vol", np.nan)) else "needs history"),
        "long": (held_days >= 30, f"longest hold {held_days} days"),
        "value": (value_n >= 3, f"{value_n} value stocks"),
        "stops": (bool(h) and all(v.get("sl") for v in h.values()),
                  f"{sum(1 for v in h.values() if v.get('sl'))}/{len(h)} with stop-loss"),
        "beat": (m.get("days", 0) >= 21 and "nifty_return" in m and m["total_return"] > m["nifty_return"],
                 f"you {m.get('total_return', 0):+.1f}% vs Nifty {m.get('nifty_return', 0):+.1f}%" if "nifty_return" in m else "needs history"),
        "lab": (bool(A.get("flags", {}).get("bank_lab")), "Bank Lab used" if A.get("flags", {}).get("bank_lab") else "not yet"),
    }
    return res


def challenge_summary(A, curve, m):
    res = check_challenges(A, curve, m)
    done = [c for c in CHALLENGES if res[c[0]][0]]
    return len(done), len(CHALLENGES), sum(c[3] for c in done)


@st.cache_data(ttl=300, show_spinner=False)
def leaderboard_rows():
    rows = []
    if not DATA_DIR.exists():
        return pd.DataFrame()
    for f in DATA_DIR.glob("*.json"):
        try:
            u = json.loads(f.read_text())
        except Exception:
            continue
        for pname, a in u.get("portfolios", {}).items():
            if not a.get("txns"):
                continue
            curve = equity_curve(a)
            m = perf_metrics(curve, a["start"])
            rows.append({"Investor": u.get("display") or f.stem, "Group": u.get("group", "") or "—",
                         "Portfolio": pname, "Return %": round(m.get("total_return", np.nan), 2),
                         "Nifty same period %": round(m.get("nifty_return", np.nan), 2),
                         "Sharpe": round(m.get("sharpe", np.nan), 2), "Max drawdown %": round(m.get("max_dd", np.nan), 2),
                         "Days": m.get("days", 0)})
    return pd.DataFrame(rows)


def page_compete(show_banner=True):
    if show_banner:
        banner("Compete", "Leaderboards reward skill, not luck: ranks use risk-adjusted returns (Sharpe ratio).")
    else:
        st.caption("Leaderboards reward skill, not luck: ranks use risk-adjusted returns (Sharpe ratio).")
    with st.expander("Your competition settings", expanded=not ss.user.get("group")):
        c1, c2 = st.columns(2)
        disp = c1.text_input("Display name on leaderboards", value=ss.user.get("display") or ss.acct_name)
        grp = c2.text_input("Group or college code (share it with friends)", value=ss.user.get("group", ""),
                            placeholder="e.g. FA-2026-SECTION-A")
        if st.button("Save settings"):
            ss.user["display"], ss.user["group"] = disp.strip(), grp.strip().upper()
            save_account()
            leaderboard_rows.clear()
            st.success("Saved.")
    t1, t2 = st.tabs(["Leaderboard", "Challenges"])
    with t1:
        lb = leaderboard_rows()
        if lb.empty:
            st.info("No ranked portfolios yet. Make a trade to join the leaderboard.")
        else:
            scope = st.radio("Show", ["Everyone", "My group only"], horizontal=True)
            if scope.startswith("My") and ss.user.get("group"):
                lb = lb[lb.Group == ss.user["group"]]
            ranked = lb[lb.Days >= 20].sort_values(["Sharpe", "Return %"], ascending=False)
            warm = lb[lb.Days < 20].sort_values("Return %", ascending=False)
            if len(ranked):
                ranked.insert(0, "Rank", range(1, len(ranked) + 1))
                st.markdown("**Ranked by Sharpe ratio** (return per unit of risk)")
                st.dataframe(ranked, hide_index=True, width="stretch")
            if len(warm):
                st.markdown("**Warming up** - ranked once a portfolio has 20 trading days of history")
                st.dataframe(warm, hide_index=True, width="stretch")
            st.caption("Why Sharpe and not plain return? Two portfolios can both make 15%. The one with smaller "
                       "swings showed more skill and less luck, so it ranks higher. No cash prizes are offered.")
    with t2:
        curve = equity_curve(ss.acct)
        m = perf_metrics(curve, ss.acct["start"])
        res = check_challenges(ss.acct, curve, m)
        done, tot, pts = challenge_summary(ss.acct, curve, m)
        k = st.columns(3)
        k[0].metric("Completed", f"{done}/{tot}")
        k[1].metric("Points", pts)
        k[2].metric("Level", level_of(pts))
        cols = st.columns(3)
        for i, (cid, name, desc, p) in enumerate(CHALLENGES):
            ok, prog = res[cid]
            badge = "🏅" if ok else "⬜"
            cols[i % 3].markdown(f'<div class="is-card is-tile{" is-done" if ok else ""}"><b>{badge} {name}</b> · {p} pts'
                                 f'<br><small>{desc}</small><br><small><i>{prog}</i></small></div>', unsafe_allow_html=True)


# ------------------------------ COACH ------------------------------
SECTOR_TO_IDX = {"Banking": "Bank", "Financials": "Financial Services", "Financial Services": "Financial Services",
                 "IT": "IT", "Technology": "IT", "FMCG": "FMCG", "Consumer Defensive": "FMCG", "Auto": "Auto",
                 "Consumer Cyclical": "Auto", "Pharma & Health": "Pharma", "Healthcare": "Pharma", "Energy": "Energy",
                 "Power": "Energy", "Utilities": "Energy", "Metals": "Metal", "Basic Materials": "Metal",
                 "Infra & Capital Goods": "Infra", "Industrials": "Infra", "Materials": "Infra", "Real Estate": "Realty",
                 "PSU Bank": "PSU Bank"}
SCENARIOS = {"Oil shock: Brent crude +25%": {"Brent crude": 25},
             "Rupee slide: USD/INR +4%": {"USD/INR": 4},
             "US sell-off: S&P 500 −10%, VIX +60%": {"S&P 500": -10, "US VIX": 60},
             "US rates jump: 10-year yield +50 bps": {"US 10Y yield": 50},
             "China slowdown: Shanghai −10%": {"Shanghai": -10},
             "Calm global rally: S&P 500 +6%, VIX −25%": {"S&P 500": 6, "US VIX": -25}}


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def factor_betas():
    """Weekly sensitivity of each NSE sector index to global factors, estimated on 2 years of data."""
    g = closes(tuple(FACTORS.values()), "2y").rename(columns={v: k for k, v in FACTORS.items()})
    s = closes(tuple(SECTOR_IDX.values()) + ("^NSEI",), "2y").rename(
        columns={**{v: k for k, v in SECTOR_IDX.items()}, "^NSEI": "Nifty 50"})
    if g.empty or s.empty:
        raise _NoData                                               # do not cache a failed download
    B, _, n, _ = factor_model(g, s, list(FACTORS))
    if B.empty or n < 20 or "Nifty 50" not in B.index:
        raise _NoData
    return B


def fifo_holding_days(txns):
    lots, held = {}, []
    for t in txns:
        d = pd.Timestamp(t["time"])
        if t["side"] == "BUY":
            lots.setdefault(t["symbol"], []).append([d, t["qty"]])
        else:
            q = t["qty"]
            for lot in lots.get(t["symbol"], []):
                if q <= 0:
                    break
                take = min(q, lot[1])
                if take > 0:
                    held.append(((d - lot[0]).days, take))
                    lot[1] -= take
                    q -= take
    now = pd.Timestamp.today()
    for s, ls in lots.items():
        for d, q in ls:
            if q > 0:
                held.append(((now - d).days, q))
    if not held:
        return 0.0
    return float(np.average([h for h, _ in held], weights=[q for _, q in held]))


def coach_why(A, hdf, curve, m):
    if curve.empty:
        st.info("Make some trades first - the coach explains what happened in your portfolio.")
        return
    rows = {}
    for t in A["txns"]:
        if t["side"] == "SELL":
            rows[t["symbol"]] = rows.get(t["symbol"], 0) + t["realized_pnl"]
    for _, r in hdf.iterrows():
        rows[r.Symbol] = rows.get(r.Symbol, 0) + r["P&L ₹"]
    sec_of = {**{t["symbol"]: sector_of(t["symbol"]) for t in A["txns"]}}
    con = pd.DataFrame([{"Symbol": s, "Sector": sec_of.get(s, "Other"), "P&L ₹": round(v),
                         "Contribution %": round(v / A["start"] * 100, 2)} for s, v in rows.items()])
    costs = sum(t["charges"] for t in A["txns"])
    sec = con.groupby("Sector")["Contribution %"].sum().sort_values()
    c1, c2 = st.columns([3, 2])
    with c1:
        f = go.Figure(go.Bar(x=sec.values, y=sec.index, orientation="h",
                             marker_color=[NEG if v < 0 else ROYAL for v in sec.values]))
        f.update_layout(title="What moved your portfolio (contribution by sector, % of starting money)")
        show(f, 340)
    with c2:
        st.dataframe(con.sort_values("Contribution %"), hide_index=True, width="stretch")
    best, worst = con.loc[con["Contribution %"].idxmax()], con.loc[con["Contribution %"].idxmin()]
    lines = [f"Your portfolio returned <b>{m['total_return']:+.2f}%</b>"
             + (f", while the same money in the Nifty 50 would have returned <b>{m['nifty_return']:+.2f}%</b>." if "nifty_return" in m else ".")]
    if best["Contribution %"] > 0:
        lines.append(f"The biggest lift came from <b>{best.Symbol}</b> ({best.Sector}): {best['Contribution %']:+.2f}% of your money.")
    if worst["Contribution %"] < 0:
        lines.append(f"The biggest drag was <b>{worst.Symbol}</b> ({worst.Sector}): {worst['Contribution %']:+.2f}%.")
    if len(sec) and abs(sec.iloc[0]) > 0 and sec.iloc[0] < 0:
        share = (hdf.loc[hdf.Sector == sec.index[0], "Value ₹"].sum() / max(hdf["Value ₹"].sum(), 1) * 100) if len(hdf) else 0
        lines.append(f"<b>{sec.index[0]}</b> was the weakest sector for you; it is {share:.0f}% of your current holdings.")
    if m.get("cash_share", 0) > 30 and "nifty_return" in m:
        lines.append(f"On average {m['cash_share']:.0f}% of your money sat in cash, which earns nothing here - "
                     f"{'this held you back while the market rose' if m['nifty_return'] > 0 else 'this cushioned you while the market fell'}.")
    lines.append(f"Trading costs so far: {inr(costs)} ({costs / A['start'] * 100:.2f}% of your starting money).")
    card("<b>What happened</b><br>" + "<br>".join("• " + l for l in lines))


def coach_personality(A, hdf):
    tx = A["txns"]
    if len(tx) < 3:
        st.info("Make at least 3 trades so the coach can read your investing style.")
        return
    first = pd.Timestamp(tx[0]["time"])
    weeks = max((pd.Timestamp.today() - first).days / 7, 1)
    tpw = len(tx) / weeks
    hold = fifo_holding_days(tx)
    buys = [t for t in tx if t["side"] == "BUY"]
    syms = tuple(sorted({t["symbol"] for t in buys}))
    px_ = closes(syms, _period_for_days((pd.Timestamp.today() - first).days + 40))
    mom = 0
    for t in buys:
        s = t["symbol"]
        if not px_.empty and s in px_:
            ser = px_[s].dropna()
            d = pd.Timestamp(t["time"]).normalize()
            past = ser[ser.index <= d - pd.Timedelta(days=28)]
            now_ = ser[ser.index <= d]
            if len(past) and len(now_) and now_.iloc[-1] / past.iloc[-1] - 1 > 0.08:
                mom += 1
    mom_share = mom / max(len(buys), 1)
    pes, pbs, betas, growth = [], [], [], []
    for s in list(A["holdings"])[:15]:
        i = info(s)
        if i.get("trailingPE"):
            pes.append(i["trailingPE"])
        if i.get("priceToBook"):
            pbs.append(i["priceToBook"])
        if i.get("beta") is not None:
            betas.append(i["beta"])
        if i.get("earningsGrowth") is not None:
            growth.append(i["earningsGrowth"])
    pe, pb = (np.median(pes) if pes else np.nan), (np.median(pbs) if pbs else np.nan)
    top_w = (hdf["Value ₹"].max() / hdf["Value ₹"].sum() * 100) if len(hdf) else 0
    traits = {
        "Value": np.clip(((30 - pe) / 20 * 60 if pd.notna(pe) else 0) + ((4 - pb) / 3 * 40 if pd.notna(pb) else 0), 0, 100),
        "Growth": np.clip(((pe - 20) / 30 * 50 if pd.notna(pe) else 0) + (np.median(growth) * 200 if growth else 0), 0, 100),
        "Momentum": np.clip(mom_share * 120, 0, 100),
        "Active trader": np.clip(tpw / 10 * 70 + (30 - min(hold, 30)) / 30 * 30, 0, 100),
        "Concentrated": np.clip((top_w - 10) / 30 * 100, 0, 100),
        "Cautious": np.clip(((1.1 - np.median(betas)) / 0.6 * 100) if betas else 0, 0, 100),
    }
    top = max(traits, key=traits.get)
    label = top if traits[top] >= 50 else "Balanced"
    desc = {"Value": "You tend to buy companies that look cheap against their profits and assets.",
            "Growth": "You lean towards companies priced for fast future growth.",
            "Momentum": "You often buy stocks that have already risen sharply in the past month.",
            "Active trader": "You trade often and hold positions for a short time.",
            "Concentrated": "A large part of your money sits in very few stocks.",
            "Cautious": "You prefer stocks that move less than the market.",
            "Balanced": "No single style dominates - your choices mix several approaches."}
    c1, c2 = st.columns([2, 3])
    with c1:
        f = go.Figure(go.Scatterpolar(r=list(traits.values()) + [list(traits.values())[0]],
                                      theta=list(traits) + [list(traits)[0]], fill="toself",
                                      line=dict(color=ROYAL), fillcolor="rgba(31,170,89,.25)"))
        f.update_layout(polar=dict(radialaxis=dict(range=[0, 100], showticklabels=False)), showlegend=False,
                        title="Your style profile")
        show(f, 380)
    with c2:
        card(f"<b>Your investor personality: {label}</b><br>{desc[label]}<br><br>"
             f"<small>Based on: {len(tx)} trades over {weeks:.0f} weeks ({tpw:.1f} a week) · average holding "
             f"{hold:.0f} days · {mom_share*100:.0f}% of buys came after a 1-month rise above 8% · median P/E "
             f"{pe:.1f} · median P/B {pb:.1f} · largest position {top_w:.0f}%.</small>")
        st.caption("This describes how you have invested so far. Every style can work - the point is to know "
                   "which one you are using, and its usual risks.")
        st.dataframe(pd.DataFrame({"Trait": list(traits), "Score (0-100)": [round(v) for v in traits.values()]}),
                     hide_index=True, width="stretch")


def coach_mistakes(A, hdf):
    tx = A["txns"]
    if not tx:
        st.info("No trades yet.")
        return
    found = []
    for t in tx:
        if t["side"] == "SELL" and t["realized_pnl"] > 0:
            q = quote(t["symbol"])
            if q and q["last"] > t["price"] * 1.10:
                found.append(("Sold a winner early", f"You sold {t['symbol']} at {t['price']:,.2f} on {t['time'][:10]}. "
                              f"It is {q['last']:,.2f} now ({(q['last']/t['price']-1)*100:+.0f}%).",
                              "Selling winners quickly and keeping losers is one of the most common investor habits."))
    for _, r in hdf.iterrows():
        if r["P&L %"] < -15 and not r["Stop-loss"]:
            found.append(("Holding a large loss without a stop-loss", f"{r.Symbol} is {r['P&L %']:.1f}% below your cost "
                          f"and has no stop-loss.", "Losses that are left open can keep growing."))
    if len(hdf) and hdf["Value ₹"].max() / hdf["Value ₹"].sum() > 0.25:
        r = hdf.loc[hdf["Value ₹"].idxmax()]
        found.append(("Concentration", f"{r.Symbol} is {r['Value ₹']/hdf['Value ₹'].sum()*100:.0f}% of your holdings.",
                      "One company's bad news can move your whole portfolio."))
    first = pd.Timestamp(tx[0]["time"])
    tpw = len(tx) / max((pd.Timestamp.today() - first).days / 7, 1)
    costs = sum(t["charges"] for t in tx)
    gains = sum(t["realized_pnl"] for t in tx if t["realized_pnl"] > 0) + float(hdf.loc[hdf["P&L ₹"] > 0, "P&L ₹"].sum() if len(hdf) else 0)
    if tpw > 5:
        found.append(("Frequent trading", f"You average {tpw:.1f} trades a week.",
                      f"Each trade costs money: {inr(costs)} so far" + (f", {costs/gains*100:.0f}% of your gross gains." if gains > 0 else ".")))
    syms = tuple(sorted({t["symbol"] for t in tx if t["side"] == "BUY"}))
    px_ = closes(syms, _period_for_days((pd.Timestamp.today() - first).days + 40))
    for t in tx:
        if t["side"] != "BUY" or px_.empty or t["symbol"] not in px_:
            continue
        ser = px_[t["symbol"]].dropna()
        d = pd.Timestamp(t["time"]).normalize()
        past = ser[ser.index <= d - pd.Timedelta(days=28)]
        if len(past) and t["price"] / past.iloc[-1] - 1 > 0.15:
            q = quote(t["symbol"])
            if q and q["last"] < t["price"]:
                found.append(("Bought after a sharp rally", f"You bought {t['symbol']} on {t['time'][:10]} after a "
                              f"{(t['price']/past.iloc[-1]-1)*100:.0f}% one-month rise; it is now {(q['last']/t['price']-1)*100:+.1f}% from your price.",
                              "Prices that have just jumped can fall back as quickly."))
    if not found:
        st.success("No common mistake patterns found in your trades so far.")
        return
    st.caption(f"{len(found)} observation(s). These describe what happened - they are not instructions.")
    for title, what, why in found[:12]:
        card(f"<b>{title}</b><br>{what}<br><small><i>Why it matters:</i> {why}</small>")


def coach_scenarios(hdf):
    try:
        B = factor_betas()
    except _NoData:
        B = pd.DataFrame()
    if B.empty:
        st.error("Not enough live data to estimate scenario effects right now.")
        return
    if hdf.empty:
        st.info("Buy some stocks first - scenarios are applied to your holdings.")
        return
    st.markdown("Pick a world event. The estimated effect on each holding comes from how its sector index "
                "moved with these global markets over the last 2 years (weekly regression).")
    pick = st.selectbox("Scenario", list(SCENARIOS) + ["Build my own"])
    shock = dict.fromkeys(FACTORS, 0.0)
    if pick == "Build my own":
        cols = st.columns(3)
        rng_ = {"S&P 500": 20, "Brent crude": 40, "USD/INR": 10, "US 10Y yield": 100, "Shanghai": 20, "US VIX": 100}
        for k_, f_ in enumerate(FACTORS):
            shock[f_] = cols[k_ % 3].slider(f"{f_} ({'bps' if f_ == 'US 10Y yield' else '%'})",
                                             -float(rng_[f_]), float(rng_[f_]), 0.0, key=f"sc_{f_}")
    else:
        shock.update(SCENARIOS[pick])
    vec = np.array([shock[f] for f in FACTORS])
    rows = []
    for _, r in hdf.iterrows():
        idx = SECTOR_TO_IDX.get(r.Sector, "Nifty 50")
        idx = idx if idx in B.index else "Nifty 50"
        pct = float(B.loc[idx].values @ vec)
        rows.append({"Symbol": r.Symbol, "Sector": r.Sector, "Linked index": idx, "Value ₹": r["Value ₹"],
                     "Estimated move %": round(pct, 2), "Estimated ₹": round(r["Value ₹"] * pct / 100)})
    R = pd.DataFrame(rows)
    tot = R["Estimated ₹"].sum()
    total_v = ss.acct["cash"] + R["Value ₹"].sum()
    k = st.columns(2)
    k[0].metric("Estimated effect on your portfolio", short_inr(tot), f"{tot/total_v*100:+.2f}%")
    k[1].metric("Nifty 50 estimate", f"{float(B.loc['Nifty 50'].values @ vec):+.2f}%")
    f = go.Figure(go.Bar(x=R["Estimated move %"], y=R.Symbol, orientation="h",
                         marker_color=[NEG if v < 0 else ROYAL for v in R["Estimated move %"]]))
    f.update_layout(title="Estimated move by holding (%)")
    show(f, 60 + 28 * len(R) + 80)
    st.dataframe(R, hide_index=True, width="stretch")
    st.caption("Historical relationships, not forecasts. Real events also change how markets relate to each other.")


def page_coach():
    banner("Coach & Compete", "Plain-language explanations of your own portfolio - what happened and why - and "
           "leaderboards that reward skill, not luck. It explains; it does not advise.")
    A = ss.acct
    hdf = holdings_table()
    curve = equity_curve(A)
    m = perf_metrics(curve, A["start"])
    t = st.tabs(["Why my returns", "Investor personality", "Mistake review", "What-if scenarios",
                 "Leaderboard & challenges"])
    with t[0]:
        coach_why(A, hdf, curve, m)
    with t[1]:
        coach_personality(A, hdf)
    with t[2]:
        coach_mistakes(A, hdf)
    with t[3]:
        coach_scenarios(hdf)
    with t[4]:
        page_compete(show_banner=False)
    next_step("Back to Bank Lab for new research", "🏦 Bank Lab", "ns_coach")


# ------------------------------ BANK LAB ------------------------------
BANK_UNIVERSE = {
    # public sector
    "SBIN.NS": "State Bank of India", "BANKBARODA.NS": "Bank of Baroda", "BANKINDIA.NS": "Bank of India",
    "PNB.NS": "Punjab National Bank", "CANBK.NS": "Canara Bank", "UNIONBANK.NS": "Union Bank of India",
    "INDIANB.NS": "Indian Bank", "UCOBANK.NS": "UCO Bank", "CENTRALBK.NS": "Central Bank of India",
    "IOB.NS": "Indian Overseas Bank", "MAHABANK.NS": "Bank of Maharashtra", "PSB.NS": "Punjab & Sind Bank",
    # private
    "HDFCBANK.NS": "HDFC Bank", "ICICIBANK.NS": "ICICI Bank", "KOTAKBANK.NS": "Kotak Mahindra Bank",
    "AXISBANK.NS": "Axis Bank", "INDUSINDBK.NS": "IndusInd Bank", "IDFCFIRSTB.NS": "IDFC First Bank",
    "FEDERALBNK.NS": "Federal Bank", "BANDHANBNK.NS": "Bandhan Bank", "AUBANK.NS": "AU Small Finance Bank",
    "RBLBANK.NS": "RBL Bank", "YESBANK.NS": "Yes Bank", "CUB.NS": "City Union Bank", "KARURVYSYA.NS": "Karur Vysya Bank",
    "SOUTHBANK.NS": "South Indian Bank", "KTKBANK.NS": "Karnataka Bank", "DCBBANK.NS": "DCB Bank",
    "CSBBANK.NS": "CSB Bank", "TMB.NS": "Tamilnad Mercantile Bank", "J&KBANK.NS": "Jammu & Kashmir Bank",
    "DHANBANK.NS": "Dhanlaxmi Bank",
    # small finance
    "EQUITASBNK.NS": "Equitas Small Finance Bank", "UJJIVANSFB.NS": "Ujjivan Small Finance Bank",
    "SURYODAY.NS": "Suryoday Small Finance Bank", "ESAFSFB.NS": "ESAF Small Finance Bank",
    "UTKARSHBNK.NS": "Utkarsh Small Finance Bank", "JSFB.NS": "Jana Small Finance Bank",
    "CAPITALSFB.NS": "Capital Small Finance Bank",
}
STRAT_DEFAULTS = {"SMA crossover": {"fast": 20, "slow": 50}, "EMA crossover": {"fast": 12, "slow": 26},
                  "RSI reversal": {"low": 30, "high": 70}, "MACD crossover": {}, "Bollinger reversal": {},
                  "ML (Random Forest)": {"thr": 0.55}, NB_STRAT: {"fast": 12, "slow": 26}}


@st.cache_data(ttl=1800, show_spinner=False)
def closes_range(symbols, start, end):
    """Daily closes between two dates (strings), columns = tickers."""
    try:
        df = yf.download(list(symbols), start=start, end=(pd.Timestamp(end) + pd.Timedelta(days=1)).strftime("%Y-%m-%d"),
                         interval="1d", auto_adjust=True, progress=False, group_by="column", threads=True)
    except Exception:
        return pd.DataFrame()
    if df is None or df.empty:
        return pd.DataFrame()
    c = df["Close"] if isinstance(df.columns, pd.MultiIndex) else df[["Close"]].rename(columns={"Close": symbols[0]})
    c.index = _naive(c.index)
    return c.dropna(how="all", axis=1).ffill()


@st.cache_data(ttl=1800, show_spinner=False)
def ohlc_range(sym, start, end):
    try:
        d = yf.Ticker(sym).history(start=start, end=(pd.Timestamp(end) + pd.Timedelta(days=1)).strftime("%Y-%m-%d"),
                                   interval="1d", auto_adjust=True)
        d.index = _naive(d.index)
        return d
    except Exception:
        return pd.DataFrame()


def lab_name(s):
    return BANK_UNIVERSE.get(s) or ss.get("lab_names", {}).get(s) or s


TEACHING = {"AAP": "Turnaround / choppy (auto retail)", "NVDA": "High-beta momentum (US tech)",
            "KO": "Range-bound / sideways (defensive)", "RELIANCE.NS": "Indian large-cap trend (NSE)",
            "BTC-USD": "24/7 high volatility (crypto)"}


def _lab_add(sym, nm):
    if sym not in ss.lab_extra:
        ss.lab_extra.append(sym)
    ss.lab_names[sym] = nm
    ss.lab_banks = list(dict.fromkeys(list(ss.get("lab_banks", [])) + [sym]))


def load_teaching():
    """Same tickers and settings as the Multi_ticker_Algo_Trading notebook."""
    ss.lab_src = "Yahoo Finance (live)"
    for t_, lbl in TEACHING.items():
        if t_ not in ss.lab_extra:
            ss.lab_extra.append(t_)
        ss.lab_names[t_] = f"{t_} - {lbl}"
    ss.lab_banks = list(TEACHING)
    ss.lab_mode = "Single period"
    ss.ps_kind, ss.ps_n = "Last N years", 1
    ss.lab_cost, ss.lab_warm = 0.0, False
    ss.lab_strats = list(STRATS)


# ------------------------------ user data file ------------------------------
FREQ_PPY = {"Daily": 252, "Weekly": 52, "Monthly": 12, "Quarterly": 4, "Yearly": 1}
PER_WORD = {"Daily": "day", "Weekly": "week", "Monthly": "month", "Quarterly": "quarter", "Yearly": "year"}
FREQ_RULE = {"Daily": "B", "Weekly": "W-FRI", "Monthly": "ME", "Quarterly": "QE", "Yearly": "YE"}


@st.cache_data(show_spinner=False)
def parse_user_file(raw, fname, kind_override, freq_override):
    """Read a CSV/Excel file of prices or returns (wide: Date + one column per asset, or long:
    Date, Ticker, Close[, Volume]). Returns price index, volumes, frequency and notes."""
    from io import BytesIO
    bio = BytesIO(raw)
    df = pd.read_excel(bio) if fname.lower().endswith((".xlsx", ".xls")) else pd.read_csv(bio)
    df.columns = [str(c).strip() for c in df.columns]
    low = {c: c.lower() for c in df.columns}
    notes, vols = [], None
    date_col = next((c for c in df.columns if any(k in low[c] for k in ("date", "time", "period", "month", "day"))), None)
    if date_col is None:
        c0 = df.columns[0]
        parsed = pd.to_datetime(df[c0], errors="coerce") if not pd.api.types.is_numeric_dtype(df[c0]) else None
        if parsed is not None and parsed.notna().mean() > 0.8:
            date_col = c0
        elif pd.api.types.is_numeric_dtype(df[c0]) and (df[c0].diff().dropna() == 1).all():
            df = df.drop(columns=c0)                     # 1, 2, 3 ... index column (like R ts())
            notes.append(f"Column '{c0}' looks like a row counter and was ignored.")
    tick_col = next((c for c in df.columns if low[c] in ("ticker", "symbol", "asset", "stock", "company", "bank")), None)
    close_col = next((c for c in df.columns if low[c] in ("close", "adj close", "adj_close", "price", "closing price")), None)
    if date_col is not None:
        df[date_col] = pd.to_datetime(df[date_col], errors="coerce", dayfirst=False)
        df = df.dropna(subset=[date_col])
    if tick_col and close_col and date_col:          # long format
        vol_col = next((c for c in df.columns if "vol" in low[c]), None)
        wide = df.pivot_table(index=date_col, columns=tick_col, values=close_col, aggfunc="last").sort_index()
        if vol_col:
            vols = df.pivot_table(index=date_col, columns=tick_col, values=vol_col, aggfunc="last").sort_index()
        notes.append("Long format detected (one row per date and ticker).")
    else:
        wide = (df.set_index(date_col).sort_index() if date_col else df.copy())
        wide = wide.apply(pd.to_numeric, errors="coerce")
        wide = wide.loc[:, wide.notna().mean() > 0.5]
        vcols = [c for c in wide.columns if re.search(r"(volume|\bvol\b)", c, re.I)]
        if vcols:
            vols = wide[vcols].copy()
            vols.columns = [re.sub(r"[\s_.-]*(volume|vol)\s*$", "", c, flags=re.I).strip() for c in vcols]
            wide = wide.drop(columns=vcols)
    wide = wide.dropna(how="all")
    has_dates = date_col is not None
    if has_dates:
        gap = pd.Series(wide.index).diff().dt.days.median()
        freq = freq_override if freq_override != "Auto" else (
            "Daily" if gap <= 4 else "Weekly" if gap <= 10 else "Monthly" if gap <= 40 else "Quarterly" if gap <= 120 else "Yearly")
    else:
        freq = freq_override if freq_override != "Auto" else "Daily"
        wide.index = pd.date_range(end=pd.Timestamp.today().normalize(), periods=len(wide), freq=FREQ_RULE[freq])
        if vols is not None:
            vols.index = wide.index
        notes.append(f"No date column found - rows treated as consecutive {freq.lower()} periods ending today.")
    vals = wide.stack()
    kind = kind_override
    if kind == "Auto":
        kind = ("Returns (decimal)" if (vals < 0).mean() > 0.05 and vals.abs().quantile(0.99) < 1.5 else
                "Returns (%)" if (vals < 0).mean() > 0.05 else "Prices")
    if kind.startswith("Returns"):
        r = wide / 100 if kind == "Returns (%)" else wide
        step = wide.index[1] - wide.index[0] if len(wide) > 1 else pd.Timedelta(days=1)
        base = pd.DataFrame(100.0, index=[wide.index[0] - step], columns=wide.columns)
        prices = pd.concat([base, 100 * (1 + r.fillna(0)).cumprod()])
    else:
        prices = wide.ffill()
    return {"prices": prices, "volumes": vols, "kind": kind, "freq": freq, "ppy": FREQ_PPY[freq],
            "has_dates": has_dates, "notes": notes, "n": len(wide), "cols": list(wide.columns)}


def period_picker(label, default_years, key, ref_end=None, allow_whole=False):
    c1, c2 = st.columns([1, 2])
    kinds = (["Whole file"] if allow_whole else []) + ["Last N years", "Custom dates"]
    kind = c1.radio(label, kinds, key=f"{key}_kind")
    end = (ref_end or pd.Timestamp.today()).normalize()
    if kind == "Whole file":
        return "1900-01-01", end.strftime("%Y-%m-%d"), "Full data"
    if kind == "Last N years":
        ss.setdefault(f"{key}_n", default_years)
        n = c2.number_input("Years", 1, 30, key=f"{key}_n")
        return (end - pd.DateOffset(years=int(n))).strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d"), f"{n}Y"
    dr = c2.date_input("From - to", value=((end - pd.DateOffset(years=default_years)).date(), end.date()),
                       max_value=max(end.date(), pd.Timestamp.today().date()), key=f"{key}_dates")
    if isinstance(dr, (tuple, list)) and len(dr) == 2 and (pd.Timestamp(dr[1]) - pd.Timestamp(dr[0])).days >= 60:
        return str(dr[0]), str(dr[1]), f"{dr[0]:%b %Y}-{dr[1]:%b %Y}"
    st.warning("Pick a start and an end date at least 2 months apart.")
    return None


# ------------------------------ optimisation (exact + PortfolioAnalytics-style) ------------------------------
@st.cache_data(ttl=1800, show_spinner=False)
def lab_opt(rets, rf, maxw, ppy, n_random=20000):
    """rets: periodic returns (rows = periods). Returns exact (SLSQP) and R-style (random search) results."""
    r = rets.dropna()
    if r.shape[1] < 2 or len(r) < 12:
        return None
    names = list(r.columns)
    m_p, c_p = r.mean().values, r.cov().values                      # per period, like PortfolioAnalytics
    mu, cov = m_p * ppy, c_p * ppy                                  # annualised
    stat = lambda w: (float(w @ mu), float(np.sqrt(w @ cov @ w)), float((w @ mu - rf) / np.sqrt(w @ cov @ w)))
    ws, wm = optimise(mu, cov, "Max Sharpe ratio", maxw, rf), optimise(mu, cov, "Min volatility", maxw, rf)
    we = np.full(len(mu), 1 / len(mu))
    if ws is None or wm is None:
        return None
    rng = np.random.default_rng(42)                                 # random portfolios (long-only, fully invested)
    W = np.vstack([rng.dirichlet(np.ones(len(mu)), n_random), np.eye(len(mu)), we])
    W = W[(W <= maxw + 1e-9).all(axis=1)]
    pm = W @ m_p
    ps = np.sqrt(np.einsum("ij,jk,ik->i", W, c_p, W))
    obj = ps - pm                                                   # add.objective(return, mean) + add.objective(risk, StdDev)
    wr = W[np.argmin(obj)]
    ex_front = []
    for t in np.linspace(wm @ mu, max_feasible_return(mu, maxw) - 1e-6, 30):
        wt = optimise(mu, cov, "Target return", maxw, rf, t)
        if wt is not None:
            ex_front.append([float(t), float(np.sqrt(wt @ cov @ wt))] + wt.tolist())
    low_ret = -max_feasible_return(-mu, maxw)                       # lowest return reachable under the weight cap
    low_front = []                                                  # inefficient lower branch (below min volatility)
    for t in np.linspace(low_ret + 1e-6, wm @ mu, 15):
        wt = optimise(mu, cov, "Target return", maxw, rf, t)
        if wt is not None:
            low_front.append([float(t), float(np.sqrt(wt @ cov @ wt))])
    edges = np.linspace(pm.min(), pm.max(), 31)                     # create.EfficientFrontier(type = "random")
    rd_front = []
    for a, b in zip(edges[:-1], edges[1:]):
        ix = np.where((pm >= a) & (pm <= b))[0]
        if len(ix):
            j = ix[np.argmin(ps[ix])]
            rd_front.append([float(pm[j]), float(ps[j])] + W[j].tolist())
    keep = rng.choice(len(W), min(3000, len(W)), replace=False)
    return {"names": names, "n": len(r), "ppy": ppy,
            "w": {"Max Sharpe": ws.tolist(), "Min volatility": wm.tolist(), "R-style (mean − StdDev)": wr.tolist(),
                  "Equal weight": we.tolist()},
            "stats": {"Max Sharpe": stat(ws), "Min volatility": stat(wm), "R-style (mean − StdDev)": stat(wr),
                      "Equal weight": stat(we)},
            "r_obj": {"mean (per period)": float(wr @ m_p), "StdDev (per period)": float(np.sqrt(wr @ c_p @ wr)),
                      "objective StdDev − mean": float(np.min(obj))},
            "ex_front": ex_front, "rd_front": rd_front, "low_front": low_front, "rf": rf,
            "cloud": {"vol": (ps[keep] * np.sqrt(ppy)).tolist(), "ret": (pm[keep] * ppy).tolist(),
                      "hhi": (W[keep] ** 2).sum(axis=1).tolist()},
            "asset_mu": mu.tolist(), "asset_vol": np.sqrt(np.diag(cov)).tolist()}


GOLD = "#C9A227"


def frontier_figure(r, label, show_cloud=False):
    """Classic efficient-frontier chart: inefficient lower branch, efficient upper branch, key portfolios, CML."""
    eff = sorted(r["ex_front"], key=lambda x: x[0])
    low = sorted(r.get("low_front", []), key=lambda x: x[0])
    f = go.Figure()
    if show_cloud:
        cl = r["cloud"]
        f.add_scatter(x=np.array(cl["vol"]) * 100, y=np.array(cl["ret"]) * 100, mode="markers", name="Random portfolios",
                      marker=dict(size=4, color="#C9D3E0", opacity=.55), hoverinfo="skip")
    if low:
        f.add_scatter(x=[x[1] * 100 for x in low], y=[x[0] * 100 for x in low], mode="lines", name="Inefficient portfolios",
                      line=dict(color=NAVY, width=2.5))
    f.add_scatter(x=[x[1] * 100 for x in eff], y=[x[0] * 100 for x in eff], mode="lines", name="Efficient frontier",
                  line=dict(color=NEG, width=4),
                  hovertemplate="Risk %{x:.1f}%<br>Return %{y:.1f}%<extra>Efficient frontier</extra>")
    ms, mv, ew = r["stats"]["Max Sharpe"], r["stats"]["Min volatility"], r["stats"]["Equal weight"]
    rf = r.get("rf", RF_RATE / 100)
    xmax = max([x[1] for x in eff] + list(r["asset_vol"])) * 100 * 1.08
    if ms[2] > 0:                                                    # capital market line: rf through the tangency portfolio
        f.add_scatter(x=[0, xmax], y=[rf * 100, (rf + ms[2] * xmax / 100) * 100], mode="lines", name="Capital market line",
                      line=dict(color="#8A94A6", width=1.5, dash="dash"), hoverinfo="skip")
    av, am = np.array(r["asset_vol"]) * 100, np.array(r["asset_mu"]) * 100
    f.add_scatter(x=av, y=am, mode="markers", name="Single banks",
                  text=[lab_name(n) for n in r["names"]], hovertemplate="%{text}<br>Risk %{x:.1f}%<br>Return %{y:.1f}%<extra></extra>",
                  marker=dict(color="white", size=10, line=dict(color=NAVY, width=2)), cliponaxis=False)
    cx, cy = float(np.mean([x[1] for x in eff]) * 100), float(np.mean([x[0] for x in eff]) * 100)
    sx = max(float(np.ptp(np.r_[av, [x[1] * 100 for x in eff]])), 1e-6)
    sy = max(float(np.ptp(np.r_[am, [x[0] * 100 for x in eff]])), 1e-6)
    for i, (n, x0, y0) in enumerate(zip(r["names"], av, am)):        # label each bank, pushed away from the curve
        dx, dy = (x0 - cx) / sx, (y0 - cy) / sy
        k = np.hypot(dx, dy) or 1.0
        near = [j for j in range(len(av)) if j != i and np.hypot((av[j] - x0) / sx, (am[j] - y0) / sy) < 0.2]
        if any(am[j] > y0 for j in near):                              # a close neighbour sits above: label this one below
            dy = -abs(dy) - 0.5
            k = np.hypot(dx, dy)
        f.add_annotation(x=x0, y=y0, text=lab_name(n).replace("Punjab National Bank", "PNB"), showarrow=True, arrowwidth=1,
                         arrowcolor="#B8C2D1", ax=float(55 * dx / k), ay=float(-38 * dy / k), font=dict(size=12, color=TEXT),
                         bgcolor="rgba(255,255,255,.8)")
    for (nm, s3, sym, col) in (("Minimum risk", mv, "circle", NAVY), ("Max Sharpe", ms, "star", GOLD)):
        f.add_scatter(x=[s3[1] * 100], y=[s3[0] * 100], mode="markers",
                      name=f"{nm}: {s3[0]*100:.1f}% return, {s3[1]*100:.1f}% risk",
                      marker=dict(symbol=sym, size=18 if sym == "star" else 12, color=col, line=dict(color="white", width=1)),
                      hovertemplate=f"{nm}<br>Risk %{{x:.1f}}%<br>Return %{{y:.1f}}%<extra></extra>")
    f.add_scatter(x=[ew[1] * 100], y=[ew[0] * 100], mode="markers", name="Equal weight",
                  marker=dict(symbol="square", size=10, color="#8A94A6"))
    allv = np.r_[av, [x[1] * 100 for x in eff + low]]
    allr = np.r_[am, [x[0] * 100 for x in eff + low]]
    if len(low) >= 3 and len(eff) >= 3:                              # same risk, better return
        lv, lr = low[0][1], low[0][0]                                  # the lowest-return inefficient portfolio
        ev = np.array([x[1] for x in eff]); er = np.array([x[0] for x in eff])
        if ev.min() <= lv <= ev.max():
            hi = float(np.interp(lv, ev, er))
            if (hi - lr) * 100 > 0.12 * float(np.ptp(allr)):
                f.add_shape(type="line", x0=lv * 100, x1=lv * 100, y0=lr * 100, y1=hi * 100,
                            line=dict(color="#8A94A6", width=1.2, dash="dot"))
                f.add_annotation(x=lv * 100, y=(lr + hi) * 50, text="Same risk,<br>higher return", showarrow=False,
                                 xanchor="left", xshift=8, font=dict(size=11, color="#5B6575"))
    pad_x, pad_y = 0.12 * float(np.ptp(allv)) + 1, 0.16 * float(np.ptp(allr)) + 1
    f.update_layout(title=f"Efficient frontier · {label}", xaxis_title="Risk (volatility, % a year)",
                    yaxis_title="Return (% a year)",
                    xaxis=dict(range=[float(allv.min()) - pad_x, float(allv.max()) + pad_x]),
                    yaxis=dict(range=[float(allr.min()) - pad_y, float(allr.max()) + pad_y]),
                    legend=dict(orientation="h", yanchor="top", y=-0.15, x=0), margin=dict(t=56, b=120, r=40))
    return f


def pair_figures(R_, pairs):
    """One clean scatter per chosen pair of assets, with a fitted line and the correlation."""
    figs = []
    for a, b in pairs:
        x, y = R_[a] * 100, R_[b] * 100
        c = float(np.corrcoef(x, y)[0, 1])
        k = np.polyfit(x, y, 1)
        xs = np.linspace(x.min(), x.max(), 2)
        f = go.Figure([go.Scatter(x=x, y=y, mode="markers", marker=dict(size=5, color=NAVY, opacity=.45), name="Days",
                                  hovertemplate=f"{a}: %{{x:.2f}}%<br>{b}: %{{y:.2f}}%<extra></extra>"),
                       go.Scatter(x=xs, y=k[0] * xs + k[1], mode="lines", line=dict(color=NEG, width=2), name="Best-fit line")])
        f.update_layout(title=dict(text=f"{a} vs {b} · correlation {c:.2f}", font=dict(size=14)), showlegend=False,
                        xaxis_title=f"{a} daily return %", yaxis_title=f"{b} daily return %", margin=dict(t=50, l=10, r=10, b=10))
        f.add_hline(y=0, line=dict(color="#D5DDE8", width=1))
        f.add_vline(x=0, line=dict(color="#D5DDE8", width=1))
        figs.append(f)
    return figs


@st.cache_data(ttl=1800, show_spinner=False)
def lab_analytics(rets, ppy, freq_name, p=0.95, mar_annual=0.10):
    """PerformanceAnalytics-style tables: table.DownsideRisk and table.Distributions."""
    from scipy.stats import kurtosis, norm, skew
    z = norm.ppf(1 - p)
    us = norm.ppf(np.linspace(1e-4, 1 - p, 400))
    cf = lambda zz, S, K: zz + (zz ** 2 - 1) * S / 6 + (zz ** 3 - 3 * zz) * K / 24 - (2 * zz ** 3 - 5 * zz) * S ** 2 / 36
    down, dist = {}, {}
    for c in rets:
        r = rets[c].dropna()
        n, mu, sd = len(r), r.mean(), r.std(ddof=1)
        S, K = skew(r), kurtosis(r)                                   # population skewness, excess kurtosis
        curve = (1 + r).cumprod()
        hvar = r.quantile(1 - p)
        down[c] = {"Semi Deviation": np.sqrt((np.minimum(r - mu, 0) ** 2).sum() / n),
                   "Gain Deviation": r[r > 0].std(ddof=1), "Loss Deviation": r[r < 0].std(ddof=1),
                   f"Downside Deviation (MAR={mar_annual*100:.0f}%)": np.sqrt((np.minimum(r - mar_annual / ppy, 0) ** 2).sum() / n),
                   "Downside Deviation (Rf=0%)": np.sqrt((np.minimum(r, 0) ** 2).sum() / n),
                   "Maximum Drawdown": -((curve / curve.cummax()) - 1).min(),
                   f"Historical VaR ({p*100:.0f}%)": hvar, f"Historical ES ({p*100:.0f}%)": r[r <= hvar].mean(),
                   f"Modified VaR ({p*100:.0f}%)": mu + sd * cf(z, S, K),
                   f"Modified ES ({p*100:.0f}%)": mu + sd * cf(us, S, K).mean()}
        dist[c] = {f"{freq_name.lower()} Std Dev": sd, "Skewness": S, "Kurtosis": K + 3, "Excess kurtosis": K,
                   "Sample skewness": skew(r, bias=False), "Sample excess kurtosis": kurtosis(r, bias=False)}
    return pd.DataFrame(down).round(4), pd.DataFrame(dist).round(4)


# ------------------------------ ARDL ------------------------------
def ardl_fit(y, X, maxlag):
    """Pure ARDL estimation (no Streamlit output). y, X are log-level series with a common index."""
    import warnings
    from statsmodels.stats.stattools import durbin_watson
    from statsmodels.tsa.ardl import UECM, ardl_select_order
    from statsmodels.tsa.stattools import adfuller
    warnings.filterwarnings("ignore")
    adf = []
    for col, s in [("Bank", y)] + [(c, X[c]) for c in X]:
        p0, p1 = adfuller(s, autolag="AIC")[1], adfuller(s.diff().dropna(), autolag="AIC")[1]
        adf.append({"Series": col, "Level p": round(p0, 3), "1st diff p": round(p1, 3),
                    "Order": "I(0)" if p0 < 0.05 else "I(1)" if p1 < 0.05 else "I(2)?"})
    sel = ardl_select_order(y, maxlag, X, maxlag, trend="c", ic="aic")
    res = sel.model.fit()
    ar, dl = (sel.ar_lags or []), (sel.dl_lags or {})
    p = max(ar) if ar else 0
    q = {c: (max(dl[c]) if dl.get(c) else 0) if c in dl else None for c in X.columns}   # None = dropped by AIC
    label = "ARDL(" + ", ".join([str(p)] + ["excl." if q[c] is None else str(q[c]) for c in X.columns]) + ")"
    out = {"order": label, "n": int(res.nobs), "r2": float(getattr(res, "rsquared", np.nan)),
           "aic": float(res.aic), "dw": float(durbin_watson(res.resid)), "adf": adf,
           "coef": pd.DataFrame({"Coefficient": res.params, "Std error": res.bse, "p-value": res.pvalues}).round(4).reset_index().rename(columns={"index": "Term"}).to_dict("records"),
           "fitted": res.fittedvalues.to_dict(), "actual": y.to_dict()}
    try:
        # bounds test always uses every chosen regressor (at least 1 lag each), as in Pesaran et al.
        u = UECM(y, max(1, p), X, {c: max(1, q[c] or 0) for c in X.columns}, trend="c").fit()
        b = u.bounds_test(case=3)
        pv = np.atleast_1d(np.asarray(b.pvalue, dtype=float))
        p_low, p_up = (pv[0], pv[-1]) if len(pv) > 1 else (pv[0], pv[0])
        out.update(F=float(b.statistic), p_low=float(p_low), p_up=float(p_up), r2_sr=float(u.rsquared),
                   longrun=(-u.ci_params.drop([y.name, "const"], errors="ignore")).round(3).to_dict(),
                   ecm=float(u.params.get(f"{y.name}.L1", np.nan)),
                   conclusion="Long-run relationship" if p_up < 0.05 else "No long-run relationship" if p_low > 0.05 else "Inconclusive")
    except Exception as e:
        out.update(F=np.nan, p_low=np.nan, p_up=np.nan, r2_sr=np.nan, longrun={}, ecm=np.nan, conclusion=f"Bounds test failed ({type(e).__name__})")
    return out


def _ardl_frame(c, start, end, freq, maxlag, base="Daily"):
    c = c.loc[start:end]
    span = (c.index[-1] - c.index[0]).days if len(c) else 0
    order_ = ["Daily", "Weekly", "Monthly", "Quarterly", "Yearly"]
    use = freq if freq != "Auto" else (base if base != "Daily" else ("Daily" if span < 730 else "Weekly"))
    if order_.index(use) < order_.index(base):
        use = base                                                  # never finer than the data itself
    if use == "Weekly":
        c = c.resample("W-FRI").last()
    elif use == "Monthly":
        c = c.resample("ME").last()
    c = c.dropna()
    lv = np.log(c.where(c > 0))
    if "US 10Y yield" in lv:
        lv["US 10Y yield"] = c["US 10Y yield"]
    lv = lv.dropna()
    if len(lv) < 30:
        return {"error": f"Only {len(lv)} {use.lower()} observations - choose a higher frequency or a longer period"}
    try:
        out = ardl_fit(lv["Bank"].rename("Bank"), lv.drop(columns="Bank"), maxlag)
    except Exception as e:
        return {"error": f"ARDL failed: {e}"}
    out["freq"] = use
    return out


@st.cache_data(ttl=1800, show_spinner=False)
def lab_ardl(bank, regs, start, end, freq, maxlag):
    tick = {"Bank": bank, **{r: ARDL_REGRESSORS[r] for r in regs}}
    c = closes_range(tuple(tick.values()), start, end)
    if c.empty or any(t not in c for t in tick.values()):
        return {"error": "Missing data from Yahoo"}
    return _ardl_frame(c.rename(columns={v: k for k, v in tick.items()}), start, end, freq, maxlag)


@st.cache_data(ttl=1800, show_spinner=False)
def lab_ardl_user(series, regs, start, end, freq, maxlag, base="Daily"):
    s_, e_ = max(pd.Timestamp(start), series.index.min()), min(pd.Timestamp(end), series.index.max())
    c = closes_range(tuple(ARDL_REGRESSORS[r] for r in regs), s_.strftime("%Y-%m-%d"), e_.strftime("%Y-%m-%d"))
    if c.empty or len(c.columns) < len(regs):
        return {"error": "Could not load the regressors from Yahoo for your file's dates"}
    c = c.rename(columns={ARDL_REGRESSORS[r]: r for r in regs})
    c = pd.concat([series.rename("Bank"), c], axis=1).sort_index().ffill()
    c = c.loc[series.index.intersection(c.index)]
    return _ardl_frame(c, start, end, freq, maxlag, base)


# ------------------------------ algorithmic trading ------------------------------
@st.cache_data(ttl=1800, show_spinner=False)
def lab_algo_core(df, start, end, strat, params_json, capital, cost, warm):
    if not warm:
        df = df.loc[start:end]
    if df.loc[start:end].shape[0] < 40:
        return None
    p = json.loads(params_json)
    try:
        pos, lines = signals(df, strat, p, pd.Timestamp(start))
    except ValueError:
        return None                                                 # e.g. too little data for the ML model
    eq, bh, T, met, held = backtest(df, pos, pd.Timestamp(start), pd.Timestamp(end), capital, cost)
    win = pos.loc[start:end]
    if "__buy" in lines:                                            # notebook strategy: raw signal days
        bpts, spts = lines["__buy"].loc[start:end], lines["__sell"].loc[start:end]
        bpts, spts = list(bpts[bpts].index), list(spts[spts].index)
    else:
        ch = win.diff().fillna(win.iloc[0])
        bpts, spts = list(ch[ch > 0].index), list(ch[ch < 0].index)
    met = {**met, "Buy signals": len(bpts), "Sell signals": len(spts),
           "Outperformance %": met["Total return %"] - met["Buy & hold %"]}
    if "__novol" in lines:
        met["Note"] = "no volume data - volume filter skipped"
    return {"met": met, "eq": eq.to_dict(), "bh": bh.to_dict(), "trades": T.to_dict("records"),
            "close": df.Close.loc[start:end].to_dict(), "buy": [str(d) for d in bpts], "sell": [str(d) for d in spts],
            "lines": {k: v.loc[start:end].to_dict() for k, v in lines.items() if not k.startswith("__")}}


def _series(d):
    s = pd.Series(d)
    s.index = pd.to_datetime(s.index)
    return s.sort_index()


# ------------------------------ page ------------------------------
def _trade_lab_banks():
    banks = ss.get("lab_banks") or list(PROJECT_BANKS.values())
    ss.sel = banks[0]
    ss.pop("pick", None)                                         # let the trade page start on this bank
    ss.nav = "🔎 Discover & Trade"


def bank_lab_hero():
    c1, c2 = st.columns([1, 3], vertical_alignment="center")
    with c1:
        st.markdown(f'<div style="text-align:center">{logo_svg("loop", 170, "hero")}</div>', unsafe_allow_html=True)
    with c2:
        st.markdown('<div class="is-hero"><h1>Research banks. Invest virtually. Learn why.</h1>'
                    '<p>InvestSim is a banking-first practice platform: analyse real banks with professional tools, '
                    'turn the research into a plan for your risk profile, trade it with virtual money at live prices, '
                    'and see honestly why it worked or did not - without risking a rupee.</p></div>', unsafe_allow_html=True)
        A = ss.acct
        hdf = holdings_table()
        total = A["cash"] + (float(hdf["Value ₹"].sum()) if len(hdf) else 0)
        k = st.columns(3)
        k[0].metric("Virtual portfolio", short_inr(total), delta=f"{(total/A['start']-1)*100:+.2f}% since start",
                    help=f"Active portfolio: {ss.user['active']}")
        k[1].metric("Risk profile", profile())
        k[2].metric("Holdings", len(A["holdings"]))
    st.markdown("#### Banking & market today")
    market_strip(True, BANK_STRIP)
    steps = [("1", "Research in Bank Lab", "You are here: optimise, test and model the banks.", None),
             ("2", "Match your risk profile", "7 questions, your surplus and goal, a plan to fit.", "🧭 Profile & Plan"),
             ("3", "Trade virtually", "Buy the banks or your plan with virtual money.", "🔎 Discover & Trade"),
             ("4", "Review in Coach", "See why your returns moved and compete on skill.", "🧠 Coach & Compete")]
    cols = st.columns(4)
    for c, (n, t, d, pg) in zip(cols, steps):
        with c:
            st.markdown(f'<div class="is-card is-tile"><b>{n}. {t}</b><br><small>{d}</small></div>',
                        unsafe_allow_html=True)
            if pg:
                st.button(f"Go to step {n} →", key=f"story_{n}", on_click=go_to, args=(pg,), width="stretch")


def page_bank_lab():
    bank_lab_hero()
    st.divider()
    st.markdown("## 🏦 Bank Lab")
    st.caption("Portfolio optimisation, ARDL and algorithmic trading for any banks, any periods - on live Yahoo data "
               "or your own data file. Default: our 4 project banks, 1 year vs 5 years.")
    bank_lab_core()
    st.divider()
    st.markdown("#### Act on this research")
    c = st.columns(3)
    c[0].button("🧭 Take the risk quiz →", key="cta_quiz", on_click=go_to, args=("🧭 Profile & Plan",), width="stretch")
    c[1].button("🔎 Trade the selected banks →", key="cta_trade", on_click=_trade_lab_banks, width="stretch")
    c[2].button("💼 Check my portfolio risk →", key="cta_risk", on_click=go_to, args=("💼 My Portfolio",), width="stretch")


def bank_lab_core():
    if not need_libs():
        return
    ss.setdefault("lab_extra", [])
    ss.setdefault("lab_names", {})
    ss.setdefault("lab_banks", list(PROJECT_BANKS.values()))
    for k_, v_ in {"lab_cost": 0.12, "lab_warm": True, "lab_strats": list(STRATS)}.items():
        ss.setdefault(k_, v_)
    src = st.radio("Data source", ["Yahoo Finance (live)", "My data file (CSV / Excel)"], horizontal=True, key="lab_src")
    U = None
    if src.startswith("My"):
        c1, c2 = st.columns([3, 1])
        up = c1.file_uploader("Upload prices or returns", type=["csv", "xlsx", "xls"], key="lab_file",
                              help="Daily data. Wide: a Date column + one column per asset (like 'Portfolio Optimisation .csv'). "
                                   "Long: Date, Ticker, Close (and optional Volume). Dates are optional.")
        kind = c2.selectbox("Values are", ["Auto", "Prices", "Returns (decimal)", "Returns (%)"], key="lab_kind")
        fq = "Daily"                                                # project data is daily
        if up is None:
            st.info("Upload a file to analyse your own data. Everything below then runs on it.")
            return
        try:
            U = parse_user_file(up.getvalue(), up.name, kind, fq)
        except Exception as e:
            st.error(f"Could not read the file: {e}")
            return
        st.caption(f"Read {U['n']} rows × {len(U['cols'])} assets · values: {U['kind']} · frequency: {U['freq']} "
                   f"({U['ppy']} periods a year) · {'dates found' if U['has_dates'] else 'no dates'}"
                   + (f" · volume for {len(U['volumes'].columns)} assets" if U["volumes"] is not None else "")
                   + ("".join(" · " + n for n in U["notes"])))
        banks = st.multiselect("Assets to analyse", U["cols"], default=U["cols"], key="lab_ucols")
        ref_end = U["prices"].index.max()
    else:
        opts = list(dict.fromkeys(list(BANK_UNIVERSE) + ss.lab_extra))
        ss.lab_banks = [b for b in ss.lab_banks if b in opts]
        c1, c2 = st.columns([3, 2])
        banks = c1.multiselect("Banks (type to search the list)", opts, format_func=lambda s: f"{lab_name(s)} ({s})",
                               key="lab_banks")
        with c2:
            q = st.text_input("Not in the list? Search Yahoo Finance", placeholder="e.g. Saraswat, HSBC, JPM")
            if q:
                res = search(q)
                if res:
                    k = st.selectbox("Results", range(len(res)), format_func=lambda j: f"{res[j]['name']} · {res[j]['symbol']} · {res[j]['exchange']}")
                    st.button("Add to the list", on_click=_lab_add, args=(res[k]["symbol"], res[k]["name"]))
                else:
                    st.caption("No match on Yahoo.")
            st.button("🎓 Load teaching scenarios (AAP, NVDA, KO, RELIANCE, BTC-USD - notebook settings)",
                      on_click=load_teaching, width="stretch")
        ref_end = None
    mode = st.radio("Periods", ["Compare two periods", "Single period"], horizontal=True, key="lab_mode")
    periods = []
    whole = U is not None
    if mode == "Compare two periods":
        a, b = st.columns(2)
        with a:
            p1 = period_picker("Period A", 1, "pa", ref_end, whole)
        with b:
            p2 = period_picker("Period B", 5, "pb", ref_end, whole)
        periods = [p for p in (p1, p2) if p]
    else:
        p1 = period_picker("Period", 1, "ps", ref_end, whole)
        periods = [p1] if p1 else []
    with st.expander("Settings"):
        c = st.columns(4)
        rf = c[0].number_input("Risk-free rate %", 0.0, 15.0, RF_RATE, 0.25, key="lab_rf") / 100
        maxw = c[1].slider("Max weight per asset %", 10, 100, 60, key="lab_maxw") / 100
        regs = c[2].multiselect("ARDL regressors", list(ARDL_REGRESSORS), default=["Nifty Bank", "USD/INR", "Brent crude"], key="lab_regs")
        freq = "Daily"
        c[3].caption("ARDL uses daily data for every period.")
        c = st.columns(4)
        maxlag = c[0].slider("ARDL max lags", 1, 6, 4, key="lab_lag")
        strats = c[1].multiselect("Trading strategies", STRATS, key="lab_strats")
        capital = c[2].number_input("Backtest capital ₹", 10_000.0, 10_00_00_000.0, 1_00_000.0, step=10_000.0, key="lab_cap")
        cost = c[3].number_input("Cost per trade %", 0.0, 1.0, step=0.01, key="lab_cost") / 100
        c = st.columns(5)
        sp = {"SMA crossover": {"fast": c[0].number_input("SMA fast", 3, 100, 20, key="lsf"),
                                "slow": c[0].number_input("SMA slow", 10, 250, 50, key="lss")},
              "EMA crossover": {"fast": c[1].number_input("EMA fast", 3, 100, 12, key="lef"),
                                "slow": c[1].number_input("EMA slow", 10, 250, 26, key="les")},
              "RSI reversal": {"low": c[2].number_input("RSI buy below", 10, 45, 30, key="lrl"),
                               "high": c[2].number_input("RSI sell above", 55, 90, 70, key="lrh")},
              "MACD crossover": {}, "Bollinger reversal": {},
              "ML (Random Forest)": {"thr": c[3].slider("ML buy if P(up) >", 0.50, 0.70, 0.55, 0.01, key="lml")},
              NB_STRAT: {"fast": c[4].number_input("Filter: fast MA", 3, 100, 12, key="lnf"),
                         "slow": c[4].number_input("Filter: slow MA", 10, 250, 26, key="lns"),
                         "rsi_hi": 70, "rsi_lo": 30, "volx": 0.7}}
        warm = st.checkbox("Use data before the period start to warm up indicators", key="lab_warm",
                           help="Off = indicators start from the first day of the period, exactly like the notebook.")
        st.caption("To match your R script: risk-free 0%, max weight 100%, and read the 'R-style' column. "
                   "To match your notebook: cost 0%, warm-up off (the teaching-scenarios button sets both).")
    if not banks or not periods:
        st.info("Choose at least one asset and a valid period.")
        return
    banks = tuple(banks)
    ss.acct.setdefault("flags", {})
    if not ss.acct["flags"].get("bank_lab"):
        ss.acct["flags"]["bank_lab"] = True
        save_account()
    plabels = [p[2] for p in periods]
    SK = "_u" if U else "_y"                                        # separate widget state per data source
    ppy = U["ppy"] if U else 252
    fname = U["freq"] if U else "Daily"
    PCOL = [NAVY, ROYAL]

    def prices_for(s_, e_):
        if U:
            return U["prices"][list(banks)].loc[s_:e_]
        return closes_range(banks, s_, e_).loc[s_:e_]

    def rets_for(s_, e_):
        px_ = clean_panel(prices_for(s_, e_), frac=0.8, min_rows=12)[0]
        return px_.pct_change().dropna()

    t = st.tabs(["📐 Portfolio optimisation", "📈 ARDL model", "⚙️ Algorithmic trading", "🗂️ Project data & ML", "⬇️ Export"])

    # ---------- optimisation ----------
    opt, ana = {}, {}
    with t[0]:
        with st.spinner("Optimising..."):
            for (s_, e_, l_) in periods:
                R_ = rets_for(s_, e_)
                opt[l_] = lab_opt(R_, rf, maxw, ppy) if R_.shape[1] >= 2 else None
                ana[l_] = (R_, *lab_analytics(R_, ppy, fname)) if len(R_) > 5 else None
        if len(banks) < 2:
            st.info("Optimisation needs at least 2 assets - the return analytics below still work.")
        cols = st.columns(len(periods))
        for col, (s_, e_, l_) in zip(cols, periods):
            r = opt.get(l_)
            with col:
                R_ = ana[l_][0] if ana.get(l_) else pd.DataFrame()
                st.markdown(f"**{l_}** · {R_.index.min():%d %b %Y} to {R_.index.max():%d %b %Y} · {len(R_)} {fname.lower()} returns"
                            if len(R_) else f"**{l_}**")
                if not r:
                    if len(banks) >= 2:
                        st.warning("Not enough overlapping data for this period.")
                    continue
                stt = pd.DataFrame(r["stats"], index=["Return %/yr", "Volatility %/yr", "Sharpe"]).T
                stt.iloc[:, :2] *= 100
                st.dataframe(stt.round(2), width="stretch")
                W = pd.DataFrame({"Asset": [lab_name(n) for n in r["names"]],
                                  **{k: np.round(np.array(v) * 100, 1) for k, v in r["w"].items() if k != "Equal weight"}})
                st.dataframe(W, hide_index=True, width="stretch")
                st.caption(f"R-style = PortfolioAnalytics objective (maximise mean, minimise StdDev) by random search over "
                           f"20,000 long-only portfolios: mean {r['r_obj']['mean (per period)']*100:.3f}%, StdDev "
                           f"{r['r_obj']['StdDev (per period)']*100:.3f}% per {PER_WORD[fname]}.")
        ok = {l: r for l, r in opt.items() if r}
        if ok:
            st.markdown("### Efficient frontier")
            explain("Efficient frontier", "Each point on the red curve is the highest return you could have earned for that "
                    "much risk, by mixing these assets. Anything below the curve takes the same risk for less return. "
                    "The gold star (Max Sharpe) gives the most return per unit of risk.")
            c1, c2 = st.columns([3, 2])
            fl = c1.radio("Period", list(ok), horizontal=True, key="ef_p" + SK) if len(ok) > 1 else list(ok)[0]
            cloud = c2.toggle("Show 20,000 random portfolios", value=False, key="ef_cloud" + SK)
            show(frontier_figure(ok[fl], fl, cloud), 560)
            st.caption("Red = efficient frontier: the highest return for each level of risk. Navy = inefficient portfolios: "
                       "same risk is available with a better return. Dashed line = capital market line from the "
                       "risk-free rate through the Max Sharpe portfolio.")
            wdf = pd.concat([pd.DataFrame({"Asset": [lab_name(n)[:22] for n in r["names"]], "Weight %": np.array(r["w"]["Max Sharpe"]) * 100,
                                           "Period": l_}) for l_, r in ok.items()])
            fw = px.bar(wdf, x="Asset", y="Weight %", color="Period", barmode="group", color_discrete_sequence=PCOL,
                        text="Weight %", title="Max-Sharpe weights by period (chart.Weights)")
            fw.update_traces(texttemplate="%{text:.0f}%", textposition="outside", cliponaxis=False)
            fw.update_layout(yaxis=dict(range=[0, max(100, float(wdf["Weight %"].max()) * 1.15)]), legend_title_text="")
            show(tidy(fw, 400), 400)
            zero = sorted({f"{a} ({p})" for a, p, w in wdf[["Asset", "Period", "Weight %"]].itertuples(index=False) if w < 0.5})
            if zero:
                st.caption("0% means the optimiser leaves that asset out of the best risk-return mix: " + ", ".join(zero) + ".")
            lines = []
            for l_, r in ok.items():
                i = int(np.argmax(r["w"]["Max Sharpe"]))
                j = int(np.argmax(r["w"]["R-style (mean − StdDev)"]))
                lines.append(f"<b>{l_}</b>: max-Sharpe mix puts {r['w']['Max Sharpe'][i]*100:.0f}% in {lab_name(r['names'][i])} "
                             f"(Sharpe {r['stats']['Max Sharpe'][2]:.2f} vs {r['stats']['Equal weight'][2]:.2f} equal-weight); "
                             f"the R-style optimum leans on {lab_name(r['names'][j])} ({r['w']['R-style (mean − StdDev)'][j]*100:.0f}%).")
            if len(ok) == 2:
                (la, ra), (lb, rb) = list(ok.items())
                common = [n for n in ra["names"] if n in rb["names"]]
                if common:
                    dif = {n: rb["w"]["Max Sharpe"][rb["names"].index(n)] - ra["w"]["Max Sharpe"][ra["names"].index(n)] for n in common}
                    n_ = max(dif, key=lambda k: abs(dif[k]))
                    lines.append(f"Biggest weight change between periods: {lab_name(n_)} ({dif[n_]*100:+.0f} points). "
                                 "Short periods chase recent winners; longer periods give steadier estimates.")
            lines.append("The R-style objective (StdDev − mean per period) is not the Sharpe ratio, so its optimum can differ "
                         "from Max Sharpe. Random search also varies slightly from run to run in R.")
            card("<b>Analysis</b><br>" + "<br>".join("• " + l for l in lines))

        st.markdown("### Return analytics (PerformanceAnalytics)")
        pl = st.radio("Period", plabels, horizontal=True, key="ana_p" + SK) if len(plabels) > 1 else plabels[0]
        A_ = ana.get(pl)
        if not A_:
            st.warning("Not enough data in this period.")
        else:
            R_, down, dist = A_
            R_ = R_.rename(columns=lambda c: lab_name(c)[:24])
            cum = (1 + R_).cumprod() - 1
            fc = px.line(cum * 100, title="Cumulative returns % (chart.CumReturns, geometric)",
                         labels={"value": "%", "index": "", "variable": ""})
            show(tidy(fc, 400), 400)
            curve = (1 + R_).cumprod()
            fd = px.line(((curve / curve.cummax()) - 1) * 100, title="Drawdowns % (chart.Drawdown)",
                         labels={"value": "%", "index": "", "variable": ""})
            show(tidy(fd, 360), 360)
            c1, c2 = st.columns(2)
            explain("Downside risk and VaR", "VaR (value at risk) is the loss you would expect on a bad day - one of "
                    "the worst 5% of days. ES (expected shortfall) is the average loss on those bad days. More negative = "
                    "riskier. High kurtosis means rare but very large moves happen more often than normal.")
            c1.markdown("**Downside risk (table.DownsideRisk, p = 0.95)**")
            c1.dataframe(down.rename(columns=lambda c: lab_name(c)[:24]), width="stretch")
            c2.markdown("**Distribution (table.Distributions)**")
            c2.dataframe(dist.rename(columns=lambda c: lab_name(c)[:24]), width="stretch")
            st.caption("VaR and ES are per-period returns (negative = loss). Modified = Cornish-Fisher, which adjusts "
                       "for skewness and fat tails. Kurtosis = raw moment kurtosis (3 for a normal distribution).")
            from itertools import combinations
            from scipy.stats import pearsonr
            cm = R_.corr()
            stars = cm.copy().astype(str)
            for a in cm.index:
                for b in cm.columns:
                    pv = pearsonr(R_[a], R_[b])[1] if a != b else 0
                    stars.loc[a, b] = f"{cm.loc[a, b]:.2f}{'***' if pv < .001 else '**' if pv < .01 else '*' if pv < .05 else ''}"
            st.markdown("### How the assets move together")
            hm = go.Figure(go.Heatmap(z=cm.values, x=list(cm.columns), y=list(cm.index), colorscale="RdBu", zmid=0, zmin=-1,
                                      zmax=1, text=stars.values, texttemplate="%{text}", textfont=dict(size=13),
                                      colorbar=dict(thickness=12, len=.8)))
            hm.update_layout(title="Correlation of daily returns (chart.Correlation)", yaxis=dict(autorange="reversed"),
                             margin=dict(t=50, l=10, r=10, b=10))
            show(hm, 120 + 60 * len(cm))
            st.caption("Stars show statistical significance: * p < 0.05 · ** p < 0.01 · *** p < 0.001.")
            names_ = list(R_.columns)
            if len(names_) >= 2:
                st.markdown("**Pairwise returns** - pick the banks or the exact pairs you want to see")
                c1, c2 = st.columns([1, 3])
                how = c1.radio("Choose by", ["Banks", "Pairs"], key="pw_how" + SK)
                if how == "Banks":
                    pick = c2.multiselect("Banks (every pair among them is shown)", names_, default=names_[:2],
                                          key="pw_banks" + SK)
                    pairs = list(combinations(pick, 2))
                else:
                    allp = [f"{a} vs {b}" for a, b in combinations(names_, 2)]
                    pick = c2.multiselect("Pairs", allp, default=allp[:1], key="pw_pairs" + SK)
                    pairs = [tuple(p.split(" vs ")) for p in pick]
                if not pairs:
                    st.info("Choose at least two banks, or at least one pair.")
                else:
                    figs = pair_figures(R_, pairs)
                    for i in range(0, len(figs), 2):
                        cc = st.columns(2)
                        for j, fg in enumerate(figs[i:i + 2]):
                            with cc[j]:
                                show(fg, 380)
            r = opt.get(pl)
            if r:
                with st.expander(f"Frontier portfolios table · {pl}"):
                    which = st.radio("Frontier method", ["Exact (optimiser)", "Random search (create.EfficientFrontier type='random')"],
                                     horizontal=True, key="ef_kind")
                    fr = r["ex_front"] if which.startswith("Exact") else r["rd_front"]
                    cols_ = ["mean", "StdDev"] + [lab_name(n)[:20] for n in r["names"]]
                    FT = pd.DataFrame(fr, columns=cols_)
                    if which.startswith("Exact"):
                        FT["mean"], FT["StdDev"] = FT["mean"] / ppy, FT["StdDev"] / np.sqrt(ppy)
                    FT.insert(2, "Mean % / yr", FT["mean"] * ppy * 100)
                    FT.insert(3, "StdDev % / yr", FT["StdDev"] * np.sqrt(ppy) * 100)
                    FT.insert(4, "Sharpe", (FT["Mean % / yr"] / 100 - rf) / (FT["StdDev % / yr"] / 100))
                    st.caption(f"{len(FT)} portfolios along the frontier (summary of create.EfficientFrontier; mean and StdDev per period).")
                    st.dataframe(FT.round(4), hide_index=True, width="stretch")

    # ---------- ARDL ----------
    ardl = {}
    with t[1]:
        explain("ARDL and the bounds test", "ARDL asks whether a bank's price and the chosen market factors share a "
                "long-run path. The bounds test answers yes or no: an F-value above the upper bound means a real long-run "
                "link. The speed of adjustment says how much of a gap closes each day. Levels R² is always near 1 - the "
                "short-run R² is the honest measure of fit.")
        if not regs:
            st.info("Choose at least one ARDL regressor in Settings.")
        elif U and not U["has_dates"]:
            st.warning("ARDL needs real dates to line your data up with the market regressors. Add a Date column to your file.")
        else:
            with st.spinner("Estimating ARDL models..."):
                for (s_, e_, l_) in periods:
                    for b_ in banks:
                        ardl[(l_, b_)] = (lab_ardl_user(U["prices"][b_].dropna(), tuple(regs), s_, e_, freq, maxlag, U["freq"]) if U
                                          else lab_ardl(b_, tuple(regs), s_, e_, freq, maxlag))
            rows = []
            for (l_, b_), r in ardl.items():
                if "error" in r:
                    rows.append({"Period": l_, "Asset": lab_name(b_), "Result": r["error"]})
                    continue
                row = {"Period": l_, "Asset": lab_name(b_), "Freq": r["freq"], "Obs": r["n"], "Model": r["order"],
                       "R² (levels)": f"{r['r2']:.6f}",
                       "R² (short-run)": round(r["r2_sr"], 3) if pd.notna(r.get("r2_sr", np.nan)) else None, "Bounds F": round(r["F"], 2) if pd.notna(r["F"]) else None,
                       "p (I(1) bound)": round(r["p_up"], 3) if pd.notna(r["p_up"]) else None,
                       "Result": r["conclusion"], "Speed of adjustment": round(r["ecm"], 3) if pd.notna(r["ecm"]) else None}
                row.update({f"LR: {k}": v for k, v in r["longrun"].items()})
                rows.append(row)
            S = pd.DataFrame(rows)
            st.markdown("**Summary** - ARDL in log levels; lags chosen by AIC ('excl.' = regressor not needed in the "
                        "short-run model). The bounds test checks every chosen regressor for a stable long-run relationship.")
            st.dataframe(S, hide_index=True, width="stretch")
            st.caption("Why two R² values? R² (levels) explains today's log price with yesterday's - prices move little from day "
                       "to day, so it is always close to 1 and says little about fit. R² (short-run) explains the daily price "
                       "CHANGES (the error-correction form of the same model) and is the more informative measure.")
            good = S[S.Result == "Long-run relationship"] if "Result" in S else S.iloc[0:0]
            lines = [f"{l_}: {len(good[good.Period == l_])} of {len(banks)} assets show a long-run relationship with "
                     f"{', '.join(regs)}." for l_ in plabels]
            lrcols = [c for c in S.columns if c.startswith("LR: ")]
            if lrcols and len(S.dropna(subset=lrcols, how="all")):
                avg = S[lrcols].abs().mean().sort_values(ascending=False)
                lines.append(f"Strongest long-run link on average: <b>{avg.index[0][4:]}</b> (|elasticity| {avg.iloc[0]:.2f}).")
            lines.append("Speed of adjustment (negative) = share of a gap from the long-run level closed each period.")
            card("<b>Analysis</b><br>" + "<br>".join("• " + l for l in lines))
            c1, c2 = st.columns(2)
            pl = c1.selectbox("Detail: period", plabels, key="ardl_dp" + SK)
            by_name = {lab_name(k): k for k in banks}
            bk = by_name.get(c2.selectbox("Detail: asset", list(by_name), key="ardl_db" + SK), banks[0])
            r = ardl.get((pl, bk), {})
            if r and "error" not in r:
                st.dataframe(pd.DataFrame([{"Model": r["order"], "Observations": r["n"],
                                            "R² (levels)": f"{r['r2']:.6f}",
                                            "R² (short-run)": f"{r.get('r2_sr', np.nan):.3f}",
                                            "Durbin-Watson": f"{r['dw']:.2f}",
                                            "Bounds F": f"{r['F']:.2f}" if pd.notna(r["F"]) else "—",
                                            "Result": r.get("conclusion", "—")}]), hide_index=True, width="stretch")
                c1, c2 = st.columns(2)
                c1.markdown("**Stationarity (ADF p-values)**")
                c1.dataframe(pd.DataFrame(r["adf"]), hide_index=True, width="stretch")
                c2.markdown("**Coefficients**")
                c2.dataframe(pd.DataFrame(r["coef"]), hide_index=True, width="stretch", height=300)
                a_, f_ = _series(r["actual"]), _series(r["fitted"])
                fa_ = go.Figure([go.Scatter(x=a_.index, y=a_, name="Actual (log price)", line=dict(color=NAVY)),
                                 go.Scatter(x=f_.index, y=f_, name="Fitted by ARDL", line=dict(color=ROYAL, dash="dot"))]
                                ).update_layout(title=f"{lab_name(bk)} · {pl}: actual vs fitted")
                show(tidy(fa_, 380), 380)
            elif r:
                st.warning(r["error"])

    # ---------- algorithmic trading ----------
    algo = {}
    with t[2]:
        if not strats:
            st.info("Choose at least one strategy in Settings.")
        else:
            with st.spinner("Backtesting strategies..."):
                for (s_, e_, l_) in periods:
                    for b_ in banks:
                        if U:
                            df = pd.DataFrame({"Close": U["prices"][b_]}).dropna()
                            if U["volumes"] is not None and b_ in U["volumes"]:
                                df["Volume"] = U["volumes"][b_]
                        else:
                            df = ohlc_range(b_, (pd.Timestamp(s_) - pd.DateOffset(years=3)).strftime("%Y-%m-%d"), e_)
                        if df.empty:
                            continue
                        for st_ in strats:
                            algo[(l_, b_, st_)] = lab_algo_core(df, s_, e_, st_, json.dumps(sp[st_]), capital, cost, warm)
            rows = [{"Period": l_, "Asset": lab_name(b_), "Strategy": st_,
                     **{k: round(v, 2) if isinstance(v, float) else v for k, v in r["met"].items()}}
                    for (l_, b_, st_), r in algo.items() if r]
            A_ = pd.DataFrame(rows)
            if A_.empty:
                st.warning("No price data for these assets and periods.")
            else:
                st.markdown("**Results** - long-only, trades at the next close after a signal, costs included")
                skipped = sum(1 for v in algo.values() if not v)
                if skipped:
                    st.caption(f"{skipped} asset-strategy combination(s) skipped for lack of data (for example, the ML "
                               "strategy needs 150+ observations, so it does not run on short monthly files).")
                first = ["Period", "Asset", "Strategy", "Buy signals", "Sell signals", "Buy & hold %", "Total return %",
                         "Outperformance %"]
                st.dataframe(A_[first + [c for c in A_.columns if c not in first]], hide_index=True, width="stretch")
                avg = A_.groupby(["Period", "Strategy"])["Sharpe"].mean().reset_index()
                explain("Strategy Sharpe ratio", "Sharpe is return earned per unit of risk. Higher is better; below 0 means "
                        "the strategy did worse than a safe 6.5% deposit. Compare each strategy with simply buying and "
                        "holding - most trading rules lose to it after costs in a strong rally.")
                fsh = px.bar(avg, y="Strategy", x="Sharpe", color="Period", barmode="group", orientation="h",
                             color_discrete_sequence=PCOL, text="Sharpe", title="Average Sharpe ratio across selected assets")
                fsh.update_traces(texttemplate="%{text:.2f}", textposition="outside", cliponaxis=False)
                fsh.update_layout(legend_title_text="", yaxis_title="", margin=dict(r=40))
                hs = 140 + 46 * avg.Strategy.nunique()
                show(tidy(fsh, hs), hs)
                lines = []
                for l_ in plabels:
                    sub = A_[A_.Period == l_]
                    if len(sub):
                        best = sub.groupby("Strategy")["Sharpe"].mean().idxmax()
                        beat = (sub["Outperformance %"] > 0).mean() * 100
                        lines.append(f"<b>{l_}</b>: best strategy on average is {best}; {beat:.0f}% of asset-strategy pairs beat buy & hold.")
                nb = A_[A_.Strategy == NB_STRAT]
                if len(nb):
                    lines.append(f"Notebook strategy (MA cross confirmed by MACD, RSI and volume): average outperformance "
                                 f"{nb['Outperformance %'].mean():+.1f} points; the filters cut trades to "
                                 f"{nb['Buy signals'].mean():.1f} buy signals per asset on average.")
                lines.append("Trend rules do better in strong trends; reversal rules in sideways markets. A rule that wins "
                             "in one period can lose in another.")
                card("<b>Analysis</b><br>" + "<br>".join("• " + l for l in lines))
                c1, c2, c3 = st.columns(3)
                pl = c1.selectbox("Period", plabels, key="algo_dp" + SK)
                sg = c2.selectbox("Strategy", strats, index=strats.index(NB_STRAT) if NB_STRAT in strats else 0, key="algo_ds" + SK)
                view = c3.radio("Chart", ["One asset", "All assets stacked (notebook figure)"], key="algo_view")
                keys = [b_ for b_ in banks if algo.get((pl, b_, sg))]
                if view == "One asset" and keys:
                    by_name = {lab_name(k): k for k in keys}
                    one = st.selectbox("Asset", list(by_name), key="algo_db" + SK)
                    keys = [by_name.get(one, keys[0])]
                if keys:
                    f = make_subplots(rows=len(keys), cols=1, shared_xaxes=False, vertical_spacing=0.06 if len(keys) > 1 else 0.02,
                                      subplot_titles=[f"{lab_name(k)} | Algo {algo[(pl, k, sg)]['met']['Total return %']:+.1f}% vs "
                                                      f"Buy & hold {algo[(pl, k, sg)]['met']['Buy & hold %']:+.1f}%" for k in keys])
                    for i, k in enumerate(keys, start=1):
                        r = algo[(pl, k, sg)]
                        cl = _series(r["close"])
                        f.add_scatter(x=cl.index, y=cl, name="Close", line=dict(color="#555", width=1.1), showlegend=i == 1, row=i, col=1)
                        for j, (nm, ln) in enumerate(r["lines"].items()):
                            s2 = _series(ln)
                            f.add_scatter(x=s2.index, y=s2, name=nm, line=dict(color=[AZURE, "#F2A541", NAVY][j % 3], width=1.4),
                                          showlegend=i == 1, row=i, col=1)
                        bi, si = pd.to_datetime(r["buy"]), pd.to_datetime(r["sell"])
                        f.add_scatter(x=bi, y=cl.reindex(bi) * 0.985, mode="markers", name="Buy", showlegend=i == 1,
                                      marker=dict(symbol="triangle-up", size=10, color=POS), row=i, col=1)
                        f.add_scatter(x=si, y=cl.reindex(si) * 1.015, mode="markers", name="Sell", showlegend=i == 1,
                                      marker=dict(symbol="triangle-down", size=10, color=NEG), row=i, col=1)
                    hh = 320 * len(keys) + 130
                    f.update_layout(title_text=f"{sg} · {pl}")
                    f.update_annotations(font=dict(size=13, color=TEXT))      # subplot titles
                    show(tidy(f, hh, top=130, lift_px=34), hh)
                    if view == "One asset":
                        r = algo[(pl, keys[0], sg)]
                        eq, bh = _series(r["eq"]), _series(r["bh"])
                        show(tidy(go.Figure([go.Scatter(x=eq.index, y=eq, name="Strategy ₹", line=dict(color=ROYAL, width=2)),
                                             go.Scatter(x=bh.index, y=bh, name="Buy & hold ₹", line=dict(color="#888", dash="dash"))]
                                            ).update_layout(title="Growth of capital"), 340), 340)
                        with st.expander(f"Trade log ({len(r['trades'])} trades)"):
                            st.dataframe(pd.DataFrame(r["trades"]), hide_index=True, width="stretch")

    # ---------- project data ----------
    with t[3]:
        bank_project_section()

    # ---------- export ----------
    with t[4]:
        st.markdown("Download every table from this run as one Excel workbook - ready for a project report.")
        if st.button("Prepare Excel file"):
            from io import BytesIO
            buf = BytesIO()
            with pd.ExcelWriter(buf, engine="openpyxl") as xw:
                pd.DataFrame({"Setting": ["Data source", "Assets", "Periods", "Risk-free rate", "Max weight", "ARDL regressors",
                                          "ARDL frequency", "Strategies", "Capital", "Cost per trade", "Indicator warm-up", "Created"],
                              "Value": [src if not U else f"File ({U['kind']}, {U['freq']})", ", ".join(lab_name(b) for b in banks),
                                        "; ".join(f"{l} ({s} to {e})" for s, e, l in periods), f"{rf*100:.2f}%",
                                        f"{maxw*100:.0f}%", ", ".join(regs), freq, ", ".join(strats), capital,
                                        f"{cost*100:.2f}%", str(warm), datetime.now().strftime("%Y-%m-%d %H:%M")]}
                             ).to_excel(xw, sheet_name="Settings", index=False)
                for l_, r in opt.items():
                    if r:
                        pd.DataFrame({"Asset": [lab_name(n) for n in r["names"]], **r["w"], "Exp. return (yr)": r["asset_mu"],
                                      "Volatility (yr)": r["asset_vol"]}).to_excel(xw, sheet_name=f"Weights {l_}"[:31], index=False)
                        pd.DataFrame(r["stats"], index=["Return (yr)", "Volatility (yr)", "Sharpe"]).T.to_excel(xw, sheet_name=f"Opt stats {l_}"[:31])
                        cols_ = ["mean", "StdDev"] + [lab_name(n) for n in r["names"]]
                        pd.DataFrame(r["rd_front"], columns=cols_).to_excel(xw, sheet_name=f"EF random {l_}"[:31], index=False)
                for l_, a in ana.items():
                    if a:
                        a[1].to_excel(xw, sheet_name=f"DownsideRisk {l_}"[:31])
                        a[2].to_excel(xw, sheet_name=f"Distributions {l_}"[:31])
                if ardl:
                    pd.DataFrame([{"Period": l_, "Asset": lab_name(b_), **({k: v for k, v in r.items()
                                                                           if k in ("freq", "n", "order", "r2", "r2_sr", "aic", "dw", "F", "p_low", "p_up", "ecm", "conclusion", "error")}),
                                   **{f"LR {k}": v for k, v in r.get("longrun", {}).items()}} for (l_, b_), r in ardl.items()]
                                 ).to_excel(xw, sheet_name="ARDL summary", index=False)
                    coef = [dict(Period=l_, Asset=lab_name(b_), **c) for (l_, b_), r in ardl.items() if "coef" in r for c in r["coef"]]
                    if coef:
                        pd.DataFrame(coef).to_excel(xw, sheet_name="ARDL coefficients", index=False)
                if algo:
                    pd.DataFrame([{"Period": l_, "Asset": lab_name(b_), "Strategy": s_, **r["met"]}
                                  for (l_, b_, s_), r in algo.items() if r]).to_excel(xw, sheet_name="Algo results", index=False)
                    tr = [dict(Period=l_, Asset=lab_name(b_), Strategy=s_, **x) for (l_, b_, s_), r in algo.items() if r for x in r["trades"]]
                    if tr:
                        pd.DataFrame(tr).to_excel(xw, sheet_name="Algo trades", index=False)
            st.download_button("⬇️ Download InvestSim_Bank_Lab.xlsx", buf.getvalue(), "InvestSim_Bank_Lab.xlsx",
                               mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


def bank_project_section():
    with st.expander("Data source"):
        st.file_uploader("Upload an updated FA_project_template.xlsx (optional)", type="xlsx", key="fa_upload")
    raw, src = fa_data()
    d = fa_features(raw)
    st.caption(f"Our collected fundamentals: {src} · {d.Bank.nunique()} banks · {len(d)} bank-years · "
               f"{d['Fiscal Year'].min()} to {d['Fiscal Year'].max()}")
    view = st.radio("View", ["Data & trends", "ML on fundamentals", "Panel ARDL (annual)"], horizontal=True,
                    label_visibility="collapsed")
    if view == "Data & trends":
        num = [c for c in d.columns if c not in ("Bank", "FY", "Fiscal Year") and d[c].notna().sum() >= 8]
        c1, c2 = st.columns([1, 3])
        metric = c1.selectbox("Metric", num, index=num.index("ROA (%)") if "ROA (%)" in num else 0)
        bsel = c1.multiselect("Banks", sorted(d.Bank.unique()), default=sorted(d.Bank.unique()))
        dd = d[d.Bank.isin(bsel)]
        with c2:
            order = d.sort_values("FY")["Fiscal Year"].unique().tolist()
            show(px.line(dd.sort_values("FY"), x="Fiscal Year", y=metric, color="Bank", markers=True,
                         category_orders={"Fiscal Year": order},
                         color_discrete_sequence=[NAVY, ROYAL, NEG, "#C9A227"], title=metric), 400)
        last = dd.sort_values("FY").groupby("Bank").tail(1).set_index("Bank")
        key = ["Fiscal Year", "ROA (%)", "ROE (%)", "NIM (%)", "GNPA (%)", "NNPA (%)", "CRAR (%)", "Cost-to-Income (%)", "P/B (x)"]
        st.markdown("**Latest year snapshot**")
        st.dataframe(last[key].round(2), width="stretch")
        issues = []
        if "Equity Beta" in d and (d["Equity Beta"].abs() > 5).any():
            bad = d[d["Equity Beta"].abs() > 5]
            issues.append(f"Equity Beta looks wrong for {', '.join(sorted(bad.Bank.unique()))} ({len(bad)} values above 5). "
                          "Bank betas are usually 0.5-2.")
        if d.groupby("Bank").FY.min().nunique() > 1:
            issues.append("Year coverage differs by bank: " + ", ".join(f"{b} {g.FY.min()-1}-{g.FY.max()}" for b, g in d.groupby("Bank")))
        if issues:
            card("<b>Data quality notes</b><ul>" + "".join(f"<li><small>{i}</small></li>" for i in issues) + "</ul>")
        with st.expander("Full data table"):
            st.dataframe(d, hide_index=True, width="stretch")
    elif view == "ML on fundamentals":
        ml_fundamentals_lab(d)
    else:
        num = [c for c in FA_FEATURES + ["Annual Stock Return (%)", "Net Profit (₹ Cr)"] if c in d]
        c1, c2 = st.columns(2)
        yv = c1.selectbox("Dependent variable", num, index=num.index("Annual Stock Return (%)"))
        xs = c2.multiselect("Explanatory (max 3)", [x for x in num if x != yv], default=["ROA (%)", "GNPA (%)", "CRAR (%)"],
                            max_selections=3)
        if xs:
            ardl_panel(d, yv, xs)


# ------------------------------ ABOUT ------------------------------
def page_about():
    banner("About InvestSim", "Learn. Invest. Compete. Improve.")
    c1, c2 = st.columns([1, 3])
    with c1:
        st.markdown(logo_svg("static", 170, "about"), unsafe_allow_html=True)
    with c2:
        st.markdown("**Team**")
        for m_ in TEAM:
            st.markdown(f"- [{m_}]({TEAM_LINKS[m_]}) (LinkedIn)" if TEAM_LINKS.get(m_) else f"- {m_}")
        st.markdown("**Faculty guide**")
        card(f"<b>{FACULTY[0]}</b><br><small>Faculty guide, Financial Analytics</small><br>"
             f"<a href='{FACULTY[1]}' target='_blank'>LinkedIn profile</a>")
    st.markdown("""
**What InvestSim is.** A banking-first investment and research platform: virtual money, real listed companies,
real prices. Start in Bank Lab, turn the research into a plan for your risk profile, trade it virtually, and review
your decisions in the Coach - competing on risk-adjusted returns.

**How it flows.** 🏦 Bank Lab → 🧭 Profile & Plan → 🔎 Discover & Trade → 💼 My Portfolio → 🧠 Coach & Compete.

**Data.** Prices, charts, company profiles, ratios and news come from Yahoo Finance through `yfinance`
(Indian quotes may be delayed a few minutes; for personal and educational use). Company descriptions fall back
to Wikipedia when Yahoo's profile is unavailable. Our bank fundamentals come from our FA project workbook.

**Methods.** SMA/EMA, RSI, MACD, Bollinger bands · logistic regression, decision tree and random forest
(scikit-learn, chronological train/test splits) · ARDL with the Pesaran bounds test (statsmodels) ·
mean-variance portfolio optimisation (scipy) · rule-based and ML algorithmic-trading backtests with costs ·
Sharpe ratio, beta, maximum drawdown, CAGR.

**Rules we follow.** Virtual money only; no real orders; no cash prizes. The coach explains what happened - it does
not tell anyone what to buy or sell. Not investment advice.
""")


ROUTES = dict(zip(PAGES, [page_bank_lab, page_profile_plan, page_discover, page_portfolio, page_coach, page_about]))
ROUTES[page]()
