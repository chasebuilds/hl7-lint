"""Value checks for HL7 v2-style date, time and numeric formats."""

from __future__ import annotations

import calendar
import re

_TS = re.compile(
    r"^(\d{4})(?:(\d{2})(?:(\d{2})(?:(\d{2})(?:(\d{2})(?:(\d{2})(?:\.(\d{1,4}))?)?)?)?)?)?"
    r"([+-]\d{4})?$")
_DT = re.compile(r"^(\d{4})(?:(\d{2})(?:(\d{2}))?)?$")
_TM = re.compile(r"^(\d{2})(?:(\d{2})(?:(\d{2})(?:\.(\d{1,4}))?)?)?([+-]\d{4})?$")
_NUM = re.compile(r"^[+-]?(\d+(\.\d*)?|\.\d+)$")
COMPARATORS = ("<", ">", "<=", ">=", "=", "<>")


def _zone_bad(tz: str | None) -> bool:
    return bool(tz) and (int(tz[1:3]) > 14 or int(tz[3:5]) > 59)  # type: ignore[index]


def _date_bad(y: str, mo: str | None, d: str | None) -> bool:
    if int(y) < 1:
        return True
    if mo and not 1 <= int(mo) <= 12:
        return True
    return bool(d) and not 1 <= int(d) <= calendar.monthrange(int(y), int(mo))[1]  # type: ignore[arg-type]


def check_datetime(text: str) -> str | None:
    """None when fine, 'format' when the shape is wrong, 'value' when a part is out of range."""
    m = _TS.match(text)
    if not m:
        return "format"
    y, mo, d, h, mi, s, _, tz = m.groups()
    if _date_bad(y, mo, d) or (h and int(h) > 23) or (mi and int(mi) > 59) \
            or (s and int(s) > 59) or _zone_bad(tz):
        return "value"
    return None


def check_date(text: str) -> str | None:
    m = _DT.match(text)
    if not m:
        return "format"
    return "value" if _date_bad(*m.groups()) else None


def check_time(text: str) -> str | None:
    m = _TM.match(text)
    if not m:
        return "format"
    h, mi, s, _, tz = m.groups()
    if int(h) > 23 or (mi and int(mi) > 59) or (s and int(s) > 59) or _zone_bad(tz):
        return "value"
    return None


def is_numeric(text: str) -> bool:
    return bool(_NUM.match(text))


def check_value(vtype: str, value: str, component: str = "^") -> bool:
    """True when value fits the value type. Types without a cheap check always pass."""
    if vtype == "NM":
        return is_numeric(value)
    if vtype == "SN":
        parts = value.split(component)
        ok_cmp = parts[0] in ("",) + COMPARATORS
        return ok_cmp and len(parts) > 1 and is_numeric(parts[1]) and all(
            is_numeric(p) for p in parts[3:4] if p)
    if vtype == "DT":
        return check_date(value) is None
    if vtype == "TM":
        return check_time(value) is None
    if vtype in ("DTM", "TS"):
        return check_datetime(value) is None
    return True


def iso(text: str) -> str:
    """ISO form of a valid HL7 date or timestamp; anything else comes back unchanged."""
    m = _TS.match(text)
    if not m or check_datetime(text):
        return text
    y, mo, d, h, mi, s, _, tz = m.groups()
    out = y + (f"-{mo}" if mo else "") + (f"-{d}" if d else "")
    if h:
        out += f"T{h}:{mi or '00'}:{s or '00'}"
    return out + (tz or "")
