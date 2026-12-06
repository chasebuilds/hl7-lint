"""Small builders for hand-written messages."""

from hl7_lint.analysis import Analysis, analyze_files

PID = "PID|1||TM000001^^^TESTHOSP^MR||TESTPATIENT^ALPHA||19800214|F"
PV1 = "PV1|1|I|4W^101^A^TESTHOSP||||1001^TESTDOC^ALPHA||||||||||||V0000001^^^TESTHOSP^VN"
OBR = "OBR|1|ORD1|FIL1|BMP^Basic panel^TESTLAB|||20260105060000"
OBX = "OBX|1|NM|NA^Sodium^TESTLAB||140|mmol/L|135-145|N|||F"
TYPES = ["ADT^A01", "ADT^A02", "ADT^A03", "ADT^A04", "ADT^A08", "ADT^A11", "ADT^A13", "ORU^R01"]


def msh(mtype: str = "ADT^A01", cid: str = "C1", when: str = "20260105060000") -> str:
    mt = mtype + "^" + mtype.replace("^", "_")
    return f"MSH|^~\\&|TESTEMR|TESTHOSP|TESTRECV|TESTHOSP|{when}||{mt}|{cid}|P|2.5"


def clean(kind: str = "ADT^A01", cid: str = "C1") -> list[str]:
    if kind == "ORU^R01":
        return [msh(kind, cid), PID, PV1, OBR, OBX]
    return [msh(kind, cid), f"EVN|{kind[-3:]}|20260105060000", PID, PV1]


def text(lines: list[str], term: str = "\r") -> str:
    return term.join(lines) + term


def run(lines: list[str], term: str = "\r") -> Analysis:
    return analyze_files([("t.hl7", text(lines, term))])


def rules(lines: list[str]) -> list[str]:
    return sorted(i.rule for i in run(lines).issues)


def replace(lines: list[str], index: int, new: str) -> list[str]:
    return lines[:index] + [new] + lines[index + 1:]
