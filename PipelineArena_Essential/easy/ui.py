"""The "Clean my data" page. Plain words only: no technical terms on screen.

Call `render(llm=None)` from a Streamlit app. All state lives in st.session_state under keys that start with "ez_",
so it can never clash with the game page.
"""
import os

import pandas as pd
import streamlit as st

from easy import assistant, connectors, exporter, mydb, panel, profiles, sandbox, upload, voice
from easy.profiles import DEFAULT_PROFILE, PROFILES
from easy.workspace import Workspace

DATE_STYLES = {"Work it out from the data (recommended)": "auto", "Day first, like 31/12/2026": "day", "Month first, like 12/31/2026": "month"}
SAVE_DIR = os.environ.get("ARENA_CLEAN_DIR", "data/cleaned")

CSS = """<style>
.ez-badge{padding:16px 20px;border-radius:16px;border:1px solid #d9bd9c;background:linear-gradient(160deg,#ffffff,#fdf8f3);margin:6px 0 12px}
.ez-badge b{font-family:'Playfair Display',Georgia,serif;font-size:1.3rem;font-weight:600}
.ez-dot{display:inline-block;width:.7rem;height:.7rem;border-radius:50%;margin-right:.5rem;background:currentColor;vertical-align:baseline}
.ez-good{border-color:#3f7f53;box-shadow:inset 3px 0 0 #52b36e}.ez-good .ez-dot{color:#52b36e}
.ez-warn{border-color:#8a6a35;box-shadow:inset 3px 0 0 #e0a84f}.ez-warn .ez-dot{color:#e0a84f}
.ez-bad{border-color:#8d3039;box-shadow:inset 3px 0 0 #e5484d}.ez-bad .ez-dot{color:#e5484d}
</style>"""
ICON = {k: '<span class="ez-dot"></span>' for k in ("good", "warn", "bad")}
SUGGEST_LABEL = {"skip": "Skip", "hold": "Hold aside", "review": "Let me review"}


# ------------------------------------------------------------------ state helpers
def _wide():
    """Full-width option that works on old and new Streamlit versions."""
    import inspect
    return {"width": "stretch"} if "width" in inspect.signature(st.button).parameters else {"use_container_width": True}


def S():
    return st.session_state


def ws():
    return S().get("ez_ws")


def say(text):
    S()["ez_last"] = text


def _clear_workspace():
    old = S().get("ez_sandbox")
    if old:
        old.destroy()
    S().update(ez_ws=None, ez_sandbox=None, ez_chat=[], ez_last="")


def _start(df, source, row_offset, raw=None, notes=(), pii=(), auto_profile=True):
    """Create a fresh workspace (and, in practice mode, a private folder that holds a copy of the original)."""
    old = S().get("ez_sandbox")
    if old:
        old.destroy()
    box = sandbox.Sandbox() if S().get("ez_sandbox_on", True) else None
    if box is not None:
        box.write("original_copy.csv", raw if raw else exporter._csv_bytes(df))
    key = profiles.suggest_profile(df) if auto_profile else S().get("ez_profile", DEFAULT_PROFILE)
    S()["ez_profile"] = key
    S()["ez_ws"] = Workspace(df, key, source=source, row_offset=row_offset,
                             date_order=DATE_STYLES.get(S().get("ez_date_style"), "auto"))
    S().update(ez_sandbox=box, ez_chat=[], ez_load_notes=list(notes), ez_load_pii=list(pii))
    say(f"Loaded {len(df):,} rows from {source}. Press **Check & fix errors** to start, or tell the Copilot what you want.")


def _load_sample():
    key = S().get("ez_profile", DEFAULT_PROFILE)
    _start(profiles.make_sample(key), "sample data", 2, auto_profile=False)
    S()["ez_load_error"] = ""


def _on_upload():
    f = S().get("ez_file")
    if f is None:
        return
    res = upload.load_file(f.name, f.getvalue())
    if not res.ok:
        S()["ez_load_error"] = res.error
        return
    S()["ez_load_error"] = ""
    _start(res.df, f.name, res.row_offset, res.raw, res.notes, res.pii)


def _load_db():
    try:
        res = connectors.read_table(S()["ez_db"], S()["ez_table"])
    except connectors.ConnectorError as e:
        S()["ez_load_error"] = str(e)
        return
    S()["ez_load_error"] = ""
    _start(res.df, f"database table {S()['ez_table']}", res.row_offset, None, res.notes, res.pii)


def _load_url():
    try:
        res = connectors.fetch_url(S().get("ez_url", ""))
    except connectors.ConnectorError as e:
        S()["ez_load_error"] = str(e)
        return
    S()["ez_load_error"] = ""
    _start(res.df, "approved web data", res.row_offset, res.raw, res.notes, res.pii)


