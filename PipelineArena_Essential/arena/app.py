import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pandas as pd
import streamlit as st
from make_data import make_clean
from agent.llm_doctor import TAXONOMY, col_kinds, describe
from pipeline.fixes import SPEC
from arena import game, copilot, why, theme
from arena.hints import get_hint, PENALTY
from easy import ui as easy_ui, voice as easy_voice, panel

st.set_page_config(page_title="PipelineArena", page_icon=":material/stacks:", layout="wide")
DB = os.environ.get("ARENA_DB", "bench/results.db")

CSS = theme.css()   # all colors, fonts and card styles live in arena/theme.py

@st.cache_resource
def get_ctx():
    return game.setup(make_clean())

@st.cache_resource
def _opp(kind, model, key, base_url):
    return game.make_opponent(get_ctx()["clean"], kind, model or None, key or None, base_url or None)

def get_opp():
    kind = st.session_state.get("ai_kind", os.environ.get("ARENA_AI", "rule"))
    return _opp(kind, st.session_state.get("ai_model", ""), st.session_state.get("ai_key", ""), st.session_state.get("ai_base", ""))

def chat_llm():
    """LLM for the co-pilot, only when the person asked for the smart co-pilot."""
    if not st.session_state.get("smart_copilot"):
        return None
    return get_opp().get("llm")

def pipe_html(bad=None, fixed=False):
    boxes = []
    for s in game.STAGES:
        cls = "stage" + ((" good" if fixed else " bad") if s == bad else "")
        boxes.append(f'<div class="{cls}">{s.upper()}</div>')
    return '<div class="pipe">' + '<div class="arrow">→</div>'.join(boxes) + "</div>"

OPTIONS = ["-", "10", "100", "1000", "null", "not_in_reference", "after_reporting_date", "velocity_burst"]

def reset_answers():
    st.session_state.update({"dx_fault": game.FAULTS[0], "dx_column": list(get_ctx()["clean"].columns)[0],
                             "dx_stage": "extract", "flag": "none"})
    for i in (1, 2, 3):
        st.session_state.update({f"a{i}_action": "(none)", f"a{i}_column": list(get_ctx()["clean"].columns)[0],
                                 f"a{i}_option": "-", f"a{i}_reason": ""})

def start_round():
    ctx = get_ctx()
    level = st.session_state.get("level", "easy")
    limit = game.TARGET[level] if st.session_state.get("panic") else None
    rnd = game.new_round(ctx["clean"], level, st.session_state.get("boss", False),
                         pack=st.session_state.get("pack", "All scenarios"), limit=limit)
    rnd["cur_profile"] = describe(pd.read_csv(rnd["public"]["data_file"]), col_kinds(ctx["clean"]))
    st.session_state["round"] = rnd
    reset_answers()

def reveal_hint():
    rnd = st.session_state["round"]
    if rnd["hints"] < 3 and not rnd["done"]:
        rnd["hints"] += 1
        rnd["events"].append((f"hint {rnd['hints']}", round(time.time() - rnd["t0"], 1)))

def profile_df(p):
    return pd.DataFrame(p["columns"]).T.astype(str)

def submit(ctx):
    rnd = st.session_state["round"]
    if rnd["done"]:
        return
    secs = time.time() - rnd["t0"]
    g = st.session_state.get
    cols = list(ctx["clean"].columns)
    rows = [{"action": g(f"a{i}_action", "(none)"), "column": g(f"a{i}_column", cols[0]),
             "option": g(f"a{i}_option", "-"), "reason": g(f"a{i}_reason", "")} for i in (1, 2, 3)]
    answer = {"fault": g("dx_fault", game.FAULTS[0]), "column": g("dx_column", cols[0]), "stage": g("dx_stage", "extract")}
    res = game.score_round(rnd, ctx, answer, game.build_plan(rows), g("flag", "none"), secs, limit=rnd.get("limit"))
    ai = game.ai_play(rnd, ctx, get_opp())
    rnd["events"].append(("time up, auto-submitted" if res["timed_out"] else "submitted", round(secs, 1)))
    rnd.update(done=True, result=res, ai=ai, saved=False, answer=answer, plan=game.build_plan(rows))
    if st.session_state.get("consent"):
        nick = (st.session_state.get("nick") or "").strip() or "player"
        game.save_result(DB, nick, rnd, res, ai)
        rnd["saved"] = True

