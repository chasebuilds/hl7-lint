"""Seeded synthetic generator. Every name, id and value is invented.

Each rule is planted a known number of times (PLANTED). The demo fires every rule exactly its
planted count and nothing else.
"""

from __future__ import annotations

import random
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

from hl7_lint.parser import Batch, Delimiters, HL7File, Message, Segment

SEED = 2026
PLANTED = {"HL001": 3, "HL002": 2, "HL003": 4, "HL004": 3, "HL005": 3, "HL006": 5, "HL007": 4,
           "HL008": 3, "HL009": 3, "HL010": 3, "HL011": 4, "HL012": 3, "HL013": 3, "HL014": 3,
           "HL015": 3, "HL016": 3, "HL017": 2}
FAMILIES = ["TESTPATIENT", "SAMPLEPERSON", "FAKEFAMILY", "DEMOSUBJECT"]
GIVEN = ["ALPHA", "BRAVO", "CHARLIE", "DELTA", "ECHO", "FOXTROT", "GOLF", "HOTEL", "INDIA",
         "JULIET", "KILO", "LIMA", "MIKE", "NOVEMBER", "OSCAR", "PAPA", "QUEBEC", "ROMEO",
         "SIERRA", "TANGO", "UNIFORM", "VICTOR", "WHISKEY", "XRAY", "YANKEE", "ZULU"]
UNITS = [("4W", "MED"), ("ICU", "ICU"), ("TELE", "CAR"), ("ORTH", "ORT")]
DOCTORS = ["1001^TESTDOC^ALPHA", "1002^TESTDOC^BRAVO", "1003^TESTDOC^CHARLIE",
           "1004^TESTDOC^DELTA", "1005^TESTDOC^ECHO", "1006^TESTDOC^FOXTROT"]
# code, name, unit, low, high, decimals
TESTS = {
    "BMP": [("NA", "Sodium", "mmol/L", 135, 145, 0), ("K", "Potassium", "mmol/L", 3.5, 5.1, 1),
            ("GLU", "Glucose", "mg/dL", 70, 99, 0), ("CREAT", "Creatinine", "mg/dL", 0.6, 1.3, 2),
            ("BUN", "Urea nitrogen", "mg/dL", 7, 20, 0)],
    "CBC": [("HGB", "Hemoglobin", "g/dL", 12.0, 16.0, 1), ("WBC", "White cell count", "10*3/uL",
                                                           4.0, 11.0, 1),
            ("PLT", "Platelets", "10*3/uL", 150, 400, 0)],
}
PANEL_NAMES = {"BMP": "Basic panel", "CBC": "Blood count"}
T0 = datetime(2026, 1, 5, 6, 0, 0)
D = Delimiters()


def ts(d: datetime) -> str:
    return d.strftime("%Y%m%d%H%M%S")


def S(name: str, f: dict[int, str]) -> Segment:
    return Segment(name, [f.get(i, "") for i in range(1, max(f) + 1)], D)


def setf(segs: list[Segment], name: str, n: int, value: str, occ: int = 0) -> Segment:
    seg = [s for s in segs if s.name == name][occ]
    seg.fields += [""] * (n - len(seg.fields))
    seg.fields[n - 1] = value
    return seg


@dataclass
class Patient:
    mrn: str
    family: str
    given: str
    dob: str
    sex: str
    unit: str
    service: str
    room: str
    bed: str
    visit: str
    doctor: str


@dataclass
class M:
    kind: str
    segs: list[Segment]
    when: datetime
    p: Patient
    cid: str = ""
    used: bool = False


@dataclass
class Demo:
    files: dict[str, bytes]
    planted: Counter[str] = field(default_factory=Counter)


def make_patients(rng: random.Random, n: int, prefix: str, start: int) -> list[Patient]:
    combos = rng.sample([(f, g) for f in FAMILIES for g in GIVEN], n)
    out = []
    for i, (fam, giv) in enumerate(combos):
        unit, svc = rng.choice(UNITS)
        dob = date(1940, 1, 1) + timedelta(days=rng.randint(0, 365 * 65))
        out.append(Patient(f"{prefix}{start + i:06d}", fam, giv, dob.strftime("%Y%m%d"),
                           rng.choice("FM"), unit, svc, f"{rng.randint(1, 4)}{rng.randint(0, 2)}"
                           f"{rng.randint(1, 9)}", rng.choice("AB"), f"V{start + i:07d}",
                           rng.choice(DOCTORS)))
    return out


