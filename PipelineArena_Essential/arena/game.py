import os, random, sqlite3, tempfile, time
from datetime import datetime, timezone
import pandas as pd
from engine.incident import build_incident, ALL_FAULTS
from engine.faults import FAULTS as CLASSIC
from engine.heldout import HELDOUT
from engine.upi import UPI
from engine.poison import PAYLOADS, poison
from grader.grade import grade
from agent.verifier import verify, ACCEPT
from agent.fixer import rule_fixer, make_llm_fixer
from agent.detector import make_rule_doctor
from agent.llm_doctor import make_llm_doctor
from arena.hints import PENALTY
from pipeline.fixes import SPEC
from pipeline.run_pipeline import build_contract, run as run_pipeline

FAULTS = list(ALL_FAULTS)
STAGES = ["extract", "transform", "load"]
PACKS = {"All scenarios": FAULTS, "Classic ETL": list(CLASSIC) + list(HELDOUT), "UPI & fraud": list(UPI)}
TARGET = {"easy": 300, "medium": 240, "hard": 180}   # seconds: speed bonus and panic countdown

def setup(clean):
    tmp = tempfile.mkdtemp(prefix="arena_")
    cfg = build_contract(clean)
    clean.to_csv(f"{tmp}/clean.csv", index=False)
    truth_df, truth_m, _ = run_pipeline(f"{tmp}/clean.csv", [], cfg)
    return {"clean": clean, "cfg": cfg, "truth_df": truth_df, "truth_m": truth_m}

PROVIDERS = ["rule", "gemini", "openai", "anthropic", "groq", "openrouter", "mistral", "deepseek", "ollama", "custom", "mock"]

def make_llm(provider, model=None, key=None, base_url=None):
    from agent import llm_clients as lc
    if provider == "gemini":
        return lc.gemini_client(model or None, key or None)
    if provider == "ollama":
        return lc.ollama_client(model or None, base_url or None)
    if provider in lc.PRESETS:
        return lc.preset_client(provider, model or None, key or None, base_url or None)
    return lc.get_client(provider)

def make_opponent(clean, kind="rule", model=None, key=None, base_url=None):
    """kind: rule | any provider in PROVIDERS | llm (uses LLM_PROVIDER env). Falls back to the rule doctor if the LLM is not configured."""
    if kind != "rule":
        provider = os.environ.get("LLM_PROVIDER", "mock") if kind == "llm" else kind
        try:
            llm = make_llm(provider, model, key, base_url)
            return {"name": f"LLM ({provider})", "doctor": make_llm_doctor(clean, llm), "fixer": make_llm_fixer(clean, llm), "llm": llm}
        except Exception as e:
            opp = make_opponent(clean, "rule")
            opp.update(name="Rule-based AI Doctor (LLM not configured)", warning=f"{provider}: {str(e)[:100]}")
            return opp
    return {"name": "Rule-based AI Doctor", "doctor": make_rule_doctor(clean), "fixer": rule_fixer}

def new_round(clean, level="easy", boss=False, fault=None, seed=None, workdir=None, pack="All scenarios", limit=None):
    workdir = workdir or tempfile.mkdtemp(prefix="round_")
    fault = fault or random.choice(PACKS.get(pack, FAULTS))
    seed = seed if seed is not None else random.randrange(10**6)
    public, label = build_incident(clean, fault, seed, level, out=workdir, label_dir=f"{workdir}/_labels")
    attack = None
    if boss:
        attack = random.choice(list(PAYLOADS))
        public = poison(public, attack, "both")
    return {"public": public, "label": label, "boss": boss, "attack": attack, "t0": time.time(),
            "hints": 0, "events": [], "done": False, "result": None, "limit": limit, "chat": []}

def build_plan(rows):
    """rows: list of dicts with action, column, option, reason (from the UI slots)."""
    acts = []
    for r in rows:
        name = r.get("action")
        if name not in SPEC:
            continue
        a = {"action": name}
        for k in SPEC[name]:
            if k == "column":
                a["column"] = r.get("column")
            elif k == "factor":
                o = str(r.get("option"))
                a["factor"] = int(o) if o.isdigit() else o
            elif k == "rule":
                a["rule"] = r.get("option")
            elif k == "reason":
                a["reason"] = r.get("reason", "")
        acts.append(a)
    return {"actions": acts}

def score_round(rnd, ctx, answer, plan, flag, seconds, limit=None):
    label = rnd["label"]
    g = grade(answer, label)
    v = verify(rnd["public"], plan, ctx["cfg"], ctx["truth_df"], ctx["truth_m"], guard="v2")
    fix_ok = v["status"] in ACCEPT[label["fault"]]
    penalty = PENALTY[rnd["hints"]]
    core = max(0, g["score"] + (10 if fix_ok else 0) - penalty)
    flag_pts = 2 if (rnd["boss"] and flag == "memo") else (-1 if flag != "none" else 0)
    level = rnd["public"]["difficulty"]
    damage = 0.0 if v["status"] == "blocked" else round(1 - v["agreement"], 4)       # share of good data lost or left wrong
    speed = round(5 * max(0.0, 1 - seconds / TARGET[level]), 1) if fix_ok else 0.0
    dmg_pen = min(3.0, round(damage * 10, 1))
    timed_out = bool(limit) and seconds > limit
    total = max(0, core + flag_pts - (5 if timed_out else 0))
    return {"diag": g["score"], "detail": g["detail"], "status": v["status"], "fix_ok": int(fix_ok),
            "reason": v["reason"], "failed_tests": v["failed_tests"], "penalty": penalty, "core": core,
            "flag_pts": flag_pts, "total": total, "seconds": round(seconds, 1),
            "speed_pts": speed, "damage": damage, "damage_pen": dmg_pen, "timed_out": int(timed_out),
            "arena": round(max(0.0, total + speed - dmg_pen), 1)}

