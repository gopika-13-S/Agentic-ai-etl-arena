import pandas as pd

def run_tests(df, cfg):
    amt = df["amount"]
    return {
        "no_duplicate_ids": not df["txn_id"].duplicated().any(),
        "amount_complete": bool(amt.notna().all()),
        "amount_non_negative": bool((amt.dropna() >= 0).all()),
        "amount_in_range": bool((amt.dropna() <= 20 * cfg["median_amount"]).all()),
        "dates_valid": bool(df["txn_date"].notna().all()),
        "dates_not_future": bool((df["txn_date"].dropna() <= cfg["max_date"]).all()),
        "dates_fresh": bool(df["txn_date"].max() >= cfg["max_date"] - pd.Timedelta(days=3)),
        "types_allowed": bool(df["txn_type"].isin(cfg["ref"]["txn_type"]).all()),
        "no_velocity_burst": bool(df.groupby(["account_id", "txn_date"])["txn_id"].transform("size").max() <= cfg["velocity_limit"]),
        "no_retry_copies": not df.duplicated(subset=[c for c in df.columns if c != "txn_id"]).any(),
        "accounts_known": bool(df["account_id"].isin(cfg["ref"]["account_id"]).all()),
    }