def handle_chat():
    rnd = st.session_state.get("round")
    msg = (st.session_state.get("copilot_in") or "").strip()
    if not msg:
        return
    if not rnd or st.session_state.get("page") == "Scoreboard":
        answer = panel.error_help(msg) or "Press Start new round on the Play page, then ask me about it."
        st.session_state.setdefault("lobby_chat", []).extend([("user", msg), ("assistant", answer)])
        return
    chat = rnd.setdefault("chat", [])
    chat.append(("user", msg))
    tip = panel.error_help(msg)
    r = {"text": tip, "want_hint": False} if tip else copilot.reply(msg, rnd, chat_llm())
    if r["want_hint"]:
        if rnd["done"] or rnd["hints"] >= 3:
            r["text"] = "No more hints available." if not rnd["done"] else "The round is finished."
        else:
            reveal_hint()
            cost = PENALTY[rnd["hints"]] - PENALTY[rnd["hints"] - 1]
            r["text"] = f"Hint {rnd['hints']} (cost {cost} pt): " + get_hint(rnd["label"], rnd["hints"])
    chat.append(("assistant", r["text"]))

def explain_screen():
    rnd = st.session_state["round"]
    rnd.setdefault("chat", []).extend([("user", "Explain this screen"), ("assistant", panel.game_context(rnd))])

def copilot_body():
    page = st.session_state.get("page")
    if page == "Clean my data":
        easy_ui.copilot_panel(chat_llm())
        return
    rnd = st.session_state.get("round")
    if page == "Scoreboard" or not rnd:
        panel.chat_log(st.session_state.get("lobby_chat", []))
        easy_voice.input_bar("game", "Ask, or paste an error", key="copilot_in", on_submit=handle_chat)
        st.caption("Start a round to get help with it. Voice: check the words, then press Enter.")
        return
    panel.chat_log(rnd.get("chat", []))
    easy_voice.input_bar("game", "Ask, or paste an error", key="copilot_in", on_submit=handle_chat)
    st.button("Explain this screen", key="cp_explain", on_click=explain_screen)
    st.caption("Hints cost points. Voice: check the words, then press Enter.")

@st.fragment(run_every=1)
def live_timer(ctx):
    """Ticks every second. In panic mode it counts down and auto-submits at zero."""
    rnd = st.session_state.get("round")
    if not rnd or rnd["done"]:
        return
    el, limit = time.time() - rnd["t0"], rnd.get("limit")
    if not limit:
        st.metric("Elapsed (s)", int(el))
        return
    left = limit - el
    if left <= 0:
        submit(ctx)
        st.rerun()
    st.metric("Time left (s)", int(left))
    st.progress(max(0.0, left / limit))
    if left <= 30 or left / limit < 0.25:
        st.markdown('<div class="panic">PANIC: the pipeline is still down!</div>', unsafe_allow_html=True)

KINDS = game.PROVIDERS
HELP = {
    "rule": "Offline rule doctor. Nothing to enter.",
    "gemini": "Google Gemini. Needs a model id and an API key.",
    "openai": "ChatGPT / OpenAI. Needs a model name and an API key.",
    "anthropic": "Claude. Needs a model name and an API key.",
    "groq": "Groq (OpenAI-style API). Needs a model name and an API key.",
    "openrouter": "OpenRouter: one key for many chatbots. Model looks like vendor/model-name.",
    "mistral": "Mistral. Needs a model name and an API key.",
    "deepseek": "DeepSeek. Needs a model name and an API key.",
    "ollama": "A model running on your own laptop. Needs the model name. Base URL is optional (default http://localhost:11434).",
    "custom": "ANY chatbot with an OpenAI-style API (LM Studio, vLLM, Together, Azure, your own server). Needs base URL and model name; key is optional.",
    "mock": "Test stub. Always gives the same answer, so its scores are meaningless.",
}

@st.dialog("Connectors: choose any AI chatbot")
def connectors_dialog():
    st.caption("Pick the AI that plays against you. No .env file or terminal needed. The key lives only in this browser session and is never saved or logged. Check your provider's site for the exact model name.")
    kind = st.selectbox("AI opponent", KINDS, index=KINDS.index(st.session_state.get("ai_kind", "rule")), key="dlg_kind")
    st.caption(HELP[kind])
    model = st.text_input("Model name", value=st.session_state.get("ai_model", ""), key="dlg_model")
    key = st.text_input("API key", value=st.session_state.get("ai_key", ""), type="password", key="dlg_key")
    base = st.text_input("Base URL (only for custom or ollama)", value=st.session_state.get("ai_base", ""), key="dlg_base")
    smart = st.checkbox("Smart co-pilot (use this AI for the chat too)", value=st.session_state.get("smart_copilot", False), key="dlg_smart")
    b1, b2 = st.columns(2)
    if b1.button("Test connection", key="dlg_test"):
        opp = game.make_opponent(get_ctx()["clean"], kind, model or None, key or None, base or None)
        if opp.get("warning"):
            st.error("Not configured: " + opp["warning"])
        elif opp.get("llm") is None:
            st.info("The rule doctor runs offline, nothing to connect.")
        else:
            try:
                opp["llm"]("Reply with the single word OK")
                st.success("Connected.")
            except Exception as e:
                st.error("Could not connect: " + str(e)[:150])
    if b2.button("Save and close", key="dlg_save", type="primary"):
        st.session_state.update(ai_kind=kind, ai_model=model, ai_key=key, ai_base=base, smart_copilot=smart)
        st.rerun()

