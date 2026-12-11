from agent.llm_doctor import TAXONOMY

PENALTY = {0: 0, 1: 1, 2: 3, 3: 6}   # points lost in total after using 0..3 hints

def get_hint(label, n):
    if n == 1:
        return f"The problem starts in the **{label['stage']}** stage."
    if n == 2:
        return f"Look closely at the column **{label['column']}**."
    return f"In plain words: {TAXONOMY[label['fault']]}."
