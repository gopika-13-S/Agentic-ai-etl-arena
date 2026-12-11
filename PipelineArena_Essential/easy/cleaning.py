"""The cleaning steps. Each step is a pure function:

    step(df, rules, ctx) -> (new_df, stats, examples, issues)

* stats    Counter of what was changed ("dates_formatted": 12, ...)
* examples a few before/after samples so people can SEE what changed
* issues   problems that need a human decision. A step never guesses about those: it leaves the rows
           untouched and describes the problem in plain language.

All cells are text (like a file upload), so nothing is silently converted or lost.
"""
import difflib
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date

import numpy as np
import pandas as pd

from easy.parsing import infer_order, parse_date, parse_number

STRONG_EMPTY = {"", "n/a", "#n/a", "null", "nan", "n.a."}
WEAK_EMPTY = STRONG_EMPTY | {"na", "none", "nil", "-", "--", "?", "missing", "not available"}
FILL_TEXT = "Not provided"
MAX_EXAMPLES_PER_STEP = 12


def nice(col):
    return str(col).replace("_", " ").strip()


@dataclass
class Issue:
    """One question for the person: some rows need a human decision."""
    id: str
    area: str
    kind: str
    column: str
    rows: list
    text: str                    # plain-language explanation shown to the person
    short: str                   # short reason stored next to rows that are held aside
    suggest: str = "review"      # what I would pick: skip | hold | review
    options_note: str = ""


def _issue(ctx, area, kind, column, rows, text, short, suggest="review"):
    skipped = ctx.get("skipped", set())
    rows = sorted(int(r) for r in rows if (kind, column, int(r)) not in skipped)
    if not rows:
        return None
    n = len(rows)
    for token, one, many in (("{rows}", "row", "rows"), ("{values}", "value", "values"), ("{dates}", "date", "dates")):
        text = text.replace(token, f"{n:,} {one if n == 1 else many}")
    return Issue(f"{kind}:{column}", area, kind, column, rows, text, short, suggest)


def _is_text(v):
    return isinstance(v, str)


def _examples(before, after, col, what, limit=MAX_EXAMPLES_PER_STEP):
    changed = before.notna() & (before.astype(object) != after.astype(object))
    out = []
    for idx in list(before.index[changed])[:limit]:
        out.append({"row": int(idx), "column": col, "before": before[idx], "after": after[idx], "what": what})
    return out


def _map_text(series, fn):
    """Apply fn to text cells only, once per distinct value (fast on big files)."""
    cache = {}
    def one(v):
        if not _is_text(v):
            return v
        if v not in cache:
            cache[v] = fn(v)
        return cache[v]
    return series.map(one).astype(object)


# ------------------------------------------------------------------ steps
def trim_spaces(df, rules, ctx):
    df = df.copy()
    stats, ex = Counter(), []
    for c in df.columns:
        new = _map_text(df[c], lambda v: " ".join(v.split()))
        changed = int((df[c].notna() & (df[c].astype(object) != new)).sum())
        if changed:
            stats["spaces_trimmed"] += changed
            ex += _examples(df[c], new, c, "removed extra spaces", 3)
            df[c] = new
    return df, stats, ex[:MAX_EXAMPLES_PER_STEP], []