def _on_profile():
    w = ws()
    if w:
        w.set_profile(S()["ez_profile"])
        say(f"Switched to {PROFILES[S()['ez_profile']].name}. I'll use its usual rules.")


def _on_date_style():
    w = ws()
    if w:
        w.set_date_order(DATE_STYLES[S()["ez_date_style"]])


def _run_quick(label):
    w = ws()
    res = assistant.run_actions(w, assistant.QUICK.get(label) or assistant.MORE[label])
    say("\n\n".join(res.messages))
    S().setdefault("ez_chat", []).extend([("user", label), ("assistant", S()["ez_last"])])


def _undo():
    w = ws()
    res = w.undo()
    say("\n\n".join(res.messages))


def _reset():
    w = ws()
    res = w.reset()
    box = S().get("ez_sandbox")
    if box:
        box.reset()
        box.write("original_copy.csv", exporter._csv_bytes(w.original))
    say("\n\n".join(res.messages))


def _decide(issue_id, choice):
    res = ws().decide(issue_id, choice)
    say("\n\n".join(res.messages))


def _chat():
    msg = (S().get("ez_copilot_in") or "").strip()
    if not msg:
        return
    reply = panel.error_help(msg) or assistant.handle(ws(), msg, S().get("ez_llm"))[0]
    S().setdefault("ez_chat", []).extend([("user", msg), ("assistant", reply)])
    say(reply)


def _numbered(df, w):
    out = df.copy()
    out.index = [w.row_number(i) for i in out.index]
    out.index.name = "Row"
    return out


def _details():
    kind = S().get("ez_my_kind", mydb.KINDS[0])
    if kind == "SQLite file":
        f = S().get("ez_my_file")
        return {"kind": kind, "file_bytes": f.getvalue() if f else None}
    return {"kind": kind, "secure": S().get("ez_my_secure", True),
            **{k: S().get(f"ez_my_{k}", "") for k in ("host", "port", "name", "user", "password")}}


def _my_connect():
    try:
        S()["ez_my_tables"] = mydb.tables(**_details())
        S()["ez_load_error"] = "" if S()["ez_my_tables"] else "Connected, but no tables were found."
    except connectors.ConnectorError as e:
        S()["ez_my_tables"], S()["ez_load_error"] = [], str(e)


def _my_load():
    table = S()["ez_my_table"]
    try:
        res = mydb.read(table, **_details())
    except connectors.ConnectorError as e:
        S()["ez_load_error"] = str(e)
        return
    S()["ez_load_error"] = ""
    _start(res.df, table, res.row_offset, res.raw, res.notes, res.pii)


def _forget_tables():
    S()["ez_my_tables"] = []


def _my_database():
    st.markdown("**Connect your database.** Enter your details, press **Connect**, then pick a table. It is only read, never changed.")
    kind = st.selectbox("Database type", mydb.KINDS, key="ez_my_kind", on_change=_forget_tables)
    if kind == "SQLite file":
        st.file_uploader("Choose your database file", type=["db", "sqlite", "sqlite3"], key="ez_my_file", on_change=_forget_tables)
    else:
        a, b = st.columns([3, 1])
        a.text_input("Server address", key="ez_my_host", on_change=_forget_tables)
        b.text_input("Port (optional)", key="ez_my_port")
        st.text_input("Database name", key="ez_my_name", on_change=_forget_tables)
        st.text_input("Username (a read-only account is safest)", key="ez_my_user")
        st.text_input("Password", type="password", key="ez_my_password")
        st.checkbox("Use a secure connection", value=True, key="ez_my_secure")
    st.button("Connect", key="ez_my_connect", on_click=_my_connect)
    if S().get("ez_my_tables"):
        st.selectbox("Table", S()["ez_my_tables"], key="ez_my_table")
        st.button("Load this table", key="ez_my_load", on_click=_my_load, type="primary")


