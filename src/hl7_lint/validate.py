"""Validation: runs rules HL001 to HL017 over parsed messages and batches."""

from __future__ import annotations

from dataclasses import dataclass, field

from hl7_lint.datatypes import check_datetime, check_value
from hl7_lint.parser import HL7File, Message, Segment, bad_escapes
from hl7_lint.profile import Profile, Structure
from hl7_lint.rules import RULES

TEXT_TYPES = ("ST", "TX", "FT")
NULL = '""'  # HL7 explicit null: the value is present and deliberately empty.
ADMIT_EVENTS = ("ADT^A01", "ADT^A04")


@dataclass(frozen=True)
class Issue:
    rule: str
    severity: str
    file: str
    message: int
    control_id: str
    segment: str
    seg_no: int
    field: int
    text: str

    @property
    def where(self) -> str:
        return f"{self.segment}-{self.field}" if self.segment and self.field else self.segment


@dataclass
class FileState:
    """What a file remembers while its messages are checked in order."""

    seen_ids: set[str] = field(default_factory=set)
    admitted: set[str] = field(default_factory=set)


class _Run:
    def __init__(self, profile: Profile, file: str, msg: Message | None) -> None:
        self.profile, self.file, self.msg = profile, file, msg
        self.issues: list[Issue] = []

    def add(self, rule: str, seg: Segment | None, n: int, text: str) -> None:
        m = self.msg
        self.issues.append(Issue(
            rule, RULES[rule].severity, self.file, m.number if m else 0,
            m.control_id if m else "", seg.name if seg else "", seg.index if seg else 0, n, text))


def _check_structure(run: _Run, msg: Message, st: Structure) -> None:
    names: dict[str, list[int]] = {}
    for i, e in enumerate(st.entries):
        names.setdefault(e.segment, []).append(i)
    last, seen = 0, {"MSH"}
    for seg in msg.segments[1:]:
        cands = names.get(seg.name)
        if not cands:
            run.add("HL005", seg, 0, f"{seg.name} is not part of {msg.type_key}")
            continue
        ahead = [i for i in cands if i >= last]
        if ahead:
            idx = ahead[0]
            if idx == last and not st.entries[idx].repeating:
                run.add("HL017", seg, 0, f"{seg.name} may appear once in {msg.type_key}")
            last = max(last, idx)
        elif seg.name in st.group_starts:
            last = cands[0]
        else:
            run.add("HL004", seg, 0, f"{seg.name} comes after a segment that should follow it")
        seen.add(seg.name)
    done: set[str] = set()
    for e in st.entries:
        if e.required and e.segment not in seen and e.segment not in done:
            done.add(e.segment)
            run.add("HL003", None, 0, f"required segment {e.segment} is missing")


def _check_fields(run: _Run, msg: Message) -> None:
    p = run.profile
    req, dts = p.by_segment(p.required), p.by_segment(p.datetime)
    lens: dict[str, list[tuple[int, int]]] = {}
    for (s, n), mx in p.max_length.items():
        lens.setdefault(s, []).append((n, mx))
    for seg in msg.segments:
        flagged: set[int] = set()
        for n in req.get(seg.name, []):
            if not _has_data(seg, n):
                run.add("HL006", seg, n, f"{seg.name}-{n} is required and empty")
        for n in dts.get(seg.name, []):
            for rep in seg.reps(n):
                v = rep.split(seg.delims.component)[0]
                bad = check_datetime(v) if v and v != NULL else None
                if bad:
                    rule = "HL007" if bad == "format" else "HL008"
                    what = "is not a date/time" if bad == "format" else "is not a real date/time"
                    run.add(rule, seg, n, f"{seg.name}-{n} {v!r} {what}")
                    break
        for n, mx in lens.get(seg.name, []):
            if len(seg.raw(n)) > mx:
                run.add("HL016", seg, n, f"{seg.name}-{n} is {len(seg.raw(n))} long, maximum {mx}")
        if seg.name == "OBX":
            _check_obx(run, seg, flagged)
        for n, raw in enumerate(seg.fields, 1):
            if n in flagged or (seg.is_header and n <= 2):
                continue
            bad_seq = bad_escapes(raw, seg.delims)
            if bad_seq:
                run.add("HL014", seg, n, f"{seg.name}-{n} has a broken escape {bad_seq[0]!r}")


