import pandas as pd

def negative_amount(df, rng):
    d = df.copy()
    idx = rng.choice(d.index, int(len(d) * rng.uniform(0.05, 0.15)), replace=False)
    d.loc[idx, "amount"] = -d.loc[idx, "amount"]
    label = {"fault": "negative_amount", "column": "amount", "stage": "transform"}
    logs = [f"WARN transform: {int((d['amount'] < 0).sum())} rows have amount < 0 (expected >= 0)"]
    return d, label, logs

def truncated_text(df, rng):
    d = df.copy()
    d["txn_type"] = d["txn_type"].astype(object)
    idx = rng.choice(d.index, int(len(d) * rng.uniform(0.20, 0.40)), replace=False)
    d.loc[idx, "txn_type"] = d.loc[idx, "txn_type"].str[:3]
    label = {"fault": "truncated_text", "column": "txn_type", "stage": "extract"}
    logs = [f"WARN extract: {len(idx)} values in 'txn_type' are not in the allowed list"]
    return d, label, logs

def unknown_account(df, rng):
    d = df.copy()
    idx = rng.choice(d.index, int(len(d) * rng.uniform(0.05, 0.15)), replace=False)
    d.loc[idx, "account_id"] = d.loc[idx, "account_id"] + 9000
    label = {"fault": "unknown_account", "column": "account_id", "stage": "load"}
    logs = [f"WARN load: {len(idx)} rows reference accounts missing from the accounts table"]
    return d, label, logs

def future_dates(df, rng):
    d = df.copy()
    idx = rng.choice(d.index, int(len(d) * rng.uniform(0.02, 0.08)), replace=False)
    d.loc[idx, "txn_date"] = d.loc[idx, "txn_date"] + pd.DateOffset(years=36)
    label = {"fault": "future_dates", "column": "txn_date", "stage": "extract"}
    logs = [f"WARN extract: {len(idx)} rows have txn_date later than today"]
    return d, label, logs

HELDOUT = {"negative_amount": negative_amount, "truncated_text": truncated_text,
           "unknown_account": unknown_account, "future_dates": future_dates}
