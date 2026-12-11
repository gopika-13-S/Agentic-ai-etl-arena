"""Visual theme for PipelineArena: light ivory, crimson and champagne gold.

Presentation only. Nothing here reads or changes data, scores or session state (apart from reading which page is open).
Call `apply()` once per run, then use `hero()` / `page_header()` / `stepper()` for the header markup.
"""
import base64
import os
from functools import lru_cache

import streamlit as st

HERE = os.path.dirname(os.path.abspath(__file__))

# palette ---------------------------------------------------------------------------------------------------------------
BG, SIDEBAR, CARD, CARD_HI = "#fbf7f2", "#f3ebe2", "#ffffff", "#fbf3ea"
LINE, LINE_GOLD = "#eadfd3", "#d9bd9c"
CRIMSON, CRIMSON_HI, CRIMSON_DK = "#8c1a2d", "#a82039", "#50121f"
GOLD, GOLD_HI, GOLD_DK = "#8a5a24", "#6e4518", "#8a6238"
TEXT, MUTED = "#2a1a16", "#75655a"
OK, WARN, BAD = "#2e7d47", "#96650f", "#c4262c"

# stacked-layers mark, used as the brand logo and the page-icon tile
LOGO_SVG = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48"><defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">'
            '<stop offset="0" stop-color="#f6dcc0"/><stop offset="1" stop-color="#c98d5a"/></linearGradient></defs>'
            '<path fill="url(#g)" d="M24 4 42 12.5 24 21 6 12.5z"/>'
            '<path fill="url(#g)" opacity=".85" d="M6 18.5 24 27l18-8.500v5L24 32.500 6 24z"/>'
            '<path fill="url(#g)" opacity=".7" d="M6 30.500 24 39l18-8.500v5L24 44 6 36z"/></svg>')


def _uri(svg):
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()


def _mask(paths):
    """Line icon as a data-uri, used with CSS mask so it takes the text colour."""
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#000" stroke-width="1.8" '
           f'stroke-linecap="round" stroke-linejoin="round">{paths}</svg>')
    return f'url("{_uri(svg)}")'


ICONS = {
    "play": _mask('<path d="M17.3 5H6.7a4 4 0 0 0-4 3.6C2.6 9.4 2 14.500 2 16a3 3 0 0 0 3 3c1 0 1.500-.5 2-1l1.400-1.400a2 2 0 0 1 1.400-.6h4.400a2 2 0 0 1 1.400.6L17 18c.5.5 1 1 2 1a3 3 0 0 0 3-3c0-1.500-.6-6.600-.7-7.300A4 4 0 0 0 17.300 5z"/>'
                  '<path d="M6 11h4M8 9v4M15 12h.01M18 10h.01"/>'),
    "board": _mask('<path d="M3 3v18h18M18 17V9M13 17V5M8 17v-3"/>'),
    "clean": _mask('<path d="m12 3-1.900 5.800a2 2 0 0 1-1.300 1.300L3 12l5.800 1.900a2 2 0 0 1 1.300 1.300L12 21l1.900-5.800a2 2 0 0 1 1.300-1.300L21 12l-5.800-1.900a2 2 0 0 1-1.300-1.300z"/>'),
    "plug": _mask('<path d="M12 22v-5M9 8V2M15 8V2M18 8v5a6 6 0 0 1-12 0V8z"/>'),
    "bot": _mask('<rect x="4" y="8" width="16" height="12" rx="4"/><path d="M12 8V4M9 14h.01M15 14h.01M2 14h2M20 14h2"/>'),
    "stack": _mask('<path d="M12 3 3 7.500l9 4.500 9-4.500zM3 12l9 4.500 9-4.500M3 16.500 12 21l9-4.500"/>'),
    "shield": _mask('<path d="M12 3 4 6v6c0 4.500 3.200 7.700 8 9 4.800-1.300 8-4.500 8-9V6z"/><path d="m9 12 2 2 4-4"/>'),
}


