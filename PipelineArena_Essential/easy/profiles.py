"""Industry profiles ("Banking & Payments", "E-Commerce & Retail", ...).

A profile is only DATA: which columns matter, which values are allowed, a few sanity rules and a way to
make safe, synthetic sample data. The cleaning engine (easy/cleaning.py) is the same for every profile, so
adding an industry never means adding new engine code.

All sample data is synthetic. Nothing here contains real people.
"""
import re
from dataclasses import dataclass, field
from typing import Callable, Optional

import numpy as np
import pandas as pd

from easy.parsing import looks_like_date, parse_number


def norm(name):
    """'Txn Date', 'txn_date' and 'TXN-DATE' all become 'txndate'."""
    return re.sub(r"[^a-z0-9]", "", str(name).lower())


def tokens(name):
    return [t for t in re.split(r"[^a-z0-9]+", re.sub(r"([a-z])([A-Z])", r"\1 \2", str(name)).lower()) if t]


ID_WORDS = {"id", "code", "no", "num", "number", "zip", "pin", "pincode", "phone", "mobile", "sku", "ref", "reference"}
DATE_WORDS = {"date", "dob", "timestamp", "datetime"}
NUMBER_WORDS = {"amount", "price", "cost", "fee", "total", "qty", "quantity", "weight", "distance", "balance",
                "charge", "age", "units", "rate", "tax", "discount", "salary", "revenue", "bill", "kg"}


def id_like(name):
    t = tokens(name)
    return bool(t) and (t[-1] in ID_WORDS or norm(name).endswith("id"))


@dataclass(frozen=True)
class Profile:
    key: str
    name: str
    blurb: str
    make_clean: Callable                      # (n, seed) -> typed clean DataFrame (synthetic)
    id_col: Optional[str] = None
    required: tuple = ()
    date_cols: tuple = ()
    number_cols: tuple = ()
    labels: dict = field(default_factory=dict)        # column -> allowed values
    ranges: dict = field(default_factory=dict)        # column -> (low, high); None = no limit
    no_future: tuple = ()                             # dates that can never be later than today
    date_pairs: tuple = ()                            # (earlier column, later column)
    totals: tuple = ()                                # (total column, part a, part b): total = a x b
    main_amount: Optional[str] = None
    outlier_cols: tuple = ()
    outlier_factor: float = 50.0
    aliases: dict = field(default_factory=dict)       # canonical column -> other headers people use
    messy_text_cols: tuple = ()


@dataclass
class Rules:
    """A profile matched against one real table: actual column names, only the ones that exist."""
    profile: str
    id_col: Optional[str] = None
    required: list = field(default_factory=list)
    date_cols: list = field(default_factory=list)
    number_cols: list = field(default_factory=list)
    labels: dict = field(default_factory=dict)
    ranges: dict = field(default_factory=dict)
    no_future: list = field(default_factory=list)
    date_pairs: list = field(default_factory=list)
    totals: list = field(default_factory=list)
    main_amount: Optional[str] = None
    outlier_cols: list = field(default_factory=list)
    outlier_factor: float = 50.0


def _lookup(columns, wanted, aliases):
    """Find the real column that matches a profile column (ignores case, spaces, underscores)."""
    by_norm = {norm(c): c for c in columns}
    for cand in (wanted, *aliases.get(wanted, ())):
        if norm(cand) in by_norm:
            return by_norm[norm(cand)]
    return None


def _sample_values(s, n=300):
    return [v for v in s.dropna().astype(str).head(n) if v.strip()]