# ------------------------------------------------------------------ page sections
def _setup():
    left, right = st.columns([2, 3], gap="medium")
    with left, st.container(border=True, key="card_kind"):
        st.markdown('<h3><span class="secnum">1</span>What kind of data is it?</h3>', unsafe_allow_html=True)
        c1 = c2 = st.container()
        c1.selectbox("Kind of data", list(PROFILES), format_func=lambda k: PROFILES[k].name, key="ez_profile", on_change=_on_profile)
        c2.caption(PROFILES[S().get("ez_profile", DEFAULT_PROFILE)].blurb + "  The same buttons work for every kind. Only the usual rules change.")
        st.toggle("Practice mode (safe to experiment)", value=True, key="ez_sandbox_on",
                  help="Everything stays in a private practice area for this visit. Your original file, the game and the scoreboard are never touched.")
        if S().get("ez_sandbox_on", True):
            st.caption("Practice mode is on: your original data is never changed, and **Start over** puts everything back.")
        else:
            st.warning("Practice mode is off. You can now connect to approved data sources and save a copy to the project folder. Your original file is still never changed.")
    with right, st.container(border=True, key="card_load"):
        st.markdown('<h3><span class="secnum">2</span>Load your data</h3>', unsafe_allow_html=True)
        t1, t2, t3 = st.tabs(["Try sample data", "Upload my file", "Connect (optional)"])
        with t1:
            st.write("Made-up data that is messy on purpose: extra spaces, mixed date styles, currency symbols, repeats, blanks and a few things that need a human decision.")
            st.button("Load sample data", key="ez_load_sample", on_click=_load_sample, type="primary")
        with t2:
            st.info(upload.PRIVACY_NOTE, icon=":material/shield:")
            st.file_uploader("Choose a CSV or JSON file", key="ez_file", on_change=_on_upload)
            st.caption(f"Up to {upload.MAX_ROWS:,} rows and {upload.MAX_BYTES // 2**20} MB. Your file is only used inside this visit.")
        with t3:
            _my_database()
            if not S().get("ez_sandbox_on", True):          # extra sources, shown only if they have been set up
                dbs = connectors.list_databases()
                if dbs:
                    st.selectbox("Database", dbs, key="ez_db", format_func=os.path.basename)
                    try:
                        tables = connectors.list_tables(S()["ez_db"])
                    except connectors.ConnectorError as e:
                        tables = []
                        st.error(str(e))
                    if tables:
                        st.selectbox("Table", tables, key="ez_table")
                        st.button("Load this table", key="ez_load_db", on_click=_load_db)
                if connectors.allowed_hosts():
                    st.text_input("Approved web data address (https://...)", key="ez_url")
                    st.button("Fetch data", key="ez_load_url", on_click=_load_url)
        if S().get("ez_load_error"):
            st.error(S()["ez_load_error"])
        for n in S().get("ez_load_notes", []):
            st.warning(n)
        for n in S().get("ez_load_pii", []):
            st.warning(n + " Only continue if you are allowed to use this data.")


def _status(w):
    s = w.status()
    st.markdown(f'<div class="ez-badge ez-{s["tone"]}">{ICON[s["tone"]]} <b>{s["label"]}</b><br>{s["why"]}</div>', unsafe_allow_html=True)
    a, b, c, d = st.columns(4)
    a.metric("Rows in your cleaned data", f"{s['rows']:,}")
    b.metric("Rows held aside", f"{s['held']:,}")
    c.metric("Rows to review", f"{s['review']:,}")
    d.metric("Questions for you", f"{s['questions']:,}")


def _actions(w):
    st.markdown('<h3><span class="secnum">3</span>Fix it</h3>', unsafe_allow_html=True)
    st.caption("Press a button, or open the Copilot (robot button) and say it in your own words. Nothing is lost: you can undo any fix.")
    cols = st.columns(4)
    for col, label in zip(cols, assistant.QUICK):
        col.button(label, key=f"ez_q_{label}", on_click=_run_quick, args=(label,), **_wide(), type="primary")
    c1, c2, c3, c4 = st.columns(4)
    c1.button("Check totals", key="ez_q_totals", on_click=_run_quick, args=("Check totals",), **_wide())
    c2.button("Remove extra spaces", key="ez_q_spaces", on_click=_run_quick, args=("Remove extra spaces",), **_wide())
    c3.button("Undo fix", key="ez_undo", on_click=_undo, disabled=not w.can_undo, **_wide(),
              help=f"Undo: {w.last_action}" if w.can_undo else "Nothing to undo yet")
    c4.button("Start over", key="ez_reset", on_click=_reset, **_wide(),
              help="Go back to exactly what you loaded and clear the practice area")
    with st.expander("More options"):
        st.selectbox("When a date like 04/05/2026 is unclear, read it as", list(DATE_STYLES), key="ez_date_style", on_change=_on_date_style)
    if S().get("ez_last"):
        with st.container(key="rose_reply"):
            panel.badge("Latest result")
            st.markdown(S()["ez_last"])


def _explain():
    reply = panel.clean_context(ws(), S().get("ez_load_error", ""))
    S().setdefault("ez_chat", []).extend([("user", "Explain this screen"), ("assistant", reply)])


def copilot_panel(llm=None):
    S()["ez_llm"] = llm
    panel.chat_log(S().get("ez_chat", []))
    voice.input_bar("clean", "e.g. remove duplicates", key="ez_copilot_in", on_submit=_chat)
    st.button("Explain this screen", key="ez_explain", on_click=_explain)
    st.caption("Voice uses your browser's speech service. Check the words, then press Enter.")