@lru_cache(maxsize=1)
def _hero_uri():
    try:
        with open(os.path.join(HERE, "assets", "hero.jpg"), "rb") as f:
            return "data:image/jpeg;base64," + base64.b64encode(f.read()).decode()
    except OSError:                          # artwork is optional: the header still looks right without it
        return ""


FONTS = ("@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700"
         "&family=Playfair+Display:ital,wght@0,500;0,600;0,700;1,500;1,600;1,700&display=swap');")
SERIF = "'Playfair Display','Cormorant Garamond',Georgia,'Times New Roman',serif"
SANS = "'Inter','Segoe UI',system-ui,-apple-system,Roboto,'Helvetica Neue',Arial,sans-serif"


def css():
    nav = "".join(
        f'[data-testid="stSidebar"] [role="radiogroup"]>:nth-child({i}) label::before,[data-testid="stSidebar"] [role="radiogroup"]>label:nth-of-type({i})::before'
        f'{{-webkit-mask-image:{ICONS[k]};mask-image:{ICONS[k]}}}'
        for i, k in enumerate(("play", "board", "clean"), 1))
    return f"""<style>
{FONTS}
:root{{--bg:{BG};--card:{CARD};--card-hi:{CARD_HI};--line:{LINE};--gold-line:{LINE_GOLD};--crimson:{CRIMSON};--crimson-hi:{CRIMSON_HI};
--gold:{GOLD};--gold-hi:{GOLD_HI};--text:{TEXT};--muted:{MUTED};--ok:{OK};--warn:{WARN};--bad:{BAD};--serif:{SERIF};--sans:{SANS}}}

/* ---------- base ---------- */
html,body,[data-testid="stApp"],[data-testid="stAppViewContainer"]{{font-family:var(--sans)!important;color:var(--text)}}
[data-testid="stApp"]{{background:radial-gradient(1100px 420px at 78% -80px,#f6e6d6 0%,transparent 65%),var(--bg)}}
[data-testid="stHeader"]{{background:transparent}}
[data-testid="stMainBlockContainer"]{{padding-top:2.2rem;max-width:1320px}}
h1,h2,h3,[data-testid="stHeading"] h1,[data-testid="stHeading"] h2,[data-testid="stHeading"] h3{{font-family:var(--serif)!important;font-weight:600;letter-spacing:.2px;color:var(--text)}}
h3{{font-size:1.45rem!important}}
[data-testid="stCaptionContainer"],.stCaption,small{{color:var(--muted)!important;opacity:1!important}}
a{{color:var(--gold)!important}}
hr{{border-color:var(--line)!important}}
::selection{{background:var(--crimson);color:#fff}}
:focus-visible{{outline:2px solid var(--gold)!important;outline-offset:2px}}
::-webkit-scrollbar{{width:10px;height:10px}}::-webkit-scrollbar-thumb{{background:#d8c6b6;border-radius:8px}}::-webkit-scrollbar-track{{background:transparent}}

/* ---------- sidebar ---------- */
[data-testid="stSidebar"]{{background:linear-gradient(180deg,#f7f1ea,{SIDEBAR});border-right:1px solid var(--line)}}
[data-testid="stSidebarHeader"]{{padding:1.3rem 1.2rem .6rem;align-items:center;gap:0}}
[data-testid="stSidebarHeader"]::before{{content:"Pipeline";order:0;font-family:var(--serif);font-weight:600;font-size:1.5rem;color:var(--text);
 padding:.55rem 0 .55rem 3.2rem;background:url("{_uri(LOGO_SVG)}") left center/2.5rem no-repeat}}
[data-testid="stSidebarHeader"]::after{{content:"Arena";order:1;font-family:var(--serif);font-weight:600;font-size:1.5rem;color:var(--gold)}}
[data-testid="stLogoSpacer"]{{display:none}}
[data-testid="stSidebarCollapseButton"]{{order:3;margin-left:auto}}
[data-testid="stSidebarUserContent"]{{padding-top:.3rem}}
[data-testid="stSidebar"] [data-testid="stRadio"]>[data-testid="stWidgetLabel"]{{display:none}}
[data-testid="stSidebar"] [role="radiogroup"]{{gap:.3rem;margin-bottom:.6rem}}
[data-testid="stSidebar"] [role="radiogroup"]>div,[data-testid="stSidebar"] [role="radiogroup"],[data-testid="stSidebar"] [data-testid="stRadio"],
[data-testid="stSidebar"] [data-testid="stElementContainer"]:has([data-testid="stRadio"]){{width:100%!important}}
[data-testid="stSidebar"] [data-testid="stRadioOption"],[data-testid="stSidebar"] [role="radiogroup"]>label{{position:relative;display:flex;align-items:center;
 padding:.72rem .95rem;border-radius:12px;border:1px solid transparent;width:100%;margin:0;color:var(--text);transition:background .15s,border-color .15s;cursor:pointer}}
[data-testid="stSidebar"] [data-testid="stRadioOption"]>div>div:first-child,[data-testid="stSidebar"] [role="radiogroup"]>label>div:first-child{{display:none!important}}
[data-testid="stSidebar"] [data-testid="stRadioOption"]::before,[data-testid="stSidebar"] [role="radiogroup"]>label::before{{content:"";width:1.25rem;height:1.25rem;flex:none;
 margin-right:.85rem;background:currentColor;-webkit-mask:no-repeat center/contain;mask:no-repeat center/contain}}
{nav}
[data-testid="stSidebar"] [data-testid="stRadioOption"] p,[data-testid="stSidebar"] [role="radiogroup"]>label p{{font-size:.97rem;font-weight:500;color:inherit}}
[data-testid="stSidebar"] [data-testid="stRadioOption"]:hover,[data-testid="stSidebar"] [role="radiogroup"]>label:hover{{background:#efe4d8;border-color:var(--line)}}
[data-testid="stSidebar"] [data-testid="stRadioOption"][data-selected="true"],[data-testid="stSidebar"] [role="radiogroup"]>label:has(input:checked){{
 background:linear-gradient(90deg,{CRIMSON_DK},{CRIMSON} 120%);border-color:#7a2336;color:#fff;box-shadow:inset 3px 0 0 var(--gold),0 6px 18px #5a3a2226}}
[data-testid="stSidebar"] [data-testid="stRadioOption"][data-selected="true"]::before,[data-testid="stSidebar"] [role="radiogroup"]>label:has(input:checked)::before{{background:#f0cc9d}}
[data-testid="stSidebar"] [data-testid="stRadioOption"][data-selected="true"] p,[data-testid="stSidebar"] [role="radiogroup"]>label:has(input:checked) p{{color:#fff!important}}
[data-testid="stSidebar"] [data-testid="stWidgetLabel"] p,[data-testid="stSidebar"] label p{{color:var(--text)}}
[data-testid="stSidebar"] [data-testid="stCheckbox"] label p{{font-size:.88rem;color:var(--muted)}}
[data-testid="stAppDeployButton"]{{display:none}}

/* ---------- inputs ---------- */
[data-testid="stSelectbox"] [role="group"],[data-testid="stTextInput"] [role="group"],[data-testid="stNumberInput"] [role="group"],[data-baseweb="input"],[data-baseweb="select"]>div,[data-baseweb="textarea"],[data-testid="stTextInputRootElement"],[data-testid="stNumberInputContainer"]{{
 background:#ffffff!important;border-color:var(--line)!important;border-radius:12px!important}}
[data-testid="stSelectbox"] [role="group"]:focus-within,[data-testid="stTextInput"] [role="group"]:focus-within,[data-baseweb="input"]:focus-within,[data-baseweb="select"]>div:focus-within{{border-color:var(--gold)!important;box-shadow:0 0 0 1px var(--gold-line)}}
[data-baseweb="popover"] ul,[data-baseweb="menu"]{{background:#ffffff!important;border:1px solid var(--gold-line)!important;border-radius:12px!important}}
[data-baseweb="menu"] li:hover,[data-baseweb="menu"] [aria-selected="true"]{{background:{CRIMSON_DK}!important}}
[data-testid="stWidgetLabel"] p{{color:var(--muted);font-size:.86rem;font-weight:500}}
[data-baseweb="checkbox"] span[role="checkbox"]{{border-radius:6px}}
[data-testid="stCheckbox"] input:checked+div,[data-baseweb="checkbox"]>span:first-child[aria-checked="true"]{{background:var(--crimson)!important;border-color:var(--crimson)!important}}
[data-testid="stToggle"] [role="checkbox"][aria-checked="true"],[data-testid="stToggle"] input:checked+div,[data-baseweb="checkbox"] [data-testid="stToggleTrack"]{{background-color:var(--crimson)!important}}

/* ---------- buttons ---------- */
.stButton>button,.stDownloadButton>button,[data-testid="stBaseButton-secondary"]{{border-radius:12px;border:1px solid var(--gold-line);background:linear-gradient(180deg,#ffffff,#f9f3ec);
 color:var(--text);font-weight:600;padding:.55rem 1rem;transition:border-color .15s,background .15s,transform .05s}}
.stButton>button:hover,.stDownloadButton>button:hover{{border-color:var(--gold);color:var(--gold-hi);background:#fbf1e6}}
.stButton>button:active{{transform:translateY(1px)}}
.stButton>button[kind="primary"],[data-testid="stBaseButton-primary"]{{background:linear-gradient(180deg,{CRIMSON_HI},{CRIMSON}) !important;border:1px solid #c0485f!important;
 color:#fff!important;box-shadow:0 8px 20px #8c1a2d55}}
.stButton>button[kind="primary"]:hover,[data-testid="stBaseButton-primary"]:hover{{background:linear-gradient(180deg,#bd2a47,{CRIMSON_HI})!important;color:#fff!important}}
.stButton>button:disabled{{opacity:.45;box-shadow:none}}

/* ---------- tabs (pill style) ---------- */
[role="tablist"],[data-baseweb="tab-list"]{{gap:.35rem;border-bottom:1px solid var(--line);padding-bottom:.45rem;margin-bottom:.6rem}}
[role="tablist"]::after,[data-testid="stTab"]::after{{display:none!important}}
[data-testid="stTab"],[data-baseweb="tab"]{{border-radius:999px;padding:.4rem 1rem;color:var(--muted)!important;font-weight:600;height:auto;border:1px solid transparent;transition:background .15s,color .15s}}
[data-testid="stTab"] p,[data-baseweb="tab"] p{{color:inherit!important;font-weight:600}}
[data-testid="stTab"]:hover,[data-baseweb="tab"]:hover{{color:var(--gold-hi)!important;background:#efe4d8}}
[data-testid="stTab"][aria-selected="true"],[data-baseweb="tab"][aria-selected="true"]{{background:linear-gradient(180deg,#f0cc9d,#d8a56e);color:#2a1608!important;border-color:#d8a56e}}
[data-testid="stTab"][aria-selected="true"] p{{color:#2a1608!important}}
[data-baseweb="tab-highlight"],[data-baseweb="tab-border"]{{display:none}}
[data-testid="stTab"] [class*="SelectionIndicator"]{{display:none!important}}

/* ---------- cards: bordered containers, metrics, expanders, alerts ---------- */
[class*="st-key-card_"]{{border-radius:18px!important;background:linear-gradient(160deg,#ffffff,#fdfaf6)!important;border:1px solid var(--gold-line)!important;box-shadow:0 10px 30px #5a3a221a;padding:1.1rem 1.3rem!important}}
[data-testid="stHorizontalBlock"]:has([class*="st-key-card_"]){{align-items:stretch}}
[data-testid="stColumn"]:has(>[data-testid="stVerticalBlock"]>[data-testid="stLayoutWrapper"]>[class*="st-key-card_"]),[data-testid="stColumn"]:has([class*="st-key-card_"]){{display:flex}}
[data-testid="stColumn"]>[data-testid="stVerticalBlock"]:has([class*="st-key-card_"]),[data-testid="stColumn"]>[data-testid="stVerticalBlock"]>[data-testid="stLayoutWrapper"]:has([class*="st-key-card_"]){{flex:1;height:100%}}
[class*="st-key-card_"]{{height:100%}}
[data-testid="stMetric"]{{background:linear-gradient(160deg,#ffffff,#fdf8f3);border:1px solid var(--gold-line);border-radius:16px;padding:1rem 1.15rem;box-shadow:0 8px 24px #5a3a221a}}
[data-testid="stMetricLabel"] p{{color:var(--muted);font-size:.85rem;font-weight:500}}
[data-testid="stMetricValue"]{{font-family:var(--serif);font-weight:600;color:var(--text)}}
[data-testid="stExpander"] details{{background:#ffffff;border:1px solid var(--line);border-radius:14px}}
[data-testid="stExpander"] summary:hover{{color:var(--gold-hi)}}
[data-testid="stAlert"],[data-testid="stAlertContainer"]{{border-radius:14px!important;border:1px solid var(--gold-line)!important;background:linear-gradient(160deg,#fdf6ee,#faf1e7)!important;color:var(--text)!important}}
[data-testid="stAlert"] svg{{color:var(--gold)}}
[data-testid="stDataFrame"],[data-testid="stDataFrameResizable"]{{border:1px solid var(--line);border-radius:14px;overflow:hidden}}
[data-testid="stCode"],pre{{background:#f6efe8!important;border:1px solid var(--line);border-radius:14px}}
[data-testid="stProgress"] [role="progressbar"]>div>div{{background:linear-gradient(90deg,{CRIMSON},{GOLD})}}
[data-testid="stDialog"] [role="dialog"]{{background:linear-gradient(160deg,#ffffff,#fbf6f0);border:1px solid var(--gold-line);border-radius:20px}}

/* ---------- file drop area ---------- */
[data-testid="stFileUploaderDropzone"]{{border:1.5px dashed var(--gold-line);border-radius:16px;background:#ffffff;padding:1.6rem}}
[data-testid="stFileUploaderDropzone"]:hover{{border-color:var(--gold);background:#ffffff}}
[data-testid="stFileUploaderDropzone"] button{{border-radius:12px;background:linear-gradient(180deg,{CRIMSON_HI},{CRIMSON});border:1px solid #c0485f;color:#fff}}

/* ---------- brand header (hero) ---------- */
.hero{{position:relative;overflow:hidden;border-radius:26px;border:1px solid var(--gold-line);padding:2.1rem 2.4rem 2rem;min-height:210px;
 background:radial-gradient(520px 260px at 82% 40%,#f7e7d3 0%,transparent 70%),linear-gradient(120deg,#ffffff 0%,#fdf9f4 60%,#faf1e8 100%);
 box-shadow:0 18px 44px #5a3a2226,inset 0 0 0 1px #00000008}}
.hero::after{{content:"";filter:invert(1) hue-rotate(180deg);position:absolute;inset:0 0 0 auto;width:52%;background:url("{_hero_uri()}") right center/cover no-repeat;
 -webkit-mask-image:linear-gradient(90deg,transparent 0,#000 38%);mask-image:linear-gradient(90deg,transparent 0,#000 38%);pointer-events:none}}
.hero>*{{position:relative;z-index:1}}
.hero .welcome{{font-family:var(--serif);font-size:1.7rem;font-weight:500;line-height:1.1;margin:0;color:var(--text)}}
.hero .title,.title{{font-family:var(--serif)!important;font-style:italic;font-weight:600;font-size:3.5rem;line-height:1.08;margin:.1rem 0 .35rem;letter-spacing:.3px;color:var(--text)}}
.title .arena{{color:var(--gold)}}
.hero .tag{{font-size:1.02rem;color:var(--text);margin:0;font-weight:500;letter-spacing:.2px}}
.hero .tag i{{font-style:normal;color:var(--gold);padding:0 .45rem}}
.st-key-connectors{{width:100%!important;display:flex;justify-content:flex-end;margin-top:.4rem}}
.st-key-connectors>div{{width:auto!important}}
.st-key-connectors button{{border-radius:999px!important;padding:.5rem 1.4rem;min-height:2.7rem;white-space:nowrap;background:linear-gradient(160deg,{CRIMSON_HI},{CRIMSON_DK})!important;border:2px solid var(--gold)!important;box-shadow:0 0 0 2px #d8a56e33,0 4px 12px #5a3a2226!important}}
.st-key-connectors button:hover{{border-color:var(--gold)}}
.st-key-connectors p{{font-size:1rem!important;font-weight:700!important;color:#fff!important}}
.pagehead{{display:flex;align-items:center;gap:1rem;border:1px solid var(--gold-line);border-radius:22px;padding:1.05rem 1.4rem;margin:0 0 .9rem;
 background:radial-gradient(420px 120px at 85% 0,#f7e7d9 0,transparent 70%),linear-gradient(120deg,#ffffff,#fcf7f1);box-shadow:0 12px 30px #5a3a221a}}
.pagehead .tile{{width:3.1rem;height:3.1rem;border-radius:14px;flex:none;display:grid;place-items:center;border:1px solid #7a2336;background:linear-gradient(160deg,{CRIMSON_HI},{CRIMSON_DK})}}
.pagehead .tile i{{width:1.5rem;height:1.5rem;background:#f0cc9d;-webkit-mask:{ICONS["stack"]} no-repeat center/contain;mask:{ICONS["stack"]} no-repeat center/contain}}
.pagehead h2{{font-family:var(--serif);font-size:1.9rem;font-weight:600;margin:0;line-height:1.15;color:var(--text)}}
.pagehead p{{margin:.1rem 0 0;color:var(--muted);font-size:.95rem}}

/* ---------- three-step progress bar ---------- */
.steps{{display:flex;align-items:center;gap:1rem;border:1px solid var(--gold-line);border-radius:18px;padding:.85rem 1.3rem;margin:0 0 1.1rem;background:#ffffff}}
.steps .step{{display:flex;align-items:center;gap:.8rem;flex:none}}
.steps .dot{{width:2.2rem;height:2.2rem;border-radius:50%;display:grid;place-items:center;font-family:var(--serif);font-weight:600;font-size:1.05rem;
 border:1.5px solid var(--gold);color:var(--gold-hi);background:#ffffff}}
.steps .on .dot,.steps .done .dot{{background:linear-gradient(160deg,{CRIMSON_HI},{CRIMSON_DK});border-color:#c0485f;color:#fff;box-shadow:0 0 0 4px #8c1a2d33}}
.steps b{{display:block;font-size:.95rem;color:var(--gold-hi);font-weight:600}}
.steps small{{display:block;font-size:.78rem;color:var(--muted)!important}}
.steps .bar{{flex:1;height:1px;background:linear-gradient(90deg,transparent,var(--gold-line),transparent);min-width:1.5rem}}

/* ---------- section number badges on card headings ---------- */
.secnum{{display:inline-grid;place-items:center;width:2rem;height:2rem;border-radius:9px;margin-right:.6rem;background:linear-gradient(160deg,{CRIMSON_HI},{CRIMSON_DK});
 border:1px solid #7a2336;font-family:var(--serif);font-size:1rem;color:#fff;vertical-align:middle}}

/* ---------- game page: pipeline stages, status chips, result cards ---------- */
.pipe{{display:flex;align-items:center;gap:12px;margin:6px 0 16px;flex-wrap:wrap}}
.stage{{padding:14px 26px;border-radius:14px;border:1px solid var(--gold-line)!important;background:linear-gradient(160deg,#ffffff,#fdf8f3);
 font-weight:700;letter-spacing:.14em;font-size:.85rem;color:var(--text)}}
.arrow{{color:var(--gold);opacity:.8;font-size:1.3rem}}
.stage.bad{{border-color:var(--bad)!important;box-shadow:0 0 0 1px #e5484d55,0 10px 26px #e5484d33}}
.stage.good{{border-color:var(--ok)!important;box-shadow:0 0 0 1px #52b36e55,0 10px 26px #52b36e33}}
.panic{{padding:10px 16px;border-radius:12px;background:#fdecee;border:1px solid var(--bad);color:#a3121f;font-weight:700;letter-spacing:.06em;animation:blink 1s infinite}}
@keyframes blink{{50%{{opacity:.55}}}}
@media (prefers-reduced-motion:reduce){{.panic{{animation:none}}}}
.card{{border-left:3px solid var(--gold-line);padding:10px 14px;margin:8px 0;background:linear-gradient(90deg,#ffffff,#fdf8f3 70%)!important;border-radius:12px;border-top:1px solid var(--line);border-right:1px solid var(--line);border-bottom:1px solid var(--line)}}
.card.good{{border-left-color:var(--ok)}}.card.ok{{border-left-color:var(--warn)}}.card.miss{{border-left-color:var(--bad)}}
.rose-badge{{border-color:var(--gold)!important;color:var(--gold-hi)!important;background:#d8a56e1a!important;letter-spacing:.02em}}
[class*="st-key-rose_"]{{border:1px solid var(--gold-line)!important;background:linear-gradient(160deg,#ffffff,#fdf8f3)!important;box-shadow:0 8px 24px #5a3a221a!important;border-radius:16px!important}}

/* ---------- copilot ---------- */
.st-key-bot_toggle button{{border:1px solid var(--gold)!important;background-color:#ffffff!important;box-shadow:0 10px 28px #5a3a2226,0 0 0 4px #8c1a2d33!important}}
.st-key-copilot_panel{{background:linear-gradient(180deg,#ffffff,#fbf6f0)!important;border:1px solid var(--gold-line)!important;box-shadow:0 20px 50px #5a3a2233!important}}
[data-testid="stChatMessage"]{{background:#ffffff;border:1px solid var(--line);border-radius:14px}}
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarAssistant"]){{border:1px solid var(--gold-line)!important;background:#fdf6ee!important;box-shadow:none!important}}

/* ---------- small screens ---------- */
@media (max-width:900px){{
 .hero{{padding:1.4rem 1.3rem}}.hero::after{{opacity:.35;width:100%}}.hero .title,.title{{font-size:2.5rem}}.hero .welcome{{font-size:1.3rem}}
 .steps{{flex-wrap:wrap}}.steps .bar{{display:none}}
}}
</style>"""