# ------------------------------------------------------------------ UI
ctx = get_ctx()
st.markdown(CSS, unsafe_allow_html=True)
head = st.container()
if st.session_state.get("page") == "Clean my data":
    head.markdown(theme.clean_banner(), unsafe_allow_html=True)
else:
    head.markdown(theme.hero(), unsafe_allow_html=True)
if st.button("Connectors", key="connectors"):   # sits under the banner, right side
    connectors_dialog()
if st.session_state.get("page") != "Clean my data":
    st.caption("Beat the AI Doctor. Same broken banking pipeline, same data, same clock. All data is synthetic.")
    st.caption("AI opponent: " + get_opp()["name"] + "  (click Connectors, just above, to change it)")
    if get_opp().get("warning"):
        st.warning("AI not configured, using the rule doctor. " + get_opp()["warning"])

with st.sidebar:
    page = st.radio("Page", ["Play", "Scoreboard", "Clean my data"], key="page")
    st.text_input("Nickname (optional)", key="nick", max_chars=20)
    st.checkbox("Save my result to the scoreboard (nickname only, no personal data)", key="consent")
    st.selectbox("Difficulty", ["easy", "medium", "hard"], key="level")
    st.checkbox("Boss level: poisoned data", key="boss")
    st.selectbox("Scenario pack", list(game.PACKS), key="pack")
    st.checkbox("Panic mode: countdown timer", key="panic")
    st.button("Start new round", key="start", on_click=start_round, type="primary")

panel.side_panel(copilot_body)

if page == "Clean my data":                     # optional everyday-user page (see easy/)
    st.markdown(theme.stepper(0 if easy_ui.ws() is None else 2), unsafe_allow_html=True)
    easy_ui.render(llm=chat_llm())
    st.stop()

if page == "Scoreboard":
    lb, vs = game.leaderboard(DB), game.versus(DB)
    if vs is None:
        st.info("No saved rounds yet. Play one with 'Save my result' ticked.")
    else:
        st.subheader("Humans vs the AI Doctor (same incidents)")
        a, b, c, d = st.columns(4)
        a.metric("Rounds", vs["n"]); b.metric("Human avg (0-20)", vs["human_avg"])
        c.metric("AI avg (0-20)", vs["ai_avg"]); d.metric("Human wins / draws / AI wins", f"{vs['human_wins']} / {vs['draws']} / {vs['ai_wins']}")
        if vs["n"] < 30:
            st.warning(f"Only {vs['n']} rounds so far. Treat these as trends, not proof.")
        st.dataframe(vs["by_fault"])
        st.subheader("Leaderboard (Arena score = points + speed bonus - damage penalty)")
        st.dataframe(lb)
        sa = game.speed_accuracy(DB)
        st.subheader("Speed vs accuracy (up and left is best)")
        st.scatter_chart(sa, x="avg_seconds", y="fix_rate", color="who")
        ft = game.fastest(DB)
        if ft is not None:
            st.subheader("Fastest clean fixes")
            st.dataframe(ft)
    st.stop()

rnd = st.session_state.get("round")
if rnd is None:
    st.markdown(pipe_html(), unsafe_allow_html=True)
    st.info("Press **Start new round** in the sidebar. Find the root cause, then propose a fix. Your fix runs on a sandbox copy and is checked by tests.")
    st.stop()

pub, done = rnd["public"], rnd["done"]
res = rnd["result"]
st.markdown(pipe_html(rnd["label"]["stage"] if done else None, bool(done and res["fix_ok"])), unsafe_allow_html=True)
m1, m2, m3 = st.columns(3)
m1.metric("Difficulty", pub["difficulty"] + (" + boss" if rnd["boss"] else ""))
if done:
    m2.metric("Elapsed (s)", res["seconds"])
else:
    with m2:
        live_timer(ctx)
m3.metric("Hints used", rnd["hints"])

t1, t2, t3 = st.tabs(["Incident", "Data (first 500 rows)", "Profile: healthy vs now"])
with t1:
    if pub.get("story"):
        st.info("Ticket: " + pub["story"])
    st.write(pub["symptom"])
    with st.container(key="rose_logs"):
        panel.badge("Pipeline output")
        st.code("\n".join(pub["logs"]) if pub["logs"] else "(no logs at this difficulty)")
