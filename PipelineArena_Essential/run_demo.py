import os
from make_data import make_clean
from engine.faults import FAULTS
from engine.incident import build_incident, LEVELS
from grader.grade import grade

os.makedirs("data/clean", exist_ok=True)
clean = make_clean()
clean.to_csv("data/clean/transactions.csv", index=False)

print("##### All 6 faults (easy level) #####")
for i, fault in enumerate(FAULTS):
    public, label = build_incident(clean, fault, seed=i + 1, level="easy")
    print(f"\n[{public['incident_id']}]")
    print(" ", public["symptom"])
    print("  logs:", public["logs"])
    print("  grade (correct answer):", grade(label, label)["score"], "/ 10")

print("\n##### Same fault at 3 difficulty levels #####")
for level in LEVELS:
    public, label = build_incident(clean, "schema_drift", seed=99, level=level)
    print(f"{level:>6}: logs = {public['logs']}")
