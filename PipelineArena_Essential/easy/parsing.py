"""Small, strict readers for dates and numbers.

Each returns (clean_text, status):
  "ok"     it was read with confidence (clean_text is the tidy version)
  "unsure" it could mean two different things, so a person should decide (clean_text is the original)
  "bad"    it is not a date / number at all (clean_text is the original)
They never guess.
"""
import re
from datetime import date
from decimal import Decimal, InvalidOperation

MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
MIN_YEAR, MAX_YEAR = 1900, 2100

_TIME = r"(?:[ T,]+(\d{1,2}):(\d{2})(?::(\d{2}))?)?"
_ISO = re.compile(r"^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})" + _TIME + r"$")
_ISO_TZ = re.compile(r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2})?(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})$")
_NUM = re.compile(r"^(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})" + _TIME + r"$")
_SHORT = re.compile(r"^\d{1,2}[-/.]\d{1,2}[-/.]\d{2}$")
_TXT1 = re.compile(r"^(\d{1,2})(?:st|nd|rd|th)?[\s\-/.]+([A-Za-z]{3,9})\.?,?[\s\-/.]+(\d{4})" + _TIME + r"$")
_TXT2 = re.compile(r"^([A-Za-z]{3,9})\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})" + _TIME + r"$")


def _build(y, m, d, h=None, mi=None, s=None):
    try:
        date(y, m, d)
    except ValueError:
        return None
    if not MIN_YEAR <= y <= MAX_YEAR:
        return None
    out = f"{y:04d}-{m:02d}-{d:02d}"
    if h is not None:
        if int(h) > 23 or int(mi) > 59 or (s is not None and int(s) > 59):
            return None
        out += f" {int(h):02d}:{int(mi):02d}" + (f":{int(s):02d}" if s is not None else "")
    return out


_FULL = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
         "november", "december"]
_NAMES = {**{k: v for k, v in MONTHS.items()}, **{f: i for i, f in enumerate(_FULL, 1)}, "sept": 9}


def _month(word):
    """Only real month names or their usual short forms ('Marketing' is not March)."""
    return _NAMES.get(word.lower())


def infer_order(values):
    """Look at a whole column: 'day' if some value can only be day/month, 'month' if only month/day, else None."""
    day_ev = month_ev = 0
    for v in values:
        m = _NUM.match(" ".join(str(v).split()))
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            if a > 12 >= b:
                day_ev += 1
            elif b > 12 >= a:
                month_ev += 1
    if day_ev and not month_ev:
        return "day"
    if month_ev and not day_ev:
        return "month"
    return None


def parse_date(value, order="auto", inferred=None):
    """order: 'auto' | 'day' | 'month' (what the person said). inferred: what the column itself proves."""
    t = " ".join(str(value).split())
    if _ISO_TZ.match(t):
        return t, "ok"                                     # already a full, unambiguous timestamp
    m = _ISO.match(t)
    if m:
        y, mo, d, h, mi, s = m.groups()
        out = _build(int(y), int(mo), int(d), h, mi, s)
        return (out, "ok") if out else (t, "bad")
    m = _NUM.match(t)
    if m:
        a, b, y, h, mi, s = m.groups()
        a, b, y = int(a), int(b), int(y)
        if a > 12 and b > 12:
            return t, "bad"
        if a > 12:
            day, mon = a, b
        elif b > 12:
            day, mon = b, a
        elif a == b:
            day, mon = a, b
        else:
            use = {"day": "day", "month": "month"}.get(order) or inferred
            if use == "day":
                day, mon = a, b
            elif use == "month":
                day, mon = b, a
            else:
                return t, "unsure"
        out = _build(y, mon, day, h, mi, s)
        return (out, "ok") if out else (t, "bad")
    if _SHORT.match(t):
        return t, "unsure"                                 # two-digit years: 03/04/05 could be many dates
    m = _TXT1.match(t)
    if m:
        d, mon, y, h, mi, s = m.groups()
        mo = _month(mon)
        out = _build(int(y), mo, int(d), h, mi, s) if mo else None
        return (out, "ok") if out else (t, "bad")
    m = _TXT2.match(t)
    if m:
        mon, d, y, h, mi, s = m.groups()
        mo = _month(mon)
        out = _build(int(y), mo, int(d), h, mi, s) if mo else None
        return (out, "ok") if out else (t, "bad")
    return t, "bad"


def looks_like_date(value):
    return parse_date(value)[1] != "bad"


_CURRENCY = re.compile(r"(?i)(?:₹|\$|€|£|¥|\brs\.?|\binr\b|\busd\b|\beur\b|\bgbp\b|\brupees?\b)")
_PLAIN = re.compile(r"^[+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?$")


def parse_number(value):
    """'₹1,234.50' -> '1234.50'; '1.234,50' -> '1234.50'; '(12)' -> '-12'; 'abc' -> bad."""
    t = str(value).strip()
    if not t:
        return t, "bad"
    s = _CURRENCY.sub("", t)
    s = re.sub(r"[\s\u00a0\u202f']", "", s)
    neg = False
    if s.startswith("(") and s.endswith(")"):
        neg, s = True, s[1:-1]
    if s.endswith("-") and not s.startswith("-"):
        neg, s = True, s[:-1]
    sign = ""
    if s[:1] in "+-":
        sign, s = ("-" if s[0] == "-" else ""), s[1:]
    if not s or not re.fullmatch(r"[\d.,eE+-]+", s):
        return t, "bad"
    if "," in s and "." in s:                              # whichever comes last is the decimal mark
        dec, th = ("." if s.rfind(".") > s.rfind(",") else ","), ("," if s.rfind(".") > s.rfind(",") else ".")
        s = s.replace(th, "").replace(dec, ".")
    elif "," in s:
        if re.fullmatch(r"\d{1,3}(,\d{3})+", s) or re.fullmatch(r"\d{1,3}(,\d{2})*,\d{3}", s):
            s = s.replace(",", "")                          # 1,234 / 12,34,567 (thousands)
        elif re.fullmatch(r"\d+,\d{1,2}", s):
            s = s.replace(",", ".")                         # 12,50 (decimal comma)
        else:
            return t, "bad"
    elif s.count(".") > 1:
        if re.fullmatch(r"\d{1,3}(\.\d{3})+", s):
            s = s.replace(".", "")
        else:
            return t, "bad"
    s = ("-" if neg else sign) + s
    if s.startswith("--") or not _PLAIN.match(s):
        return t, "bad"
    try:
        d = Decimal(s)
    except InvalidOperation:
        return t, "bad"
    if not d.is_finite():
        return t, "bad"
    out = format(d, "f")
    if out.startswith("-") and Decimal(out) == 0:
        out = out[1:]
    return out, "ok"