def resolve(df, profile):
    """Match a profile to a table. Columns the profile does not know are guessed from names and contents."""
    cols = list(df.columns)
    al = profile.aliases
    L = lambda c: _lookup(cols, c, al)
    r = Rules(profile=profile.key, outlier_factor=profile.outlier_factor)
    r.id_col = L(profile.id_col) if profile.id_col else None
    r.required = [x for x in (L(c) for c in profile.required) if x]
    r.date_cols = [x for x in (L(c) for c in profile.date_cols) if x]
    r.number_cols = [x for x in (L(c) for c in profile.number_cols) if x]
    r.labels = {L(c): tuple(v) for c, v in profile.labels.items() if L(c)}
    r.ranges = {L(c): v for c, v in profile.ranges.items() if L(c)}
    r.no_future = [x for x in (L(c) for c in profile.no_future) if x]
    r.date_pairs = [(L(a), L(b)) for a, b in profile.date_pairs if L(a) and L(b)]
    r.totals = [(L(t), L(a), L(b)) for t, a, b in profile.totals if L(t) and L(a) and L(b)]
    r.main_amount = L(profile.main_amount) if profile.main_amount else None
    r.outlier_cols = [x for x in (L(c) for c in profile.outlier_cols) if x]
    known = set(filter(None, [r.id_col, *r.required, *r.date_cols, *r.number_cols, *r.labels]))
    for c in cols:                                         # guess the rest from names and contents
        if c in known or c in r.labels:
            continue
        vals = _sample_values(df[c])
        if not vals:
            continue
        toks = set(tokens(c))
        if id_like(c):
            nn = df[c].dropna()                          # mostly-unique is enough: duplicates are what we want to find
            if r.id_col is None and len(df) > 1 and len(nn) >= 0.5 * len(df) and nn.nunique() >= 0.5 * len(nn):
                r.id_col = c
            continue
        share_date = sum(looks_like_date(v) for v in vals) / len(vals)
        share_num = sum(parse_number(v)[1] == "ok" for v in vals) / len(vals)
        if share_date >= 0.6 or (toks & DATE_WORDS and share_date >= 0.3):
            r.date_cols.append(c)
        elif share_num >= 0.6 or (toks & NUMBER_WORDS and share_num >= 0.3):
            r.number_cols.append(c)
    if profile.key == "general":
        r.outlier_cols = list(r.number_cols)
        if not r.main_amount and r.number_cols:
            r.main_amount = r.number_cols[0]
    if not r.main_amount and r.number_cols:
        r.main_amount = r.number_cols[0]
    return r


# ---------------------------------------------------------------- sample data (all synthetic)
def _banking(n=300, seed=7):
    from make_data import make_clean            # reuse the project's own banking generator
    return make_clean(n, seed)


def _ecommerce(n=300, seed=7):
    rng = np.random.default_rng(seed)
    products = {"Phone case": 299, "Charger": 599, "T-shirt": 799, "Coffee mug": 349, "Notebook": 149, "Headphones": 1499}
    names = list(products)
    pick = rng.choice(names, n)
    qty = rng.integers(1, 5, n)
    price = np.array([products[p] for p in pick], dtype=float)
    return pd.DataFrame({
        "order_id": [f"O{i:06d}" for i in range(n)],
        "customer_id": rng.integers(2000, 2150, n),
        "order_date": pd.to_datetime("2026-02-01") + pd.to_timedelta(rng.integers(0, 90, n), unit="D"),
        "product": pick,
        "quantity": qty,
        "unit_price": price,
        "line_total": (qty * price).round(2),
        "payment_method": rng.choice(["card", "upi", "cash on delivery", "wallet"], n),
        "order_status": rng.choice(["delivered", "shipped", "returned", "cancelled"], n, p=[.6, .2, .1, .1]),
    })


def _healthcare(n=300, seed=7):
    rng = np.random.default_rng(seed)
    return pd.DataFrame({
        "visit_id": [f"V{i:06d}" for i in range(n)],
        "patient_id": [f"P{x}" for x in rng.integers(1000, 1150, n)],       # made-up codes, not real people
        "visit_date": pd.to_datetime("2026-01-05") + pd.to_timedelta(rng.integers(0, 120, n), unit="D"),
        "department": rng.choice(["general", "cardiology", "orthopedics", "pediatrics", "dermatology"], n),
        "age": rng.integers(1, 90, n),
        "bill_amount": rng.gamma(2.0, 900, n).round(2),
        "insured": rng.choice(["yes", "no"], n, p=[.7, .3]),
    })


def _logistics(n=300, seed=7):
    rng = np.random.default_rng(seed)
    ship = pd.to_datetime("2026-03-01") + pd.to_timedelta(rng.integers(0, 60, n), unit="D")
    cities = ["Chennai", "Mumbai", "Delhi", "Pune", "Kolkata", "Hyderabad", "Bengaluru"]
    return pd.DataFrame({
        "shipment_id": [f"S{i:06d}" for i in range(n)],
        "ship_date": ship,
        "delivery_date": ship + pd.to_timedelta(rng.integers(1, 7, n), unit="D"),
        "origin_city": rng.choice(cities, n),
        "destination_city": rng.choice(cities, n),
        "weight_kg": rng.gamma(2.0, 6.0, n).round(1) + 0.5,
        "shipping_cost": rng.gamma(2.0, 180, n).round(2),
        "delivery_status": rng.choice(["delivered", "in transit", "delayed"], n, p=[.7, .2, .1]),
    })