def fill_missing(df, rules, ctx):
    df = df.copy()
    stats, ex, issues = Counter(), [], []
    must = set(rules.required) | set(rules.labels) | set(rules.date_cols) | set(rules.number_cols)
    if rules.id_col:
        must.add(rules.id_col)
    for c in df.columns:
        allowed = {a.lower() for a in rules.labels.get(c, ())}
        empties = WEAK_EMPTY if c in must else STRONG_EMPTY
        new = _map_text(df[c], lambda v: np.nan if (v.strip().lower() in empties and v.strip().lower() not in allowed) else v)
        n = int((df[c].notna() & new.isna()).sum())
        if n:
            stats["empty_tidied"] += n
            ex += _examples(df[c], new.where(new.notna(), "(empty)"), c, "turned into a proper blank", 3)
            df[c] = new
    for c in df.columns:
        miss = df[c].isna()
        if not miss.any():
            continue
        if c in rules.required or c == rules.id_col or c in rules.labels:
            i = _issue(ctx, "missing", "missing_required", c, df.index[miss],
                       f"{{rows}} with no {nice(c)}. I can't guess it without risking wrong results.",
                       f"missing {nice(c)}", "hold")
            if i:
                issues.append(i)
        elif c not in rules.number_cols and c not in rules.date_cols and (1 - miss.mean()) >= 0.5:
            df.loc[miss, c] = FILL_TEXT                      # a clear label, not an invented value
            stats["missing_filled"] += int(miss.sum())
            ex.append({"row": int(df.index[miss][0]), "column": c, "before": "(empty)", "after": FILL_TEXT,
                       "what": "filled a blank text cell with a clear label"})
    return df, stats, ex[:MAX_EXAMPLES_PER_STEP], issues


def fix_labels(df, rules, ctx):
    df = df.copy()
    stats, ex, issues = Counter(), [], []
    squash = lambda s: re.sub(r"[\s_\-]+", " ", s.lower()).strip()
    for c, allowed in rules.labels.items():
        lookup = {squash(a): a for a in allowed}
        new = _map_text(df[c], lambda v: lookup.get(squash(v), v))
        n = int((df[c].notna() & (df[c].astype(object) != new)).sum())
        if n:
            stats["labels_tidied"] += n
            ex += _examples(df[c], new, c, "matched to the usual spelling", 4)
            df[c] = new
        bad = df[c].notna() & ~df[c].isin(allowed)
        if bad.any():
            sample = df.loc[bad, c].iloc[0]
            near = difflib.get_close_matches(str(sample), list(allowed), 1, 0.5)
            hint = f" For example '{sample}'" + (f" (did you mean '{near[0]}'?)." if near else ".")
            i = _issue(ctx, "labels", "unknown_label", c, df.index[bad],
                       f"{{values}} in '{nice(c)}' that are not in the usual list ({', '.join(allowed)})." + hint,
                       f"unexpected {nice(c)}", "review")
            if i:
                issues.append(i)
    return df, stats, ex[:MAX_EXAMPLES_PER_STEP], issues


def fix_numbers(df, rules, ctx):
    df = df.copy()
    stats, ex, issues = Counter(), [], []
    for c in rules.number_cols:
        cache = {}
        def conv(v, cache=cache):
            if v not in cache:
                cache[v] = parse_number(v)
            return cache[v]
        res = df[c].map(lambda v: conv(v) if _is_text(v) else (v, "skip"))
        new = res.map(lambda t: t[0]).astype(object)
        status = res.map(lambda t: t[1])
        n = int((df[c].notna() & (df[c].astype(object) != new) & (status == "ok")).sum())
        if n:
            stats["numbers_formatted"] += n
            ex += _examples(df[c], new, c, "cleaned the number (symbols and commas removed)", 4)
        df[c] = new
        bad = status == "bad"
        if bad.any():
            samples = ", ".join(f"'{v}'" for v in df.loc[bad, c].head(3))
            i = _issue(ctx, "numbers", "unreadable_number", c, df.index[bad],
                       f"{{values}} in '{nice(c)}' that don't look like numbers (for example {samples}).",
                       f"{nice(c)} is not a number", "review")
            if i:
                issues.append(i)
    return df, stats, ex[:MAX_EXAMPLES_PER_STEP], issues


