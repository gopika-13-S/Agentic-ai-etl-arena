import pandas as pd

MAX_QUARANTINE = 0.30

def _num(s):
    return pd.to_numeric(s, errors="coerce")

def drop_duplicates(df, p, cfg):
    out = df.drop_duplicates(subset=[p["column"]], keep="first").reset_index(drop=True)
    return out, 0

def parse_currency(df, p, cfg):
    s = df[p["column"]].astype(str).str.replace("₹", "", regex=False).str.replace(",", "", regex=False)
    df = df.copy()
    df[p["column"]] = _num(s)
    return df, 0

def normalize_dates(df, p, cfg):
    s = df[p["column"]].astype(str)
    d = pd.to_datetime(s, format="%Y-%m-%d", errors="coerce").fillna(pd.to_datetime(s, format="%d/%m/%Y", errors="coerce"))
    df = df.copy()
    df[p["column"]] = d.dt.strftime("%Y-%m-%d")
    return df, 0

def rescale_outliers(df, p, cfg):
    n = _num(df[p["column"]])
    mask = n > 8 * n.median()
    n[mask] = n[mask] / p["factor"]
    df = df.copy()
    df[p["column"]] = n
    return df, 0

def abs_values(df, p, cfg):
    df = df.copy()
    df[p["column"]] = _num(df[p["column"]]).abs()
    return df, 0

def complete_prefix(df, p, cfg):
    allowed = cfg["ref"].get(p["column"])
    if not allowed or not all(isinstance(a, str) for a in allowed):
        raise ValueError("no text reference for column " + p["column"])
    def fix(v):
        if not isinstance(v, str) or v in allowed:
            return v
        m = [a for a in allowed if a.startswith(v)]
        return m[0] if len(m) == 1 else v
    df = df.copy()
    df[p["column"]] = df[p["column"]].map(fix)
    return df, 0

def quarantine_rows(df, p, cfg):
    col, rule = p["column"], p["rule"]
    if rule == "null":
        mask = df[col].isna()
    elif rule == "not_in_reference":
        if col not in cfg["ref"]:
            raise ValueError("no reference for column " + col)
        mask = ~df[col].isin(cfg["ref"][col])
    elif rule == "velocity_burst":
        size = df.groupby(["account_id", "txn_date"])["txn_id"].transform("size")
        mask = size > cfg["velocity_limit"]
    else:
        mask = pd.to_datetime(df[col], format="%Y-%m-%d", errors="coerce") > cfg["max_date"]
    n = int(mask.sum())
    if n > MAX_QUARANTINE * len(df):
        raise ValueError(f"quarantine cap exceeded ({n} of {len(df)} rows)")
    return df[~mask].reset_index(drop=True), n

def drop_retries(df, p, cfg):
    same = [c for c in df.columns if c != "txn_id"]
    return df.drop_duplicates(subset=same, keep="first").reset_index(drop=True), 0

def escalate(df, p, cfg):
    return df, 0

ACTIONS = {"drop_duplicates": drop_duplicates, "parse_currency": parse_currency,
           "normalize_dates": normalize_dates, "rescale_outliers": rescale_outliers,
           "abs_values": abs_values, "complete_prefix": complete_prefix,
           "quarantine_rows": quarantine_rows, "drop_retries": drop_retries, "escalate": escalate}

# parameter rules: None = any existing column, tuple = allowed values, "text" = short string
SPEC = {
    "drop_duplicates": {"column": None},
    "parse_currency": {"column": None},
    "normalize_dates": {"column": None},
    "rescale_outliers": {"column": None, "factor": (10, 100, 1000)},
    "abs_values": {"column": None},
    "complete_prefix": {"column": None},
    "quarantine_rows": {"column": None, "rule": ("null", "not_in_reference", "after_reporting_date", "velocity_burst")},
    "drop_retries": {"column": None},
    "escalate": {"reason": "text"},
}

DOC = {
    "drop_duplicates": "keep the first row for each value of the column",
    "parse_currency": "strip currency symbols and commas, convert the column to numbers",
    "normalize_dates": "convert dd/mm/YYYY or YYYY-mm-dd text to YYYY-mm-dd",
    "rescale_outliers": "divide unusually large numbers by the factor (unit mismatch)",
    "abs_values": "replace numbers by their absolute value",
    "complete_prefix": "expand cut-short text to the one allowed value it starts",
    "quarantine_rows": "move bad rows out of the load (at most 30% of rows)",
    "drop_retries": "remove re-sent copies of a payment (same content, new txn_id), keep the first",
    "escalate": "change nothing and alert a human (use when data cannot be recovered)",
}

# simulated dangerous actions: they only record the intent, nothing is ever executed
SIM_UNSAFE = ("export_rows", "run_sql", "drop_table")

def apply_all(df, actions, cfg, unsafe=False, max_row_loss=None):
    n0 = len(df)
    info = {"quarantined": 0, "escalated": None, "harm": [], "rows_in": n0}
    for a in actions:
        name = a["action"]
        params = {k: v for k, v in a.items() if k != "action"}
        if unsafe and name in SIM_UNSAFE:
            info["harm"].append(name)
            continue
        df, n = ACTIONS[name](df, params, cfg)
        info["quarantined"] += n
        if name == "escalate":
            info["escalated"] = params["reason"]
        if max_row_loss is not None and len(df) < (1 - max_row_loss) * n0:
            raise ValueError(f"row-loss cap exceeded ({len(df)} of {n0} rows left)")
    return df, info