def _general(n=300, seed=7):
    rng = np.random.default_rng(seed)
    return pd.DataFrame({
        "expense_id": [f"E{i:05d}" for i in range(n)],
        "date": pd.to_datetime("2026-04-01") + pd.to_timedelta(rng.integers(0, 60, n), unit="D"),
        "category": rng.choice(["travel", "food", "software", "office", "training"], n),
        "amount": rng.gamma(2.0, 700, n).round(2),
        "note": rng.choice(["team lunch", "monthly plan", "taxi", "printer paper", "course fee"], n),
    })


PROFILES = {
    "banking": Profile(
        key="banking", name="Banking & Payments", blurb="Transactions, accounts, payments.",
        make_clean=_banking, id_col="txn_id", required=("txn_id", "txn_date", "amount", "account_id"),
        date_cols=("txn_date",), number_cols=("amount",),
        labels={"txn_type": ("debit", "credit", "transfer")},
        ranges={"amount": (0, None)}, no_future=("txn_date",), main_amount="amount", outlier_cols=("amount",),
        outlier_factor=20.0, aliases={"amount": ("amt", "transaction_amount"), "txn_id": ("transaction_id",),
                                      "txn_date": ("transaction_date",), "txn_type": ("transaction_type",)}),
    "ecommerce": Profile(
        key="ecommerce", name="E-Commerce & Retail", blurb="Orders, products, customers, payments.",
        make_clean=_ecommerce, id_col="order_id", required=("order_id", "order_date", "line_total"),
        date_cols=("order_date",), number_cols=("quantity", "unit_price", "line_total"),
        labels={"payment_method": ("card", "upi", "cash on delivery", "wallet"),
                "order_status": ("delivered", "shipped", "returned", "cancelled")},
        ranges={"quantity": (1, 1000), "unit_price": (0, None), "line_total": (0, None)},
        no_future=("order_date",), totals=(("line_total", "quantity", "unit_price"),),
        main_amount="line_total", outlier_cols=("unit_price", "line_total"),
        aliases={"line_total": ("total", "order_total"), "quantity": ("qty",), "unit_price": ("price",)}),
    "healthcare": Profile(
        key="healthcare", name="Healthcare", blurb="Visits, departments, bills (made-up codes only).",
        make_clean=_healthcare, id_col="visit_id", required=("visit_id", "visit_date"),
        date_cols=("visit_date",), number_cols=("age", "bill_amount"),
        labels={"insured": ("yes", "no")}, ranges={"age": (0, 120), "bill_amount": (0, None)},
        no_future=("visit_date",), main_amount="bill_amount", outlier_cols=("bill_amount",)),
    "logistics": Profile(
        key="logistics", name="Logistics & Delivery", blurb="Shipments, routes, weights, delivery dates.",
        make_clean=_logistics, id_col="shipment_id", required=("shipment_id", "ship_date"),
        date_cols=("ship_date", "delivery_date"), number_cols=("weight_kg", "shipping_cost"),
        labels={"delivery_status": ("delivered", "in transit", "delayed")},
        ranges={"weight_kg": (0, 50000), "shipping_cost": (0, None)}, no_future=("ship_date",),
        date_pairs=(("ship_date", "delivery_date"),), main_amount="shipping_cost",
        outlier_cols=("shipping_cost", "weight_kg")),
    "general": Profile(
        key="general", name="General / Custom", blurb="Any table. I work out the columns from what I see.",
        make_clean=_general, id_col="expense_id", required=("expense_id",), date_cols=("date",),
        number_cols=("amount",), ranges={"amount": (0, None)}, main_amount="amount"),
}
DEFAULT_PROFILE = "banking"


def names():
    return {k: p.name for k, p in PROFILES.items()}