def _questions(w):
    qs = w.open_questions()
    if not qs:
        return
    st.subheader("Needs your decision")
    st.caption("I won't guess about these. For each one, choose what to do. You can undo your choice afterwards.")
    for q in qs:
        with st.container(border=True):
            st.markdown(f"**{q.text}**")
            with st.expander("Show these rows"):
                st.dataframe(_numbered(w.df.loc[[r for r in q.rows if r in w.df.index]].head(20), w))
            st.caption(f"My suggestion: {SUGGEST_LABEL[q.suggest].lower()}.")
            b1, b2, b3 = st.columns(3)
            for col, choice, label in ((b1, "skip", "Skip (leave as they are)"), (b2, "hold", "Hold aside (keep out of the cleaned file)"),
                                       (b3, "review", "Let me review")):
                col.button(label, key=f"ez_d_{choice}_{q.id}", on_click=_decide, args=(q.id, choice),
                           type="primary" if choice == q.suggest else "secondary", **_wide())


def _review(w):
    if not len(w.review):
        return
    st.subheader("Rows to review")
    st.caption("Fix any value by clicking on it. When you're happy, put the rows back, or hold them aside.")
    view = w.review.rename(columns={"_why": "Why I stopped"})
    view.index = [w.row_number(i) for i in view.index]
    view.index.name = "Row"
    edited = st.data_editor(view, key="ez_editor", disabled=["Why I stopped"], num_rows="fixed", **_wide())
    b1, b2 = st.columns(2)
    if b1.button("Put these rows back (with my edits)", key="ez_put_back", type="primary"):
        back = edited.drop(columns=["Why I stopped"])
        back.index = [i - w.row_offset for i in back.index]
        say("\n\n".join(w.apply_review_edits(back).messages))
        st.rerun()
    if b2.button("Hold these rows aside", key="ez_hold_review"):
        say("\n\n".join(w.hold_review().messages))
        st.rerun()


def _changes(w):
    st.subheader("What changed (before vs after)")
    panel.badge("Change summary")
    for line in w.summary_lines():
        st.markdown("- " + line)
    st.dataframe(w.summary_table(), hide_index=True, **_wide())
    if w.examples:
        with st.expander("See examples of the changes"):
            ex = pd.DataFrame(w.examples)
            ex["row"] = ex["row"].map(w.row_number)
            st.dataframe(ex.rename(columns={"row": "Row", "column": "Column", "before": "Before", "after": "After", "what": "What I did"}),
                         hide_index=True, **_wide())


def _downloads(w):
    st.markdown('<h3><span class="secnum">4</span>Your cleaned data</h3>', unsafe_allow_html=True)
    t1, t2 = st.tabs(["Cleaned data (first 200 rows)", "Rows held aside"])
    with t1:
        st.dataframe(_numbered(w.clean_frame().head(200), w), **_wide())
    with t2:
        if len(w.held) or len(w.review):
            st.dataframe(_numbered(pd.concat([w.held, w.review]).sort_index().rename(columns={"_why": "Why held"}), w), **_wide())
        else:
            st.caption("No rows are being held aside.")
    if w.status()["label"] != "Ready to run":
        st.caption("Your data isn't fully ready yet. You can still download it now.")
    base = os.path.splitext(os.path.basename(w.source))[0].replace(" ", "_") or "data"
    d1, d2, d3, d4 = st.columns(4)
    d1.download_button("Download cleaned file (CSV)", exporter.cleaned_csv(w), f"{base}_cleaned.csv", "text/csv", key="ez_dl_csv", **_wide())
    d2.download_button("Download cleaned file (JSON)", exporter.cleaned_json(w), f"{base}_cleaned.json", "application/json", key="ez_dl_json", **_wide())
    d3.download_button("Download held rows (CSV)", exporter.held_csv(w), f"{base}_held_rows.csv", "text/csv", key="ez_dl_held",
                       disabled=not (len(w.held) or len(w.review)), **_wide())
    d4.download_button("Download change report", exporter.report_text(w), f"{base}_report.txt", "text/plain", key="ez_dl_report", **_wide())
    st.caption("Text that starts with = + or @ gets a leading ' in the CSV so spreadsheets show it as text instead of running it as a formula.")
    if not S().get("ez_sandbox_on", True):
        if st.button("Save a copy to the project folder", key="ez_save_copy"):
            paths = exporter.save_copy(w, SAVE_DIR)
            st.success("Saved: " + ", ".join(os.path.basename(p) for p in paths.values()) + f" in {SAVE_DIR}")
    st.button("Clear my data from this page", key="ez_clear", on_click=_clear_workspace,
              help="Removes the loaded data and the private practice area")


def render(llm=None):
    st.markdown(CSS, unsafe_allow_html=True)
    _setup()
    w = ws()
    if w is None:
        st.info("Load the sample data or upload a file above to begin.")
        return
    st.divider()
    _status(w)
    _actions(w)
    _questions(w)
    _review(w)
    _changes(w)
    _downloads(w)
