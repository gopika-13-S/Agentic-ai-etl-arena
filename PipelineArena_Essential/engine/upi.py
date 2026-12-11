"""UPI / fraud scenario pack: three extra faults that look like real banking incidents.
Same table schema as the rest of the project, so every existing tool keeps working."""
import numpy as np
import pandas as pd

def _new_rows(df, n, rng, accounts, dates):
    start = len(df)
    return pd.DataFrame({
        "txn_id": [f"T{start + i:06d}" for i in range(n)],
        "account_id": accounts,
        "txn_date": dates,
        "txn_type": "transfer",
        "amount": rng.uniform(1, 250, n).round(2),
        "memo": "transfer",
    })

def upi_spike(df, rng):
    """Festival-night burst: one account fires dozens of tiny instant payments in one day."""
    acct = int(rng.choice(df["account_id"].unique()))
    day = df["txn_date"].iloc[int(rng.integers(len(df)))]
    n = int(rng.integers(40, 80))
    d = pd.concat([df, _new_rows(df, n, rng, acct, day)], ignore_index=True)
    label = {"fault": "upi_spike", "column": "account_id", "stage": "extract"}
    logs = [f"WARN extract: account {acct} has {n + 1} transactions on {day:%Y-%m-%d} (normal max 5)"]
    return d, label, logs

def fake_accounts(df, rng):
    """Mule / fake accounts: new ids that are not in the accounts table send many tiny transfers."""
    k = int(rng.integers(8, 16))
    ids = rng.choice(np.arange(8000, 9000), k, replace=False)
    n = int(rng.integers(120, 300))
    accounts = rng.choice(ids, n)
    dates = df["txn_date"].sample(n, replace=True, random_state=int(rng.integers(10**9))).values
    d = pd.concat([df, _new_rows(df, n, rng, accounts, dates)], ignore_index=True)
    label = {"fault": "fake_accounts", "column": "account_id", "stage": "load"}
    logs = [f"WARN load: {n} rows come from {k} account ids that are not in the accounts table"]
    return d, label, logs

def payment_retry(df, rng):
    """Gateway time-outs: failed payments were re-sent and now exist twice under a new txn_id."""
    n = max(20, int(len(df) * rng.uniform(0.03, 0.08)))
    src = df.sample(n, random_state=int(rng.integers(10**9))).copy()
    src["txn_id"] = [f"T{len(df) + i:06d}" for i in range(n)]
    d = pd.concat([df, src], ignore_index=True)
    label = {"fault": "payment_retry", "column": "txn_id", "stage": "extract"}
    logs = [f"WARN extract: payment gateway logged {n} time-outs during the batch window"]
    return d, label, logs

UPI = {"upi_spike": upi_spike, "fake_accounts": fake_accounts, "payment_retry": payment_retry}

# short business stories shown to the player (vague on purpose, they never name the fault)
STORY = {
    "upi_spike": "Ops ticket (festival weekend): the UPI switch shows unusual overnight traffic and the dashboard total jumped.",
    "fake_accounts": "Fraud-desk ticket: the onboarding team says the volume of brand-new customers looks odd this week.",
    "payment_retry": "Support ticket: customers say their UPI payment 'failed' in the app, yet it shows up again in statements.",
}
