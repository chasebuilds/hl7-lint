"""The rule list. Each rule has a stable id so a finding can be cited, filtered and tracked."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Rule:
    id: str
    severity: str
    title: str


RULES: dict[str, Rule] = {r.id: r for r in (
    Rule("HL001", "error", "MSH missing or delimiters unusable"),
    Rule("HL002", "error", "Unknown or unsupported message type"),
    Rule("HL003", "error", "Required segment missing"),
    Rule("HL004", "error", "Segment out of order"),
    Rule("HL005", "warning", "Unexpected segment for this message type"),
    Rule("HL006", "error", "Required field empty"),
    Rule("HL007", "error", "Date/time format wrong"),
    Rule("HL008", "error", "Date/time value invalid"),
    Rule("HL009", "error", "Duplicate message control id in the file"),
    Rule("HL010", "error", "Batch or file trailer count does not match"),
    Rule("HL011", "error", "OBX value does not fit its value type"),
    Rule("HL012", "error", "OBX-11 result status not allowed"),
    Rule("HL013", "error", "OBX-8 abnormal flag not allowed"),
    Rule("HL014", "warning", "Unescaped delimiter or broken escape suspected"),
    Rule("HL015", "warning", "A08 update for a patient never admitted in the file"),
    Rule("HL016", "warning", "Field longer than the profile maximum"),
    Rule("HL017", "error", "Segment repeated where the structure allows one"),
)}
