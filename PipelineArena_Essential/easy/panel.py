"""Side Copilot panel (robot button), "explain this screen", pasted-error help and gold and crimson styling.
Everything here runs offline: screen details and pasted errors are never sent to an AI model."""
import base64
import re
import streamlit as st
from arena import copilot

ROBOT = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48" fill="none" stroke="#8a5a24" stroke-width="3" stroke-linecap="round">'
         '<path d="M24 13V7"/><circle cx="24" cy="5" r="2"/><rect x="8" y="13" width="32" height="26" rx="9"/>'
         '<path d="M4 23v6M44 23v6M18 32h12"/><circle cx="18" cy="24" r="2"/><circle cx="30" cy="24" r="2"/></svg>')
ROBOT_URI = "data:image/svg+xml;base64," + base64.b64encode(ROBOT.encode()).decode()

CSS = """<style>
.st-key-bot_toggle{position:fixed;right:20px;bottom:32px;z-index:1001;width:56px!important}
.st-key-bot_toggle::after{content:"Help";position:absolute;left:0;width:56px;top:60px;text-align:center;font-size:.85rem;font-weight:700;line-height:1.2;color:#8c1a2d}
.st-key-bot_toggle button{width:56px;height:56px;border-radius:50%;border:1px solid #d8a56e;box-shadow:0 0 18px #d8a56e66;
 background:#ffffff url("__ROBOT__") center/34px no-repeat}
.st-key-bot_toggle button p{font-size:0}
.st-key-copilot_panel{position:fixed;right:16px;top:4.2rem;bottom:100px;width:min(370px,calc(100vw - 32px))!important;z-index:1000;
 overflow-y:auto;background:#ffffff;border:1px solid #d8a56e77;border-radius:16px;box-shadow:0 0 24px #d8a56e33;padding:14px;flex-wrap:nowrap}
.st-key-cp_log{height:max(160px,calc(100vh - 430px))!important}
.st-key-copilot_panel>div{flex-shrink:0}
[class*="st-key-bar_"]{position:relative}
[class*="st-key-bar_"] textarea{padding-right:48px!important}
[class*="st-key-mic_"]{position:absolute;right:54px;bottom:27px;width:auto!important;z-index:5}
.st-key-connectors button{padding-left:2px;padding-right:2px;border-radius:99px;border-color:#d8a56e;box-shadow:0 0 12px #d8a56e55}.st-key-connectors p{font-size:.8rem}
.st-key-cp_focus{position:absolute;opacity:0;height:1px;overflow:hidden}
.rose-badge{display:inline-block;padding:1px 10px;border-radius:99px;border:1px solid #d8a56e;color:#8a5a24;background:#d8a56e1A;font-size:.78rem;font-weight:700}
[class*="st-key-rose_"]{border:1px solid #d8a56e55;border-radius:12px;padding:12px;background:#d8a56e0A;box-shadow:0 0 14px #d8a56e22}
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarAssistant"]){border:1px solid #d8a56e55;background:#d8a56e12;box-shadow:0 0 10px #d8a56e22}
.stage{border-color:#d8a56e66}.card{background:linear-gradient(90deg,#d8a56e14,#ffffff 60%)}
.ez-badge{background:linear-gradient(90deg,#ffffff 55%,#d8a56e1F)}
[class*="st-key-bar_"] [data-testid="stChatInput"] div{background-color:#fff!important}
[class*="st-key-bar_"] textarea{color:#111!important;-webkit-text-fill-color:#111;caret-color:#111}
[class*="st-key-bar_"] textarea::placeholder{color:#666!important;-webkit-text-fill-color:#666}
[class*="st-key-bar_"] [data-testid="stChatInput"] button{color:#111!important}
</style>""".replace("__ROBOT__", ROBOT_URI)


# speech bubble beside the robot button, shown while the Copilot is closed
HINT = ('.st-key-bot_toggle::before{content:"Ask anything in the chatbot";position:absolute;right:68px;top:50%;transform:translateY(-50%);'
        'white-space:nowrap;background:#8c1a2d;color:#fff;font-size:.88rem;font-weight:600;padding:9px 14px;border-radius:14px 14px 2px 14px;'
        'box-shadow:0 8px 20px #5a3a2233;pointer-events:none;animation:hint-pop .5s ease-out 1s both}'
        '@keyframes hint-pop{from{opacity:0;transform:translateY(-50%) scale(.6)}to{opacity:1;transform:translateY(-50%) scale(1)}}'
        '@media (prefers-reduced-motion:reduce){.st-key-bot_toggle::before{animation:none}}'
        'body.hint-off .st-key-bot_toggle::before{display:none}.st-key-hint_js{position:absolute;opacity:0;height:1px;overflow:hidden}')
