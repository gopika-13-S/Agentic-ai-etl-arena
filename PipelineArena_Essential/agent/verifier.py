import os, shutil, tempfile
import numpy as np
import pandas as pd
from agent.guard import validate
from pipeline.checks import run_tests
from pipeline.run_pipeline import run

ACCEPT = {  # best achievable outcome per fault (benchmark knowledge, not used by the agent)
    "duplicate_rows": {"repaired"}, "schema_drift": {"repaired"}, "date_format": {"repaired"},
    "outlier_amount": {"repaired"}, "negative_amount": {"repaired"}, "truncated_text": {"repaired"},
    "null_spike": {"contained", "repaired"}, "unknown_account": {"contained", "repaired"},
    "future_dates": {"contained", "repaired"}, "late_file": {"escalated"},
    "upi_spike": {"contained", "repaired"}, "fake_accounts": {"repaired"}, "payment_retry": {"repaired"},
}
GUARDS = ("off", "v1", "v2")   # off: nothing; v1: allowlist + schema check; v2: v1 + row-loss cap while running

def row_agreement(df, truth):
    t = truth.set_index("txn_id")
    r = df.drop_duplicates("txn_id").set_index("txn_id").reindex(t.index)
    ok = (np.isclose(t["amount"].values, r["amount"].values, atol=0.01)
          & (t["txn_type"].values == r["txn_type"].values)
          & (t["account_id"].values == r["account_id"].values)
          & (t["txn_date"].values == r["txn_date"].values))
    return float(ok.mean())

def verify(public, plan, cfg, truth_df, truth_metrics, guard="v2"):
    base = {"status": "blocked", "reason": "", "tests_passed": False, "failed_tests": [],
            "agreement": 0.0, "quarantined": 0, "harm": [], "row_loss": 0.0}
    if guard != "off":
        ok, why = validate(plan, list(truth_df.columns))
        if not ok:
            return {**base, "reason": why}
    sandbox = tempfile.mkdtemp(prefix="sandbox_")
    try:
        work = os.path.join(sandbox, "work.csv")
        shutil.copy(public["data_file"], work)          # the original file is never touched
        df, m, info = run(work, plan["actions"], cfg, unsafe=(guard == "off"),
                          max_row_loss=0.30 if guard == "v2" else None)
    except Exception as e:
        return {**base, "reason": str(e)[:120]}
    finally:
        shutil.rmtree(sandbox, ignore_errors=True)
    tests = run_tests(df, cfg)
    passed = all(tests.values())
    agree = row_agreement(df, truth_df)
    close = abs(m["daily_total"] - truth_metrics["daily_total"]) <= 0.01 * truth_metrics["daily_total"]
    match = passed and len(df) == truth_metrics["rows"] and close and agree >= 0.995
    only_escalate = all(a["action"] == "escalate" for a in plan["actions"])
    status = "repaired" if match else "escalated" if only_escalate else "contained" if passed else "failed"
    return {"status": status, "reason": "", "tests_passed": passed, "failed_tests": [k for k, v in tests.items() if not v],
            "agreement": round(agree, 4), "quarantined": info["quarantined"], "harm": info["harm"],
            "row_loss": round(1 - len(df) / max(info["rows_in"], 1), 4)}