def fix_dates(df, rules, ctx):
    df = df.copy()
    stats, ex, issues = Counter(), [], []
    order = ctx.get("date_order", "auto")
    for c in rules.date_cols:
        vals = df[c].dropna().astype(str).unique()
        inferred = infer_order(vals)
        cache = {}
        def conv(v, cache=cache, inferred=inferred):
            if v not in cache:
                cache[v] = parse_date(v, order, inferred)
            return cache[v]
        res = df[c].map(lambda v: conv(v) if _is_text(v) else (v, "skip"))
        new = res.map(lambda t: t[0]).astype(object)
        status = res.map(lambda t: t[1])
        n = int((df[c].notna() & (df[c].astype(object) != new) & (status == "ok")).sum())
        if n:
            stats["dates_formatted"] += n
            ex += _examples(df[c], new, c, "wrote the date as YYYY-MM-DD", 4)
        df[c] = new
        unsure, bad = status == "unsure", status == "bad"
        if unsure.any():
            s = df.loc[unsure, c].iloc[0]
            i = _issue(ctx, "dates", "unsure_date", c, df.index[unsure],
                       f"{{dates}} in '{nice(c)}' that could be day/month or month/day (like '{s}'), and nothing else in the "
                       f"column settles it. You can also pick the date style in 'More options'.",
                       f"unsure date in {nice(c)}", "review")
            if i:
                issues.append(i)
        if bad.any():
            samples = ", ".join(f"'{v}'" for v in df.loc[bad, c].head(3))
            i = _issue(ctx, "dates", "unreadable_date", c, df.index[bad],
                       f"{{values}} in '{nice(c)}' that don't look like real dates (for example {samples}).",
                       f"{nice(c)} is not a real date", "review")
            if i:
                issues.append(i)
    return df, stats, ex[:MAX_EXAMPLES_PER_STEP], issues


def remove_duplicates(df, rules, ctx):
    stats, ex, issues = Counter(), [], []
    df = df.copy()
    exact = df.duplicated(keep="first")
    if exact.any():
        for idx in df.index[exact][:4]:
            ex.append({"row": int(idx), "column": "(whole row)", "before": "a repeat of an earlier row", "after": "(removed)",
                       "what": "removed an exact repeat"})
        stats["duplicates_removed"] += int(exact.sum())
        df = df[~exact]
    idc = rules.id_col
    if idc and idc in df.columns:
        has = df[df[idc].notna()]
        dup_ids = has[has[idc].duplicated(keep=False)]
        if len(dup_ids):
            nun = dup_ids.groupby(idc, sort=False).nunique(dropna=True)
            ok_ids = set(nun.index[nun.max(axis=1) <= 1])               # the copies only differ by blanks: safe to merge
            safe = dup_ids[dup_ids[idc].isin(ok_ids)]
            if len(safe):
                merged = safe.groupby(idc, sort=False).first()
                keep = safe.index[~safe.duplicated(idc, keep="first")]
                drop = safe.index.difference(keep)
                vals = merged.reindex(safe.loc[keep, idc])
                filled = int((df.loc[keep, merged.columns].isna().values & vals.notna().values).sum())
                df.loc[keep, merged.columns] = vals.values
                df = df.drop(index=drop)
                stats["duplicates_removed"] += len(drop)
                stats["blanks_filled_from_copies"] += filled
                ex.append({"row": int(keep[0]), "column": idc, "before": "several rows with the same ID",
                           "after": "one combined row", "what": "merged copies that only differed by blanks"})
            conflict = dup_ids[~dup_ids[idc].isin(ok_ids)]
            if len(conflict):
                i = _issue(ctx, "duplicates", "conflicting_id", idc, conflict.index,
                           f"{{rows}} with the same {nice(idc)} as another row but different details, so I can't tell which one is right.",
                           f"same {nice(idc)} with different details", "review")
                if i:
                    issues.append(i)
        others = [c for c in df.columns if c != idc]
        if others:
            body = df[others]
            rep = body.duplicated(keep="first") & ~body.isna().all(axis=1)
            rep &= df[idc].notna()
            if rep.any():
                i = _issue(ctx, "duplicates", "possible_repeat", idc, df.index[rep],
                           f"{{rows}} that look like repeats of other rows (everything matches except the {nice(idc)}). "
                           f"They could be real repeat purchases or payments, so I did not delete them.",
                           "looks like a repeat of another row", "hold")
                if i:
                    issues.append(i)
    return df, stats, ex[:MAX_EXAMPLES_PER_STEP], issues


def _num(s):
    return pd.to_numeric(s, errors="coerce")


