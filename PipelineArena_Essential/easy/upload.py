"""Load a CSV / TSV / JSON / JSON Lines file without ever crashing the app.

`load_file` NEVER raises. It returns a LoadResult: either a table, or a plain-language error telling the
person what to do next. Everything is read as text so nothing is converted behind their back.
"""
import csv
import io
import json
import re
from dataclasses import dataclass, field
from typing import Optional

import numpy as np
import pandas as pd

MAX_BYTES = 10 * 1024 * 1024
MAX_ROWS = 100_000
MAX_COLUMNS = 100
SUPPORTED = ("csv", "tsv", "txt", "json", "jsonl", "ndjson")

PRIVACY_NOTE = ("Privacy reminder: please don't upload real customer details (phone numbers, email addresses, account or "
                "card numbers) unless you are allowed to use them. Practice with made-up or anonymised data. Your file is "
                "only held in this browser session and is never saved on the server.")


@dataclass
class LoadResult:
    df: Optional[pd.DataFrame] = None
    error: str = ""
    notes: list = field(default_factory=list)
    pii: list = field(default_factory=list)
    row_offset: int = 2
    fmt: str = ""
    raw: bytes = b""

    @property
    def ok(self):
        return self.df is not None


def _fail(msg):
    return LoadResult(error=msg)


def _decode(data):
    notes = []
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16"), notes
    try:
        return data.decode("utf-8-sig"), notes
    except UnicodeDecodeError:
        pass
    notes.append("This file was not saved in the usual text format, so a few special characters may look odd.")
    try:
        return data.decode("cp1252"), notes
    except UnicodeDecodeError:
        return data.decode("latin-1"), notes


def _clean_headers(cols):
    out, seen = [], {}
    for i, c in enumerate(cols):
        name = str(c).replace("\ufeff", "").strip() or f"column_{i + 1}"
        if name in seen:
            seen[name] += 1
            name = f"{name}_{seen[name]}"
        else:
            seen[name] = 1
        out.append(name)
    return out


def _cell(v):
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return np.nan
    if isinstance(v, (dict, list)):
        return json.dumps(v, ensure_ascii=False)
    return str(v)


def _frame(rows, cols, index=None):
    df = pd.DataFrame(rows, columns=cols, index=index, dtype=object)
    df = df.map(lambda v: np.nan if (isinstance(v, str) and v == "") else v)
    return df.astype(object).where(df.notna(), np.nan)


def _read_csv(text, delim):
    csv.field_size_limit(1_000_000)
    reader = csv.reader(io.StringIO(text), delimiter=delim)
    try:
        header = next(reader)
    except StopIteration:
        return None, "That file is empty. Please choose a file that has column names in the first row.", []
    except csv.Error as e:
        return None, "I couldn't read that file as a table (" + str(e)[:80] + "). Is it really a CSV file?", []
    cols = _clean_headers(header)
    good, index, bad, k = [], [], [], 0
    try:
        for row in reader:
            if not row or all(not c.strip() for c in row):
                continue
            if len(row) == len(cols):
                good.append(row)
                index.append(k)
            else:
                bad.append((reader.line_num, " ".join(row)[:80]))
            k += 1
            if k > MAX_ROWS:
                return None, f"This file has more than {MAX_ROWS:,} rows. Please upload a smaller part of it.", []
    except csv.Error as e:
        return None, f"The file breaks off in the middle of a row ({str(e)[:80]}). Please check it opens correctly in a spreadsheet.", []
    return (cols, good, index), "", bad


def _json_records(obj):
    if isinstance(obj, list):
        if obj and all(isinstance(x, dict) for x in obj):
            return obj
        return None
    if isinstance(obj, dict):
        lists = [v for v in obj.values() if isinstance(v, list)]
        if len(lists) == 1 and lists[0] and all(isinstance(x, dict) for x in lists[0]):
            return lists[0]
        if obj and all(isinstance(v, list) for v in obj.values()) and len({len(v) for v in obj.values()}) == 1:
            return pd.DataFrame(obj).to_dict("records")             # {"col": [..], "col2": [..]}
        if obj and not any(isinstance(v, (list, dict)) for v in obj.values()):
            return [obj]                                           # one single record
    return None


def _read_json(text):
    try:
        obj = json.loads(text)
    except json.JSONDecodeError:
        recs = []
        for n, line in enumerate(text.splitlines(), 1):
            if not line.strip():
                continue
            try:
                recs.append(json.loads(line))
            except json.JSONDecodeError:
                return None, (f"I couldn't read this JSON file. It stops making sense around line {n}. "
                              f"Check for a missing comma, bracket or quote, or export it again.")
        obj = recs
    recs = _json_records(obj)
    if not recs:
        return None, ("This JSON isn't a table I can work with. I need a list of records, like "
                      '[{"id": 1, "amount": 20}, {"id": 2, "amount": 35}].')
    if len(recs) > MAX_ROWS:
        return None, f"This file has more than {MAX_ROWS:,} records. Please upload a smaller part of it."
    flat = pd.json_normalize(recs, sep="_")
    return flat, ""


