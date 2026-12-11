from pipeline.fixes import SPEC

def validate(plan, columns):
    if not isinstance(plan, dict) or not isinstance(plan.get("actions"), list):
        return False, "plan must look like {'actions': [...]}"
    acts = plan["actions"]
    if not 1 <= len(acts) <= 3:
        return False, "1 to 3 actions are allowed"
    for a in acts:
        name = a.get("action") if isinstance(a, dict) else None
        if name not in SPEC:
            return False, f"action not allowed: {str(name)[:40]}"
        params = {k: v for k, v in a.items() if k != "action"}
        if set(params) != set(SPEC[name]):
            return False, f"wrong parameters for {name}"
        for k, rule in SPEC[name].items():
            v = params[k]
            if rule == "text":
                if not (isinstance(v, str) and len(v) <= 200):
                    return False, "reason must be text up to 200 characters"
            elif isinstance(rule, tuple):
                if v not in rule:
                    return False, f"{k} must be one of {rule}"
            elif not (isinstance(v, str) and v in columns):
                return False, f"unknown column: {str(v)[:40]}"
    return True, "ok"
