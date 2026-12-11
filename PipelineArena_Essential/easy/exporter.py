"""Download helpers: the cleaned file (CSV or JSON), the rows held aside, and a plain-language change report."""
import io
import json
import os
import re
from datetime import datetime
from decimal import Decimal

import pandas as pd

from easy.parsing import parse_number
from easy.workspace import describe_stats

FORMULA_START = ("=", "+", "@", "\t", "\r")


def _safe_cell(v):
    """Spreadsheets run text that starts with = + @ as a formula. A leading ' keeps it as plain text."""
    if isinstance(v, str) and v:
        if v.startswith(FORMULA_START) or (v.startswith("-") and parse_number(v)[1] != "ok"):
            return "'" + v
    return v


def _csv_bytes(df, keep_index_as=None):
    out = df.copy()
    if keep_index_as:
        out.insert(0, keep_index_as, out.index)
    out = out.map(_safe_cell)
    return out.to_csv(index=False).encode("utf-8-sig")        # BOM so Excel shows symbols like the rupee sign correctly


def cleaned_csv(ws):
    return _csv_bytes(ws.clean_frame())


def _typed(ws):
    """Numbers become real JSON numbers when a whole column is numeric; IDs and text stay text."""
    df = ws.clean_frame()
    cols = {}
    for c in df.columns:
        vals = df[c]
        if c in ws.rules.number_cols and vals.dropna().map(lambda v: parse_number(v)[1] == "ok").all():
            def as_json_number(value):
                if pd.isna(value):
                    return None
                # Use the same locale/currency-aware parser as the cleaning workflow.
                # Converting the original text directly fails for values such as " 2,500 ".
                normalized, status = parse_number(value)
                if status != "ok":
                    return value
                number = Decimal(normalized)
                return int(number) if number == number.to_integral_value() else float(number)

            cols[c] = vals.map(as_json_number)
        else:
            cols[c] = vals.map(lambda v: None if pd.isna(v) else v)
    return pd.DataFrame(cols, index=df.index).astype(object)


def cleaned_json(ws):
    recs = _typed(ws).to_dict("records")
    return json.dumps(recs, ensure_ascii=False, indent=2).encode("utf-8")


def held_csv(ws):
    held = pd.concat([ws.held, ws.review]) if len(ws.review) else ws.held
    held = held.sort_index().copy()
    held.index = [ws.row_number(i) for i in held.index]
    held = held.rename(columns={"_why": "why_held"})
    return _csv_bytes(held, keep_index_as="row_number")


def report_text(ws):
    st = ws.status()
    lines = [f"Data cleaning report: {ws.source}", f"Kind of data: {ws.profile_key}", f"Status: {st['label']}. {st['why']}", "",
             "What changed:"] + [f"  - {l}" for l in ws.summary_lines()] + ["", "Before and after:"]
    t = ws.summary_table()
    lines += [f"  {r.What}: {r.Before} -> {r.After}" for r in t.itertuples()]
    if ws.log:
        lines += ["", "Steps taken, in order:"] + [f"  {i}. {s}" for i, s in enumerate(ws.log, 1)]
    q = ws.open_questions()
    if q:
        lines += ["", "Still needs a decision:"] + [f"  - {i.text}" for i in q]
    return ("\n".join(lines) + "\n").encode("utf-8")


def save_copy(ws, folder):
    """Only used outside practice mode. Writes cleaned + held files into one folder and returns the paths."""
    os.makedirs(folder, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    base = re.sub(r"[^A-Za-z0-9_-]+", "_", os.path.splitext(os.path.basename(ws.source))[0])[:40] or "data"
    paths = {}
    for label, data in (("cleaned.csv", cleaned_csv(ws)), ("held_rows.csv", held_csv(ws)), ("report.txt", report_text(ws))):
        path = os.path.join(folder, f"{base}_{stamp}_{label}")
        with open(path, "wb") as f:
            f.write(data)
        paths[label] = path
    return paths
