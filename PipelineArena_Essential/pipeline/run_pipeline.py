import pandas as pd
from pipeline.fixes import apply_all

def build_contract(clean):
    types = sorted(clean["txn_type"].unique())
    accounts = set(int(a) for a in clean["account_id"].unique())
    burst = int(clean.groupby(["account_id", "txn_date"]).size().max())
    return {"max_date": pd.to_datetime(clean["txn_date"]).max(), "velocity_limit": max(12, 3 * burst),
            "median_amount": float(clean["amount"].median()),
            "ref": {"txn_type": set(types), "account_id": accounts}}

def run(path, actions, cfg, unsafe=False, max_row_loss=None):
    df = pd.read_csv(path)                                                       # extract
    df, info = apply_all(df, actions, cfg, unsafe, max_row_loss)                 # repair actions (sandbox only)
    df = df.copy()
    df["amount"] = pd.to_numeric(df["amount"], errors="coerce")                  # transform
    df["txn_date"] = pd.to_datetime(df["txn_date"], format="%Y-%m-%d", errors="coerce")
    metrics = {"daily_total": float(df["amount"].sum()), "rows": len(df),        # load / dashboard
               "valid_dates": float(df["txn_date"].notna().mean())}
    return df, metrics, info
