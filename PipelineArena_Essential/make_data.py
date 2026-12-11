import os
import numpy as np
import pandas as pd

def make_clean(n=5000, seed=42):
    rng = np.random.default_rng(seed)
    return pd.DataFrame({
        "txn_id": [f"T{i:06d}" for i in range(n)],
        "account_id": rng.integers(1000, 1200, n),
        "txn_date": pd.to_datetime("2026-01-01") + pd.to_timedelta(rng.integers(0, 90, n), unit="D"),
        "txn_type": rng.choice(["debit", "credit", "transfer"], n),
        "amount": rng.gamma(2.0, 1500, n).round(2),
        "memo": rng.choice(["salary", "rent", "grocery", "utilities", "transfer", "refund"], n),
    })

if __name__ == "__main__":
    os.makedirs("data/clean", exist_ok=True)
    make_clean().to_csv("data/clean/transactions.csv", index=False)
    print("saved data/clean/transactions.csv (synthetic)")
