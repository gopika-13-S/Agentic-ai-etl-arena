"""The Copilot brain for the data helper: plain words in, plain words out.

It maps what the person said to a fixed set of actions (easy/intents.py), runs them on the workspace, and answers
in everyday language. It never runs anything outside that fixed list and never guesses about risky rows.
"""
from easy import intents
from easy.workspace import Result, plural

RUNNERS = {
    "check_fix": lambda ws: ws.check_and_fix(),
    "fix_missing": lambda ws: ws.fix_missing(),
    "remove_duplicates": lambda ws: ws.remove_duplicates(),
    "format_dates": lambda ws: ws.format_dates(),
    "format_numbers": lambda ws: ws.format_numbers(),
    "trim_spaces": lambda ws: ws.tidy_spaces(),
    "check_totals": lambda ws: ws.check_totals(),
    "undo": lambda ws: ws.undo(),
    "reset": lambda ws: ws.reset(),
}
QUICK = {   # the one-click buttons: label -> actions
    "Check & fix errors": ["check_fix"],
    "Fix missing values": ["fix_missing"],
    "Remove duplicate rows": ["remove_duplicates"],
    "Format dates & numbers": ["format_dates", "format_numbers"],
}
MORE = {"Check totals": ["check_totals"], "Remove extra spaces": ["trim_spaces"]}


def _status_line(ws):
    s = ws.status()
    return f"Status: **{s['label']}**. {s['why']}"


def run_actions(ws, actions):
    """Run a list of action names. Returns Result with plain messages."""
    msgs, changed, ok = [], False, True
    for a in actions:
        if a in RUNNERS:
            r = RUNNERS[a](ws)
            msgs += r.messages
            changed |= r.changed
            ok &= r.ok
        elif a == "status":
            msgs.append(_status_line(ws))
        elif a == "summary":
            msgs += ["Here is what changed so far:"] + [f"- {l}" for l in ws.summary_lines()]
        elif a == "download":
            msgs.append("Use the **Download** buttons under 'Your cleaned data' to get a CSV or JSON copy.")
        elif a == "help":
            msgs.append(intents.HELP_TEXT)
    if actions and not set(actions) <= {"help", "download", "status", "summary", "undo", "reset"}:
        msgs.append(_status_line(ws))
    return Result(ok, msgs, changed)


def handle(ws, text, llm=None):
    """One chat message in, one plain-language reply out. Returns (reply_text, actions_run)."""
    if ws is None:
        return "Please load some data first (use sample data or upload a file), then tell me what to do.", []
    acts = intents.understand(text, llm)
    if not acts:
        return ("I'm not sure what you'd like me to do. " + intents.HELP_TEXT), []
    res = run_actions(ws, acts)
    return "\n\n".join(res.messages) if res.messages else "Done.", acts