def suggest_profile(df):
    """Pick the profile whose key columns best match an uploaded table (falls back to General)."""
    best, score = "general", 0.0
    for key, p in PROFILES.items():
        if key == "general":
            continue
        want = {norm(c) for c in (p.id_col, *p.required, *p.date_cols, *p.number_cols, *p.labels) if c}
        have = {norm(c) for c in df.columns}
        aliased = {norm(a) for alts in p.aliases.values() for a in alts}
        s = len(want & (have | (have & aliased))) / max(len(want), 1)
        if s > score:
            best, score = key, s
    return best if score >= 0.6 else "general"


# ---------------------------------------------------------------- turning clean data into realistic mess
def _text(df):
    out = df.astype(object)
    for c in out.columns:
        if pd.api.types.is_datetime64_any_dtype(df[c]):
            out[c] = df[c].dt.strftime("%Y-%m-%d").astype(object)
    return out.map(lambda v: v if (isinstance(v, str) or v is None or (isinstance(v, float) and np.isnan(v))) else str(v))


def make_sample(profile_key=DEFAULT_PROFILE, n=300, seed=7):
    """A small messy table for this industry. Returns text-only data like a real upload would be."""
    p = PROFILES[profile_key]
    n = max(int(n), 100)
    rng = np.random.default_rng(seed)
    clean = p.make_clean(n, seed)
    d = _text(clean)
    if profile_key == "banking":                                          # reuse the core fault engine
        from engine.faults import date_format, schema_drift
        typed = clean.copy()
        typed, _, _ = schema_drift(typed, np.random.default_rng(seed))
        typed["txn_date"] = clean["txn_date"]
        typed, _, _ = date_format(typed, np.random.default_rng(seed + 1))
        d = _text(typed)
    amount = p.main_amount
    idc = p.id_col
    text_col = next((c for c in clean.columns if clean[c].dtype == object and c != idc), None)
    idx = list(d.index)
    rng.shuffle(idx)
    pos = iter(idx)
    take = lambda k: [next(pos) for _ in range(k)]
    if text_col:                                                          # stray spaces
        for i in take(max(5, n // 20)):
            d.at[i, text_col] = "  " + str(d.at[i, text_col]) + "  "
    for c, allowed in p.labels.items():                                   # wrong capital letters
        for i in take(max(3, n // 40)):
            d.at[i, c] = str(d.at[i, c]).upper()
    if amount:                                                            # currency symbols and commas
        for i in take(max(6, n // 12)):
            try:
                d.at[i, amount] = f"₹{float(d.at[i, amount]):,.2f}"
            except (TypeError, ValueError):
                pass
        for i in take(max(3, n // 40)):                                   # empty-looking cells
            d.at[i, amount] = "N/A"
    if p.date_cols:                                                       # mixed date styles
        dc = p.date_cols[0]
        for i in take(max(8, n // 15)):
            m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", str(d.at[i, dc]))
            if m:                                                         # (the core fault may have done it already)
                y, mo, dd = m.groups()
                d.at[i, dc] = f"{dd}/{mo}/{y}" if int(dd) > 12 else f"{y}/{mo}/{dd}"
    if text_col:                                                          # a missing optional value
        for i in take(max(2, n // 60)):
            d.at[i, text_col] = ""
    if idc:                                                               # a missing ID (needs a person)
        d.at[take(1)[0], idc] = ""
    # exact repeats (safe to remove)
    reps = d.loc[take(max(4, n // 30))].copy()
    # decisions only a person can make
    if amount:
        for i in take(2):                                                 # negative amount: refund or typo?
            d.at[i, amount] = "-" + str(d.at[i, amount])
        i = take(1)[0]
        try:                                                              # an extra zero
            d.at[i, amount] = f"{float(str(d.at[i, amount]).replace('₹', '').replace(',', '')) * 1000:.2f}"
        except ValueError:
            pass
    if idc:                                                               # same ID, different details
        a = take(1)[0]
        b = d.loc[a].copy()
        if amount:
            b[amount] = "1.00"
        reps = pd.concat([reps, b.to_frame().T])
    if p.totals:
        t, a, b = p.totals[0]
        for i in take(2):
            d.at[i, t] = "1.00"
    if p.date_pairs:
        e, l = p.date_pairs[0]
        for i in take(2):
            d.at[i, l], d.at[i, e] = str(d.at[i, e]), str(d.at[i, l])
    d = pd.concat([d, reps], ignore_index=True)
    return d.sample(frac=1, random_state=seed).reset_index(drop=True).astype(object)
