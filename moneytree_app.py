"""
Moneytree - a simple personal-finance journey for Indian investors.

Flow: Welcome -> Chat (know you) -> Risk & reward (self-decided) -> Portfolio -> Goals plan (SIP / SWP)
      -> Model room (how the models decided) -> Research (Bank Lab).

The risk limit and the reward target are NOT typed in by the user. They are worked out from the answers.
The portfolio comes from three models used in InvestSim (the file investsim_app.py must sit next to this file):
  1. mean-variance portfolio optimisation (SLSQP)
  2. ARDL with the Pesaran bounds test (statsmodels)
  3. algorithmic trading back-tests (SMA 50/200 trend rule)
Educational only. Not investment advice.
"""
import ast
import base64
import html
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

st.set_page_config(page_title="Moneytree", page_icon="🪷", layout="wide", initial_sidebar_state="collapsed")
ss = st.session_state

# ------------------------------------------------------------------ theme
GREEN, DEEP, MINT, LIGHT = "#2E9E5B", "#1F5A3A", "#D5EFD9", "#EAF6EC"
PINK, BLUSH, PETAL = "#E75A8A", "#FDE7EF", "#F7B5CC"
GOLDC, TXT, MUTED = "#E0A93B", "#111111", "#111111"          # all reading text is black


def force_light():
    """Keep the app light even when the visitor's laptop or browser is in dark mode (dark mode turned the text near-white)."""
    want = {"theme.base": "light", "theme.primaryColor": GREEN, "theme.backgroundColor": "#FFFFFF",
            "theme.secondaryBackgroundColor": "#F1F8F2", "theme.textColor": TXT}
    try:
        from streamlit import config as _cfg
        if all(_cfg.get_option(k) == v for k, v in want.items()):
            return
        for k, v in want.items():
            _cfg.set_option(k, v)
    except Exception:
        return                                                # the CSS below still keeps the text black
    if not ss.get("_themed"):
        ss["_themed"] = True
        st.rerun()                                            # send the light theme to this visitor straight away


force_light()
ASSETS = ["Equity", "Debt", "Gold", "Mutual funds"]
A_HI = {"Equity": "इक्विटी", "Debt": "डेट", "Gold": "सोना", "Mutual funds": "म्यूचुअल फंड"}
A_COL = {"Equity": GREEN, "Debt": "#86CBAE", "Gold": GOLDC, "Mutual funds": PINK}
A_TICK = {"Equity": "NIFTYBEES.NS", "Debt": "LIQUIDBEES.NS", "Gold": "GOLDBEES.NS", "Mutual funds": "MID150BEES.NS"}
A_PROXY = {"Equity": "Nifty 50 index fund (NIFTYBEES)", "Debt": "Liquid / money-market fund (LIQUIDBEES)",
           "Gold": "Gold ETF (GOLDBEES)", "Mutual funds": "Diversified equity fund, proxied by Nifty Midcap 150 (MID150BEES)"}
