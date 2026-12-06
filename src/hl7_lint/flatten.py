"""Flatten parsed messages into tidy tables: patients, visits, events, observations."""

from __future__ import annotations

import csv
import io
import json
from typing import Any

from hl7_lint.datatypes import is_numeric, iso
from hl7_lint.parser import HL7File, Message, Segment

Table = tuple[list[str], list[list[str]]]

PATIENT_COLS = ["mrn", "family_name", "given_name", "birth_date", "sex", "messages"]
VISIT_COLS = ["visit_number", "mrn", "patient_class", "unit", "room", "bed", "service",
              "attending", "admit_time", "discharge_time", "events", "last_event"]
EVENT_COLS = ["file", "message", "control_id", "message_type", "event_time", "mrn",
              "visit_number", "unit", "flags"]
OBS_COLS = ["file", "message", "control_id", "mrn", "visit_number", "order_id", "test_code",
            "test_name", "value_type", "value", "numeric", "units", "ref_range",
            "abnormal_flag", "status", "observed_time"]


def to_csv(table: Table) -> str:
    buf = io.StringIO(newline="")
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(table[0])
    w.writerows(table[1])
    return buf.getvalue()


def _mrn(msg: Message) -> str:
    pid = msg.first("PID")
    return pid.get(3, 1) if pid else ""


def _visit(msg: Message) -> str:
    pv1 = msg.first("PV1")
    return pv1.get(19, 1) if pv1 else ""


def _flat_value(obx: Segment) -> str:
    comps = obx.components(5)
    if obx.raw(2) in ("CE", "CWE") and len(comps) > 1 and comps[1]:
        return obx.get(5, 2)
    return obx.get(5, 1) if len(comps) == 1 else obx.reps(5)[0]


def patients_table(files: list[tuple[str, HL7File]]) -> Table:
    rows: dict[str, dict[str, Any]] = {}
    for _, f in files:
        for msg in f.messages:
            pid = msg.first("PID")
            if not msg.usable or not pid or not _mrn(msg):
                continue
            r = rows.setdefault(_mrn(msg), {"messages": 0})
            r["messages"] += 1
            for key, val in (("family_name", pid.get(5, 1)), ("given_name", pid.get(5, 2)),
                             ("birth_date", iso(pid.get(7))), ("sex", pid.get(8))):
                if val:
                    r[key] = val
    return PATIENT_COLS, [[m] + [str(r.get(c, "")) for c in PATIENT_COLS[1:]]
                          for m, r in sorted(rows.items())]


def visits_table(files: list[tuple[str, HL7File]]) -> Table:
    rows: dict[str, dict[str, Any]] = {}
    for _, f in files:
        for msg in f.messages:
            pv1 = msg.first("PV1")
            if not msg.usable or not pv1 or msg.type_key == "ORU^R01":
                continue
            key = pv1.get(19, 1) or _mrn(msg)
            if not key:
                continue
            r = rows.setdefault(key, {"events": 0, "visit_number": pv1.get(19, 1)})
            r["events"] += 1
            r["last_event"] = msg.type_key.split("^")[-1]
            for col, val in (("mrn", _mrn(msg)), ("patient_class", pv1.get(2)),
                             ("unit", pv1.get(3, 1)), ("room", pv1.get(3, 2)),
                             ("bed", pv1.get(3, 3)), ("service", pv1.get(10)),
                             ("attending", pv1.get(7, 2) + " " + pv1.get(7, 3)),
                             ("admit_time", iso(pv1.get(44))),
                             ("discharge_time", iso(pv1.get(45)))):
                if val.strip():
                    r[col] = val.strip()
    return VISIT_COLS, [[str(r.get(c, "")) for c in VISIT_COLS] for _, r in sorted(rows.items())]


def events_table(files: list[tuple[str, HL7File]],
                 flags: dict[tuple[str, int], list[str]]) -> Table:
    rows = []
    for name, f in files:
        for msg in f.messages:
            if not msg.usable:
                continue
            msh, evn, pv1 = msg.msh, msg.first("EVN"), msg.first("PV1")
            assert msh is not None
            when = (evn.get(2) if evn else "") or msh.get(7)
            rows.append([name, str(msg.number), msg.control_id, msg.type_key, iso(when),
                         _mrn(msg), _visit(msg), pv1.get(3, 1) if pv1 else "",
                         " ".join(flags.get((name, msg.number), []))])
    return EVENT_COLS, rows


def observations_table(files: list[tuple[str, HL7File]]) -> Table:
    rows = []
    for name, f in files:
        for msg in f.messages:
            if not msg.usable:
                continue
            obr: Segment | None = None
            for seg in msg.segments:
                if seg.name == "OBR":
                    obr = seg
                if seg.name != "OBX":
                    continue
                val = _flat_value(seg)
                when = seg.get(14) or (obr.get(7) if obr else "")
                rows.append([name, str(msg.number), msg.control_id, _mrn(msg), _visit(msg),
                             obr.get(2) if obr else "", seg.get(3, 1), seg.get(3, 2),
                             seg.raw(2), val,
                             val if seg.raw(2) == "NM" and is_numeric(val) else "",
                             seg.get(6), seg.get(7), seg.get(8), seg.raw(11), iso(when)])
    return OBS_COLS, rows


def rows_as_dicts(table: Table) -> list[dict[str, str]]:
    return [dict(zip(table[0], r, strict=True)) for r in table[1]]


def segment_tree(seg: Segment) -> dict[str, Any]:
    out: list[Any] = []
    for n in range(1, len(seg.fields) + 1):
        if seg.is_header and n <= 2:
            out.append(seg.raw(n))
            continue
        out.append([[seg.get(n, c + 1, rep=r) for c in range(len(seg.components(n, r)))]
                    for r in range(len(seg.reps(n)))])
    return {"segment": seg.name, "fields": out}


def message_tree(msg: Message) -> dict[str, Any]:
    return {"number": msg.number, "type": msg.type_key, "control_id": msg.control_id,
            "problems": msg.problems, "segments": [segment_tree(s) for s in msg.segments]}


def dump_json(obj: Any) -> str:
    return json.dumps(obj, indent=2) + "\n"
