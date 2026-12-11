"""Why-cards: after a round, explain WHY each move (human or AI) was right or wrong."""
from agent.fixer import PLAYBOOK
from agent.llm_doctor import TAXONOMY
from pipeline.fixes import DOC

FAULT_CLUE = {
    "null_spike": "the null rate in one column jumped far above normal and the dashboard total dropped.",
    "duplicate_rows": "row count and total went UP, and the same txn_id appears more than once.",
    "schema_drift": "the total dropped although the row count is the same: some amounts are text like a currency symbol and no longer parse as numbers.",
    "late_file": "the newest transaction date is much older than expected and the row count shrank: recent data never arrived.",
    "date_format": "the total is unchanged but many dates do not match YYYY-MM-DD.",
    "outlier_amount": "the total exploded while the row count stayed the same: a few amounts are about 100x too big (unit mismatch).",
    "negative_amount": "some amounts are below zero, which a bank amount column should never be.",
    "truncated_text": "text values in a category column were cut short (for example 3 letters) and are not in the allowed list.",
    "unknown_account": "some account ids point to accounts that do not exist, but the row count did not change.",
    "future_dates": "some dates are decades in the future, so they are later than today.",
    "upi_spike": "extra rows appeared and one account has dozens of tiny transfers on a single day (a velocity spike).",
    "fake_accounts": "extra rows appeared and they belong to many account ids that are not in the accounts table.",
    "payment_retry": "extra rows appeared that are exact copies of other payments (same account, date, amount) but with a new txn_id.",
}
STAGE_WHY = {
    "extract": "the problem is already in the data that was read from the source.",
    "transform": "the data was read fine, but cleaning, casting or parsing went wrong.",
    "load": "the problem appears when writing into the target tables.",
}
ACTION_WHY = {
    "drop_duplicates": "keeps one row per txn_id, so a payment is not counted twice.",
    "parse_currency": "strips the currency symbol and commas so the text becomes numbers again.",
    "normalize_dates": "converts mixed date formats back to one YYYY-MM-DD format.",
    "rescale_outliers": "divides the amounts that were inflated by a unit mismatch back to normal size.",
    "abs_values": "turns wrongly signed amounts back into positive numbers.",
    "complete_prefix": "expands cut-short text to the single allowed value it starts.",
    "quarantine_rows": "moves the bad rows out of the load so they cannot pollute reports (this loses those rows, so it is containment, not a full repair).",
    "drop_retries": "removes the re-sent copies of a payment and keeps the first one.",
    "escalate": "changes nothing and alerts a human, the right move when missing data cannot be invented.",
}

def _expected(label):
    return [a["action"] for a in PLAYBOOK[label["fault"]](label["column"])]

def _diag_card(who, ans, label, reason=""):
    f, c, s = ans.get("fault", ""), ans.get("column", ""), ans.get("stage", "")
    lines = []
    if f == label["fault"]:
        verdict = "good"
        lines.append(f"The evidence fits **{f}**: {FAULT_CLUE[f]}")
    else:
        verdict = "miss"
        said = TAXONOMY.get(f, "no valid fault chosen")
        lines.append(f"**{f or 'none'}** means: {said}. The clues point to **{label['fault']}** instead: {FAULT_CLUE[label['fault']]}")
    if c != label["column"]:
        lines.append(f"Column should be **{label['column']}** (you said {c or 'none'}).")
        verdict = "miss" if verdict == "miss" else "ok"
    if s != label["stage"]:
        lines.append(f"Stage should be **{label['stage']}**: {STAGE_WHY[label['stage']]}")
        verdict = "miss" if verdict == "miss" else "ok"
    if reason:
        lines.append(f"Reasoning given: _{reason}_")
    return {"who": who, "title": f"Diagnosis: {f or 'none'} / {c or '-'} / {s or '-'}", "verdict": verdict, "why": " ".join(lines)}

def _plan_cards(who, plan, label, status="", reason=""):
    acts = [a for a in (plan or {}).get("actions", []) if isinstance(a, dict)]
    want = _expected(label)
    if not acts:
        why = "No fix action was chosen. The guard needs 1 to 3 actions, so nothing ran."
        return [{"who": who, "title": "Fix plan: (empty)", "verdict": "miss", "why": why}]
    out = []
    for a in acts:
        name = a.get("action", "?")
        if name in want:
            verdict, why = "good", f"**{name}** {ACTION_WHY.get(name, DOC.get(name, ''))}"
        else:
            verdict = "miss"
            right = ", ".join(f"**{w}**" for w in want)
            why = f"**{name}** ({DOC.get(name, 'not an allowed action')}) is not what this fault needs. The right move is {right}, which {ACTION_WHY[want[0]]}"
        out.append({"who": who, "title": f"Action: {name}", "verdict": verdict, "why": why})
    if status == "blocked" and reason:
        out.append({"who": who, "title": "Guard decision", "verdict": "miss", "why": f"The guard blocked the plan: {reason}."})
    return out

def cards(rnd, answer, plan, res, ai):
    label = rnd["label"]
    mine = [_diag_card("You", answer, label)] + _plan_cards("You", plan, label, res.get("status", ""), res.get("reason", ""))
    ai_ans = ai.get("answer", {})
    theirs = [_diag_card(ai["name"], ai_ans, label, ai.get("reason", ""))] + _plan_cards(ai["name"], ai.get("plan"), label)
    return mine, theirs