def msh(mtype: str, cid: str, when: datetime) -> Segment:
    return S("MSH", {1: "|", 2: "^~\\&", 3: "TESTEMR", 4: "TESTHOSP", 5: "TESTRECV",
                     6: "TESTHOSP", 7: ts(when), 9: mtype, 10: cid, 11: "P", 12: "2.5"})


def pid(p: Patient) -> Segment:
    return S("PID", {1: "1", 3: f"{p.mrn}^^^TESTHOSP^MR", 5: f"{p.family}^{p.given}", 7: p.dob,
                     8: p.sex, 11: "0 NOWHERE LANE^^FAKETOWN^ZZ^00000"})


def pv1(p: Patient, cls: str, admit: datetime, discharge: datetime | None = None,
        unit: str | None = None) -> Segment:
    f = {1: "1", 2: cls, 3: f"{unit or p.unit}^{p.room}^{p.bed}^TESTHOSP", 7: p.doctor,
         10: p.service, 19: f"{p.visit}^^^TESTHOSP^VN", 44: ts(admit)}
    if discharge:
        f[45] = ts(discharge)
    return S("PV1", f)


def adt(ev: str, p: Patient, when: datetime, admit: datetime, rng: random.Random,
        discharge: datetime | None = None, unit: str | None = None) -> M:
    segs = [msh(f"ADT^{ev}^ADT_{ev}", "", when), S("EVN", {1: ev, 2: ts(when)}), pid(p)]
    if ev in ("A01", "A04") and rng.random() < 0.4:
        segs.append(S("NK1", {1: "1", 2: "TESTRELATIVE^BRAVO", 3: "SPO"}))
    segs.append(pv1(p, "I", admit, discharge, unit))
    if ev == "A03":
        segs.append(S("DG1", {1: "1", 3: "I10CODE^Test diagnosis^TESTCODES"}))
    if ev == "A01" and rng.random() < 0.3:
        segs.append(S("AL1", {1: "1", 3: "TESTALLERGEN^Fake allergen^TESTCODES"}))
    return M(ev, segs, when, p)


def admission_events(rng: random.Random, patients: list[Patient]) -> list[M]:
    out: list[M] = []
    for i, p in enumerate(patients):
        t = T0 + timedelta(minutes=rng.randint(0, 60 * 24 * 20))
        if i % 8 == 0:
            out += [adt("A01", p, t, t, rng), adt("A11", p, t + timedelta(minutes=30), t, rng),
                    adt("A04", p, t + timedelta(hours=3), t + timedelta(hours=3), rng)]
            continue
        if i % 8 == 1:
            out += [adt("A01", p, t, t, rng),
                    adt("A03", p, t + timedelta(days=2), t, rng, t + timedelta(days=2)),
                    adt("A13", p, t + timedelta(days=2, minutes=20), t, rng)]
            continue
        out.append(adt("A04" if rng.random() < 0.3 else "A01", p, t, t, rng))
        for k in range(rng.randint(0, 2)):
            out.append(adt("A08", p, t + timedelta(hours=2 + 5 * k), t, rng))
        if i % 3 == 0:
            unit = rng.choice([u for u, _ in UNITS if u != p.unit])
            out.append(adt("A02", p, t + timedelta(days=1), t, rng, unit=unit))
        if i % 5 != 4:
            end = t + timedelta(days=rng.randint(2, 6))
            out.append(adt("A03", p, end, t, rng, end))
    return out


def observation(rng: random.Random, k: int, test: tuple, when: datetime) -> Segment:
    code, name, unit, lo, hi, nd = test
    v = round(rng.uniform(lo - (hi - lo) * 0.4, hi + (hi - lo) * 0.4), nd)
    flag = "LL" if v < lo * 0.9 else "L" if v < lo else "HH" if v > hi * 1.15 else \
        "H" if v > hi else "N"
    val = f"{v:.{nd}f}"
    return S("OBX", {1: str(k), 2: "NM", 3: f"{code}^{name}^TESTLAB", 5: val, 6: unit,
                     7: f"{lo:.{nd}f}-{hi:.{nd}f}", 8: flag, 11: "F", 14: ts(when)})


