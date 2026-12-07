"""Text and JSON reports."""

from __future__ import annotations

from hl7_lint import __version__
from hl7_lint.analysis import Analysis
from hl7_lint.flatten import dump_json, rows_as_dicts
from hl7_lint.rules import RULES
from hl7_lint.util import num

NOTE = ("Synthetic HL7 v2-style messages. Built from general knowledge of the v2 structure; "
        "not a certified or conformance-tested implementation.")


def to_text(an: Analysis) -> str:
    t = an.totals
    lines = [
        f"hl7-lint {__version__} report",
        f"{t['files']} files, {t['batches']} batches, {num(t['messages'])} messages, "
        f"{num(t['segments'])} segments",
        f"{t['patients']} patients, {t['visits']} visits, {num(t['observations'])} observations",
        f"{t['issues']} issues ({t['errors']} error, {t['warnings']} warning): "
        f"{t['in_messages']} in {t['flagged']} messages, {t['envelope']} on batch or file "
        f"envelopes; {t['clean']} messages clean",
        f"ACKs: {t['AA']} AA, {t['AE']} AE, {t['AR']} AR",
        "message types: " + ", ".join(f"{k} {v}" for k, v in sorted(an.type_counts.items())),
        "",
        "rule  sev      count  title",
    ]
    for rid, r in RULES.items():
        lines.append(f"{rid}  {r.severity:<8} {an.rule_counts[rid]:>5}  {r.title}")
    lines += ["", "issues"]
    for i in an.issues:
        lines.append(f"{i.file}:{i.message or '-'} {i.control_id or '-'} {i.rule} "
                     f"{i.severity} {i.where or '-'} {i.text}")
    lines += ["", NOTE]
    return "\n".join(lines) + "\n"


def issues_rows(an: Analysis) -> tuple[list[str], list[list[str]]]:
    return (["file", "message", "control_id", "rule", "severity", "where", "text"],
            [[i.file, str(i.message or ""), i.control_id, i.rule, i.severity, i.where, i.text]
             for i in an.issues])


def to_json(an: Analysis) -> str:
    data = {
        "tool": "hl7-lint", "version": __version__, "note": NOTE,
        "totals": an.totals,
        "message_types": dict(sorted(an.type_counts.items())),
        "rules": [{"id": r.id, "severity": r.severity, "title": r.title,
                   "count": an.rule_counts[r.id]} for r in RULES.values()],
        "issues": rows_as_dicts(issues_rows(an)),
        **{k: rows_as_dicts(v) for k, v in an.tables.items()},
    }
    return dump_json(data)
