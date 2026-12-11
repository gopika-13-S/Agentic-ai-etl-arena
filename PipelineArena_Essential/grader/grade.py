def norm(s):
    return str(s).strip().lower().replace(" ", "_").replace("-", "_")

def grade(answer, label):
    pts = {"fault": 6, "column": 2, "stage": 2}
    got = {k: (p if norm(answer.get(k, "")) == norm(label[k]) else 0) for k, p in pts.items()}
    return {"score": sum(got.values()), "max": 10, "detail": got}