def oru(rng: random.Random, p: Patient, when: datetime, n: int) -> M:
    segs = [msh("ORU^R01^ORU_R01", "", when), pid(p), pv1(p, "I", when - timedelta(hours=6))]
    panels = rng.sample(sorted(TESTS), rng.randint(1, 2))
    k = 0
    for g, panel in enumerate(panels, 1):
        order = n * 10 + g
        segs.append(S("OBR", {1: str(g), 2: f"ORD{order:06d}", 3: f"FIL{order:06d}",
                              4: f"{panel}^{PANEL_NAMES[panel]}^TESTLAB", 7: ts(when),
                              22: ts(when + timedelta(minutes=10))}))
        if rng.random() < 0.3:
            segs.append(S("NTE", {1: "1", 2: "L", 3: "Specimen received late\\F\\see lab note"}))
        for test in TESTS[panel]:
            k += 1
            segs.append(observation(rng, k, test, when))
        if rng.random() < 0.25:
            k += 1
            segs.append(S("OBX", {1: str(k), 2: "ST", 3: "COM^Comment^TESTLAB",
                                  5: "Sample slightly hemolyzed\\.br\\recollect if needed",
                                  11: "F", 14: ts(when)}))
        if rng.random() < 0.2:
            k += 1
            segs.append(S("OBX", {1: str(k), 2: "CE", 3: "PREG^Pregnancy test^TESTLAB",
                                  5: "NEG^Negative^TESTLAB", 11: "F", 14: ts(when)}))
    return M("ORU", segs, when, p)


class Pool:
    def __init__(self, rng: random.Random, msgs: list[M]) -> None:
        self.rng, self.msgs = rng, msgs

    def take(self, *kinds: str) -> M:
        ok = [m for i, m in enumerate(self.msgs) if i > 3 and not m.used and m.kind in kinds]
        m = self.rng.choice(ok)
        m.used = True
        return m


def _first_obx(m: M, vtype: str = "NM") -> Segment:
    return next(s for s in m.segs if s.name == "OBX" and s.raw(2) == vtype)


def _text_obx(seg: Segment, vtype: str, value: str) -> None:
    seg.fields[:] = ["1", vtype, "COM^Comment^TESTLAB", "", value, "", "", "", "", "", "F"]


def _clear_value_meta(seg: Segment) -> None:
    for n in (6, 7, 8):
        seg.fields[n - 1] = ""


def plant_admissions(pool: Pool, msgs: list[M], planted: Counter[str]) -> None:
    originals = [m.cid for m in msgs[:3]]
    for m in msgs[:3]:
        m.used = True
    for _ in range(2):  # HL003 PV1 missing
        m = pool.take("A01")
        m.segs = [s for s in m.segs if s.name != "PV1"]
        planted["HL003"] += 1
    m = pool.take("A03")  # HL003 EVN missing
    m.segs = [s for s in m.segs if s.name != "EVN"]
    planted["HL003"] += 1
    for _ in range(2):  # HL004 EVN after PID
        m = pool.take("A01", "A04")
        m.segs[1], m.segs[2] = m.segs[2], m.segs[1]
        planted["HL004"] += 1
    m = pool.take("A08")  # HL005 local Z segment
    m.segs.insert(3, S("ZXT", {1: "1", 2: "LOCALDATA"}))
    m = pool.take("A02")  # HL005 DG1 is not in A02
    m.segs.append(S("DG1", {1: "1", 3: "I10CODE^Test diagnosis^TESTCODES"}))
    planted["HL005"] += 2
    m = pool.take("A01", "A04")  # HL017 two PID
    m.segs.insert(3, Segment("PID", list(m.segs[2].fields), D))
    m = pool.take("A08")  # HL017 two EVN
    m.segs.insert(2, Segment("EVN", list(m.segs[1].fields), D))
    planted["HL017"] += 2
    m = pool.take("A08")  # HL006 empty control id
    m.cid = ""
    for _ in range(2):  # HL006 empty PID-3
        setf(pool.take("A03").segs, "PID", 3, "")
    setf(pool.take("A02").segs, "PV1", 2, "")  # HL006 empty PV1-2
    planted["HL006"] += 4
    setf(pool.take("A08").segs, "MSH", 7, "2026-01-20")  # HL007
    setf(pool.take("A08").segs, "EVN", 2, "20260204T1200")
    setf(pool.take("A04").segs, "PID", 7, "14FEB1980")
    planted["HL007"] += 3
    setf(pool.take("A04").segs, "PID", 7, "19801301")  # HL008
    setf(pool.take("A03").segs, "EVN", 2, "20260230120000")
    planted["HL008"] += 2
    for orig in originals:  # HL009 reused control id
        m = pool.take("A08")
        m.cid = orig
        planted["HL009"] += 1
    m = pool.take("A08")  # HL002 unknown trigger event
    setf(m.segs, "MSH", 9, "ADT^A99^ADT_A99")
    planted["HL002"] += 1
    m = pool.take("A08")  # HL001 short encoding characters
    setf(m.segs, "MSH", 2, "^~\\")
    m = pool.take("A08")  # HL001 repeated delimiter
    setf(m.segs, "MSH", 2, "^^\\&")
    planted["HL001"] += 2
    for _ in range(2):  # HL016 long name
        m = pool.take("A01", "A04")
        setf(m.segs, "PID", 5, f"{m.p.family}^{m.p.given}ALPHABRAVOCHARLIEDELTAECHOFOXTROTGOLF")
        planted["HL016"] += 1
    m = pool.take("A03")  # HL016 long identifier list
    setf(m.segs, "PID", 3, f"{m.p.mrn}^^^TESTHOSP^MR~{m.p.mrn}ALT^^^TESTLEGACYSYSTEM^PI")
    planted["HL016"] += 1


