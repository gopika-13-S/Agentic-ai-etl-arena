"""One person's cleaning session on one table.

Everything is in memory and works on COPIES of the data. The original is never changed, so "Start over"
always works, and "Undo fix" steps back one change at a time.
"""
import copy
from collections import Counter
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from easy.cleaning import FULL_RUN, STEPS, AREA, nice
from easy.parsing import parse_number
from easy.profiles import DEFAULT_PROFILE, PROFILES, resolve
from pipeline.fixes import MAX_QUARANTINE          # the core engine's safety cap, reused

MAX_UNDO = 15
MAX_EXAMPLES = 300
HOLD_CHOICES = ("skip", "hold", "review")

STATUS_READY, STATUS_ATTENTION, STATUS_PARTIAL = "Ready to run", "Needs attention", "Partially fixed"


@dataclass
class Result:
    ok: bool
    messages: list = field(default_factory=list)
    changed: bool = False


def normalise(df):
    """Everything becomes text (or empty), so nothing is converted behind the person's back."""
    out = df.copy()
    out.columns = [str(c) for c in out.columns]
    out = out.astype(object)
    return out.where(out.notna(), np.nan)


def _empty(cols):
    return pd.DataFrame({c: pd.Series(dtype=object) for c in [*cols, "_why"]})


def plural(n, one, many=None):
    return f"{n:,} {one if n == 1 else (many or one + 's')}"


PHRASES = [
    ("duplicates_removed", lambda n: f"Removed {plural(n, 'duplicate row')}."),
    ("blanks_filled_from_copies", lambda n: f"Filled {plural(n, 'blank cell')} using details from duplicate rows."),
    ("dates_formatted", lambda n: f"Formatted {plural(n, 'date')} as YYYY-MM-DD."),
    ("numbers_formatted", lambda n: f"Cleaned {plural(n, 'number')} (removed currency symbols and commas)."),
    ("spaces_trimmed", lambda n: f"Removed extra spaces in {plural(n, 'cell')}."),
    ("empty_tidied", lambda n: f"Turned {plural(n, 'empty-looking cell')} (like 'N/A') into proper blanks."),
    ("missing_filled", lambda n: f"Filled {plural(n, 'blank text cell')} with 'Not provided'."),
    ("labels_tidied", lambda n: f"Fixed the spelling or capital letters of {plural(n, 'label')}."),
    ("rows_held", lambda n: f"Held {plural(n, 'row')} aside."),
    ("rows_left_as_is", lambda n: f"Left {plural(n, 'row')} as they are, as you asked."),
    ("edits_applied", lambda n: f"Applied your edits to {plural(n, 'row')}."),
]
NOTHING = {"missing": "missing values", "duplicates": "duplicate rows", "dates": "dates", "numbers": "numbers",
           "labels": "labels", "rules": "values", "totals": "totals"}


def describe_stats(stats):
    return [f(stats[k]) for k, f in PHRASES if stats.get(k)]