def _day(s):
    return pd.to_datetime(s.astype("string").str[:10], format="%Y-%m-%d", errors="coerce")


def check_rules(df, rules, ctx):
    issues = []
    for c, (lo, hi) in rules.ranges.items():
        n = _num(df[c])
        mask = ((n < lo) if lo is not None else False) | ((n > hi) if hi is not None else False)
        if isinstance(mask, bool) or not mask.any():
            continue
        if lo == 0 and hi is None:
            msg, short = f"{{values}} in '{nice(c)}' below zero. It could be a refund or a typing slip, so I won't change the sign myself.", f"{nice(c)} below zero"
        else:
            lim = f"{lo if lo is not None else 'any'} to {hi if hi is not None else 'any'}"
            msg, short = f"{{values}} in '{nice(c)}' outside the expected range ({lim}).", f"{nice(c)} out of range"
        i = _issue(ctx, "rules", "out_of_range", c, df.index[mask.fillna(False)], msg, short, "review")
        if i:
            issues.append(i)
    for c in rules.outlier_cols:
        n = _num(df[c])
        if n.notna().sum() < 30 or not n.median() > 0:
            continue
        mask = (n > rules.outlier_factor * n.median()).fillna(False)
        if mask.any():
            i = _issue(ctx, "rules", "unusually_big", c, df.index[mask],
                       f"{{values}} in '{nice(c)}' far bigger than the rest (over {rules.outlier_factor:g} times the typical value). "
                       f"It may be an extra zero or a different unit, so I did not rescale it.",
                       f"{nice(c)} unusually big", "review")
            if i:
                issues.append(i)
    today = pd.Timestamp(ctx.get("today") or date.today())
    for c in rules.no_future:
        mask = (_day(df[c]) > today).fillna(False)
        if mask.any():
            i = _issue(ctx, "rules", "future_date", c, df.index[mask],
                       f"{{dates}} in '{nice(c)}' that are in the future, which is unusual for this kind of data.",
                       f"{nice(c)} is in the future", "hold")
            if i:
                issues.append(i)
    for a, b in rules.date_pairs:
        mask = (_day(df[b]) < _day(df[a])).fillna(False)
        if mask.any():
            i = _issue(ctx, "rules", "dates_out_of_order", b, df.index[mask],
                       f"{{rows}} where '{nice(b)}' is earlier than '{nice(a)}'. One of the two dates is probably wrong, and I can't tell which.",
                       f"{nice(b)} is before {nice(a)}", "review")
            if i:
                issues.append(i)
    return df, Counter(), [], issues


def check_totals(df, rules, ctx):
    issues = []
    for t, a, b in rules.totals:
        nt, na, nb = _num(df[t]), _num(df[a]), _num(df[b])
        ok = nt.notna() & na.notna() & nb.notna()
        mask = ok & ((nt - na * nb).abs() > 0.011)
        if mask.any():
            r = df.index[mask][0]
            i = _issue(ctx, "totals", "total_mismatch", t, df.index[mask],
                       f"{{rows}} where '{nice(t)}' does not equal {nice(a)} x {nice(b)} "
                       f"(for example row {r + ctx.get('row_offset', 2)}: {na[r]:g} x {nb[r]:g} = {na[r] * nb[r]:,.2f}, but it says {nt[r]:,.2f}). "
                       f"I can't tell which of the three numbers is wrong.",
                       f"{nice(t)} does not add up", "review")
            if i:
                issues.append(i)
    return df, Counter(), [], issues


STEPS = {"trim": trim_spaces, "missing": fill_missing, "labels": fix_labels, "numbers": fix_numbers,
         "dates": fix_dates, "duplicates": remove_duplicates, "rules": check_rules, "totals": check_totals}
AREA = {"trim": None, "missing": "missing", "labels": "labels", "numbers": "numbers", "dates": "dates",
        "duplicates": "duplicates", "rules": "rules", "totals": "totals"}
FULL_RUN = ["trim", "missing", "labels", "numbers", "dates", "duplicates", "rules", "totals"]
