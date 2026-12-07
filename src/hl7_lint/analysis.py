"""Run everything over one or more files and keep the results together."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

from hl7_lint.ack import ack_code, make_ack
from hl7_lint.flatten import (
    Table,
    events_table,
    observations_table,
    patients_table,
    visits_table,
)
from hl7_lint.parser import HL7File, Message, parse_file
from hl7_lint.profile import Profile, load_profile
from hl7_lint.rules import RULES
from hl7_lint.validate import Issue, validate_file

EXTENSIONS = (".hl7", ".mllp")


class InputError(ValueError):
    """The input path cannot be read."""


@dataclass
class Analysis:
    profile: Profile
    files: list[tuple[str, HL7File]]
    issues: list[Issue]

    @cached_property
    def by_message(self) -> dict[tuple[str, int], list[Issue]]:
        out: dict[tuple[str, int], list[Issue]] = {}
        for i in self.issues:
            if i.message:
                out.setdefault((i.file, i.message), []).append(i)
        return out

    @property
    def messages(self) -> list[tuple[str, Message]]:
        return [(n, m) for n, f in self.files for m in f.messages]

    @cached_property
    def rule_counts(self) -> Counter[str]:
        return Counter(i.rule for i in self.issues)

    @cached_property
    def acks(self) -> list[tuple[str, int, str, Message]]:
        out = []
        for name, m in self.messages:
            iss = self.by_message.get((name, m.number), [])
            out.append((name, m.number, ack_code(iss), make_ack(m, iss)))
        return out

    @cached_property
    def tables(self) -> dict[str, Table]:
        flags = {k: sorted({i.rule for i in v}) for k, v in self.by_message.items()}
        return {"patients": patients_table(self.files), "visits": visits_table(self.files),
                "events": events_table(self.files, flags),
                "observations": observations_table(self.files)}

    @cached_property
    def totals(self) -> dict[str, int]:
        msgs = self.messages
        errors = sum(1 for i in self.issues if i.severity == "error")
        codes = Counter(a[2] for a in self.acks)
        return {
            "files": len(self.files),
            "batches": sum(1 for _, f in self.files for b in f.batches if b.header),
            "messages": len(msgs),
            "segments": sum(f.segment_count for _, f in self.files),
            "patients": len(self.tables["patients"][1]),
            "visits": len(self.tables["visits"][1]),
            "observations": len(self.tables["observations"][1]),
            "issues": len(self.issues), "errors": errors,
            "warnings": len(self.issues) - errors,
            "in_messages": sum(1 for i in self.issues if i.message),
            "envelope": sum(1 for i in self.issues if not i.message),
            "flagged": len(self.by_message), "clean": len(msgs) - len(self.by_message),
            "AA": codes["AA"], "AE": codes["AE"], "AR": codes["AR"],
            "framed_files": sum(1 for _, f in self.files if f.framed),
        }

    @cached_property
    def type_counts(self) -> Counter[str]:
        return Counter(m.type_label for _, m in self.messages)

    def known_rules(self) -> list[str]:
        return list(RULES)


def analyze_files(items: list[tuple[str, bytes | str]], profile: Profile | None = None) -> Analysis:
    profile = profile or load_profile()
    files = [(name, parse_file(data)) for name, data in items]
    issues = [i for name, f in files for i in validate_file(name, f, profile)]
    return Analysis(profile, files, issues)


def read_inputs(path: str | Path) -> list[tuple[str, bytes]]:
    p = Path(path)
    if p.is_dir():
        found = sorted(q for q in p.iterdir() if q.is_file() and q.suffix.lower() in EXTENSIONS)
        if not found:
            raise InputError(f"no .hl7 or .mllp files in {path}")
    elif p.is_file():
        found = [p]
    else:
        raise InputError(f"{path} does not exist")
    return [(q.name, q.read_bytes()) for q in found]


def analyze_path(path: str | Path, profile: Profile | None = None) -> Analysis:
    return analyze_files(list(read_inputs(path)), profile)  # type: ignore[arg-type]