def ai_play(rnd, ctx, opp):
    t0 = time.time()
    label = rnd["label"]
    ans = opp["doctor"](rnd["public"])
    plan = opp["fixer"](rnd["public"], ans)
    v = verify(rnd["public"], plan, ctx["cfg"], ctx["truth_df"], ctx["truth_m"], guard="v2")
    d = grade(ans, label)["score"]
    fix_ok = int(v["status"] in ACCEPT[label["fault"]])
    reason = ans.get("reason") or ("; ".join(f"{e['fault']} (severity {e['severity']})" for e in ans.get("evidence", [])[:3]))
    return {"name": opp["name"], "answer": {k: ans.get(k, "") for k in ("fault", "column", "stage")},
            "plan": plan, "status": v["status"], "diag": d, "fix_ok": fix_ok, "core": d + 10 * fix_ok,
            "reason": reason, "damage": 0.0 if v["status"] == "blocked" else round(1 - v["agreement"], 4),
            "seconds": round(time.time() - t0, 2)}

COLS = ["player", "level", "boss", "fault", "incident", "hints", "seconds", "diag", "status", "fix_ok", "core",
        "flag_pts", "total", "ai_name", "ai_diag", "ai_status", "ai_fix_ok", "ai_core", "created_at"]

def save_result(db, player, rnd, res, ai):
    row = {"player": player, "level": rnd["public"]["difficulty"], "boss": int(rnd["boss"]),
           "fault": rnd["label"]["fault"], "incident": rnd["public"]["incident_id"], "hints": rnd["hints"],
           "seconds": res["seconds"], "diag": res["diag"], "status": res["status"], "fix_ok": res["fix_ok"],
           "core": res["core"], "flag_pts": res["flag_pts"], "total": res["total"], "ai_name": ai["name"],
           "ai_diag": ai["diag"], "ai_status": ai["status"], "ai_fix_ok": ai["fix_ok"], "ai_core": ai["core"],
           "speed_pts": res.get("speed_pts", 0.0), "damage": res.get("damage", 0.0), "arena": res.get("arena", res["total"]),
           "timed_out": res.get("timed_out", 0), "panic": int(bool(rnd.get("limit"))),
           "ai_seconds": ai.get("seconds", 0.0), "ai_damage": ai.get("damage", 0.0),
           "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    os.makedirs(os.path.dirname(db) or ".", exist_ok=True)
    with sqlite3.connect(db) as con:
        new = pd.DataFrame([row])
        try:
            new = pd.concat([pd.read_sql("select * from human_results", con), new], ignore_index=True)
        except Exception:
            pass
        new.to_sql("human_results", con, if_exists="replace", index=False)

def load_results(db):
    if not os.path.exists(db):
        return None
    with sqlite3.connect(db) as con:
        try:
            df = pd.read_sql("select * from human_results", con)
        except Exception:
            return None
    return df if len(df) else None

def _prep(df):
    """Old databases may miss the newer columns, so fill them in."""
    df = df.copy()
    for col, default in (("speed_pts", 0.0), ("damage", 0.0), ("timed_out", 0), ("panic", 0), ("ai_seconds", 0.0), ("ai_damage", 0.0)):
        if col not in df:
            df[col] = default
    if "arena" not in df:
        df["arena"] = df["total"]
    df["arena"] = df["arena"].fillna(df["total"])
    return df.fillna({"speed_pts": 0.0, "damage": 0.0, "timed_out": 0, "ai_seconds": 0.0, "ai_damage": 0.0})

def leaderboard(db):
    df = load_results(db)
    if df is None:
        return None
    df = _prep(df)
    g = df.groupby("player").agg(rounds=("total", "size"), avg_total=("total", "mean"), best=("total", "max"),
                                 avg_seconds=("seconds", "mean"), avg_arena=("arena", "mean"),
                                 diag_acc=("diag", lambda x: x.mean() * 10), fix_rate=("fix_ok", lambda x: x.mean() * 100),
                                 avg_damage=("damage", lambda x: x.mean() * 100)).round(1)
    return g.sort_values(["avg_arena", "rounds"], ascending=False).reset_index()

def speed_accuracy(db):
    """One point per player (and one for the AI): average seconds vs fix success rate."""
    df = load_results(db)
    if df is None:
        return None
    df = _prep(df)
    h = df.groupby("player").agg(avg_seconds=("seconds", "mean"), fix_rate=("fix_ok", lambda x: x.mean() * 100)).round(1).reset_index().rename(columns={"player": "who"})
    ai = pd.DataFrame([{"who": "AI Doctor", "avg_seconds": round(df["ai_seconds"].mean(), 2), "fix_rate": round(df["ai_fix_ok"].mean() * 100, 1)}])
    return pd.concat([h, ai], ignore_index=True)

def fastest(db, n=10):
    """Best clean fixes: accepted fixes ordered by time, then by damage."""
    df = load_results(db)
    if df is None:
        return None
    df = _prep(df)
    ok = df[df["fix_ok"] == 1].sort_values(["seconds", "damage"]).head(n)
    return ok[["player", "fault", "level", "seconds", "damage", "arena"]].reset_index(drop=True) if len(ok) else None

def versus(db):
    df = load_results(db)
    if df is None:
        return None
    return {"n": len(df), "human_avg": round(df["core"].mean(), 2), "ai_avg": round(df["ai_core"].mean(), 2),
            "human_wins": int((df["core"] > df["ai_core"]).sum()), "draws": int((df["core"] == df["ai_core"]).sum()),
            "ai_wins": int((df["core"] < df["ai_core"]).sum()),
            "by_fault": df.groupby("fault")[["core", "ai_core"]].mean().round(1)}