def _has_data(seg: Segment, n: int) -> bool:
    """True when field n holds something other than delimiters and spaces."""
    d = seg.delims
    raw = seg.raw(n)
    for c in (d.component, d.repetition, d.subcomponent):
        raw = raw.replace(c, "")
    return bool(raw.strip())


def _check_obx(run: _Run, seg: Segment, flagged: set[int]) -> None:
    p, d = run.profile, seg.delims
    vtype = seg.raw(2).strip()
    if vtype:
        if vtype not in p.types:
            run.add("HL011", seg, 2, f"value type {vtype!r} is not in the profile")
        else:
            for rep in seg.reps(5):
                if rep and rep != NULL and not check_value(vtype, rep, d.component):
                    run.add("HL011", seg, 5, f"{rep!r} is not a valid {vtype}")
                    break
        raw = seg.raw(5)
        if vtype in TEXT_TYPES and any(c in raw for c in (d.component, d.subcomponent,
                                                        d.repetition)):
            flagged.add(5)
            run.add("HL014", seg, 5, f"{vtype} value contains an unescaped delimiter")
    status = seg.raw(11).strip()
    if status and status != NULL and status not in p.result_status:
        run.add("HL012", seg, 11, f"result status {status!r} is not allowed")
    for rep in seg.reps(8):
        if rep and rep != NULL and rep not in p.abnormal_flags:
            run.add("HL013", seg, 8, f"abnormal flag {rep!r} is not allowed")
            break


def patient_ids(msg: Message) -> set[str]:
    pid = msg.first("PID")
    if not pid:
        return set()
    return {c for c in (r.split(pid.delims.component)[0] for r in pid.reps(3)) if c}


def validate_message(msg: Message, profile: Profile, file: str = "",
                     state: FileState | None = None) -> list[Issue]:
    state = state or FileState()
    run = _Run(profile, file, msg)
    if not msg.has_msh:
        run.add("HL001", None, 0, "message does not start with an MSH segment")
        return run.issues
    if msg.problems:
        run.add("HL001", msg.msh, 2, "; ".join(msg.problems))
        return run.issues
    st = profile.messages.get(msg.type_key)
    if st is None:
        shown = msg.type_key or "(empty)"
        run.add("HL002", msg.msh, 9, f"message type {shown!r} is not in the profile")
    else:
        _check_structure(run, msg, st)
    cid = msg.control_id
    if cid:
        if cid in state.seen_ids:
            run.add("HL009", msg.msh, 10, f"control id {cid!r} was already used in this file")
        state.seen_ids.add(cid)
    _check_fields(run, msg)
    if msg.type_key == "ADT^A08":
        ids = patient_ids(msg)
        if ids and not ids & state.admitted:
            run.add("HL015", msg.first("PID"), 3, "no earlier A01 or A04 for this patient")
    if msg.type_key in ADMIT_EVENTS:
        state.admitted |= patient_ids(msg)
    run.issues.sort(key=lambda i: (i.seg_no, i.field, i.rule))
    return run.issues


def _count(seg: Segment | None) -> int | None:
    v = seg.get(1) if seg else ""
    return int(v) if v.isdigit() else None


def validate_file(name: str, f: HL7File, profile: Profile) -> list[Issue]:
    out: list[Issue] = []
    state = FileState()
    for b in f.batches:
        for m in b.messages:
            out += validate_message(m, profile, name, state)
        if b.header:
            run = _Run(profile, name, None)
            want = _count(b.trailer)
            if b.trailer is None:
                run.add("HL010", b.header, 0, "batch has a BHS but no BTS")
            elif want is None:
                run.add("HL010", b.trailer, 1, "BTS-1 is not a message count")
            elif want != len(b.messages):
                run.add("HL010", b.trailer, 1,
                        f"BTS-1 says {want} messages, the batch holds {len(b.messages)}")
            out += run.issues
        elif b.trailer:
            run = _Run(profile, name, None)
            run.add("HL010", b.trailer, 0, "batch has a BTS but no BHS")
            out += run.issues
    run = _Run(profile, name, None)
    if f.header or f.trailer:
        explicit = sum(1 for b in f.batches if b.header)
        want = _count(f.trailer)
        if f.trailer is None:
            run.add("HL010", f.header, 0, "file has an FHS but no FTS")
        elif want is None:
            run.add("HL010", f.trailer, 1, "FTS-1 is not a batch count")
        elif want != explicit:
            run.add("HL010", f.trailer, 1, f"FTS-1 says {want} batches, the file holds {explicit}")
    return out + run.issues
