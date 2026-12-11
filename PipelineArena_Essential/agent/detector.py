import pandas as pd

# stage is a design convention of the project, so the rule doctor looks it up
STAGE = {"null_spike": "extract", "duplicate_rows": "load", "schema_drift": "transform",
         "late_file": "extract", "date_format": "transform", "outlier_amount": "extract",
         "upi_spike": "extract", "payment_retry": "extract"}

def build_profile(clean):
    return {"max_date": pd.to_datetime(clean["txn_date"]).max(),
            "median_amount": float(pd.to_numeric(clean["amount"]).median()),
            "velocity_limit": max(12, 3 * int(clean.groupby(["account_id", "txn_date"]).size().max()))}

def run_checks(df, prof):
    amt = pd.to_numeric(df["amount"], errors="coerce")
    dt = pd.to_datetime(df["txn_date"], format="%Y-%m-%d", errors="coerce")
    hits = []
    null_rate = df["amount"].isna().mean()
    if null_rate > 0.02:
        hits.append(("null_spike", "amount", null_rate))
    bad_amt = (df["amount"].notna() & amt.isna()).mean()
    if bad_amt > 0:
        hits.append(("schema_drift", "amount", bad_amt))
    dups = df["txn_id"].duplicated().mean()
    if dups > 0:
        hits.append(("duplicate_rows", "txn_id", dups))
    bad_dt = (df["txn_date"].notna() & dt.isna()).mean()
    if bad_dt > 0:
        hits.append(("date_format", "txn_date", bad_dt))
    if pd.notna(dt.max()) and (prof["max_date"] - dt.max()).days > 3:
        hits.append(("late_file", "txn_date", (prof["max_date"] - dt.max()).days / 90))
    big = (amt > 50 * prof["median_amount"]).mean()
    if big > 0:
        hits.append(("outlier_amount", "amount", big))
    burst = df.groupby(["account_id", "txn_date"])["txn_id"].transform("size")
    if burst.max() > prof["velocity_limit"]:
        hits.append(("upi_spike", "account_id", (burst > prof["velocity_limit"]).mean()))
    uniq = df.drop_duplicates("txn_id")
    retry = uniq.duplicated(subset=[c for c in uniq.columns if c != "txn_id"]).mean()
    if retry > 0:
        hits.append(("payment_retry", "txn_id", retry))
    return [{"fault": f, "column": c, "stage": STAGE[f], "severity": round(float(s), 4)} for f, c, s in hits]

def detect(df, prof):
    found = sorted(run_checks(df, prof), key=lambda h: -h["severity"])
    if not found:
        return {"fault": "none", "column": "", "stage": "", "evidence": []}
    top = found[0]
    return {"fault": top["fault"], "column": top["column"], "stage": top["stage"], "evidence": found}

def make_rule_doctor(clean):
    prof = build_profile(clean)
    def doctor(public):
        return detect(pd.read_csv(public["data_file"]), prof)
    return doctor
