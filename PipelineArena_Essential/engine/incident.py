import hashlib, json, os
import numpy as np
from engine.faults import FAULTS, total, valid_dates
from engine.heldout import HELDOUT
from engine.upi import UPI, STORY

ALL_FAULTS = {**FAULTS, **HELDOUT, **UPI}
LEVELS = ("easy", "medium", "hard")

def make_logs(level, label, easy_logs):
    if level == "easy":
        return easy_logs
    if level == "medium":
        return [f"WARN {label['stage']}: validation warning (details not logged)"]
    return []

def symptom(clean, broken):
    t0, t1 = total(clean), total(broken)
    parts = [f"daily total {t0:,.0f} -> {t1:,.0f} ({(t1 - t0) / t0:+.1%})"]
    if len(broken) != len(clean):
        parts.append(f"row count {len(clean)} -> {len(broken)}")
    v = valid_dates(broken)
    if v < 1:
        parts.append(f"rows with a valid date: {v:.1%}")
    if abs(t1 - t0) / t0 < 1e-9 and len(broken) == len(clean) and v == 1:
        parts.append("headline numbers unchanged, but an analyst reported odd values in a report")
    return "Dashboard: " + "; ".join(parts)

def build_incident(clean, fault, seed, level="easy", out="data/generated", label_dir="data/labels"):
    rng = np.random.default_rng(seed)
    broken, label, easy_logs = ALL_FAULTS[fault](clean, rng)
    iid = "inc_" + hashlib.sha1(f"{fault}|{level}|{seed}".encode()).hexdigest()[:8]
    os.makedirs(out, exist_ok=True)
    os.makedirs(label_dir, exist_ok=True)
    broken.to_csv(f"{out}/{iid}.csv", index=False)
    with open(f"{label_dir}/{iid}.json", "w") as f:
        json.dump(label, f)
    public = {
        "incident_id": iid,
        "difficulty": level,
        "symptom": symptom(clean, broken),
        "logs": make_logs(level, label, easy_logs),
        "story": STORY.get(fault, ""),
        "sample": broken.head(3).to_dict("records"),
        "data_file": f"{out}/{iid}.csv",
    }
    return public, label