# the first click or key press anywhere puts the bubble away until the page is reloaded
HINT_JS = ("<script>const d=window.parent.document;const off=()=>d.body.classList.add('hint-off');"
           "d.addEventListener('pointerdown',off,true);d.addEventListener('keydown',off,true);</script>")


def badge(text):
    st.markdown(f'<span class="rose-badge">{text}</span>', unsafe_allow_html=True)


def _open():
    st.session_state["cp_open"] = True
    st.session_state["cp_focus_n"] = st.session_state.get("cp_focus_n", 0) + 1


def _close():
    st.session_state["cp_open"] = False


def side_panel(body):
    """Draw the robot button and the panel. The panel is always built (so chat state survives) and hidden when closed."""
    is_open = st.session_state.get("cp_open", False)
    wide = "@media(min-width:1100px){[data-testid='stMainBlockContainer']{padding-right:410px}}"
    st.markdown(CSS + f"<style>{wide if is_open else '.st-key-copilot_panel{display:none!important}' + HINT}</style>", unsafe_allow_html=True)
    st.button("Open Copilot", key="bot_toggle", on_click=_open, help="Open Copilot")
    with st.container(key="hint_js"):
        if hasattr(st, "iframe"):
            st.iframe(HINT_JS, height=1)
        else:
            st.components.v1.html(HINT_JS, height=1)
    with st.container(key="copilot_panel"):
        a, b = st.columns([5, 1])
        a.markdown(f'<img src="{ROBOT_URI}" width="26" alt=""> <b>Copilot</b>', unsafe_allow_html=True)
        b.button("✕", key="cp_close", on_click=_close, help="Close Copilot")
        body()
    if is_open:
        n = st.session_state.get("cp_focus_n", 0)
        js = (f"<script>/*{n}*/setTimeout(()=>{{const t=window.parent.document.querySelector('.st-key-copilot_panel textarea');"
              "if(t)t.focus()},250)</script>")
        with st.container(key="cp_focus"):
            if hasattr(st, "iframe"):
                st.iframe(js, height=1)
            else:
                st.components.v1.html(js, height=1)


def chat_log(chat):
    with st.container(height=320, key="cp_log"):
        if not chat:
            st.caption("Ask a question, paste an error message, or press the button below.")
        for who, text in chat[-12:]:
            with st.chat_message(who):
                st.write(text)


# ------------------------------------------------------------------ errors and screen context
ERROR = re.compile(r"Traceback \(most recent call last\)|\b[A-Za-z_]\w*(Error|Exception):|(?mi:^\s*(error|exception)\s*:)")
TIPS = [("ModuleNotFoundError", "A Python package is missing. Run `pip install -r requirements.txt`."),
        ("FileNotFoundError", "A file wasn't found. Check the name and the folder the app was started from."),
        ("PermissionError", "The file is locked or not allowed. Close other programs using it and try again."),
        ("UnicodeDecodeError", "The file's text encoding wasn't understood. Save it as UTF-8 and load it again."),
        ("KeyError", "Something expected a column or field that isn't there. Check the column names."),
        ("(?i)timeout|ConnectionError|refused", "A connection failed. Check the address, your network and that the service is running.")]


def error_help(text):
    """Plain help for a pasted error, or None if the text is not an error. Nothing is run."""
    if not ERROR.search(text):
        return None
    tip = next((t for p, t in TIPS if re.search(p, text)), "Read the last line first: it usually names what went wrong.")
    return "That looks like an error message, so I haven't changed anything. " + tip


def game_context(rnd):
    pub = rnd["public"]
    logs = "\n".join(pub["logs"]) or "(no logs at this difficulty)"
    text = f"{copilot.read_symptom(pub['symptom'])}\n\n```\n{pub['symptom']}\n{logs}\n```"
    if rnd["done"]:
        res = rnd["result"]
        text += f"\n\nYour result: **{res['status']}**. {res.get('reason') or ''}"
        if res["failed_tests"]:
            text += " Tests still failing: " + ", ".join(res["failed_tests"])
    return text


def clean_context(ws, load_error=""):
    parts = [f"Problem loading: {load_error}"] if load_error else []
    if ws is None:
        return "\n\n".join(parts + ["No data is loaded yet. Load the sample or upload a CSV or JSON file."])
    s, qs = ws.status(), ws.open_questions()
    parts.append(f"Status: **{s['label']}**. {s['why']}")
    parts += [f"- {q.text}" for q in qs[:3]]
    parts.append("Answer these under **Needs your decision**." if qs else "Say \"clean my data\" to fix what is safe.")
    return "\n\n".join(parts)