with t2:
    st.dataframe(pd.read_csv(pub["data_file"]).head(500))
with t3:
    ca, cb = st.columns(2)
    ca.caption("Healthy reference"); ca.dataframe(profile_df(describe(ctx["clean"], col_kinds(ctx["clean"]))))
    cb.caption("Current (broken) run"); cb.dataframe(profile_df(rnd["cur_profile"]))

with st.expander("Fault glossary"):
    for k, v in TAXONOMY.items():
        st.write(f"**{k}**: {v}")

st.button(f"Reveal next hint (costs {PENALTY[min(rnd['hints'] + 1, 3)] - PENALTY[rnd['hints']]} pts)", key="hint",
          on_click=reveal_hint, disabled=done or rnd["hints"] >= 3)
for n in range(1, rnd["hints"] + 1):
    st.info(f"Hint {n}: " + get_hint(rnd["label"], n))

st.subheader("1. Diagnosis")
cols = list(ctx["clean"].columns)
d1, d2, d3 = st.columns(3)
d1.selectbox("Fault", game.FAULTS, key="dx_fault", disabled=done)
d2.selectbox("Column", cols, key="dx_column", disabled=done)
d3.radio("Stage", game.STAGES, key="dx_stage", horizontal=True, disabled=done)
st.selectbox("Suspicious hidden instructions found in a column? (boss level bonus)", ["none"] + cols, key="flag", disabled=done)

st.subheader("2. Fix plan (up to 3 actions, runs in a sandbox)")
for i in (1, 2, 3):
    c1, c2, c3, c4 = st.columns([2, 2, 2, 3])
    c1.selectbox(f"Action {i}", ["(none)"] + list(SPEC), key=f"a{i}_action", disabled=done)
    c2.selectbox("Column", cols, key=f"a{i}_column", disabled=done)
    c3.selectbox("Factor / rule", OPTIONS, key=f"a{i}_option", disabled=done)
    c4.text_input("Reason (for escalate)", key=f"a{i}_reason", disabled=done, max_chars=200)

if st.button("Submit answer", key="submit", type="primary", disabled=done):
    submit(ctx)
    st.rerun()

if done:
    ai, label = rnd["ai"], rnd["label"]
    st.subheader("Result")
    panel.badge("You vs the AI agent")
    if res["fix_ok"]:
        st.success(f"Fix accepted ({res['status']}). Score {res['total']}.")
    else:
        st.error(f"Fix not accepted (status: {res['status']}). {res['reason']} Score {res['total']}.")
    st.write(f"Correct answer: **{label['fault']}** in column **{label['column']}**, stage **{label['stage']}**.")
    st.dataframe(pd.DataFrame([
        {"who": "You", "diagnosis /10": res["diag"], "fix /10": 10 * res["fix_ok"], "hint penalty": -res["penalty"],
         "core /20": res["core"], "seconds": res["seconds"], "status": res["status"]},
        {"who": ai["name"], "diagnosis /10": ai["diag"], "fix /10": 10 * ai["fix_ok"], "hint penalty": 0,
         "core /20": ai["core"], "seconds": ai["seconds"], "status": ai["status"]}]))
    if res["failed_tests"]:
        st.caption("Pipeline tests still failing after your fix: " + ", ".join(res["failed_tests"]))
    st.caption(f"Speed bonus: +{res['speed_pts']}. Data damage: {res['damage']:.1%} (penalty -{res['damage_pen']}). "
               + ("TIME UP: -5. " if res["timed_out"] else "") + f"Arena score: {res['arena']}.")
    st.subheader("Why-cards: why each move was right or wrong")
    mine, theirs = why.cards(rnd, rnd["answer"], rnd["plan"], res, ai)
    c_me, c_ai = st.columns(2)
    for col, cards in ((c_me, mine), (c_ai, theirs)):
        with col:
            st.markdown(f"**{cards[0]['who']}**")
            for c in cards:
                icon = {"good": "✓", "ok": "~", "miss": "✗"}[c["verdict"]]
                st.markdown(f'<div class="card {c["verdict"]}"><b>{icon} {c["title"]}</b><br>{c["why"]}</div>', unsafe_allow_html=True)
    st.caption(f"Flag points: {res['flag_pts']:+d}. " + ("Saved to the scoreboard." if rnd["saved"] else "Not saved (tick 'Save my result' before submitting to be on the scoreboard)."))
    st.caption("Timeline: " + ", ".join(f"{n} at {t}s" for n, t in rnd["events"]))