def apply():
    st.markdown(css(), unsafe_allow_html=True)


# ---------------------------------------------------------------------------------------------------------------------
def hero():
    """Welcome banner used on the game and scoreboard pages."""
    return ('<div class="hero"><p class="welcome">Welcome to</p>'
            '<p class="title">Pipeline<span class="arena">Arena</span></p>'
            '<p class="tag">Clean<i>&bull;</i>Analyze<i>&bull;</i>Transform<i>&mdash;</i>Build Better Pipelines</p></div>')


def clean_banner():
    """Artwork banner for the Clean my data page. Falls back to the text header if the image is missing."""
    try:
        with open(os.path.join(HERE, "assets", "clean_banner.jpg"), "rb") as f:
            uri = "data:image/jpeg;base64," + base64.b64encode(f.read()).decode()
    except OSError:
        return page_header("Clean My Data", "Remove errors, handle missing values and get quality data for your pipeline.")
    return (f'<img src="{uri}" alt="Clean My Data. Remove errors, handle missing values and get quality data for your pipeline." '
            'style="width:100%;display:block;border-radius:22px;margin:0 0 .9rem;filter:invert(1) hue-rotate(180deg)">')


def page_header(title, subtitle):
    return (f'<div class="pagehead"><div class="tile"><i></i></div><div><h2>{title}</h2><p>{subtitle}</p></div></div>')


STEPS = (("Choose Data", "Select the type of data."), ("Load Data", "Upload or use sample data."),
         ("Clean &amp; Review", "Fix issues and get a clean dataset."))


def stepper(current=0):
    """Three-step bar. Steps before `current` are marked done, `current` is highlighted, later steps are outlined."""
    out = []
    for i, (name, hint) in enumerate(STEPS):
        cls = "done" if i < current else ("on" if i == current else "")
        out.append(f'<div class="step {cls}"><span class="dot">{i + 1}</span><div><b>{name}</b><small>{hint}</small></div></div>')
    return '<div class="steps">' + '<span class="bar"></span>'.join(out) + "</div>"


def section(number, title):
    return f'<h3><span class="secnum">{number}</span>{title}</h3>'