def plant_results(pool: Pool, planted: Counter[str]) -> None:
    m = pool.take("ORU")  # HL002 order message is not in the profile
    setf(m.segs, "MSH", 9, "ORM^O01^ORM_O01")
    planted["HL002"] += 1
    m = pool.take("ORU")  # HL003 no OBR
    m.segs = [s for s in m.segs if s.name != "OBR"]
    planted["HL003"] += 1
    m = pool.take("ORU")  # HL004 PV1 after results
    pv = next(s for s in m.segs if s.name == "PV1")
    m.segs.remove(pv)
    m.segs.append(pv)
    planted["HL004"] += 1
    m = pool.take("ORU")  # HL005 insurance segment is not in ORU
    m.segs.insert(2, S("IN1", {1: "1", 2: "TESTPLAN"}))
    planted["HL005"] += 1
    setf(pool.take("ORU").segs, "OBR", 4, "")  # HL006
    planted["HL006"] += 1
    setf(pool.take("ORU").segs, "OBR", 7, "20260206 0930")  # HL007
    planted["HL007"] += 1
    setf(pool.take("ORU").segs, "OBR", 7, "202602062561")  # HL008
    planted["HL008"] += 1
    for bad in ("HIGH", "12..5"):  # HL011
        _first_obx(pool.take("ORU")).fields[4] = bad
    for vtype, val in (("DT", "2026-01-01"), ("TM", "99")):
        o = _first_obx(pool.take("ORU"))
        o.fields[1], o.fields[4] = vtype, val
        _clear_value_meta(o)
    planted["HL011"] += 4
    for bad in ("Z", "FINAL", "K"):  # HL012
        _first_obx(pool.take("ORU")).fields[10] = bad
        planted["HL012"] += 1
    for bad in ("X", "HIGH", "Q"):  # HL013
        _first_obx(pool.take("ORU")).fields[7] = bad
        planted["HL013"] += 1
    for val in ("Trace^bacteria noted", "Cells&debris seen"):  # HL014 bare delimiter in ST
        _text_obx(_first_obx(pool.take("ORU")), "ST", val)
        planted["HL014"] += 1
    m = pool.take("ORU")  # HL014 broken escape
    at = next(i for i, s in enumerate(m.segs) if s.name == "OBR") + 1
    m.segs.insert(at, S("NTE", {1: "1", 2: "L", 3: "Call back \\Q pending"}))
    planted["HL014"] += 1


def frame(msg_text: str) -> bytes:
    return b"\x0b" + msg_text.encode("utf-8") + b"\x1c\r"


def to_message(m: M) -> Message:
    for i, s in enumerate(m.segs, 1):
        s.index = i
    return Message(m.segs, D, [], 0)


def _header(name: str, when: datetime, ident: str) -> Segment:
    return S(name, {1: "|", 2: "^~\\&", 3: "TESTEMR", 4: "TESTHOSP", 5: "TESTRECV", 6: "TESTHOSP",
                    7: ts(when), 9: ident, 11: ident})


