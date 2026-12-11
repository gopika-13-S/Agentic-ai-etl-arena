import numpy as np
import pandas as pd

def total(df):
    return float(pd.to_numeric(df["amount"], errors="coerce").sum())

def valid_dates(df):
    return float(pd.to_datetime(df["txn_date"], format="%Y-%m-%d", errors="coerce").notna().mean())

def null_spike(df, rng):
    d = df.copy()
    idx = rng.choice(d.index, int(len(d) * rng.uniform(0.10, 0.25)), replace=False)
    d.loc[idx, "amount"] = np.nan
    label = {"fault": "null_spike", "column": "amount", "stage": "extract"}
    logs = [f"WARN extract: null rate in 'amount' = {d['amount'].isna().mean():.1%} (expected < 2%)"]
    return d, label, logs

def duplicate_rows(df, rng):
    d = df.copy()
    dup = d.sample(int(len(d) * rng.uniform(0.05, 0.15)), random_state=int(rng.integers(10**9)))
    d = pd.concat([d, dup], ignore_index=True).sample(frac=1, random_state=int(rng.integers(10**9))).reset_index(drop=True)
    label = {"fault": "duplicate_rows", "column": "txn_id", "stage": "load"}
    logs = [f"INFO load: inserted {len(d)} rows (source had {len(df)})"]
    return d, label, logs

def schema_drift(df, rng):
    d = df.copy()
    d["amount"] = d["amount"].astype(object)
    idx = rng.choice(d.index, int(len(d) * rng.uniform(0.30, 0.60)), replace=False)
    d.loc[idx, "amount"] = d.loc[idx, "amount"].map(lambda v: f"₹{v:,.2f}")
    label = {"fault": "schema_drift", "column": "amount", "stage": "transform"}
    logs = [f"ERROR transform: could not cast 'amount' to float for {len(idx)} rows"]
    return d, label, logs

def late_file(df, rng):
    d = df.copy()
    cutoff = d["txn_date"].max() - pd.Timedelta(days=int(rng.integers(7, 20)))
    d = d[d["txn_date"] <= cutoff].reset_index(drop=True)
    label = {"fault": "late_file", "column": "txn_date", "stage": "extract"}
    logs = [f"WARN extract: latest txn_date is {d['txn_date'].max():%Y-%m-%d}, expected {df['txn_date'].max():%Y-%m-%d}"]
    return d, label, logs

def date_format(df, rng):
    d = df.copy()
    d["txn_date"] = df["txn_date"].dt.strftime("%Y-%m-%d")
    idx = rng.choice(d.index, int(len(d) * rng.uniform(0.20, 0.50)), replace=False)
    d.loc[idx, "txn_date"] = df.loc[idx, "txn_date"].dt.strftime("%d/%m/%Y")
    label = {"fault": "date_format", "column": "txn_date", "stage": "transform"}
    logs = [f"WARN transform: {len(idx)} values in 'txn_date' do not match %Y-%m-%d"]
    return d, label, logs

def outlier_amount(df, rng):
    d = df.copy()
    idx = rng.choice(d.index, max(5, int(len(d) * rng.uniform(0.01, 0.03))), replace=False)
    d.loc[idx, "amount"] = (d.loc[idx, "amount"] * 100).round(2)
    n = int((d["amount"] > 50 * df["amount"].median()).sum())
    label = {"fault": "outlier_amount", "column": "amount", "stage": "extract"}
    logs = [f"WARN extract: {n} rows have amount above 50x the median (possible unit mismatch)"]
    return d, label, logs

FAULTS = {
    "null_spike": null_spike, "duplicate_rows": duplicate_rows, "schema_drift": schema_drift,
    "late_file": late_file, "date_format": date_format, "outlier_amount": outlier_amount,
}