PRIOR = {"Equity": 0.12, "Debt": 0.068, "Gold": 0.09, "Mutual funds": 0.13}      # long-run India estimates
ASSUMED_VOL = {"Equity": 0.16, "Debt": 0.012, "Gold": 0.14, "Mutual funds": 0.20}
ASSUMED_CORR = np.array([[1, .05, .05, .85], [.05, 1, .05, .05], [.05, .05, 1, .05], [.85, .05, .05, 1]])
RF = 0.065
INFL = 0.06
REGS = {"USD/INR": "INR=X", "Brent crude": "BZ=F", "US 10Y yield": "^TNX"}

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Poppins:wght@400;500;600;700&display=swap');
html, body, [class*="css"], .stApp { font-family: 'Poppins', system-ui, sans-serif; color: #111111; }
.stApp { background: radial-gradient(1200px 500px at 85% -5%, #FDE7EF 0%, rgba(253,231,239,0) 60%),
         radial-gradient(900px 500px at -5% 10%, #D5EFD9 0%, rgba(213,239,217,0) 60%),
         linear-gradient(180deg, #F3FAF4 0%, #FFFFFF 55%, #FFF7FA 100%); }
header[data-testid="stHeader"] { display: none !important; }
#MainMenu, footer, [data-testid="stToolbar"], [data-testid="stSidebar"], [data-testid="collapsedControl"] { display: none !important; }
.block-container { max-width: 1080px; padding-top: 1.6rem; padding-bottom: 4rem; }
h1, h2, h3, h4 { color: #111111; font-weight: 600; letter-spacing: -0.2px; }
.mt-card, .bw-card { background: #fff; border: 1px solid #D5EFD9; border-radius: 20px; padding: 18px 20px; margin: 8px 0 14px;
         box-shadow: 0 6px 22px rgba(46,158,91,.08); }
.mt-card.pink { background: linear-gradient(135deg, #FFF 0%, #FDE7EF 100%); border-color: #F7B5CC; }
.mt-card.green { background: linear-gradient(135deg, #FFF 0%, #EAF6EC 100%); }
.bw-banner { background: linear-gradient(120deg, #2E9E5B, #6CC38B 60%, #F7B5CC); color: #fff; border-radius: 22px; padding: 18px 24px; margin-bottom: 14px; }
.bw-banner h2 { color: #fff; margin: 0; } .bw-banner p { margin: 2px 0 0; opacity: .95; }
.bw-tag { background: #EAF6EC; color: #111111; border-radius: 99px; padding: 2px 10px; margin-right: 6px; font-size: .78rem; }
.mt-metric { background: #fff; border: 1px solid #D5EFD9; border-radius: 18px; padding: 14px 16px; box-shadow: 0 6px 18px rgba(46,158,91,.07); height: 100%; }
.mt-metric .l { font-size: .78rem; color: #111111; text-transform: uppercase; letter-spacing: .6px; }
.mt-metric .v { font-size: 1.65rem; font-weight: 700; color: #111111; line-height: 1.25; }
.mt-metric:has(.v.pk) { background: linear-gradient(135deg, #FFF 0%, #FDE7EF 100%); border-color: #F7B5CC; }
.mt-metric .s { font-size: .82rem; color: #111111; }
.mt-why { border-left: 4px solid #E75A8A; background: #FFF7FA; border-radius: 10px; padding: 10px 14px; margin: 8px 0; font-size: .92rem; }
.mt-pill { display: inline-block; padding: 3px 12px; border-radius: 99px; font-size: .78rem; font-weight: 600; }
.mt-pill.ok { background: #D5EFD9; color: #111111; } .mt-pill.mid { background: #FFF1D6; color: #8A5A00; } .mt-pill.bad { background: #FDE7EF; color: #B5336A; }
.mt-bar { height: 10px; background: #EAF6EC; border-radius: 99px; overflow: hidden; } .mt-bar > span { display: block; height: 100%; border-radius: 99px; background: linear-gradient(90deg, #86CBAE, #2E9E5B); }
.mt-brand { font-size: 1.35rem; font-weight: 700; color: #1F5A3A; } .mt-brand b { color: #E75A8A; }
.mt-hero { position: relative; text-align: center; border-radius: 34px; padding: 10px 10px 26px; overflow: hidden;
           background: radial-gradient(600px 360px at 50% 52%, rgba(247,181,204,.55), rgba(247,181,204,0) 70%),
                       linear-gradient(180deg, #E4F5E8 0%, #F6FBF7 55%, #FFF4F8 100%); border: 1px solid #D5EFD9; }
.mt-hero .word { font-size: 3.4rem; font-weight: 700; margin: -6px 0 0; background: linear-gradient(90deg, #1F5A3A, #2E9E5B 45%, #E75A8A);
           -webkit-background-clip: text; background-clip: text; color: transparent; }
.mt-hero .tag { color: #111111; font-size: 1.12rem; margin: 2px 0 14px; }
.mt-hero img.photo { width: 100%; max-height: 430px; object-fit: cover; border-radius: 26px; }
.mt-chip { display: inline-block; background: rgba(255,255,255,.85); border: 1px solid #D5EFD9; border-radius: 99px; padding: 6px 14px; margin: 4px; font-size: .86rem; color: #111111; }
@keyframes glow { 0%,100% { opacity: .55; transform: scale(.96);} 50% { opacity: 1; transform: scale(1.05);} }
@keyframes twinkle { 0%,100% { opacity: .15;} 50% { opacity: .95;} }
@keyframes sway { 0%,100% { transform: rotate(-.8deg);} 50% { transform: rotate(.8deg);} }
.mt-glow { animation: glow 4.5s ease-in-out infinite; transform-box: fill-box; transform-origin: center; }
.mt-tw { animation: twinkle 3.2s ease-in-out infinite; }
.mt-sway { animation: sway 7s ease-in-out infinite; transform-box: fill-box; transform-origin: 50% 100%; }
.stButton > button, .stFormSubmitButton > button { border-radius: 99px; border: 1px solid #2E9E5B; padding: .45rem 1.3rem; font-weight: 600;
         background: #fff; color: #111111; transition: all .2s; }
.stButton > button:hover, .stFormSubmitButton > button:hover { border-color: #E75A8A; color: #D94F87; transform: translateY(-1px); }
.stButton > button[kind="primary"], .stFormSubmitButton > button[kind="primary"], .stFormSubmitButton > button {
         background: linear-gradient(90deg, #2E9E5B, #5DBB82); color: #fff; border: none; box-shadow: 0 8px 20px rgba(46,158,91,.28); }
.stButton > button[kind="primary"]:hover, .stFormSubmitButton > button:hover { background: linear-gradient(90deg, #E75A8A, #F28BAE); color: #fff; }
.st-key-nav [role="radiogroup"] { gap: 6px; flex-wrap: wrap; }
.st-key-nav [role="radiogroup"] label { background: #fff; border: 1px solid #D5EFD9; border-radius: 99px; padding: 6px 16px; }
.st-key-nav [role="radiogroup"] label:has(input:checked) { background: linear-gradient(90deg, #2E9E5B, #5DBB82); border-color: transparent; }
.st-key-nav [role="radiogroup"] label:has(input:checked) p { color: #fff; font-weight: 600; }
[data-testid="stChatMessage"] { background: #fff; border: 1px solid #D5EFD9; border-radius: 20px; padding: 12px 16px; box-shadow: 0 4px 14px rgba(46,158,91,.06); }
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) { background: #EAF6EC; border-color: #BFE3C8; }
.stTabs [data-baseweb="tab"] { border-radius: 99px; padding: 6px 16px; }
.stTabs [aria-selected="true"] { background: #EAF6EC; }
.mt-foot { color: #111111; font-size: .78rem; text-align: center; margin-top: 26px; }

/* ---- black text everywhere, whatever theme the visitor's browser asks for ---- */
.stApp { color-scheme: light; }
.stApp [data-testid="stWidgetLabel"] *, .stApp [data-testid="stRadioOption"] p, .stApp [data-testid="stCheckbox"] p,
.stApp [data-testid="stCaptionContainer"], .stApp [data-testid="stCaptionContainer"] *, .stApp [data-testid="stChatMessage"] p,
.stApp [data-testid="stChatMessage"] li, .stApp [data-testid="stMarkdownContainer"] li, .stApp [data-testid="stExpander"] summary *,
.stApp [data-testid="stExpander"] p, .stApp [data-testid="stAlert"] p, .stApp [data-testid="stTabs"] [role="tab"] p,
.stApp [data-testid="stMetric"] *, .stApp [data-testid="stFileUploader"] * { color: #111111 !important; opacity: 1; }
.stApp input, .stApp textarea, .stApp [data-baseweb="input"], .stApp [data-baseweb="base-input"], .stApp [data-baseweb="select"] > div,
.stApp [data-testid="stNumberInputContainer"], .stApp [data-testid="stNumberInputContainer"] button {
         background-color: #FFFFFF !important; color: #111111 !important; -webkit-text-fill-color: #111111; }
.stApp input::placeholder { color: #555555 !important; -webkit-text-fill-color: #555555; }
.stApp [data-testid="stForm"] { background: #fff; border: 1px solid #D5EFD9; border-radius: 20px; }
/* menu pills: no radio dot, black text, white on the open page */
.st-key-nav [data-testid="stRadioOption"] > div > div:not([data-testid="stMarkdownContainer"]) { display: none; }
.st-key-nav [data-testid="stRadioOption"]:hover { border-color: #2E9E5B; }
.stApp .st-key-nav [data-testid="stRadioOption"]:has(input:checked) p { color: #fff !important; }
.stApp .stButton > button[kind="primary"] p, .stApp .stFormSubmitButton > button p { color: #fff !important; }
.st-key-home_top button, .st-key-home_bottom button { background: #FDE7EF; border-color: #E75A8A; color: #111111; }
.st-key-home_bottom { margin-top: 10px; }
.bw-banner h2, .bw-banner p { text-shadow: 0 1px 3px rgba(0,0,0,.35); }
/* tables */
[class*="st-key-mtc_"] { background: #fff; border: 1px solid #D5EFD9; border-radius: 20px; padding: 14px 4px 4px; gap: .2rem; box-shadow: 0 6px 22px rgba(46,158,91,.06); }
.stApp [class*="st-key-mtc_"] [data-testid="stPlotlyChart"] { border: none; box-shadow: none; }
.mt-ct { font-size: 1.05rem; font-weight: 600; color: #111111; padding: 0 16px 18px; line-height: 1.35; }
.stApp [data-testid="stMultiSelect"] input, .stApp [data-testid="stSelectbox"] input { background: transparent !important; }
.mt-tbl { overflow-x: auto; border: 1px solid #D5EFD9; border-radius: 16px; background: #fff; margin: 4px 0 12px; }
.mt-tbl table { width: 100%; border-collapse: collapse; font-size: .9rem; color: #111111; margin: 0; }
.mt-tbl th { background: #EAF6EC; color: #111111; text-align: left; font-weight: 600; padding: 10px 12px; border: none; border-bottom: 1px solid #D5EFD9; }
.mt-tbl td { color: #111111; padding: 9px 12px; border: none; border-bottom: 1px solid #EEF5EF; }
.mt-tbl tr:last-child td { border-bottom: none; }
.mt-tbl .n { text-align: right; white-space: nowrap; font-variant-numeric: tabular-nums; }
.stApp [data-testid="stPlotlyChart"] { background: #fff; border: 1px solid #D5EFD9; border-radius: 20px; overflow: hidden; box-shadow: 0 6px 22px rgba(46,158,91,.06); }
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)


# ------------------------------------------------------------------ small helpers
def L(en, hi=None):
    return hi if (ss.get("lang") == "हिन्दी" and hi) else en


def inr(x):
    x = float(x)
    s, x = ("-" if x < 0 else ""), abs(x)
    if x >= 1e7:
        return f"{s}₹{x / 1e7:.2f} Cr"
    if x >= 1e5:
        return f"{s}₹{x / 1e5:.2f} L"
    return f"{s}₹{x:,.0f}"


def pct(x, d=1):
    return f"{x * 100:.{d}f}%"


def card(html, cls=""):
    st.markdown(f'<div class="mt-card {cls}">{html}</div>', unsafe_allow_html=True)


def metric(label, value, sub="", pink=False):
    st.markdown(f'<div class="mt-metric"><div class="l">{label}</div><div class="v{" pk" if pink else ""}">{value}</div>'
                f'<div class="s">{sub}</div></div>', unsafe_allow_html=True)


def why(text):
    st.markdown(f'<div class="mt-why">💡 {text}</div>', unsafe_allow_html=True)


def table(rows):
    """Plain HTML table: always black on white, and it wraps on small screens. Numbers sit on the right."""
    df = pd.DataFrame(rows)
    txt = lambda v: "–" if v is None or (isinstance(v, float) and not np.isfinite(v)) else html.escape(str(v))
    num = {c: all(txt(v)[:1] in "0123456789₹+-−–⬆⬇" for v in df[c]) for c in df.columns}
    cls = lambda c: ' class="n"' if num[c] else ""
    head = "".join(f"<th{cls(c)}>{html.escape(str(c))}</th>" for c in df.columns)
    body = "".join("<tr>" + "".join(f"<td{cls(c)}>{txt(r[c])}</td>" for c in df.columns) + "</tr>" for _, r in df.iterrows())
    st.markdown(f'<div class="mt-tbl"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>', unsafe_allow_html=True)


FONT = "Poppins, Noto Sans Devanagari, sans-serif"


def style(fig, h=380, legend=True):
    fig.update_layout(template="plotly_white", height=h, margin=dict(l=20, r=30, t=88 if legend else 58, b=22), paper_bgcolor="#FFFFFF", plot_bgcolor="#FFFFFF",
                      font=dict(family=FONT, color=TXT, size=13), showlegend=legend,
                      title=dict(x=0.02, xanchor="left", y=1, yref="container", yanchor="top", pad=dict(t=14), font=dict(size=16, color=TXT, weight=600)),
                      legend=dict(orientation="h", y=1.02, yanchor="bottom", x=0, font=dict(color=TXT, size=12)),
                      hoverlabel=dict(bgcolor="#FFFFFF", bordercolor="#BFE3C8", font=dict(family=FONT, color=TXT)))
    ax = dict(gridcolor="#E9EFEA", zeroline=False, automargin=True, tickfont=dict(color=TXT, size=12), title_font=dict(color=TXT, size=13))
    fig.update_xaxes(**ax)
    fig.update_yaxes(**ax)
    fig.update_annotations(font_color=TXT)
    return fig


def chart(fig, key, h=380, legend=True, below=False):
    """One white card: title as normal text (so it wraps on phones and never meets the legend), then the plot."""
    style(fig, h, legend)
    title = fig.layout.title.text or ""
    fig.update_layout(title_text="", margin_t=max(20, (fig.layout.margin.t or 0) - 48))
    if below:                                                 # legend under the plot (used by the ring chart)
        fig.update_layout(margin=dict(t=30, b=70), legend=dict(y=-0.14, yanchor="top", x=.5, xanchor="center"))
    with st.container(key=f"mtc_{key}"):
        st.markdown(f'<div class="mt-ct">{title}</div>', unsafe_allow_html=True)
        st.plotly_chart(fig, width="stretch", theme=None, key=f"fig_{key}", config={"displayModeBar": False})


def go_home():
    if ss.get("page") in PAGES:
        ss.last_page = ss.page                                # so "Continue" on the home page comes back here
    if "goal_sel" in ss:
        ss.goal_keep = list(ss.goal_sel)
    ss.started = False


def home_btn(key):
    st.button(L("🏠 Home", "🏠 होम"), key=key, on_click=go_home)


def unit(maxv):
    return (1e7, "₹ crore") if maxv >= 1e7 else (1e5, "₹ lakh") if maxv >= 1e5 else (1.0, "₹")


def go_page(p):
    ss.page = p


# ------------------------------------------------------------------ the lotus (art)
def _bez(p0, p1, p2, p3, t):
    u = 1 - t
    x = u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0]
    y = u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1]
    dx = 3 * u * u * (p1[0] - p0[0]) + 6 * u * t * (p2[0] - p1[0]) + 3 * t * t * (p3[0] - p2[0])
    dy = 3 * u * u * (p1[1] - p0[1]) + 6 * u * t * (p2[1] - p1[1]) + 3 * t * t * (p3[1] - p2[1])
    return x, y, math.degrees(math.atan2(dy, dx))


def lotus_svg(w=900, h=500):
    cx, cy = w / 2, h * 0.64
    rng = np.random.default_rng(5)
    out = [f'<svg viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg" style="width:100%;max-width:900px;height:auto" role="img" aria-label="Glowing lotus with climbing leaves">',
           '<defs>'
           '<radialGradient id="glow" cx="50%" cy="50%" r="50%"><stop offset="0" stop-color="#FFF6FA" stop-opacity=".98"/>'
           '<stop offset=".35" stop-color="#FFC9DD" stop-opacity=".75"/><stop offset="1" stop-color="#FFC9DD" stop-opacity="0"/></radialGradient>'
           '<linearGradient id="pet1" x1="0" y1="1" x2="0" y2="0"><stop offset="0" stop-color="#F26A9C"/><stop offset=".55" stop-color="#F8A1C0"/><stop offset="1" stop-color="#FFEAF2"/></linearGradient>'
           '<linearGradient id="pet2" x1="0" y1="1" x2="0" y2="0"><stop offset="0" stop-color="#EC5C93"/><stop offset=".6" stop-color="#F9B3CC"/><stop offset="1" stop-color="#FFFFFF"/></linearGradient>'
           '<linearGradient id="pet3" x1="0" y1="1" x2="0" y2="0"><stop offset="0" stop-color="#FFD76A"/><stop offset=".4" stop-color="#FFB6D0"/><stop offset="1" stop-color="#FFF4F8"/></linearGradient>'
           '<linearGradient id="pad" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#8ED6A3"/><stop offset="1" stop-color="#2E9E5B"/></linearGradient>'
           '<linearGradient id="leaf" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#9BE0AF"/><stop offset="1" stop-color="#2E9E5B"/></linearGradient>'
           '<linearGradient id="water" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#DFF3E6" stop-opacity=".0"/><stop offset="1" stop-color="#BFE3C8" stop-opacity=".75"/></linearGradient>'
           '<filter id="blur"><feGaussianBlur stdDeviation="9"/></filter></defs>']
    out.append(f'<rect x="0" y="{cy + 40}" width="{w}" height="{h - cy - 40}" fill="url(#water)"/>')
    for k in range(4):                                       # ripples
        out.append(f'<ellipse cx="{cx}" cy="{cy + 52 + k * 10}" rx="{150 + k * 70}" ry="{14 + k * 5}" fill="none" stroke="#fff" stroke-opacity="{.7 - k * .14}" stroke-width="2"/>')
    out.append(f'<circle class="mt-glow" cx="{cx}" cy="{cy - 80}" r="250" fill="url(#glow)"/>')
    for (px, py, rx, ry, rot) in [(cx - 290, cy + 70, 120, 26, -4), (cx + 300, cy + 78, 130, 28, 3), (cx - 120, cy + 100, 80, 17, 2), (cx + 140, cy + 104, 86, 18, -2)]:
        out.append(f'<g transform="translate({px},{py}) rotate({rot})"><ellipse rx="{rx}" ry="{ry}" fill="url(#pad)" opacity=".95"/>'
                   f'<path d="M0,0 L{rx * .96},{-ry * .25} L{rx * .96},{ry * .25} Z" fill="#E4F5E8"/>'
                   f'<ellipse rx="{rx}" ry="{ry}" fill="none" stroke="#fff" stroke-opacity=".6"/></g>')
    out.append(f'<path d="M{cx},{cy + 50} C{cx - 6},{cy + 10} {cx + 6},{cy - 20} {cx},{cy - 30}" stroke="#5DBB82" stroke-width="7" fill="none" stroke-linecap="round"/>')
    petal = "M0,0 C-36,-34 -42,-108 0,-158 C42,-108 36,-34 0,0Z"
    rows = [(1.0, [-74, -37, 0, 37, 74], "url(#pet1)", .95), (.88, [-56, -19, 19, 56], "url(#pet2)", .97), (.72, [-34, 0, 34], "url(#pet3)", 1.0)]
    out.append(f'<g transform="translate({cx},{cy - 28})"><g class="mt-sway">')
    for sc, angs, fill, op in rows:
        for a in angs:
            out.append(f'<path d="{petal}" transform="rotate({a}) scale({sc})" fill="{fill}" opacity="{op}" stroke="#fff" stroke-opacity=".75" stroke-width="1.4"/>')
    out.append('<circle r="12" cy="-6" fill="#FFD76A"/><circle r="7" cy="-6" fill="#FFF1B8"/></g></g>')
    vines = [((34, h), (120, h * .72), (6, h * .46), (150, h * .14)), ((w - 34, h), (w - 120, h * .74), (w - 4, h * .42), (w - 160, h * .12)),
             ((96, h), (190, h * .82), (110, h * .6), (230, h * .36)), ((w - 100, h), (w - 190, h * .8), (w - 120, h * .58), (w - 235, h * .34))]
    for (p0, p1, p2, p3) in vines:
        out.append(f'<path d="M{p0[0]},{p0[1]} C{p1[0]},{p1[1]} {p2[0]},{p2[1]} {p3[0]},{p3[1]}" stroke="#3E9E68" stroke-width="3.4" fill="none" stroke-linecap="round"/>')
        for i, t in enumerate(np.linspace(.07, .97, 12)):
            x, y, ang = _bez(p0, p1, p2, p3, t)
            sd = 1 if i % 2 == 0 else -1
            sc = 1.25 - .55 * t
            out.append(f'<g transform="translate({x:.1f},{y:.1f}) rotate({ang + sd * 52:.1f}) scale({sc:.2f})">'
                       '<path d="M0,0 C8,-13 26,-13 36,0 C26,13 8,13 0,0Z" fill="url(#leaf)" stroke="#fff" stroke-opacity=".5"/>'
                       '<path d="M2,0 L32,0" stroke="#E4F5E8" stroke-width="1.2"/></g>')
        x, y, ang = _bez(p0, p1, p2, p3, 1.0)
        out.append(f'<path d="M{x:.1f},{y:.1f} q14,-16 26,-2 q10,14 -6,18" stroke="#3E9E68" stroke-width="2.2" fill="none" stroke-linecap="round"/>')
    for _ in range(34):
        x, y, r = rng.uniform(40, w - 40), rng.uniform(20, cy - 20), rng.uniform(1.5, 3.8)
        out.append(f'<circle class="mt-tw" style="animation-delay:{rng.uniform(0, 3):.1f}s" cx="{x:.0f}" cy="{y:.0f}" r="{r:.1f}" fill="{"#FFFFFF" if rng.random() < .6 else "#FFD6E5"}"/>')
    out.append("</svg>")
    return "".join(out)


def hero_html():
    photo = next((p for p in [Path(__file__).with_name(n) for n in ("lotus.jpg", "lotus.jpeg", "lotus.png")] if p.exists()), None)
    if photo:
        b64 = base64.b64encode(photo.read_bytes()).decode()
        art = f'<img class="photo" src="data:image/{photo.suffix[1:].replace("jpg", "jpeg")};base64,{b64}" alt="Lotus"/>'
    else:
        art = lotus_svg()
    return (f'<div class="mt-hero">{art}<div class="word">Moneytree</div>'
            f'<div class="tag">{L("The first personal finance app made for Indians. Simple. Calm. Yours.", "भारतीयों के लिए बना पहला पर्सनल फाइनेंस ऐप। आसान। शांत। आपका।")}</div>'
            f'<span class="mt-chip">💬 {L("Answer a few questions", "कुछ सवालों के जवाब दें")}</span>'
            f'<span class="mt-chip">🧮 {L("Risk & reward decided by models", "रिस्क और रिवॉर्ड मॉडल तय करते हैं")}</span>'
            f'<span class="mt-chip">🌱 {L("Plan with SIP & SWP", "SIP और SWP के साथ प्लान")}</span></div>')


# ------------------------------------------------------------------ InvestSim models (reused)
@st.cache_resource(show_spinner=False)
def lab():
    """Load the functions of investsim_app.py (optimiser helpers, ARDL, algo back-test, Bank Lab) without running its pages."""
    p = Path(__file__).with_name("investsim_app.py")
    if not p.exists():
        return None
    tree = ast.parse(p.read_text(encoding="utf-8"))
    keep = [n for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom, ast.FunctionDef, ast.ClassDef, ast.Assign, ast.AnnAssign))]
    ns = {"__name__": "investsim_lib", "__file__": str(p)}
    exec(compile(ast.Module(body=keep, type_ignores=[]), str(p), "exec"), ns)

    def show(fig, h=None):                                    # Bank Lab charts: same black text and clean frame as the rest of the app
        fig.update_layout(font=dict(family=FONT, color=TXT), title_font=dict(color=TXT, size=16), legend_font_color=TXT, paper_bgcolor="#FFFFFF", plot_bgcolor="#FFFFFF",
                          hoverlabel=dict(bgcolor="#FFFFFF", font_color=TXT))
        fig.update_xaxes(tickfont_color=TXT, title_font_color=TXT, gridcolor="#E9EFEA", automargin=True)
        fig.update_yaxes(tickfont_color=TXT, title_font_color=TXT, gridcolor="#E9EFEA", automargin=True)
        if (fig.layout.legend.y or 0) < 0:                    # legend under the plot: leave room for the axis title
            fig.update_layout(legend_y=-0.24, margin_b=150)
        mg = fig.layout.margin
        fig.update_layout(margin=dict(l=max(mg.l or 0, 20), r=max(mg.r or 0, 26), b=max(mg.b or 0, 22)))
        if h:
            fig.update_layout(height=h)
        st.plotly_chart(fig, width="stretch", theme=None, config={"displayModeBar": False})
    ns["show"] = show
    ns["TEXT"] = ns["MUTED"] = TXT
    ns["pio"].templates["investsim"].layout.colorway = [DEEP, PINK, GOLDC, "#3B7DD8", "#8E6BBF", "#5DBB82", "#C2542D", "#5B6575"]   # clearly different lines
    return ns


# ------------------------------------------------------------------ market models (cached, same for every user)
@st.cache_data(ttl=3600, show_spinner=False)
def market_models(_v=3):
    ns = lab()
    out = {"live": False, "note": "", "ardl": {}, "algo": {}, "hist": {}}
    px = pd.DataFrame()
    if ns is not None:
        try:
            px = ns["closes"](tuple(A_TICK.values()), "5y")
            px = px.rename(columns={v: k for k, v in A_TICK.items()})
            px = px[[a for a in ASSETS if a in px]].ffill().dropna()
        except Exception:
            px = pd.DataFrame()
    live = (not px.empty) and len(px.columns) == 4 and len(px) >= 400
    if live:
        lr = np.log(px).diff().dropna()
        ppy = 252
        hist_mu = np.exp(lr.mean().values * ppy) - 1
        cov = lr.cov().values * ppy
        out["hist"] = {a: dict(ret=float(hist_mu[i]), vol=float(np.sqrt(cov[i, i])), last=float(px[a].iloc[-1])) for i, a in enumerate(ASSETS)}
        out["rets"] = lr
        out["px"] = px
        out["live"] = True
        out["years"] = round(len(px) / 252, 1)
    else:
        vols = np.array([ASSUMED_VOL[a] for a in ASSETS])
        cov = ASSUMED_CORR * np.outer(vols, vols)
        hist_mu = np.array([PRIOR[a] for a in ASSETS])
        out["hist"] = {a: dict(ret=float(hist_mu[i]), vol=float(vols[i]), last=np.nan) for i, a in enumerate(ASSETS)}
        out["note"] = "Live Yahoo data was not reachable, so Moneytree used long-run India assumptions instead."
        out["years"] = 0
    out["cov"] = cov
    out["mu_hist"] = np.clip(hist_mu, -0.05, 0.30)
    out["mu_base"] = np.array([0.5 * out["mu_hist"][i] + 0.5 * PRIOR[a] for i, a in enumerate(ASSETS)])
    tilt_ardl, tilt_algo = np.zeros(4), np.zeros(4)
    if live and ns is not None:
        # ---- ARDL: is each asset linked to USD/INR, crude and US yields? if it sits away from that link, expect a pull back.
        try:
            rg = ns["closes"](tuple(REGS.values()), "5y").rename(columns={v: k for k, v in REGS.items()})
        except Exception:
            rg = pd.DataFrame()
        for i, a in enumerate(ASSETS):
            try:
                if rg.empty or len(rg.columns) < 3:
                    raise ValueError("no regressors")
                w = pd.concat([px[a].rename("Asset"), rg], axis=1).ffill().dropna().resample("W-FRI").last().dropna()
                lv = np.log(w.where(w > 0))
                lv["US 10Y yield"] = w["US 10Y yield"]
                lv = lv.dropna()
                if len(lv) < 80:
                    raise ValueError("short")
                r = ns["ardl_fit"](lv["Asset"], lv.drop(columns="Asset"), 2)
                lr_ = r.get("longrun", {}) or {}
                theta = {c: next((v for k, v in lr_.items() if str(k).startswith(c)), 0.0) for c in lv.columns if c != "Asset"}
                eq = sum(theta[c] * lv[c] for c in theta)
                const = float((lv["Asset"] - eq).mean())
                gap = float(lv["Asset"].iloc[-1] - eq.iloc[-1] - const)
                ecm = r.get("ecm", np.nan)
                tilt = 0.0
                if r.get("conclusion") == "Long-run relationship" and np.isfinite(ecm) and -1 < ecm < 0:
                    tilt = float(np.clip(-gap * (1 - (1 + ecm) ** 52), -0.04, 0.04))
                tilt_ardl[i] = tilt
                out["ardl"][a] = dict(order=r["order"], n=r["n"], r2=r["r2"], F=r.get("F"), p_up=r.get("p_up"), ecm=ecm,
                                      conclusion=r.get("conclusion"), gap=(gap if r.get("conclusion") == "Long-run relationship" else np.nan),
                                      tilt=tilt, longrun=lr_, freq="Weekly")
            except Exception as e:
                out["ardl"][a] = dict(conclusion=f"Not estimated ({type(e).__name__})", tilt=0.0, gap=np.nan, order="-", n=0, r2=np.nan,
                                      F=np.nan, p_up=np.nan, ecm=np.nan, longrun={}, freq="Weekly")
        # ---- Algo: SMA 50/200 trend rule, back-tested on each asset
        for i, a in enumerate(ASSETS):
            try:
                df = ns["history"](A_TICK[a], "5y")
                if df.empty or len(df) < 260:
                    raise ValueError("short")
                start = df.index[min(210, len(df) - 2)]
                pos, lines = ns["signals"](df, "SMA crossover", {"fast": 50, "slow": 200}, start)
                eq, bh, T, met, held = ns["backtest"](df, pos, start, df.index[-1], 100.0, 0.0012)
                up = bool(pos.iloc[-1] == 1)
                bh_dd, st_dd = ((bh / bh.cummax()) - 1).min() * 100, met["Max drawdown %"]
                bh_r = bh.pct_change().dropna()
                bh_sh = (bh_r.mean() * 252 - RF) / (bh_r.std() * np.sqrt(252)) if bh_r.std() > 0 else np.nan
                tilt = 0.0
                if (not up) and st_dd > bh_dd + 5:
                    tilt = -0.02                                  # trend rule has protected well here and says "down" now
                elif up and np.isfinite(met["Sharpe"]) and np.isfinite(bh_sh) and met["Sharpe"] >= bh_sh:
                    tilt = 0.01
                tilt_algo[i] = tilt
                out["algo"][a] = dict(up=up, tilt=tilt, strat_ret=met["Total return %"], hold_ret=met["Buy & hold %"], sharpe=met["Sharpe"],
                                      hold_sharpe=float(bh_sh), dd=st_dd, hold_dd=float(bh_dd), trades=met["Trades"],
                                      time_in=met["Time in market %"], eq=eq, bh=bh, fast=lines.get("SMA 50"), slow=lines.get("SMA 200"))
            except Exception as e:
                out["algo"][a] = dict(up=None, tilt=0.0, note=f"Not run ({type(e).__name__})")
    out["tilt_ardl"], out["tilt_algo"] = tilt_ardl, tilt_algo
    out["mu"] = out["mu_base"] + tilt_ardl + tilt_algo
    return out


# ------------------------------------------------------------------ portfolio optimiser (mean-variance, SLSQP)
def mv_solve(mu, cov, kind, bounds, eqcap, target=None, vol_cap=None):
    from scipy.optimize import minimize
    n = len(mu)
    vol = lambda w: float(np.sqrt(max(w @ cov @ w, 1e-12)))
    cons = [{"type": "eq", "fun": lambda w: w.sum() - 1},
            {"type": "ineq", "fun": lambda w: eqcap - (w[0] + w[3])}]
    if kind == "minvol_target":
        cons.append({"type": "ineq", "fun": lambda w: w @ mu - target})
        fun = vol
    elif kind == "maxret_vol":
        cons.append({"type": "ineq", "fun": lambda w: vol_cap - vol(w)})
        fun = lambda w: -(w @ mu)
    elif kind == "maxret":
        fun = lambda w: -(w @ mu)
    elif kind == "maxsharpe":
        fun = lambda w: -((w @ mu - RF) / vol(w))
    else:
        fun = vol
    x0 = np.array([(lo + hi) / 2 for lo, hi in bounds], dtype=float)
    x0 = x0 / x0.sum()
    best = None
    for start in (x0, np.full(n, 1 / n), np.array([.2, .6, .1, .1])):
        r = minimize(fun, start, method="SLSQP", bounds=bounds, constraints=cons, options={"maxiter": 400, "ftol": 1e-10})
        w = np.clip(r.x, 0, 1)
        w = w / w.sum()
        ok = abs(w.sum() - 1) < 1e-6 and (w[0] + w[3]) <= eqcap + 1e-4 and all(lo - 1e-4 <= wi <= hi + 1e-4 for wi, (lo, hi) in zip(w, bounds))
        if kind == "minvol_target":
            ok = ok and (w @ mu) >= target - 1e-4
        if kind == "maxret_vol":
            ok = ok and vol(w) <= vol_cap + 1e-4
        if ok and (best is None or fun(w) < fun(best)):
            best = w
    return best


# ------------------------------------------------------------------ goals
GOALS = {  # key: (English, Hindi, icon, inflation)
    "emergency": ("Emergency fund", "आपातकालीन निधि", "🛟", .06), "retire": ("Retirement", "रिटायरमेंट", "🌴", .06),
    "edu": ("Child's education", "बच्चे की शिक्षा", "🎓", .08), "kidwed": ("Child's marriage", "बच्चे की शादी", "💍", .07),
    "home": ("Buy a home (down payment)", "घर खरीदना (डाउन पेमेंट)", "🏠", .06), "car": ("Buy a car", "कार खरीदना", "🚗", .05),
    "trip": ("Family vacation", "पारिवारिक यात्रा", "✈️", .06), "wedding": ("My wedding", "मेरी शादी", "💒", .07),
    "biz": ("Start a business", "अपना व्यवसाय शुरू करना", "🏪", .06), "health": ("Parents' healthcare", "माता-पिता का स्वास्थ्य", "🩺", .09),
    "debt": ("Close a loan early", "लोन जल्दी चुकाना", "🧾", .0), "wealth": ("Build long-term wealth", "लंबी अवधि की संपत्ति", "🌳", .06),
    "gold": ("Gold for family occasions", "परिवार के लिए सोना", "🪙", .06)}


def gname(k):
    return f"{GOALS[k][2]} {L(GOALS[k][0], GOALS[k][1])}"


def default_goal(k, a):
    exp, age = a.get("expenses", 30000), a.get("age", 30)
    ry = max(1, int(a.get("retire_age", 60)) - int(age))
    return {"emergency": (max(0, 6 * exp - a.get("emergency", 0)), 1), "retire": (max(100000, round(exp * 12 * 25 / 1e5) * 1e5), ry),
            "edu": (2500000, 15), "kidwed": (1500000, 20), "home": (2000000, 7), "car": (500000, 4), "trip": (200000, 2),
            "wedding": (1000000, 3), "biz": (1000000, 5), "health": (1000000, 5), "debt": (500000, 3), "wealth": (10000000, 15),
            "gold": (300000, 5)}[k]


# ------------------------------------------------------------------ risk & reward (decided by the app)
def risk_profile(a, fvs):
    income = max(1.0, a["income"] + a.get("spouse_income", 0))
    surplus = max(0.0, income - a["expenses"])
    srate = surplus / income
    em_m = a.get("emergency", 0) / max(1, a["expenses"])
    tot = sum(f["fv"] for f in fvs) or 1
    hz = sum(f["fv"] * f["years"] for f in fvs) / tot
    stab = {"Salaried (government)": 10, "Salaried (private)": 8, "Business / self-employed": 5, "Freelancer / gig": 3, "Retired": 4, "Student": 2}.get(a["work"], 6)
    stab += {"Steady": 0, "Some ups and downs": -1, "Very irregular": -3}.get(a.get("income_var", "Steady"), 0)
    stab += {"Likely to grow": 2, "Stay about the same": 0, "May fall": -3}.get(a.get("income_growth", "Stay about the same"), 0)
    stab = float(np.clip(stab, 0, 10))
    cover = {"Health + term life": 0, "Only health": -1, "Only term life": -1, "None yet": -3}.get(a.get("cover", "None yet"), 0)
    dep = max(0.0, 10 - 2 * a.get("dependents", 0))
    emi_pen = -5 if a.get("emi", 0) > 0.4 * income else 0
    parts = [
        ("Age (time to recover from falls)", float(np.clip((65 - a["age"]) / 40, 0, 1) * 30), 30, f"Age {a['age']}: more years left means more time to recover from a market fall."),
        ("Goal horizon", float(np.clip(hz / 15, 0, 1) * 20), 20, f"Money-weighted goal horizon is {hz:.1f} years. Longer horizons can ride out dips."),
        ("Savings rate", float(np.clip(srate / 0.4, 0, 1) * 15), 15, f"You keep {srate:.0%} of income. A bigger surplus means a loss hurts less."),
        ("Emergency cushion", float(np.clip(em_m / 6, 0, 1) * 15), 15, f"{em_m:.1f} months of expenses saved. Six months is the usual target."),
        ("Income stability", stab, 10, f"Work type: {a['work']}. Steady pay lets you take more market risk."),
        ("Dependents", dep, 10, f"{a.get('dependents', 0)} {'person depends' if a.get('dependents', 0) == 1 else 'people depend'} on you. More dependents lower the room for risk."),
        ("Insurance & loans", float(max(0, 10 + cover + emi_pen)), 10, f"Cover: {a.get('cover', 'None yet')}. Loan EMI is {a.get('emi', 0) / income:.0%} of income."),
    ]
    score = float(np.clip(sum(p[1] for p in parts), 0, 100))
    label = "Low" if score < 35 else "Medium" if score < 55 else "High" if score < 75 else "Very high"
    return dict(score=score, label=label, parts=parts, vol_cap=0.06 + score / 100 * 0.16, eq_cap=float(np.clip(0.20 + 0.70 * score / 100, 0.20, 0.85)),
                debt_min=float(np.clip(0.40 - 0.50 * score / 100, 0.05, 0.40)), maxw=0.60 if score >= 60 else 0.50, srate=srate, surplus=surplus,
                em_months=em_m, horizon=hz)


def feasible(r, fvs, sip, c0):
    mr = (1 + r) ** (1 / 12) - 1
    ev = {}
    for f in fvs:
        ev[f["months"]] = ev.get(f["months"], 0) + f["fv"]
    bal = c0
    for m in range(1, max(ev) + 1 if ev else 1):
        bal = bal * (1 + mr) + sip - ev.get(m, 0)
        if bal < -1:
            return False
    return True


def required_return(fvs, sip, c0):
    fvs = [f for f in fvs if f["fv"] > 0]
    if not fvs:
        return 0.0
    if feasible(0.0, fvs, sip, c0):
        return 0.0
    if not feasible(0.30, fvs, sip, c0):
        return None
    lo, hi = 0.0, 0.30
    for _ in range(30):
        mid = (lo + hi) / 2
        lo, hi = (lo, mid) if feasible(mid, fvs, sip, c0) else (mid, hi)
    return hi


# ------------------------------------------------------------------ Monte Carlo
def mc_acc(mu, vol, months, sip, start, n=1200, seed=7):
    rng = np.random.default_rng(seed)
    m, s = (1 + mu) ** (1 / 12) - 1, vol / math.sqrt(12)
    R = rng.normal(m, s, (n, months))
    bal = np.full(n, float(start))
    path = np.empty((n, months + 1))
    path[:, 0] = bal
    for t in range(months):
        bal = bal * (1 + R[:, t]) + sip
        path[:, t + 1] = bal
    return path


def ab_paths(mu, vol, months, c0, n=2000, seed=21):
    """Final value of a goal pot = A (what today's money grows to) + SIP x B (what 1 rupee a month grows to), path by path."""
    rng = np.random.default_rng(seed)
    m, sg = (1 + mu) ** (1 / 12) - 1, vol / math.sqrt(12)
    R = rng.normal(m, sg, (n, months))
    A, B = np.full(n, float(c0)), np.zeros(n)
    for t in range(months):
        A = A * (1 + R[:, t])
        B = B * (1 + R[:, t]) + 1.0
    return A, B


def swp_safe(start_bal, mu, vol, years, n_each=1, seed=11, target=0.85):
    rng = np.random.default_rng(seed)
    n, months = len(start_bal), int(years * 12)
    m, s = (1 + mu) ** (1 / 12) - 1, vol / math.sqrt(12)
    R = rng.normal(m, s, (n, months))
    med = float(np.median(start_bal))

    def ok(rate):
        w0 = rate * med / 12
        bal = start_bal.copy()
        for t in range(months):
            bal = bal * (1 + R[:, t]) - w0 * (1 + INFL) ** (t // 12)
            bal = np.where(bal < 0, -1, bal)
        return float((bal >= 0).mean())

    lo, hi = 0.0, 0.15
    if ok(hi) >= target:
        return hi * med / 12, ok(hi)
    for _ in range(14):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if ok(mid) >= target else (lo, mid)
    return lo * med / 12, ok(lo)


# ------------------------------------------------------------------ the plan (all three models together)
@st.cache_data(ttl=3600, show_spinner=False)
def build_plan(a_json, _v=3):
    a = json.loads(a_json)
    M = market_models()
    mu, cov = M["mu"].copy(), M["cov"]
    fvs = []
    for g in a["goals"]:
        k = g["key"]
        fv = g["amount"] * (1 + GOALS[k][3]) ** g["years"]
        fvs.append(dict(key=k, amount=g["amount"], years=g["years"], months=int(g["years"] * 12), fv=fv))
    income = max(1.0, a["income"] + a.get("spouse_income", 0))
    surplus = max(0.0, income - a["expenses"])
    sip_budget = 0.8 * surplus
    c0 = float(a.get("invested", 0))
    rp = risk_profile(a, fvs)
    r_req = required_return(fvs, sip_budget, c0)
    bounds = [(0, rp["maxw"]), (rp["debt_min"], 0.90), (0, 0.20), (0, rp["maxw"])]
    if sum(b[1] for b in bounds) < 1 or sum(b[0] for b in bounds) > 1:
        bounds = [(0, 0.7), (0.05, 0.9), (0, 0.2), (0, 0.7)]
    eqcap = rp["eq_cap"]
    w_min = mv_solve(mu, cov, "minvol", bounds, eqcap)
    w_max = mv_solve(mu, cov, "maxret_vol", bounds, eqcap, vol_cap=rp["vol_cap"])
    w_sh = mv_solve(mu, cov, "maxsharpe", bounds, eqcap)
    if w_min is None:
        w_min = np.array([.25, .55, .1, .1])
    if w_max is None:
        w_max = w_min
    r_min, r_max = float(w_min @ mu), float(w_max @ mu)
    if r_req is None:
        target, status = r_max, "stretch"
    else:
        target = float(np.clip(max(r_req, RF + 0.005), r_min, r_max))
        status = "reachable" if r_req <= r_max + 1e-9 else "stretch"
    w_core = mv_solve(mu, cov, "minvol_target", bounds, eqcap, target=target) if status == "reachable" and target > r_min + 1e-6 else (w_min if status == "reachable" and target <= r_min + 1e-6 else w_max)
    if w_core is None:
        w_core = w_max
    # frontier under the same limits
    fr = []
    r_top = None
    wt = mv_solve(mu, cov, "maxret", bounds, eqcap)
    if wt is not None:
        r_top = float(wt @ mu)
        for t in np.linspace(r_min, r_top, 22):
            w = mv_solve(mu, cov, "minvol_target", bounds, eqcap, target=t)
            if w is not None:
                fr.append((float(np.sqrt(w @ cov @ w)), float(w @ mu)))
    stat = lambda w: dict(ret=float(w @ mu), vol=float(np.sqrt(w @ cov @ w)), sharpe=float((w @ mu - RF) / np.sqrt(w @ cov @ w)))
    # ---- goal buckets
    safe = np.array([0, 1.0, 0, 0])
    mixes = {"Safe": safe, "Balanced": 0.5 * safe + 0.5 * w_core, "Growth": w_core}
    gouts = []
    for f in fvs:
        b = "Safe" if f["years"] <= 3 else "Balanced" if f["years"] <= 7 else "Growth"
        mix = mixes[b]
        f.update(bucket=b, mix=mix.tolist(), r_b=float(mix @ mu), s_b=float(np.sqrt(mix @ cov @ mix)))
    pv = [f["fv"] / (1 + f["r_b"]) ** f["years"] for f in fvs]
    tot_pv = sum(pv) or 1.0
    need_sum = 0.0
    ab = []
    for f, p in zip(fvs, pv):
        f["share"] = p / tot_pv
        f["c0"] = c0 * f["share"]
        A, B = ab_paths(f["r_b"], f["s_b"], f["months"], f["c0"])
        ab.append((A, B))
        f["need"] = float(max(0.0, np.quantile((f["fv"] - A) / B, 0.80))) if f["fv"] > 0 else 0.0     # SIP that works in 80% of markets
        need_sum += f["need"]
    rem = sip_budget                                          # the emergency fund is paid first, the rest share what is left
    for f in fvs:
        if f["key"] == "emergency":
            f["planned"] = min(f["need"], rem)
            rem -= f["planned"]
    others = [f for f in fvs if f["key"] != "emergency"]
    need_o = sum(f["need"] for f in others)
    scale = min(1.0, rem / need_o) if need_o > 0 else 1.0
    for f in others:
        f["planned"] = f["need"] * scale
    for f, (A, B) in zip(fvs, ab):
        f["prob"] = 1.0 if f["fv"] <= 0 else float((A + f["planned"] * B >= f["fv"]).mean())
        f["status"] = "ok" if f["prob"] >= .8 else "mid" if f["prob"] >= .5 else "bad"
    w_all = sum(f["share"] * np.array(f["mix"]) for f in fvs) if fvs else w_core
    w_all = w_all / w_all.sum()
    sip_split = sum(f["planned"] * np.array(f["mix"]) for f in fvs) if fvs else np.zeros(4)
    sip_used = float(sum(f["planned"] for f in fvs))
    # ---- drawdown / VaR of the blended portfolio
    risk = stat(w_all)
    var95 = float(-(risk["ret"] - 1.645 * risk["vol"]))
    dd = None
    if M["live"]:
        pr = (M["rets"].values @ w_all)
        curve = np.exp(np.cumsum(pr))
        dd = float((curve / np.maximum.accumulate(curve) - 1).min())
    # ---- SWP (retirement income)
    swp = None
    rf_ = next((f for f in fvs if f["key"] == "retire"), None)
    if rf_ is not None:
        t_ret = rf_["years"]
        path = mc_acc(rf_["r_b"], rf_["s_b"], rf_["months"], rf_["planned"], rf_["c0"], n=1200)
        corpus = path[:, -1]
        wd_years = max(15, 85 - (a["age"] + t_ret))
        mix_wd = 0.6 * safe + 0.4 * w_core
        r_wd, s_wd = float(mix_wd @ mu), float(np.sqrt(mix_wd @ cov @ mix_wd))
        w0, p_ok = swp_safe(corpus, r_wd, s_wd, wd_years)
        need_today = 0.8 * a["expenses"]
        swp = dict(years_to_ret=t_ret, wd_years=wd_years, corpus_p10=float(np.percentile(corpus, 10)), corpus_p50=float(np.percentile(corpus, 50)),
                   corpus_p90=float(np.percentile(corpus, 90)), monthly_future=float(w0), monthly_today=float(w0 / (1 + INFL) ** t_ret), p_ok=float(p_ok),
                   need_today=float(need_today), mix=mix_wd.tolist(), r=r_wd, s=s_wd, planned=rf_["planned"], c0=rf_["c0"], r_b=rf_["r_b"], s_b=rf_["s_b"],
                   retire_age=int(a["age"] + t_ret))
    return dict(rp=rp, r_req=r_req, target=target, status=status, w_core=w_core.tolist(), w_all=w_all.tolist(), w_min=w_min.tolist(), w_sh=(w_sh.tolist() if w_sh is not None else None),
                stat_core=stat(w_core), stat_all=risk, stat_min=stat(w_min), stat_sh=(stat(w_sh) if w_sh is not None else None), frontier=fr, goals=fvs, var95=var95, dd=dd,
                sip_budget=sip_budget, sip_used=sip_used, sip_split=sip_split.tolist(), surplus=surplus, income=income, c0=c0, swp=swp, r_max=r_max, r_min=r_min,
                mu=mu.tolist(), eqcap=eqcap, bounds=bounds)


# ------------------------------------------------------------------ chat questions
WORK = [("Salaried (private)", "नौकरी (प्राइवेट)"), ("Salaried (government)", "नौकरी (सरकारी)"), ("Business / self-employed", "व्यवसाय / स्वरोज़गार"),
        ("Freelancer / gig", "फ्रीलांसर / गिग"), ("Retired", "सेवानिवृत्त"), ("Student", "छात्र")]
MARITAL = [("Single", "अविवाहित"), ("Married", "विवाहित"), ("Married with children", "विवाहित, बच्चों के साथ"), ("Divorced / widowed", "तलाकशुदा / विधवा-विधुर")]
COVER = [("Health + term life", "हेल्थ + टर्म लाइफ"), ("Only health", "सिर्फ़ हेल्थ"), ("Only term life", "सिर्फ़ टर्म लाइफ"), ("None yet", "अभी कुछ नहीं")]
VAR = [("Steady", "स्थिर"), ("Some ups and downs", "कुछ उतार-चढ़ाव"), ("Very irregular", "बहुत अनियमित")]
GROW = [("Likely to grow", "बढ़ने की संभावना"), ("Stay about the same", "लगभग समान"), ("May fall", "घट सकती है")]


def questions(a):
    nm = a.get("name", "friend")
    Q = [dict(id="name", kind="text", en="Namaste! 🙏 I'm Maya, your Moneytree guide. What should I call you?",
              hi="नमस्ते! 🙏 मैं माया हूँ, आपकी Moneytree गाइड। मैं आपको क्या कहकर बुलाऊँ?")]
    Q.append(dict(id="age", kind="num", lo=18, mx=80, d=30, step=1, en=f"Nice to meet you, {nm}! How old are you?", hi=f"आपसे मिलकर अच्छा लगा, {nm}! आपकी उम्र क्या है?"))
    Q.append(dict(id="marital", kind="choice", opts=MARITAL, en="Thanks. What is your marital status?", hi="धन्यवाद। आपकी वैवाहिक स्थिति क्या है?"))
    Q.append(dict(id="dependents", kind="num", lo=0, mx=10, d=1 if "children" in a.get("marital", "") else 0, step=1,
                  en="How many people depend on your income? (children, parents, others)", hi="आपकी आमदनी पर कितने लोग निर्भर हैं? (बच्चे, माता-पिता, अन्य)"))
    Q.append(dict(id="work", kind="choice", opts=WORK, en="What kind of work do you do?", hi="आप किस तरह का काम करते हैं?"))
    if a.get("work") in ("Business / self-employed", "Freelancer / gig"):
        Q.append(dict(id="income_var", kind="choice", opts=VAR, en="Quick check: how steady is your income month to month?", hi="एक सवाल: आपकी आमदनी महीने-दर-महीने कितनी स्थिर है?"))
    Q.append(dict(id="income", kind="rupee", d=60000, en="What is your monthly take-home income (₹)?", hi="आपकी मासिक हाथ में आने वाली आमदनी (₹) कितनी है?"))
    if "Married" in a.get("marital", ""):
        Q.append(dict(id="spouse_income", kind="rupee", d=0, en="Does your spouse earn? Enter their monthly take-home (₹), or 0.", hi="क्या जीवनसाथी कमाते हैं? उनकी मासिक आमदनी (₹) लिखें, या 0।"))
    Q.append(dict(id="expenses", kind="rupee", d=35000, en=f"Got it. What do you spend in a month, including rent and EMIs (₹)?", hi="समझ गई। किराया और EMI मिलाकर आप महीने में कितना खर्च करते हैं (₹)?"))
    Q.append(dict(id="emi", kind="rupee", d=0, en="Of that, how much is loan EMI (₹)? Enter 0 if none.", hi="इसमें से लोन EMI कितनी है (₹)? नहीं है तो 0 लिखें।"))
    if "expenses" in a and "income" in a:
        inc = a["income"] + a.get("spouse_income", 0)
        if inc > 0 and (inc - a["expenses"]) / inc < 0.15:
            Q.append(dict(id="income_growth", kind="choice", opts=GROW, en="Your savings are thin right now. Do you expect your income to change in the next 2 years?",
                          hi="अभी बचत कम है। क्या अगले 2 सालों में आपकी आमदनी बदलने की उम्मीद है?"))
    Q.append(dict(id="emergency", kind="rupee", d=100000, en="How much do you have set aside for emergencies (savings account, FD, liquid funds) (₹)?",
                  hi="आपातकाल के लिए कितना पैसा अलग रखा है (बचत खाता, FD, लिक्विड फंड) (₹)?"))
    Q.append(dict(id="invested", kind="rupee", d=200000, en="And how much is already invested (shares, mutual funds, gold, PPF/EPF) (₹)?",
                  hi="और कितना पहले से निवेश है (शेयर, म्यूचुअल फंड, सोना, PPF/EPF) (₹)?"))
    Q.append(dict(id="cover", kind="choice", opts=COVER, en="Which insurance do you have?", hi="आपके पास कौन सा बीमा है?"))
    if a.get("age", 0) >= 45 or a.get("work") == "Retired":
        Q.append(dict(id="retire_age", kind="num", lo=max(45, a.get("age", 45)) if a.get("work") != "Retired" else a.get("age", 60), mx=80,
                      d=max(60, a.get("age", 60)), step=1, en="At what age do you plan to stop working (or did you)?", hi="आप किस उम्र में काम बंद करना चाहते हैं (या कर चुके हैं)?"))
    Q.append(dict(id="goals", kind="goals", en="Last one, and the most important. Pick 5 to 8 goals. I'll set a target and a time for each.",
                  hi="आख़िरी और सबसे ज़रूरी सवाल। 5 से 8 लक्ष्य चुनें। मैं हर एक के लिए रकम और समय तय करूँगी।"))
    return Q


def show_ans(q, v):
    if q["kind"] == "rupee":
        return inr(v)
    if q["kind"] == "choice":
        return next((hi if ss.get("lang") == "हिन्दी" else en for en, hi in q["opts"] if en == v), v)
    if q["kind"] == "goals":
        return " · ".join(f"{GOALS[g['key']][2]} {L(GOALS[g['key']][0], GOALS[g['key']][1])} ({inr(g['amount'])}, {g['years']}y)" for g in v)
    return str(v)


def bot(text):
    with st.chat_message("assistant", avatar="🪷"):
        st.markdown(text)


def me(text):
    with st.chat_message("user", avatar="🙂"):
        st.markdown(text)


SAMPLE = dict(name="Aditi", age=29, marital="Married", dependents=1, work="Salaried (private)", income=95000, spouse_income=45000, expenses=60000,
              emi=12000, emergency=200000, invested=600000, cover="Only health",
              goals=[dict(key="emergency", amount=160000, years=1), dict(key="retire", amount=12000000, years=31), dict(key="home", amount=2000000, years=7),
                     dict(key="edu", amount=1500000, years=15), dict(key="trip", amount=150000, years=2), dict(key="wealth", amount=3000000, years=15)])


def load_sample():
    ss.answers = dict(SAMPLE)
    ss.order = list(SAMPLE)
    ss.done = False


def page_you():
    a = ss.answers
    st.markdown(f"### 💬 {L('Let’s get to know you', 'आइए आपको जानें')}")
    st.caption(L("One question at a time. You never have to guess your risk. We work it out for you.",
                 "एक बार में एक सवाल। आपको अपना रिस्क अंदाज़े से नहीं बताना है। हम इसे खुद निकालेंगे।"))
    if not a:
        st.button(L("⚡ Try a sample profile", "⚡ नमूना प्रोफ़ाइल आज़माएँ"), key="sample", on_click=load_sample)
    Q = questions(a)
    for q in Q:
        if q["id"] in a:
            bot(q[("hi" if ss.get("lang") == "हिन्दी" else "en")] if q["id"] != "goals" or True else "")
            me(show_ans(q, a[q["id"]]))
    nxt = next((q for q in Q if q["id"] not in a), None)
    if nxt is not None:
        bot(nxt["hi" if ss.get("lang") == "हिन्दी" else "en"])
        if nxt["kind"] == "goals":
            goals_input(nxt, a)
        else:
            with st.form(f"f_{nxt['id']}", clear_on_submit=True):
                k = nxt["kind"]
                if k == "text":
                    v = st.text_input(L("Your name", "आपका नाम"), max_chars=30)
                elif k == "num":
                    v = st.number_input(L("Your answer", "आपका उत्तर"), min_value=int(nxt["lo"]), max_value=int(nxt["mx"]), value=int(nxt["d"]), step=int(nxt["step"]))
                elif k == "rupee":
                    v = st.number_input("₹", min_value=0, max_value=100_000_000, value=int(nxt["d"]), step=1000)
                else:
                    labels = {en: (hi if ss.get("lang") == "हिन्दी" else en) for en, hi in nxt["opts"]}
                    v = st.radio(L("Choose one", "एक चुनें"), list(labels), format_func=lambda x: labels[x], horizontal=True)
                if st.form_submit_button(L("Send ➤", "भेजें ➤"), type="primary"):
                    if nxt["kind"] == "text" and not str(v).strip():
                        st.warning(L("Please type a name.", "कृपया नाम लिखें।"))
                    else:
                        a[nxt["id"]] = v.strip() if isinstance(v, str) else (int(v) if k in ("num", "rupee") else v)
                        ss.order.append(nxt["id"])
                        st.rerun()
        if ss.order and st.button(L("↩ Change my last answer", "↩ पिछला उत्तर बदलें"), key="back"):
            last = ss.order.pop()
            a.pop(last, None)
            ss.done = False
            st.rerun()
    else:
        sip = max(0, a["income"] + a.get("spouse_income", 0) - a["expenses"])
        bot(f"**{L('Here is what I understood', 'मैंने यह समझा')}**\n\n"
            f"- {L('Age', 'उम्र')} **{a['age']}**, {a['marital'].lower()}, {a['dependents']} {L('dependents', 'आश्रित')}\n"
            f"- {L('Household income', 'घर की आमदनी')} **{inr(a['income'] + a.get('spouse_income', 0))}**/{L('month', 'माह')}, {L('spend', 'खर्च')} **{inr(a['expenses'])}** → {L('left over', 'बचत')} **{inr(sip)}**\n"
            f"- {L('Emergency savings', 'आपातकालीन बचत')} **{inr(a['emergency'])}**, {L('invested', 'निवेशित')} **{inr(a['invested'])}**\n"
            f"- {len(a['goals'])} {L('goals chosen', 'लक्ष्य चुने')}\n\n{L('Shall I run the models now?', 'क्या मैं अब मॉडल चलाऊँ?')}")
        c1, c2, _ = st.columns([2, 2, 3])
        c1.button(L("Looks right. Build my plan ➜", "सही है। मेरा प्लान बनाएँ ➜"), type="primary", key="build", on_click=lambda: (ss.update(done=True), go_page("risk")))
        if c2.button(L("↩ Change my last answer", "↩ पिछला उत्तर बदलें"), key="back2"):
            last = ss.order.pop()
            a.pop(last, None)
            ss.done = False
            st.rerun()
    if a and st.button(L("Start over", "फिर से शुरू करें"), key="reset"):
        ss.answers, ss.order, ss.done = {}, [], False
        for k in ("goal_sel", "goal_vals"):
            ss.pop(k, None)
        st.rerun()


def goals_input(q, a):
    kids = a.get("dependents", 0) > 0 or "children" in a.get("marital", "")
    ss.setdefault("goal_sel", ss.pop("goal_keep", None) or ["emergency", "retire", "home", "trip", "wealth"] + (["edu"] if kids else []))
    keys = list(GOALS)
    sel = st.multiselect(L("Your goals (5 to 8)", "आपके लक्ष्य (5 से 8)"), keys, key="goal_sel", format_func=gname, max_selections=8)
    vals = ss.setdefault("goal_vals", {})
    rows = []
    for k in sel:
        amt, yrs = vals.get(k, default_goal(k, a))
        rows.append({"Goal": gname(k), "Target in today's ₹": float(amt), "Years": int(yrs)})
    if rows:
        df = pd.DataFrame(rows)
        ed = st.data_editor(df, hide_index=True, num_rows="fixed", width="stretch", disabled=["Goal"], key=f"ged_{'_'.join(sel)}",
                            column_config={"Target in today's ₹": st.column_config.NumberColumn(L("Target in today's ₹", "आज के ₹ में लक्ष्य"), min_value=0, step=10000, format="%d"),
                                           "Years": st.column_config.NumberColumn(L("Years", "वर्ष"), min_value=1, max_value=40, step=1, format="%d")})
        for k, (_, r) in zip(sel, ed.iterrows()):
            vals[k] = (float(r["Target in today's ₹"]), int(r["Years"]))
    st.caption(L("Targets are in today's money. Moneytree adds inflation for each goal (education 8%, healthcare 9%, others about 6%).",
                 "रकम आज के पैसों में है। Moneytree हर लक्ष्य पर महंगाई जोड़ता है (शिक्षा 8%, स्वास्थ्य 9%, बाकी लगभग 6%)।"))
    ok = 5 <= len(sel) <= 8
    if not ok:
        st.warning(L(f"You picked {len(sel)}. Please pick between 5 and 8 goals.", f"आपने {len(sel)} चुने हैं। कृपया 5 से 8 लक्ष्य चुनें।"))
    if st.button(L("Send ➤", "भेजें ➤"), type="primary", key="send_goals", disabled=not ok):
        a["goals"] = [dict(key=k, amount=vals[k][0], years=vals[k][1]) for k in sel]
        ss.order.append("goals")
        st.rerun()


# ------------------------------------------------------------------ gate
def need_profile():
    if ss.get("done"):
        return False
    st.info(L("Please finish the short chat first. The models need your answers.", "कृपया पहले छोटी चैट पूरी करें। मॉडल को आपके उत्तर चाहिए।"))
    st.button(L("Go to the chat", "चैट पर जाएँ"), on_click=go_page, args=("you",), type="primary", key="gate")
    return True


def get_plan():
    with st.spinner(L("Reading 5 years of Indian market data and running the three models…", "5 साल का भारतीय बाज़ार डेटा पढ़कर तीनों मॉडल चला रहे हैं…")):
        return build_plan(json.dumps(ss.answers, sort_keys=True, default=str)), market_models()


def nxt_btn(label, page, key):
    st.button(label, on_click=go_page, args=(page,), type="primary", key=key)


# ------------------------------------------------------------------ page: risk & reward
def page_risk():
    if need_profile():
        return
    P, M = get_plan()
    rp, a = P["rp"], ss.answers
    st.markdown(f"### 🎯 {L('Your risk and reward', 'आपका रिस्क और रिवॉर्ड')}")
    st.caption(L(f"{a['name']}, you did not have to guess your risk. Moneytree worked it out from your answers.",
                 f"{a['name']}, आपको अपना रिस्क अंदाज़े से नहीं बताना पड़ा। Moneytree ने आपके उत्तरों से इसे निकाला।"))
    c = st.columns(4)
    with c[0]:
        metric(L("Risk capacity", "रिस्क क्षमता"), f"{rp['score']:.0f}/100", rp["label"])
    with c[1]:
        metric(L("Risk limit", "रिस्क सीमा"), pct(rp["vol_cap"], 0), L("max yearly ups and downs", "सालाना अधिकतम उतार-चढ़ाव"))
    with c[2]:
        if P["r_req"] is None:
            metric(L("Reward target", "रिवॉर्ड लक्ष्य"), L("Stretch", "कठिन"), L("goals need more than savings can reach", "लक्ष्य बचत से ज़्यादा माँगते हैं"), pink=True)
        else:
            metric(L("Reward target", "रिवॉर्ड लक्ष्य"), pct(max(P["r_req"], 0), 1), L("lowest yearly return that funds your goals", "लक्ष्य पूरे करने लायक न्यूनतम सालाना रिटर्न"), pink=True)
    with c[3]:
        metric(L("Monthly SIP room", "मासिक SIP की गुंजाइश"), inr(P["sip_budget"]), L("80% of what you save each month", "आपकी मासिक बचत का 80%"))
    st.markdown("")
    left, right = st.columns([3, 2])
    with left:
        st.markdown(f"**{L('How your risk capacity was scored', 'आपकी रिस्क क्षमता कैसे आँकी गई')}**")
        for name, got, mx, note in rp["parts"]:
            st.markdown(f'<div style="display:flex;justify-content:space-between;font-size:.9rem"><span>{name}</span><span><b>{got:.0f}</b> / {mx}</span></div>'
                        f'<div class="mt-bar"><span style="width:{got / mx * 100:.0f}%"></span></div><div style="font-size:.78rem;color:{MUTED};margin:2px 0 10px">{note}</div>', unsafe_allow_html=True)
    with right:
        card(f"<b>{L('What the models took from this', 'मॉडल ने इससे क्या लिया')}</b><br>"
             f"• {L('Risk limit', 'रिस्क सीमा')}: <b>{pct(rp['vol_cap'], 0)}</b> {L('yearly volatility', 'सालाना अस्थिरता')}<br>"
             f"• {L('Shares + equity funds at most', 'शेयर + इक्विटी फंड अधिकतम')}: <b>{pct(rp['eq_cap'], 0)}</b><br>"
             f"• {L('Safe debt at least', 'सुरक्षित डेट कम से कम')}: <b>{pct(rp['debt_min'], 0)}</b><br>"
             f"• {L('Single asset at most', 'एक एसेट अधिकतम')}: <b>{pct(rp['maxw'], 0)}</b>", "green")
        why(L("Why? A young earner with steady pay, few dependents and a big cushion can ride out falls. The same person with a loan and no cover cannot. "
              "So the limit moves with your life, not with a guess.",
              "क्यों? कम उम्र, स्थिर आय, कम आश्रित और बड़ी जमा-पूँजी वाला व्यक्ति गिरावट झेल सकता है। लोन और बिना बीमा वाला नहीं। इसलिए सीमा आपके जीवन के साथ बदलती है।"))
    st.markdown(f"**{L('How the reward target was found', 'रिवॉर्ड लक्ष्य कैसे निकला')}**")
    if P["r_req"] is None:
        why(L("Even at a 30% yearly return, your savings and current investments cannot fund every goal on time. Moneytree will aim for the best return inside your risk limit and show which goals fall short.",
              "30% सालाना रिटर्न पर भी आपकी बचत से हर लक्ष्य समय पर पूरा नहीं होता। Moneytree आपकी रिस्क सीमा के भीतर सबसे अच्छा रिटर्न लक्ष्य रखेगा और बताएगा कौन से लक्ष्य पीछे हैं।"))
    else:
        why(L(f"Moneytree replays your savings month by month and asks: what is the smallest yearly return that pays every goal on its due date? The answer is {pct(max(P['r_req'], 0))}. "
              f"A lower target means less risk is needed, so the optimiser aims for exactly that, not more.",
              f"Moneytree आपकी बचत को महीने-दर-महीने चलाकर पूछता है: हर लक्ष्य को समय पर पूरा करने के लिए सबसे छोटा सालाना रिटर्न क्या है? उत्तर {pct(max(P['r_req'], 0))} है। कम लक्ष्य यानी कम रिस्क।"))
    gs = sorted(P["goals"], key=lambda g: g["years"], reverse=True)
    gs = [g for g in gs if g["fv"] > 0]
    fig = go.Figure()
    for lo, hi, col, nm in ((0, 3, PINK, L("Within 3 years", "3 साल के भीतर")), (3, 7, GOLDC, L("3 to 7 years", "3 से 7 साल")), (7, 99, GREEN, L("Over 7 years", "7 साल से ज़्यादा"))):
        sub = [g for g in gs if lo < g["years"] <= hi]
        if not sub:
            continue
        ys = [gname(g["key"]) for g in sub]
        lx, ly = [], []
        for g, y in zip(sub, ys):
            lx += [g["amount"], g["fv"], None]
            ly += [y, y, None]
        fig.add_trace(go.Scatter(x=lx, y=ly, mode="lines", line=dict(color=col, width=5), opacity=.45, showlegend=False, hoverinfo="skip"))
        fig.add_trace(go.Scatter(x=[g["amount"] for g in sub], y=ys, mode="markers", marker=dict(size=13, color="#fff", line=dict(color=col, width=3)), showlegend=False,
                                 customdata=[inr(g["amount"]) for g in sub], hovertemplate="%{y}<br>" + L("Today", "आज") + ": %{customdata}<extra></extra>"))
        fig.add_trace(go.Scatter(x=[g["fv"] for g in sub], y=ys, mode="markers+text", marker=dict(size=17, color=col), name=nm, cliponaxis=False,
                                 text=[f"  <b>{inr(g['fv'])}</b> {L('in', 'में')} {g['years']}y" for g in sub], textposition="middle right", textfont=dict(color=TXT, size=13),
                                 customdata=[[inr(g["fv"]), inr(g["amount"])] for g in sub],
                                 hovertemplate="%{y}<br>" + L("On its date", "तय तारीख़ पर") + ": %{customdata[0]}<br>" + L("Today", "आज") + ": %{customdata[1]}<extra></extra>"))
    if gs:
        fig.update_layout(title=L("What each goal costs: today and on its date", "हर लक्ष्य की लागत: आज और तय तारीख़ पर"))
        lo_, hi_ = min(max(1, min(g["amount"], g["fv"])) for g in gs) / 1.8, max(g["fv"] for g in gs) * 6
        tk = [10 ** e for e in range(3, 10) if lo_ <= 10 ** e <= hi_]
        fig.update_xaxes(type="log", range=[np.log10(lo_), np.log10(hi_)], tickvals=tk, ticktext=[inr(t).replace(".00", "") for t in tk])
        fig.update_yaxes(categoryorder="array", categoryarray=[gname(g["key"]) for g in gs], showgrid=False)
        chart(fig, "cost", 90 + 52 * len(gs))
        st.caption(L("Hollow dot = cost today. Solid dot = cost on its date, after inflation. Each step on the scale is 10 times the one before, so small and large goals fit on one chart.",
                     "खाली बिंदु = आज की लागत। भरा बिंदु = महंगाई के बाद तय तारीख़ पर लागत। स्केल का हर कदम पिछले से 10 गुना है, ताकि छोटे और बड़े लक्ष्य एक चार्ट में दिखें।"))
    nxt_btn(L("Next: see my portfolio ➜", "आगे: मेरा पोर्टफोलियो ➜"), "portfolio", "n_risk")


# ------------------------------------------------------------------ page: portfolio
def page_portfolio():
    if need_profile():
        return
    P, M = get_plan()
    rp, a = P["rp"], ss.answers
    w = np.array(P["w_all"])
    st.markdown(f"### 🌳 {L('Your model-suggested portfolio', 'मॉडल द्वारा सुझाया गया आपका पोर्टफोलियो')}")
    if not M["live"]:
        st.warning(M["note"])
    else:
        st.caption(L(f"Built from {M['years']} years of daily prices (Yahoo Finance) for four Indian asset classes.", f"चार भारतीय एसेट क्लास के {M['years']} साल के दैनिक भाव (Yahoo Finance) से बना।"))
    c = st.columns(4)
    s = P["stat_all"]
    with c[0]:
        metric(L("Expected return", "अपेक्षित रिटर्न"), pct(s["ret"]), L("per year, after model views", "सालाना, मॉडल के नज़रिए के बाद"))
    with c[1]:
        metric(L("Ups and downs", "उतार-चढ़ाव"), pct(s["vol"]), L(f"limit {pct(rp['vol_cap'], 0)}", f"सीमा {pct(rp['vol_cap'], 0)}"))
    with c[2]:
        metric(L("Bad-year loss (95%)", "बुरे साल का नुकसान (95%)"), pct(max(P["var95"], 0)), L("in 1 of 20 years, worse than this", "20 में से 1 साल इससे बुरा"), pink=True)
    with c[3]:
        metric(L("Risk-adjusted score", "रिस्क-समायोजित स्कोर"), f"{s['sharpe']:.2f}", L("Sharpe ratio, higher is better", "शार्प अनुपात, ज़्यादा बेहतर"))
    st.markdown("")
    c1, c2 = st.columns([2, 3])
    with c1:
        fig = go.Figure(go.Pie(labels=[L(x, A_HI[x]) for x in ASSETS], values=[round(x * 100, 1) for x in w], hole=.6, sort=False, marker=dict(colors=[A_COL[x] for x in ASSETS], line=dict(color="#fff", width=3)),
                               text=[f"{x:.0%}" for x in w], texttemplate="<b>%{text}</b>", textposition="outside", textfont=dict(size=15, color=TXT), hovertemplate="%{label}: %{text}<extra></extra>"))
        fig.add_annotation(text=f"<b>{pct(s['ret'], 1)}</b><br><span style='font-size:11px'>{L('expected / yr', 'अपेक्षित / वर्ष')}</span>", showarrow=False, font=dict(size=20, color=TXT))
        fig.update_layout(title=L("Where your money would sit", "आपका पैसा कहाँ रहेगा"))
        chart(fig, "mix", 370, below=True)
    with c2:
        rows = []
        for i, x in enumerate(ASSETS):
            rows.append({L("Asset class", "एसेट क्लास"): L(x, A_HI[x]), L("Share", "हिस्सा"): f"{w[i]:.0%}", L("Monthly SIP", "मासिक SIP"): inr(P["sip_split"][i]),
                         L("Today's investments", "आज के निवेश"): inr(P["c0"] * w[i]), L("Expected return", "अपेक्षित रिटर्न"): pct(P["mu"][i])})
        table(rows)
        st.caption(L("SIP = the monthly amount the plan routes to each asset. Existing investments are shown at the same mix.",
                     "SIP = योजना हर एसेट में जो मासिक राशि भेजती है। मौजूदा निवेश भी इसी अनुपात में दिखाए गए हैं।"))
        card(f"<b>SIP & SWP</b><br>• <b>SIP</b>: {L('how you put money in. Monthly, so you buy at many prices.', 'पैसा डालने का तरीका। हर महीने, ताकि आप कई भावों पर खरीदें।')} "
             f"<b>{inr(P['sip_used'])}</b>/{L('month', 'माह')}.<br>• <b>SWP</b>: {L('how you take money out in retirement. A fixed monthly amount from the fund.', 'रिटायरमेंट में पैसा निकालने का तरीका। फंड से हर माह तय राशि।')} "
             f"{L('See the Goals plan page.', 'लक्ष्य प्लान पेज देखें।')}", "pink")
    st.markdown(f"**{L('Why this mix', 'यह मिश्रण क्यों')}**")
    corr = np.corrcoef(M["rets"].values.T)[0] if M["live"] else ASSUMED_CORR[0]
    reasons = {
        "Equity": L(f"Highest long-run growth, but swings the most. Held at {w[0]:.0%} so that equity + equity funds stay under your cap of {pct(rp['eq_cap'], 0)}.",
                    f"सबसे ज़्यादा लंबी अवधि की बढ़त, पर उतार-चढ़ाव भी ज़्यादा। आपकी सीमा {pct(rp['eq_cap'], 0)} के भीतर रखने के लिए {w[0]:.0%}।"),
        "Debt": L(f"The steady base. It keeps total swings inside your {pct(rp['vol_cap'], 0)} limit and holds money for goals due within 3 years.",
                  f"स्थिर आधार। यह कुल उतार-चढ़ाव को आपकी {pct(rp['vol_cap'], 0)} सीमा में रखता है और 3 साल के भीतर के लक्ष्यों का पैसा संभालता है।"),
        "Gold": L(f"Gold moves almost on its own path (link to equity {corr[2]:.2f}), so it softens falls in shares.", f"सोना लगभग अपनी चाल चलता है (इक्विटी से संबंध {corr[2]:.2f}), इसलिए शेयरों की गिरावट को नरम करता है।"),
        "Mutual funds": L(f"A wider spread of companies than one index. It is {corr[3]:.2f} linked to equity, so the optimiser keeps it within the equity cap.",
                          f"एक इंडेक्स से ज़्यादा कंपनियों में फैलाव। यह इक्विटी से {corr[3]:.2f} जुड़ा है, इसलिए इक्विटी सीमा के भीतर रखा गया।")}
    for i, x in enumerate(ASSETS):
        if w[i] >= 0.01:
            why(f"<b>{L(x, A_HI[x])} {w[i]:.0%}</b>: {reasons[x]}")
        else:
            why(f"<b>{L(x, A_HI[x])} 0%</b>: {L('The optimiser left it out because other assets gave the same return for less risk.', 'ऑप्टिमाइज़र ने इसे छोड़ा क्योंकि दूसरे एसेट कम रिस्क में वही रिटर्न दे रहे थे।')}")
    st.markdown(f"**{L('What each of the three models said', 'तीनों मॉडल ने क्या कहा')}**")
    rows = []
    for i, x in enumerate(ASSETS):
        ar, al = M["ardl"].get(x, {}), M["algo"].get(x, {})
        up = al.get("up")
        rows.append({L("Asset", "एसेट"): L(x, A_HI[x]),
                     L("History (5y/yr)", "इतिहास (5 वर्ष/वर्ष)"): pct(M["hist"][x]["ret"]),
                     "ARDL": (f"{ar.get('conclusion', '-')} · {ar.get('tilt', 0):+.1%}" if ar else "-"),
                     L("Algo trend", "ऐल्गो ट्रेंड"): ("⬆ Up" if up else "⬇ Down") if up is not None else "-",
                     L("Final expected", "अंतिम अपेक्षित"): pct(P["mu"][i])})
    table(rows)
    st.caption(L("Final expected return = 50% own history + 50% long-run India estimate, then adjusted by the ARDL view and the trend signal. This avoids trusting one lucky or unlucky stretch.",
                 "अंतिम अपेक्षित रिटर्न = 50% अपना इतिहास + 50% लंबी अवधि का भारत अनुमान, फिर ARDL और ट्रेंड संकेत से समायोजित। इससे एक अच्छे या बुरे दौर पर भरोसा नहीं होता।"))
    down = [x for x in ASSETS if M["algo"].get(x, {}).get("up") is False and w[ASSETS.index(x)] > 0.05]
    if down:
        why(L(f"Timing note from the trend model: {', '.join(down)} is in a downtrend now. When a trend is down, the models favour entering through monthly SIPs over one lump sum.",
              f"ट्रेंड मॉडल का नोट: {', '.join(A_HI[x] for x in down)} अभी गिरावट के रुझान में है। ऐसे में मॉडल एकमुश्त की जगह मासिक SIP से प्रवेश को तरजीह देते हैं।"))
    with st.expander(L("Assumptions and limits", "मान्यताएँ और सीमाएँ")):
        st.markdown("\n".join(f"- **{x}**: {A_PROXY[x]}" for x in ASSETS) + f"\n- Risk-free rate {RF:.1%}; inflation {INFL:.0%} (education 8%, healthcare 9%).\n"
                    "- Past returns do not repeat. Fund returns are proxied by listed ETFs, so real funds differ by fees.\n- SIP and SWP are ways to invest and withdraw, so they are planned on top of the four asset classes.")
    st.markdown(f'<div class="mt-foot">{L("Educational model output, not investment advice. Moneytree is not a SEBI-registered adviser. Please speak to a registered adviser before investing.", "यह शैक्षिक मॉडल आउटपुट है, निवेश सलाह नहीं। Moneytree SEBI-पंजीकृत सलाहकार नहीं है। निवेश से पहले पंजीकृत सलाहकार से बात करें।")}</div>', unsafe_allow_html=True)
    nxt_btn(L("Next: goals, SIP & SWP plan ➜", "आगे: लक्ष्य, SIP और SWP प्लान ➜"), "plan", "n_port")


# ------------------------------------------------------------------ page: goals plan
def page_plan():
    if need_profile():
        return
    P, M = get_plan()
    st.markdown(f"### 🌱 {L('Goals, SIP and SWP plan', 'लक्ष्य, SIP और SWP प्लान')}")
    gap = max(0.0, sum(g["need"] for g in P["goals"]) - P["sip_budget"])
    c = st.columns(4)
    with c[0]:
        metric(L("Monthly savings", "मासिक बचत"), inr(P["surplus"]), L("income minus expenses", "आमदनी − खर्च"))
    with c[1]:
        metric(L("SIP the plan uses", "प्लान में SIP"), inr(P["sip_used"]), L(f"room: {inr(P['sip_budget'])}", f"गुंजाइश: {inr(P['sip_budget'])}"))
    with c[2]:
        metric(L("SIP for 80% odds, all goals", "सभी लक्ष्यों के लिए 80% संभावना वाला SIP"), inr(sum(g["need"] for g in P["goals"])), L("so each goal works in 8 of 10 markets", "ताकि हर लक्ष्य 10 में से 8 बाज़ारों में बने"))
    with c[3]:
        on = sum(1 for g in P["goals"] if g["status"] == "ok")
        metric(L("Goals on track", "ट्रैक पर लक्ष्य"), f"{on}/{len(P['goals'])}", L("≥80% chance in 2,000 simulations", "सिमुलेशन में ≥80% संभावना"), pink=True)
    if gap > 1:
        why(L(f"Your goals need about {inr(gap)} more per month than the SIP room. Moneytree shares the room across goals, so the chance of success falls for some. Options the numbers show: a longer time, a smaller target, or more savings.",
              f"आपके लक्ष्यों को SIP गुंजाइश से लगभग {inr(gap)} और चाहिए। इसलिए कुछ लक्ष्यों की सफलता संभावना घटती है। संख्याएँ दिखाती हैं: ज़्यादा समय, छोटा लक्ष्य या ज़्यादा बचत।"))
    rows = []
    for g in sorted(P["goals"], key=lambda g: g["years"]):
        rows.append({L("Goal", "लक्ष्य"): gname(g["key"]), L("In", "में"): f"{g['years']}y", L("Cost then", "तब लागत"): inr(g["fv"]),
                     L("Money bucket", "पैसे का बकेट"): {"Safe": L("Safe (debt)", "सुरक्षित (डेट)"), "Balanced": L("Balanced", "संतुलित"), "Growth": L("Growth", "ग्रोथ")}[g["bucket"]],
                     L("SIP for 80% odds", "80% संभावना के लिए SIP"): inr(g["need"]), L("SIP planned", "योजना का SIP"): inr(g["planned"]),
                     L("Chance", "संभावना"): f"{g['prob']:.0%}"})
    table(rows)
    why(L("Buckets: goals within 3 years sit in safe debt, so a market fall cannot hit them. Goals over 7 years use the full growth mix. In between, half and half. This is why one portfolio can serve many goals.",
          "बकेट: 3 साल के भीतर के लक्ष्य सुरक्षित डेट में रहते हैं ताकि बाज़ार गिरावट का असर न पड़े। 7 साल से ज़्यादा वाले पूरे ग्रोथ मिश्रण में। बीच वाले आधे-आधे।"))
    sel = st.selectbox(L("See how a goal could play out", "देखें कि कोई लक्ष्य कैसे बन सकता है"), range(len(P["goals"])), format_func=lambda i: gname(P["goals"][i]["key"]))
    g = P["goals"][sel]
    path = mc_acc(g["r_b"], g["s_b"], g["months"], g["planned"], g["c0"], n=1000)
    short = g["years"] <= 3                                   # short goals read better in months
    x = np.arange(g["months"] + 1) / (1 if short else 12)
    p10, p25, p50, p75, p90 = (np.percentile(path, q, axis=0) for q in (10, 25, 50, 75, 90))
    put_in = g["c0"] + g["planned"] * np.arange(g["months"] + 1)
    dv, un = unit(max(p90.max(), g["fv"]))
    ht = "₹%{y:.2f}" + {1e7: " Cr", 1e5: " L"}.get(dv, "")
    fig = go.Figure()
    for lo, hi, op, nm in ((p10, p90, .16, L("8 in 10 markets", "10 में से 8 बाज़ार")), (p25, p75, .30, L("Middle half of markets", "बीच के आधे बाज़ार"))):
        fig.add_trace(go.Scatter(x=x, y=hi / dv, mode="lines", line=dict(width=0), showlegend=False, hoverinfo="skip"))
        fig.add_trace(go.Scatter(x=x, y=lo / dv, mode="lines", fill="tonexty", fillcolor=f"rgba(46,158,91,{op})", line=dict(width=0), name=nm, hoverinfo="skip"))
    fig.add_trace(go.Scatter(x=x, y=put_in / dv, mode="lines", line=dict(color="#555555", width=2, dash="dot"), name=L("Money you put in", "आपका डाला पैसा"), hovertemplate=ht))
    fig.add_trace(go.Scatter(x=x, y=p50 / dv, mode="lines", line=dict(color=DEEP, width=3.5), name=L("Middle case", "बीच का परिदृश्य"), hovertemplate=ht))
    fig.add_trace(go.Scatter(x=[x[-1]], y=[p50[-1] / dv], mode="markers", marker=dict(size=11, color=DEEP, line=dict(color="#fff", width=2)), showlegend=False, hoverinfo="skip"))
    fig.add_hline(y=g["fv"] / dv, line=dict(color=PINK, dash="dash", width=2.5), annotation_text=f"<b>{L('Target', 'लक्ष्य')} {inr(g['fv'])}</b>", annotation_position="top left")
    fig.update_layout(title=f"{gname(g['key'])}: {L('chance of reaching target', 'लक्ष्य तक पहुँचने की संभावना')} {g['prob']:.0%}", hovermode="x unified",
                      xaxis_title=L("Months from now", "अब से महीने") if short else L("Years from now", "अब से वर्ष"), yaxis_title=un)
    fig.update_xaxes(range=[0, x[-1] * 1.02], dtick=(3 if g["months"] > 12 else 1) if short else None)
    fig.update_yaxes(range=[0, max(p90.max(), g["fv"]) / dv * 1.14])
    chart(fig, "goal", 400)
    st.caption(L(f"Middle case at the end: {inr(p50[-1])}. You put in {inr(put_in[-1])} (today's savings for this goal plus the SIP).",
                 f"अंत में बीच का परिदृश्य: {inr(p50[-1])}। आपका डाला पैसा {inr(put_in[-1])} (इस लक्ष्य की मौजूदा बचत और SIP)।"))
    sip_goals = [q for q in sorted(P["goals"], key=lambda q: q["years"], reverse=True) if q["planned"] >= 1]
    if sip_goals:
        fig = go.Figure()
        tot = [q["planned"] for q in sip_goals]
        for i, x_ in enumerate(ASSETS):
            v = [q["planned"] * q["mix"][i] for q in sip_goals]
            if sum(v) < 1:
                continue
            fig.add_trace(go.Bar(y=[gname(q["key"]) for q in sip_goals], x=v, orientation="h", name=f"{L(x_, A_HI[x_])} {inr(P['sip_split'][i])}", marker=dict(color=A_COL[x_], line=dict(color="#fff", width=1.5)),
                                 customdata=[inr(k) for k in v], hovertemplate="%{y}<br>" + L(x_, A_HI[x_]) + ": %{customdata}<extra></extra>"))
        fig.add_trace(go.Scatter(y=[gname(q["key"]) for q in sip_goals], x=tot, mode="text", text=[f"  <b>{inr(t)}</b>" for t in tot], textposition="middle right", textfont=dict(color=TXT, size=13),
                                 showlegend=False, hoverinfo="skip", cliponaxis=False))
        fig.update_layout(barmode="stack", bargap=.38, title=L("Where each month’s SIP goes", "हर महीने का SIP कहाँ जाता है"), legend_traceorder="normal")
        fig.update_xaxes(visible=False, range=[0, max(tot) * 1.18])
        chart(fig, "sip", 90 + 46 * len(sip_goals))
    st.markdown(f"#### 💧 {L('SWP: income from your savings', 'SWP: बचत से आमदनी')}")
    sw = P["swp"]
    if sw is None:
        st.info(L("Add the Retirement goal to see the SWP plan.", "SWP प्लान देखने के लिए रिटायरमेंट लक्ष्य जोड़ें।"))
    else:
        c = st.columns(4)
        with c[0]:
            metric(L("Corpus at retirement", "रिटायरमेंट पर कोष"), inr(sw["corpus_p50"]), L(f"age {sw['retire_age']}; range {inr(sw['corpus_p10'])}–{inr(sw['corpus_p90'])}", f"आयु {sw['retire_age']}; दायरा {inr(sw['corpus_p10'])}–{inr(sw['corpus_p90'])}"))
        with c[1]:
            metric(L("Steady monthly SWP", "नियमित मासिक SWP"), inr(sw["monthly_today"]), L("in today's money", "आज के पैसों में"), pink=True)
        with c[2]:
            metric(L("Your need (80% of spend)", "आपकी ज़रूरत (खर्च का 80%)"), inr(sw["need_today"]), L("today's money", "आज के पैसों में"))
        with c[3]:
            cov_ = sw["monthly_today"] / max(1, sw["need_today"])
            metric(L("Need covered", "ज़रूरत पूरी"), f"{min(cov_, 9.99):.0%}", L(f"lasts {sw['wd_years']}y in {sw['p_ok']:.0%} of runs", f"{sw['wd_years']} वर्ष तक {sw['p_ok']:.0%} सिमुलेशन में"))
        why(L(f"After retirement the money shifts to 60% debt and 40% growth mix. The SWP shown is the largest monthly amount (rising 6% a year for inflation) that still lasts {sw['wd_years']} years in at least 85% of 1,200 simulated markets.",
              f"रिटायरमेंट के बाद पैसा 60% डेट और 40% ग्रोथ मिश्रण में जाता है। दिखाया गया SWP वह सबसे बड़ी मासिक राशि है (महंगाई के साथ 6% सालाना बढ़ती) जो कम से कम 85% सिमुलेशन में {sw['wd_years']} साल चलती है।"))
        path = mc_acc(sw["r_b"], sw["s_b"], int(sw["years_to_ret"] * 12), sw["planned"], sw["c0"], n=600)
        bal = path[:, -1].copy()
        mw, sw_ = (1 + sw["r"]) ** (1 / 12) - 1, sw["s"] / math.sqrt(12)
        rng = np.random.default_rng(3)
        res = [path]
        wd = []
        b = bal.copy()
        w0 = sw["monthly_future"]
        for t in range(sw["wd_years"] * 12):
            b = np.maximum(b * (1 + rng.normal(mw, sw_, len(b))) - w0 * (1 + INFL) ** (t // 12), 0)
            wd.append(b.copy())
        wd = np.array(wd).T
        full = np.hstack([path, wd])
        xs = np.arange(full.shape[1]) / 12 + ss.answers["age"]
        q10, q25, q50, q75 = (np.percentile(full, q, axis=0) for q in (10, 25, 50, 75))
        dv, un = unit(float(q75.max()))
        ht = "₹%{y:.2f}" + {1e7: " Cr", 1e5: " L"}.get(dv, "")
        top, age0 = float(q75.max()) / dv * 1.16, ss.answers["age"]
        fig = go.Figure()
        fig.add_vrect(x0=age0, x1=sw["retire_age"], fillcolor="#EAF6EC", opacity=.7, line_width=0, layer="below")
        fig.add_vrect(x0=sw["retire_age"], x1=xs[-1], fillcolor="#FFF4F8", opacity=1, line_width=0, layer="below")
        fig.add_trace(go.Scatter(x=xs, y=q75 / dv, mode="lines", line=dict(width=0), showlegend=False, hoverinfo="skip"))
        fig.add_trace(go.Scatter(x=xs, y=q25 / dv, mode="lines", fill="tonexty", fillcolor="rgba(231,90,138,.25)", line=dict(width=0), name=L("Middle half of markets", "बीच के आधे बाज़ार"), hoverinfo="skip"))
        fig.add_trace(go.Scatter(x=xs, y=q10 / dv, mode="lines", line=dict(color="#555555", width=2, dash="dot"), name=L("Poor case (1 in 10 is worse)", "कमज़ोर परिदृश्य (10 में से 1 इससे बुरा)"), hovertemplate=ht))
        fig.add_trace(go.Scatter(x=xs, y=q50 / dv, mode="lines", line=dict(color=PINK, width=3.5), name=L("Middle case", "बीच का परिदृश्य"), hovertemplate=ht))
        i_r = int(sw["years_to_ret"] * 12)
        fig.add_trace(go.Scatter(x=[sw["retire_age"]], y=[q50[i_r] / dv], mode="markers", marker=dict(size=12, color=PINK, line=dict(color="#fff", width=2)), showlegend=False, hoverinfo="skip"))
        fig.add_vline(x=sw["retire_age"], line=dict(color=DEEP, dash="dot", width=2))
        if sw["years_to_ret"] >= 8:
            fig.add_annotation(x=(age0 + sw["retire_age"]) / 2, y=top * .95, text=f"<b>{L('Saving years (SIP)', 'बचत के साल (SIP)')}</b>", showarrow=False)
        fig.add_annotation(x=(sw["retire_age"] + xs[-1]) / 2, y=top * .95, text=f"<b>{L('Income years (SWP)', 'आमदनी के साल (SWP)')}</b>", showarrow=False)
        fig.update_layout(title=L("Savings grow with SIP, then fund the SWP", "SIP से बचत बढ़ती है, फिर SWP चलता है"), xaxis_title=L("Your age", "आपकी आयु"), yaxis_title=un, hovermode="x unified")
        fig.update_xaxes(range=[age0, xs[-1]], hoverformat=".0f")
        fig.update_yaxes(range=[0, top])
        chart(fig, "swp", 400)
        st.caption(L("Amounts are in future rupees, so they look large. The best quarter of markets goes above the pink band.", "रकम भविष्य के रुपयों में है, इसलिए बड़ी दिखती है। सबसे अच्छे एक-चौथाई बाज़ार गुलाबी पट्टी से ऊपर जाते हैं।"))
    nxt_btn(L("Next: see how the models decided ➜", "आगे: मॉडलों ने कैसे तय किया ➜"), "models", "n_plan")


# ------------------------------------------------------------------ page: model room
def page_models():
    if need_profile():
        return
    P, M = get_plan()
    st.markdown(f"### 🔬 {L('Model room: how the three models decided', 'मॉडल रूम: तीन मॉडल ने कैसे तय किया')}")
    st.markdown("""<div class="mt-card green"><b>1 · Portfolio optimisation</b> finds the mix with the least risk for the return your goals need.<br>
<b>2 · ARDL</b> checks if each asset is linked to USD/INR, crude oil and US yields, and adjusts the return view if it sits away from that link.<br>
<b>3 · Algo trading</b> back-tests a trend rule (50-day vs 200-day average) and adjusts the view when the trend is down or up.</div>""", unsafe_allow_html=True)
    t1, t2, t3 = st.tabs([L("Optimiser", "ऑप्टिमाइज़र"), "ARDL", L("Algo trading", "ऐल्गो ट्रेडिंग")])
    with t1:
        fr = P["frontier"]
        fig = go.Figure()
        vols = np.sqrt(np.diag(M["cov"])) * 100
        mus = np.array(P["mu"]) * 100
        s, m_, cap = P["stat_core"], P["stat_min"], P["rp"]["vol_cap"] * 100
        xmax = max(cap, vols.max(), max([v * 100 for v, _ in fr] or [0])) * 1.14
        ally = np.r_[mus, [r * 100 for _, r in fr], s["ret"] * 100]
        pad = max(float(np.ptp(ally)) * .2, .8)
        yr = [float(ally.min()) - pad, float(ally.max()) + pad]
        fig.add_vrect(x0=cap, x1=xmax, fillcolor="#FDE7EF", opacity=.75, line_width=0, layer="below")
        fig.add_vline(x=cap, line=dict(color=PINK, dash="dash", width=2))
        fig.add_annotation(x=(cap + xmax) / 2, y=(yr[0] + yr[1]) / 2, textangle=-90, text=f"{L('Your risk limit', 'आपकी रिस्क सीमा')} {cap:.0f}%", showarrow=False)
        ht = L("Risk", "रिस्क") + " %{x:.1f}%<br>" + L("Return", "रिटर्न") + " %{y:.1f}%<extra>%{fullData.name}</extra>"
        if fr:
            fig.add_trace(go.Scatter(x=[v * 100 for v, _ in fr], y=[r * 100 for _, r in fr], mode="lines", line=dict(color=GREEN, width=4, shape="spline"), hovertemplate=ht, name=L("Best mixes within your limits", "आपकी सीमाओं में सबसे अच्छे मिश्रण")))
        for i, x in enumerate(ASSETS):
            fig.add_trace(go.Scatter(x=[vols[i]], y=[mus[i]], mode="markers", marker=dict(size=14, color=A_COL[x], line=dict(color="#fff", width=2)), name=L(x, A_HI[x]), hovertemplate=ht, showlegend=False))
        fig.add_trace(go.Scatter(x=[m_["vol"] * 100], y=[m_["ret"] * 100], mode="markers", marker=dict(size=13, color=DEEP, symbol="diamond", line=dict(color="#fff", width=1.5)), hovertemplate=ht, name=L("Least-risk mix", "सबसे कम रिस्क")))
        fig.add_trace(go.Scatter(x=[s["vol"] * 100], y=[s["ret"] * 100], mode="markers", marker=dict(symbol="star", size=23, color=PINK, line=dict(color="#fff", width=1.5)), hovertemplate=ht, name=L("Your core mix", "आपका कोर मिश्रण")))
        # labels: try a few places around each dot and keep the first one that hits no dot, no curve and no other label
        W_, H_ = 620.0, 350.0
        xmin = -.07 * xmax
        px_ = lambda a, b: ((a - xmin) / (xmax - xmin) * W_, (b - yr[0]) / (yr[1] - yr[0]) * H_)
        fine = [((1 - t) * p[0] + t * q[0], (1 - t) * p[1] + t * q[1]) for p, q in zip(fr, fr[1:]) for t in np.linspace(0, 1, 6)]
        busy = [px_(v * 100, r * 100) for v, r in fine] + [px_(a, b) for a, b in zip(vols, mus)] + [px_(s["vol"] * 100, s["ret"] * 100), px_(m_["vol"] * 100, m_["ret"] * 100)]
        boxes = []
        labs = [(s["vol"] * 100, s["ret"] * 100, f"<b>{L('Your core mix', 'आपका कोर मिश्रण')}</b><br>{L('return', 'रिटर्न')} {pct(s['ret'])}, {L('risk', 'रिस्क')} {pct(s['vol'])}", 170, 36),
                (m_["vol"] * 100, m_["ret"] * 100, f"{L('Least-risk mix', 'सबसे कम रिस्क')} ({pct(m_['ret'])})", 160, 18)] + [(vols[i], mus[i], L(x, A_HI[x]), 24 + 7 * len(x), 18) for i, x in enumerate(ASSETS)]
        for a, b, t, bw, bh in labs:
            X, Y = px_(a, b)
            best = None
            wide = [(bw / 2 + 25, -42), (bw / 2 + 10, -80)] if bw > 130 else []      # long labels go to the open space at the lower right first
            for ox, oy in wide + [(0, 30), (0, -30), (bw / 2 + 18, 0), (-bw / 2 - 18, 0), (bw / 2 + 25, -42), (-bw / 2 - 25, 42), (bw / 2 + 25, 42), (-bw / 2 - 25, -42), (0, 72), (0, -72), (bw / 2 + 60, -80), (-bw / 2 - 60, 80)]:
                cx, cy = X + ox, Y + oy
                x0, x1, y0, y1 = cx - bw / 2 - 3, cx + bw / 2 + 3, cy - bh / 2 - 5, cy + bh / 2 + 5
                hits = sum(x0 < u < x1 and y0 < v < y1 for u, v in busy) + 3 * sum(x0 < q1 and x1 > q0 and y0 < q3 and y1 > q2 for q0, q1, q2, q3 in boxes)
                hits += 5 * (x0 < 0 or x1 > W_ or y0 < 0 or y1 > H_)
                if best is None or hits < best[0]:
                    best = (hits, ox, oy, (x0, x1, y0, y1))
                if hits == 0:
                    break
            _, ox, oy, box = best
            boxes.append(box)
            far = abs(oy) > 32
            fig.add_annotation(x=a, y=b, text=t, ax=ox, ay=-oy, showarrow=True, arrowwidth=1.2, arrowcolor="#555555" if far else "rgba(0,0,0,0)", standoff=9, font=dict(size=12.5))
        fig.update_layout(title=L("Efficient frontier (risk vs return)", "इफ़िशिएंट फ्रंटियर (रिस्क बनाम रिटर्न)"), xaxis_title=L("Risk: yearly ups and downs", "रिस्क: सालाना उतार-चढ़ाव"),
                          yaxis_title=L("Expected return a year", "अपेक्षित सालाना रिटर्न"))
        fig.update_xaxes(range=[xmin, xmax], ticksuffix="%", tickvals=list(range(0, int(xmax) + 1, 5)))
        fig.update_yaxes(range=yr, ticksuffix="%")
        chart(fig, "frontier", 460)
        why(L(f"The reward target was {pct(P['target'])}. The star is the lowest-risk mix on the curve that reaches it, inside your {pct(P['rp']['vol_cap'], 0)} limit. "
              "The core mix is for long-term money. Short goals use debt, middle goals use half and half.",
              f"रिवॉर्ड लक्ष्य {pct(P['target'])} था। तारा उस वक्र का सबसे कम-रिस्क मिश्रण है जो इसे आपकी {pct(P['rp']['vol_cap'], 0)} सीमा में पाता है।"))
        wd = pd.DataFrame({L("Mix", "मिश्रण"): [L("Your core mix", "कोर मिश्रण"), L("Overall (all goals)", "कुल (सभी लक्ष्य)"), L("Least risk", "सबसे कम रिस्क")] + ([L("Best risk-adjusted", "सबसे अच्छा जोखिम-समायोजित")] if P["w_sh"] else [])})
        for i, x in enumerate(ASSETS):
            wd[L(x, A_HI[x])] = [f"{P['w_core'][i]:.0%}", f"{P['w_all'][i]:.0%}", f"{P['w_min'][i]:.0%}"] + ([f"{P['w_sh'][i]:.0%}"] if P["w_sh"] else [])
        table(wd)
    with t2:
        rows = []
        for x in ASSETS:
            r = M["ardl"].get(x)
            if not r:
                continue
            rows.append({L("Asset", "एसेट"): L(x, A_HI[x]), "ARDL order": r.get("order", "-"), "Weeks": r.get("n", 0), "R²": None if not np.isfinite(r.get("r2", np.nan)) else round(r["r2"], 2),
                         "Bounds test": r.get("conclusion", "-"), "Speed back to link": None if not np.isfinite(r.get("ecm", np.nan)) else round(r["ecm"], 3),
                         L("Away from link", "लिंक से दूरी"): None if not np.isfinite(r.get("gap", np.nan)) else f"{r['gap']:+.1%}", L("Return adjustment", "रिटर्न समायोजन"): f"{r.get('tilt', 0):+.1%}"})
        if rows:
            table(rows)
        else:
            st.info(L("ARDL needs live market data. It is skipped when data is not reachable.", "ARDL को लाइव बाज़ार डेटा चाहिए। डेटा न मिलने पर यह छोड़ा जाता है।"))
        why(L("ARDL is fitted on weekly log prices with USD/INR, Brent crude and the US 10Y yield. The Pesaran bounds test checks for a long-run link. "
              "Only when that link is proven does Moneytree act on it: if the price sits below its link, the model adds a small pull-up to the return view (at most ±4% a year); if above, a pull-down.",
              "ARDL साप्ताहिक लॉग भाव पर USD/INR, ब्रेंट क्रूड और US 10Y यील्ड के साथ चलता है। Pesaran बाउंड्स टेस्ट लंबी अवधि का संबंध जाँचता है। संबंध सिद्ध होने पर ही असर (अधिकतम ±4% सालाना) जोड़ा जाता है।"))
    with t3:
        ok = [x for x in ASSETS if M["algo"].get(x, {}).get("eq") is not None]
        if not ok:
            st.info(L("The trend back-test needs live market data.", "ट्रेंड बैक-टेस्ट को लाइव बाज़ार डेटा चाहिए।"))
        else:
            rows = []
            for x in ok:
                r = M["algo"][x]
                rows.append({L("Asset", "एसेट"): L(x, A_HI[x]), L("Trend now", "अभी ट्रेंड"): "⬆ Up" if r["up"] else "⬇ Down", L("Rule return %", "नियम रिटर्न %"): round(r["strat_ret"], 1),
                             L("Buy & hold %", "खरीदकर रखें %"): round(r["hold_ret"], 1), L("Worst fall (rule)", "सबसे बड़ी गिरावट (नियम)"): f"{r['dd']:.0f}%", L("Worst fall (hold)", "सबसे बड़ी गिरावट (होल्ड)"): f"{r['hold_dd']:.0f}%",
                             L("Time invested", "निवेशित समय"): f"{r['time_in']:.0f}%", L("Return adjustment", "रिटर्न समायोजन"): f"{r['tilt']:+.1%}"})
            table(rows)
            pick = st.selectbox(L("Asset", "एसेट"), ok, format_func=lambda x: L(x, A_HI[x]), key="algo_pick")
            r = M["algo"][pick]
            fig = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[.68, .32], vertical_spacing=.12, subplot_titles=("", L("Fall from the last high (%)", "पिछले शिखर से गिरावट (%)")))
            for ser, col, fillc, nm in ((r["bh"], DEEP, "rgba(31,90,58,.12)", L("Buy & hold", "खरीदकर रखें")), (r["eq"], PINK, "rgba(231,90,138,.18)", L("Trend rule (50/200)", "ट्रेंड नियम (50/200)"))):
                fig.add_trace(go.Scatter(x=ser.index, y=ser.values, mode="lines", name=f"{nm}: ₹{ser.iloc[-1]:,.0f}", line=dict(color=col, width=2.5), hovertemplate="₹%{y:.0f}"), row=1, col=1)
                fall = (ser / ser.cummax() - 1) * 100
                fig.add_trace(go.Scatter(x=fall.index, y=fall.values, mode="lines", line=dict(color=col, width=1.5), fill="tozeroy", fillcolor=fillc, showlegend=False, name=nm, hovertemplate="%{y:.1f}%"), row=2, col=1)
            fig.add_hline(y=100, line=dict(color="#999999", width=1, dash="dot"), row=1, col=1)
            fig.update_layout(title=f"{L(pick, A_HI[pick])}: {L('growth of ₹100', '₹100 की बढ़त')}", hovermode="x unified")
            fig.update_annotations(font_size=13, x=0, xanchor="left")
            fig.update_yaxes(tickprefix="₹", row=1, col=1)
            fig.update_yaxes(ticksuffix="%", row=2, col=1)
            chart(fig, "algo", 460)
            why(L("The rule is invested while the 50-day average is above the 200-day average. Moneytree does not trade for you. It uses the rule's record to judge if the current trend is worth respecting: "
                  "a downtrend with a good record lowers that asset's return view by 2%; an uptrend with a good record raises it by 1%.",
                  "नियम तब निवेशित रहता है जब 50-दिन औसत 200-दिन औसत से ऊपर हो। Moneytree आपके लिए ट्रेड नहीं करता। यह नियम के रिकॉर्ड से तय करता है कि मौजूदा ट्रेंड मायने रखता है या नहीं।"))
    nxt_btn(L("Next: Research (Bank Lab) ➜", "आगे: रिसर्च (बैंक लैब) ➜"), "research", "n_models")


# ------------------------------------------------------------------ page: research (the old Bank Lab)
def page_research():
    ns = lab()
    st.markdown(f'<div class="bw-banner"><h2>🏦 {L("Research: Bank Lab", "रिसर्च: बैंक लैब")}</h2><p>{L("Go deeper on any bank or your own data: optimiser, ARDL and algo strategies.", "किसी भी बैंक या अपने डेटा पर गहराई से जाएँ: ऑप्टिमाइज़र, ARDL और ऐल्गो रणनीतियाँ।")}</p></div>', unsafe_allow_html=True)
    if ns is None:
        st.error("investsim_app.py was not found next to moneytree_app.py, so Bank Lab is unavailable. Put both files in the same folder.")
        return
    ss.setdefault("view_mode", "Guided")
    if "acct" not in ss:
        ss.acct = ns["new_account"]()                           # Bank Lab expects an account object; Moneytree keeps it in memory only
    st.radio(L("View", "व्यू"), ["Guided", "Pro / Research"], horizontal=True, key="view_mode")
    try:
        ns["bank_lab_core"]()
    except Exception as e:
        st.error(f"Bank Lab could not run: {type(e).__name__}: {e}")


# ------------------------------------------------------------------ welcome + shell
def welcome():
    c1, c2 = st.columns([5, 1])
    with c2:
        st.radio("Language", ["English", "हिन्दी"], horizontal=True, key="lang", label_visibility="collapsed")
    st.markdown(hero_html(), unsafe_allow_html=True)
    _, mid, _ = st.columns([2, 2, 2])
    with mid:
        if ss.answers:                                        # came back with the Home button: answers are kept
            st.button(L("Continue my journey ➜", "यात्रा जारी रखें ➜"), type="primary", key="resume", width="stretch", on_click=lambda: ss.update(started=True, page=ss.get("last_page", "you")))
        else:
            st.button(L("Start my journey  🪷", "मेरी यात्रा शुरू करें  🪷"), type="primary", key="start", width="stretch", on_click=lambda: ss.update(started=True, page="you"))
    st.markdown(f'<div class="mt-foot">{L("Educational use only. Not investment advice. Moneytree is not a SEBI-registered adviser.", "सिर्फ़ शैक्षिक उपयोग। निवेश सलाह नहीं। Moneytree SEBI-पंजीकृत सलाहकार नहीं है।")}</div>', unsafe_allow_html=True)


NAV = [("you", "1 · You", "1 · आप"), ("risk", "2 · Risk & reward", "2 · रिस्क और रिवॉर्ड"), ("portfolio", "3 · Portfolio", "3 · पोर्टफोलियो"),
       ("plan", "4 · Goals plan", "4 · लक्ष्य प्लान"), ("models", "5 · Model room", "5 · मॉडल रूम"), ("research", "6 · Research", "6 · रिसर्च")]
PAGES = {"you": page_you, "risk": page_risk, "portfolio": page_portfolio, "plan": page_plan, "models": page_models, "research": page_research}


def shell():
    c1, c0, c2 = st.columns([6, 1.4, 2.2], vertical_alignment="center")
    with c1:
        st.markdown('<div class="mt-brand">🪷 Money<b>tree</b></div>', unsafe_allow_html=True)
    with c0:
        home_btn("home_top")
    with c2:
        st.radio("Language", ["English", "हिन्दी"], horizontal=True, key="lang", label_visibility="collapsed")
    with st.container(key="nav"):
        st.radio("Menu", [k for k, _, _ in NAV], format_func=lambda k: next(L(en, hi) for kk, en, hi in NAV if kk == k), horizontal=True, key="page", label_visibility="collapsed")
    PAGES[ss.page]()
    home_btn("home_bottom")
    st.markdown(f'<div class="mt-foot">{L("Educational use only. Not investment advice.", "सिर्फ़ शैक्षिक उपयोग। निवेश सलाह नहीं।")}</div>', unsafe_allow_html=True)


ss.setdefault("lang", "English")
ss.setdefault("answers", {})
ss.setdefault("order", [])
ss.setdefault("done", False)
ss.setdefault("started", False)
ss.setdefault("page", "you")
if ss.page not in PAGES:
    ss.page = "you"
if ss.get("started"):
    shell()
else:
    welcome()