def _batches(chunks: list[list[Message]], counts: list[int] | None = None) -> list[Batch]:
    out = []
    for i, ms in enumerate(chunks):
        n = len(ms) if counts is None else counts[i]
        out.append(Batch(_header("BHS", T0, f"BATCH{i + 1:02d}"), S("BTS", {1: str(n)}), ms))
    return out


def _split(items: list, parts: int) -> list[list]:
    size = -(-len(items) // parts)
    return [items[i:i + size] for i in range(0, len(items), size)]


def build(seed: int = SEED) -> Demo:
    rng = random.Random(seed)
    planted: Counter[str] = Counter()
    patients = make_patients(rng, 40, "TM", 100231)
    adm = sorted(admission_events(rng, patients), key=lambda m: m.when)
    for i, m in enumerate(adm, 1):
        m.cid = f"ADT{i:06d}"
    plant_admissions(Pool(rng, adm), adm, planted)
    extras = make_patients(rng, 3, "TX", 900001)
    late = T0 + timedelta(days=30)
    for k, p in enumerate(extras):  # HL015 update for a patient never admitted here
        m = adt("A08", p, late + timedelta(hours=k), late, rng)
        m.cid = f"ADT{len(adm) + k + 1:06d}"
        adm.append(m)
        planted["HL015"] += 1
    for m in adm:
        setf(m.segs, "MSH", 10, m.cid)
    msgs = [to_message(m) for m in adm]
    orphan = adt("A01", make_patients(rng, 1, "TO", 800001)[0], T0, T0, rng)
    orphan_msg = Message([s for s in to_message(orphan).segments if s.name != "MSH"], D, [], 0)
    planted["HL001"] += 1
    chunks = _split(msgs, 3)
    chunks[1].insert(0, orphan_msg)
    counts = [len(c) for c in chunks]
    counts[0] += 1  # HL010 batch trailer count wrong
    counts[2] -= 1
    planted["HL010"] += 3
    batches = _batches(chunks, counts)
    fts = S("FTS", {1: str(len(batches) + 1)})
    admissions = HL7File(_header("FHS", T0, "ADMISSIONS"), fts, batches)

    oru_msgs = []
    for n in range(1, 57):
        p = rng.choice(patients)
        oru_msgs.append(oru(rng, p, T0 + timedelta(days=rng.randint(0, 25), hours=rng.randint(0, 9),
                                                    minutes=rng.randint(0, 59)), n))
    oru_msgs.sort(key=lambda m: m.when)
    for i, m in enumerate(oru_msgs, 1):
        m.cid = f"ORU{i:06d}"
    plant_results(Pool(rng, oru_msgs), planted)
    for m in oru_msgs:
        setf(m.segs, "MSH", 10, m.cid)
    rmsgs = [to_message(m) for m in oru_msgs]
    rb = _batches(_split(rmsgs, 2))
    results = HL7File(_header("FHS", T0, "RESULTS"), S("FTS", {1: str(len(rb))}), rb)

    fp = make_patients(rng, 7, "TF", 500001)
    fm = [adt("A01", fp[0], T0, T0, rng), adt("A04", fp[1], T0, T0, rng),
          adt("A08", fp[0], T0 + timedelta(hours=3), T0, rng),
          adt("A02", fp[2], T0, T0, rng, unit="ICU"),
          adt("A03", fp[3], T0 + timedelta(days=3), T0, rng, T0 + timedelta(days=3)),
          adt("A11", fp[4], T0, T0, rng), adt("A13", fp[5], T0, T0, rng),
          oru(rng, fp[6], T0 + timedelta(hours=4), 90)]
    for i, m in enumerate(fm, 1):
        setf(m.segs, "MSH", 10, f"FRM{i:06d}")
    framed = b"".join(frame(to_message(m).encode("\r")) for m in fm)

    files = {
        "admissions.hl7": admissions.encode("\r").encode("utf-8"),
        "results.hl7": results.encode("\r\n").encode("utf-8"),
        "framed.mllp": framed,
    }
    return Demo(files, planted)


def write_demo(folder: str | Path) -> Demo:
    from hl7_lint.profile import POLICY_TOML

    out = Path(folder)
    out.mkdir(parents=True, exist_ok=True)
    demo = build()
    for name, data in demo.files.items():
        (out / name).write_bytes(data)
    (out / "profile.toml").write_text(POLICY_TOML, encoding="utf-8", newline="\n")
    return demo