class Workspace:
    def __init__(self, df, profile_key=DEFAULT_PROFILE, source="your data", row_offset=2, date_order="auto", today=None):
        self.original = normalise(df)
        self.profile_key = profile_key if profile_key in PROFILES else DEFAULT_PROFILE
        self.source, self.row_offset, self.date_order, self.today = source, row_offset, date_order, today
        self.rules = resolve(self.original, PROFILES[self.profile_key])
        self.reset()

    # -------------------------------------------------------------- state
    def reset(self):
        """Start over: back to exactly what was loaded. Nothing outside this session is touched."""
        self.df = self.original.copy()
        self.held = _empty(self.original.columns)
        self.review = _empty(self.original.columns)
        self.review_meta = {}
        self.issues = {}
        self.skipped = set()
        self.stats = Counter()
        self.examples = []
        self.log = []
        self.history = []
        self.fixes_applied = 0
        self.version = 0
        self._scan_cache = None
        return Result(True, ["Started over. Your data is back to how it was when you loaded it."], True)

    _STATE = ("df", "held", "review", "review_meta", "issues", "skipped", "stats", "examples", "log", "fixes_applied")

    def _snapshot(self, label):
        self.history.append((label, copy.deepcopy({k: getattr(self, k) for k in self._STATE})))
        del self.history[:-MAX_UNDO]

    def _drop_snapshot(self):
        if self.history:
            self.history.pop()

    @property
    def can_undo(self):
        return bool(self.history)

    @property
    def last_action(self):
        return self.history[-1][0] if self.history else None

    def undo(self):
        if not self.history:
            return Result(False, ["There is nothing to undo yet."])
        label, state = self.history.pop()
        for k, v in state.items():
            setattr(self, k, v)
        self.version += 1
        return Result(True, [f"Undid: {label}."], True)

    def set_profile(self, key):
        if key in PROFILES and key != self.profile_key:
            self.profile_key = key
            self.rules = resolve(self.original, PROFILES[key])
            self.issues = {}
            self.version += 1

    def set_date_order(self, order):
        if order in ("auto", "day", "month") and order != self.date_order:
            self.date_order = order
            self.version += 1

    def row_number(self, idx):
        return int(idx) + self.row_offset

    def _ctx(self):
        return {"date_order": self.date_order, "today": self.today, "skipped": self.skipped, "row_offset": self.row_offset}

    # -------------------------------------------------------------- running steps
    def _compute(self, df, ops):
        stats, ex, issues = Counter(), [], {}
        ctx = self._ctx()
        for op in ops:
            df, st, e, iss = STEPS[op](df, self.rules, ctx)
            stats += st
            ex += e
            for i in iss:
                issues[i.id] = i
        return df, stats, ex, issues

    def _prune(self):
        for k in list(self.issues):
            i = self.issues[k]
            i.rows = [r for r in i.rows if r in self.df.index]
            if not i.rows:
                del self.issues[k]

    def run(self, ops, label):
        """Run some cleaning steps, keep an undo point, and describe what happened in plain words."""
        self._snapshot(label)
        old_issue_sig = {k: tuple(v.rows) for k, v in self.issues.items()}
        df, st, ex, issues = self._compute(self.df, ops)
        self.df = df
        self.stats += st
        self.examples = (self.examples + ex)[:MAX_EXAMPLES]
        areas = {AREA[o] for o in ops if AREA[o]}
        self.issues = {k: v for k, v in self.issues.items() if v.area not in areas}
        self.issues.update(issues)
        self._prune()
        changed = sum(st.values()) > 0
        new_sig = {k: tuple(v.rows) for k, v in self.issues.items()}
        if not changed and new_sig == old_issue_sig:
            self._drop_snapshot()                       # nothing happened, so nothing to undo
        else:
            self.version += 1
            self.log.append(label)
            if changed:
                self.fixes_applied += 1
        msgs = describe_stats(st)
        mine = {a: [i for i in self.issues.values() if i.area == a] for a in areas}
        if not msgs:
            quiet = [NOTHING[a] for a in areas if not mine[a]]
            msgs = [f"I checked the {', '.join(quiet) if quiet else 'data'}: nothing needed fixing."] if not any(mine.values()) else []
        asks = [i for l in mine.values() for i in l]
        if asks:
            rows = len({r for i in asks for r in i.rows})
            msgs.append(f"I need your decision on {plural(len(asks), 'thing')} ({plural(rows, 'row')}). See 'Needs your decision' below.")
        return Result(True, msgs, changed)

    # the everyday actions, one per quick-action button
    def check_and_fix(self):
        return self.run(FULL_RUN, "Check & fix errors")

    def fix_missing(self):
        return self.run(["trim", "missing"], "Fix missing values")

    def remove_duplicates(self):
        return self.run(["trim", "duplicates"], "Remove duplicate rows")

    def format_dates(self):
        return self.run(["trim", "dates"], "Format dates")

    def format_numbers(self):
        return self.run(["trim", "numbers"], "Format numbers")

    def tidy_spaces(self):
        return self.run(["trim"], "Remove extra spaces")

    def format_dates_and_numbers(self):
        return self.run(["trim", "dates", "numbers"], "Format dates & numbers")

    def check_totals(self):
        res = self.run(["trim", "numbers", "totals"], "Check totals")
        return Result(True, res.messages + self.totals_lines(), res.changed)

    # -------------------------------------------------------------- questions that need a person
    def open_questions(self):
        return sorted(self.issues.values(), key=lambda i: (i.area, i.id))

    def _reasons(self, rows):
        out = {}
        for r in rows:
            out[r] = "; ".join(dict.fromkeys(i.short for i in self.issues.values() if r in i.rows))
        return out

    def _cap_ok(self, extra):
        limit = MAX_QUARANTINE * len(self.original)
        if len(self.held) + extra > limit:
            pct = round(100 * (len(self.held) + extra) / max(len(self.original), 1))
            return False, (f"That would set aside {pct}% of your rows (the safe limit is {round(MAX_QUARANTINE * 100)}%). "
                           f"When this many rows look wrong, the columns are usually being read the wrong way, so please check "
                           f"your file. You can still choose 'Let me review' or 'Skip'.")
        return True, ""

    def _move(self, rows, target, reasons):
        part = self.df.loc[rows].copy()
        part["_why"] = [reasons.get(r, "") for r in rows]
        self.df = self.df.drop(index=rows)
        return pd.concat([target, part]) if len(target) else part

    def decide(self, issue_id, choice):
        issue = self.issues.get(issue_id)
        if issue is None or choice not in HOLD_CHOICES:
            return Result(False, ["That question has already been answered."])
        rows = [r for r in issue.rows if r in self.df.index]
        n = len(rows)
        if choice == "hold":
            ok, why = self._cap_ok(n)
            if not ok:
                return Result(False, [why])
        verb = {"skip": "Skip", "hold": "Hold aside", "review": "Review"}[choice]
        self._snapshot(f"{verb}: {issue.short}")
        reasons = self._reasons(rows)
        if choice == "skip":
            self.skipped |= {(issue.kind, issue.column, r) for r in rows}
            self.stats["rows_left_as_is"] += n
            msg = f"OK, I left {plural(n, 'row')} as they are."
        elif choice == "hold":
            self.held = self._move(rows, self.held, reasons)
            self.stats["rows_held"] += n
            msg = f"Held {plural(n, 'row')} aside. They are not in your cleaned file, and you can still download them separately."
        else:
            for r in rows:
                self.review_meta.setdefault(r, [])
                self.review_meta[r] += [(i.kind, i.column) for i in self.issues.values() if r in i.rows]
            self.review = self._move(rows, self.review, reasons)
            msg = f"Moved {plural(n, 'row')} to 'Rows to review'. Fix them there, or hold them aside."
        self.issues.pop(issue_id, None)
        self._prune()
        self.fixes_applied += 1
        self.version += 1
        self.log.append(self.history[-1][0])
        return Result(True, [msg], True)

    def hold_review(self):
        rows = list(self.review.index)
        if not rows:
            return Result(False, ["There are no rows waiting for review."])
        ok, why = self._cap_ok(len(rows))
        if not ok:
            return Result(False, [why])
        self._snapshot("Hold the rows I was reviewing")
        part = self.review.copy()
        self.held = pd.concat([self.held, part]) if len(self.held) else part
        self.review = _empty(self.original.columns)
        self.review_meta = {}
        self.stats["rows_held"] += len(rows)
        self.fixes_applied += 1
        self.version += 1
        self.log.append(self.history[-1][0])
        return Result(True, [f"Held {plural(len(rows), 'row')} aside."], True)

    def apply_review_edits(self, edited):
        """Put reviewed rows back into the data (with the person's edits). Their decision is final: I won't ask again."""
        if not len(self.review):
            return Result(False, ["There are no rows waiting for review."])
        cols = list(self.original.columns)
        try:
            ed = edited[cols].loc[list(self.review.index)]
        except KeyError:
            return Result(False, ["I couldn't match the edited rows. Please try again."])
        self._snapshot("Apply my review edits")
        ed = normalise(ed).map(lambda v: v if (isinstance(v, str) or pd.isna(v)) else str(v))
        for r, metas in self.review_meta.items():
            self.skipped |= {(k, c, r) for k, c in metas}
        back = ed.copy()
        self.df = pd.concat([self.df, back]).sort_index()
        n = len(back)
        self.review = _empty(cols)
        self.review_meta = {}
        self.stats["edits_applied"] += n
        self.fixes_applied += 1
        self.version += 1
        self.log.append(self.history[-1][0])
        return Result(True, [f"Put {plural(n, 'row')} back into your data."], True)

    # -------------------------------------------------------------- how healthy is the data?
    def scan(self):
        """Dry run on a copy: what would still be fixed, and what still needs a person?"""
        if self._scan_cache and self._scan_cache[0] == self.version:
            return self._scan_cache[1]
        _, st, _, issues = self._compute(self.df, FULL_RUN)
        out = {"auto": {k: v for k, v in st.items() if v}, "open": len(issues),
               "open_rows": len({r for i in issues.values() for r in i.rows})}
        self._scan_cache = (self.version, out)
        return out

    def status(self):
        s = self.scan()
        waiting = len(self.review)
        todo = sum(s["auto"].values())
        held = len(self.held)
        extra = f" {plural(held, 'row')} {'is' if held == 1 else 'are'} held aside." if held else ""
        if not todo and not s["open"] and not waiting:
            return {"label": STATUS_READY, "tone": "good",
                    "why": "No problems found. Your data is ready for the next step." + extra, **self._counts(s)}
        bits = []
        if todo:
            bits.append(f"{plural(todo, 'thing')} I can fix automatically")
        if s["open"]:
            bits.append(f"{plural(s['open'], 'question')} that need your decision")
        if waiting:
            bits.append(f"{plural(waiting, 'row')} waiting for your review")
        label = STATUS_PARTIAL if self.fixes_applied else STATUS_ATTENTION
        tone = "warn" if self.fixes_applied else "bad"
        return {"label": label, "tone": tone, "why": "Still to do: " + ", ".join(bits) + "." + extra, **self._counts(s)}

    def _counts(self, s):
        return {"rows": len(self.df), "held": len(self.held), "review": len(self.review), "questions": s["open"]}

    # -------------------------------------------------------------- before / after
    def _sum(self, series):
        tot, n = 0.0, 0
        for v in series.dropna():
            t, st = parse_number(v)
            if st == "ok":
                tot += float(t)
                n += 1
        return tot, n

    def totals_lines(self):
        lines = []
        for t, a, b in self.rules.totals:
            na, nb, nt = (pd.to_numeric(self.df[x], errors="coerce") for x in (a, b, t))
            ok = na.notna() & nb.notna() & nt.notna()
            bad = int((ok & ((nt - na * nb).abs() > 0.011)).sum())
            lines.append(f"Row totals: {plural(int(ok.sum()), 'row')} checked, " +
                         ("every total equals " + f"{nice(a)} x {nice(b)}." if not bad else f"{plural(bad, 'row')} do not add up."))
        m = self.rules.main_amount
        if m:
            before, _ = self._sum(self.original[m])
            after, _ = self._sum(self.df[m])
            gone = len(self.held) + len(self.review)
            diff = after - before
            lines.append(f"Grand total of '{nice(m)}': {before:,.2f} before, {after:,.2f} now"
                         + (f" (difference {diff:+,.2f}, from rows that were removed, held or fixed)." if abs(diff) > 0.005 else " (same)."))
            if gone:
                held_sum, _ = self._sum(pd.concat([self.held, self.review])[m]) if m in self.held.columns else (0.0, 0)
                lines.append(f"The {plural(gone, 'row')} held aside or in review add up to {held_sum:,.2f}.")
        if not self.rules.totals:
            lines.insert(0, "This kind of data has no 'parts add up to a total' columns, so I compared the grand total before and after.")
        return lines

    def summary_lines(self):
        lines = describe_stats(self.stats)
        if len(self.review):
            lines.append(f"{plural(len(self.review), 'row')} {'is' if len(self.review) == 1 else 'are'} waiting for your review.")
        return lines or ["No changes yet."]

    def summary_table(self):
        o, d = self.original, self.df
        empties_before = int(o.isna().sum().sum() + sum(o[c].map(lambda v: isinstance(v, str) and v.strip().lower() in
                                                                 {"", "n/a", "na", "null", "none", "-", "nan"}).sum() for c in o.columns))
        rows = [("Rows", len(o), len(d)),
                ("Rows held aside", 0, len(self.held)),
                ("Rows waiting for review", 0, len(self.review)),
                ("Exact repeat rows", int(o.duplicated().sum()), int(d.duplicated().sum())),
                ("Empty or 'N/A' cells", empties_before, int(d.isna().sum().sum()))]
        m = self.rules.main_amount
        if m:
            rows.append((f"Total of {nice(m)}", round(self._sum(o[m])[0], 2), round(self._sum(d[m])[0], 2)))
        fmt = lambda v: f"{v:,.2f}" if isinstance(v, float) else f"{v:,}"
        return pd.DataFrame([(w, fmt(b), fmt(a)) for w, b, a in rows], columns=["What", "Before", "After"])

    def clean_frame(self):
        return self.df.sort_index()