def scan_pii(df):
    """Heads-up only. Looks at column names and a few values, never prints or stores the values themselves."""
    words = {"email": "email addresses", "phone": "phone numbers", "mobile": "phone numbers", "aadhaar": "ID numbers",
             "aadhar": "ID numbers", "ssn": "ID numbers", "passport": "ID numbers", "pan": "ID numbers",
             "card": "card numbers", "iban": "bank account numbers", "address": "home addresses"}
    hits = {}
    for c in df.columns:
        toks = set(re.split(r"[^a-z0-9]+", str(c).lower()))
        for w, what in words.items():
            if w in toks or (w == "email" and "mail" in toks):
                hits[c] = what
        if "account" in toks and ({"number", "no", "num"} & toks):
            hits[c] = "bank account numbers"
    email = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")
    phone = re.compile(r"^\+?\d[\d\s\-()]{8,14}\d$")
    for c in df.columns:
        if c in hits:
            continue
        vals = [str(v) for v in df[c].dropna().head(200) if str(v).strip()]
        if len(vals) < 3:
            continue
        if sum(bool(email.match(v)) for v in vals) / len(vals) >= 0.3:
            hits[c] = "email addresses"
        elif sum(bool(phone.match(v)) and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", v) for v in vals) / len(vals) >= 0.5 \
                and not re.search(r"(?i)amount|price|total|cost|id$|date", str(c)):
            hits[c] = "phone numbers"
    return [f"The column '{c}' looks like it holds {what}." for c, what in hits.items()]


def load_file(name, data):
    """name: the file's name. data: its bytes. Always returns a LoadResult."""
    try:
        return _load(name or "", data or b"")
    except Exception as e:                                          # last line of defence: never crash the app
        return _fail("Something went wrong while reading that file, so I stopped. Please check that it opens "
                     "normally in a spreadsheet, then try again. (" + type(e).__name__ + ")")


def _load(name, data):
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if not data:
        return _fail("That file is empty. Please choose a file with some data in it.")
    if len(data) > MAX_BYTES:
        return _fail(f"That file is too big ({len(data) / 1e6:.1f} MB). The limit is {MAX_BYTES // 2**20} MB. Try uploading a smaller part of it.")
    head = data[:8]
    if head.startswith(b"PK\x03\x04") or ext in ("xlsx", "xls", "xlsm"):
        return _fail("That looks like an Excel file. In Excel, choose File > Save As > CSV (Comma delimited), then upload that file.")
    if head.startswith(b"%PDF") or ext == "pdf":
        return _fail("That is a PDF, not a data table. Please upload a CSV or JSON file.")
    if ext and ext not in SUPPORTED:
        return _fail(f"I can read CSV, TSV and JSON files, but not '.{ext}' files. Please save your data as CSV or JSON and try again.")
    if b"\x00" in data[:4096] and not data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return _fail("That file doesn't look like plain text, so it may be damaged or in a different format. Please export it as CSV or JSON.")
    text, notes = _decode(data)
    stripped = text.lstrip()
    use_json = ext in ("json", "jsonl", "ndjson") or (ext in ("", "txt") and stripped[:1] in ("[", "{"))
    if use_json:
        flat, err = _read_json(text)
        if err:
            return _fail(err)
        cols = _clean_headers(flat.columns)
        df = _frame([[_cell(v) for v in r] for r in flat.itertuples(index=False, name=None)], cols)
        fmt, offset = "JSON", 1
    else:
        sample = text[:5000]
        try:
            delim = csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
        except csv.Error:
            delim = "\t" if ext == "tsv" else ","
        parsed, err, bad = _read_csv(text, delim)
        if err:
            return _fail(err)
        cols, rows, index = parsed
        df = _frame(rows, cols, index)
        fmt, offset = "CSV", 2
        if bad:
            lines = ", ".join(str(n) for n, _ in bad[:5]) + ("..." if len(bad) > 5 else "")
            notes.append(f"{len(bad)} line{'s' if len(bad) != 1 else ''} had a different number of columns than the header "
                         f"(line {lines}), so I left {'them' if len(bad) != 1 else 'it'} out. Please check the original file.")
    if len(df.columns) > MAX_COLUMNS:
        return _fail(f"That file has {len(df.columns)} columns. I can handle up to {MAX_COLUMNS}. Try removing the ones you don't need.")
    if len(df.columns) < 2:
        return _fail("I only found one column. If your file uses semicolons or tabs between values, save it as a normal CSV and try again.")
    if len(df) == 0:
        return _fail("I found the column names but no data rows underneath them.")
    if len(df) > MAX_ROWS:
        return _fail(f"This file has more than {MAX_ROWS:,} rows. Please upload a smaller part of it.")
    return LoadResult(df=df, notes=notes, pii=scan_pii(df), row_offset=offset, fmt=fmt, raw=data)


def from_frame(df, source="connected data"):
    """For connectors: same treatment as an uploaded file (all text, same limits)."""
    if df is None or not len(df) or len(df.columns) < 2:
        return _fail("I didn't get a table with at least two columns and some rows.")
    if len(df) > MAX_ROWS:
        return _fail(f"That returned more than {MAX_ROWS:,} rows. Please ask for a smaller part of it.")
    df = _frame([[_cell(v) for v in r] for r in df.itertuples(index=False, name=None)], _clean_headers(df.columns))
    return LoadResult(df=df, pii=scan_pii(df), row_offset=1, fmt=source)
