"""The message profile: structures, required fields, limits and allowed values.

A profile is a TOML file. The built-in one below is the default and the template to edit.
"""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

POLICY_TOML = """\
# hl7-lint profile. Edit and pass it with --profile.
# Structure tokens: NAME optional, NAME! required, NAME* repeating, NAME!* both.
# group_starts lists segments that may begin a repeating group (they restart the order).
name = "default"

[message."ADT^A01"]
structure = [
    "MSH!", "SFT*", "EVN!", "PID!", "PD1", "NK1*", "PV1!", "PV2", "OBX*", "AL1*", "DG1*",
    "IN1*",
]

[message."ADT^A02"]
structure = ["MSH!", "SFT*", "EVN!", "PID!", "PD1", "PV1!", "PV2", "OBX*"]

[message."ADT^A03"]
structure = ["MSH!", "SFT*", "EVN!", "PID!", "PD1", "PV1!", "PV2", "OBX*", "DG1*", "PR1*"]

[message."ADT^A04"]
structure = [
    "MSH!", "SFT*", "EVN!", "PID!", "PD1", "NK1*", "PV1!", "PV2", "OBX*", "AL1*", "DG1*",
    "IN1*",
]

[message."ADT^A08"]
structure = [
    "MSH!", "SFT*", "EVN!", "PID!", "PD1", "NK1*", "PV1!", "PV2", "OBX*", "AL1*", "DG1*",
    "IN1*",
]

[message."ADT^A11"]
structure = ["MSH!", "SFT*", "EVN!", "PID!", "PD1", "PV1!", "PV2"]

[message."ADT^A13"]
structure = ["MSH!", "SFT*", "EVN!", "PID!", "PD1", "NK1*", "PV1!", "PV2", "OBX*", "DG1*"]

[message."ORU^R01"]
structure = ["MSH!", "SFT*", "PID!", "PD1", "PV1", "ORC", "OBR!*", "NTE*", "OBX*", "NTE*"]
group_starts = ["ORC", "OBR", "OBX"]

[fields]
required = [
    "MSH-10", "MSH-12", "PID-3", "PID-5", "PV1-2", "OBR-4", "OBX-2", "OBX-3", "OBX-11",
]
datetime = [
    "MSH-7", "EVN-2", "EVN-6", "PID-7", "PV1-44", "PV1-45", "OBR-7", "OBR-22", "OBX-14",
]

[max_length]
"PID-3" = 30
"PID-5" = 48
"PID-11" = 60
"PV1-3" = 40
"OBX-6" = 20
"OBX-7" = 30

[values]
types = ["CE", "CWE", "DT", "DTM", "FT", "ID", "IS", "NM", "SN", "ST", "TM", "TS", "TX"]
result_status = ["C", "D", "F", "I", "O", "P", "R", "S", "U", "W", "X"]
abnormal_flags = [
    "<", ">", "A", "AA", "B", "D", "H", "HH", "I", "L", "LL", "MS", "N", "R", "S", "U", "VS",
    "W",
]
"""

TOKEN = re.compile(r"^([A-Z][A-Z0-9]{2})(!?)(\*?)$")
REF = re.compile(r"^([A-Z][A-Z0-9]{2})-([1-9]\d*)$")


class ProfileError(ValueError):
    """The profile file is unreadable or malformed."""


@dataclass(frozen=True)
class Entry:
    segment: str
    required: bool = False
    repeating: bool = False


@dataclass
class Structure:
    entries: list[Entry]
    group_starts: frozenset[str] = frozenset()


@dataclass
class Profile:
    name: str = "default"
    messages: dict[str, Structure] = field(default_factory=dict)
    required: list[tuple[str, int]] = field(default_factory=list)
    datetime: list[tuple[str, int]] = field(default_factory=list)
    max_length: dict[tuple[str, int], int] = field(default_factory=dict)
    types: frozenset[str] = frozenset()
    result_status: frozenset[str] = frozenset()
    abnormal_flags: frozenset[str] = frozenset()

    def by_segment(self, pairs: list[tuple[str, int]]) -> dict[str, list[int]]:
        out: dict[str, list[int]] = {}
        for seg, n in pairs:
            out.setdefault(seg, []).append(n)
        return out


def _ref(text: object, where: str) -> tuple[str, int]:
    m = REF.match(str(text))
    if not m:
        raise ProfileError(f"{where}: {text!r} is not a field reference such as PID-3")
    return m.group(1), int(m.group(2))


def _strlist(raw: object, where: str) -> list[str]:
    if not isinstance(raw, list) or not all(isinstance(x, str) for x in raw):
        raise ProfileError(f"{where} must be a list of strings")
    return raw


def parse_profile(text: str) -> Profile:
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        raise ProfileError(f"profile is not valid TOML: {e}") from e
    p = Profile(name=str(data.get("name", "custom")))
    for key, body in (data.get("message") or {}).items():
        if not isinstance(body, dict) or "structure" not in body:
            raise ProfileError(f"message {key!r} needs a structure list")
        entries = []
        for tok in _strlist(body["structure"], f"message {key!r} structure"):
            m = TOKEN.match(tok)
            if not m:
                raise ProfileError(f"message {key!r}: bad structure token {tok!r}")
            entries.append(Entry(m.group(1), bool(m.group(2)), bool(m.group(3))))
        if not entries or entries[0].segment != "MSH":
            raise ProfileError(f"message {key!r}: structure must start with MSH")
        starts = frozenset(_strlist(body.get("group_starts", []), f"message {key!r} group_starts"))
        p.messages[key] = Structure(entries, starts)
    f = data.get("fields", {})
    p.required = [_ref(x, "fields.required") for x in _strlist(f.get("required", []), "required")]
    p.datetime = [_ref(x, "fields.datetime") for x in _strlist(f.get("datetime", []), "datetime")]
    for k, v in (data.get("max_length") or {}).items():
        if not isinstance(v, int) or isinstance(v, bool) or v < 1:
            raise ProfileError(f"max_length {k!r} must be a positive integer")
        p.max_length[_ref(k, "max_length")] = v
    vals = data.get("values", {})
    p.types = frozenset(_strlist(vals.get("types", []), "values.types"))
    p.result_status = frozenset(_strlist(vals.get("result_status", []), "values.result_status"))
    p.abnormal_flags = frozenset(_strlist(vals.get("abnormal_flags", []), "values.abnormal_flags"))
    return p


def load_profile(path: str | Path | None = None) -> Profile:
    if path is None:
        return parse_profile(POLICY_TOML)
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError as e:
        raise ProfileError(f"cannot read profile {path}: {e.strerror or e}") from e
    return parse_profile(text)
