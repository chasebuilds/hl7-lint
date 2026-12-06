"""ACK generation: AA accept, AE application error, AR reject, one per message."""

from __future__ import annotations

from hl7_lint.parser import Delimiters, Message, Segment, escape
from hl7_lint.rules import RULES
from hl7_lint.validate import Issue

REJECT_RULES = ("HL001", "HL002")


def ack_code(issues: list[Issue]) -> str:
    errors = [i for i in issues if i.severity == "error"]
    if any(i.rule in REJECT_RULES for i in errors):
        return "AR"
    return "AE" if errors else "AA"


def _seg(name: str, d: Delimiters, fields: list[str], index: int) -> Segment:
    return Segment(name, fields, d, index)


def make_ack(msg: Message, issues: list[Issue]) -> Message:
    """ACK for one message. The text uses the sender's delimiters when they are usable."""
    code = ack_code(issues)
    d = msg.delims if msg.usable else Delimiters()
    m = msg.msh if msg.usable else None
    g = (lambda n, c=1: m.get(n, c)) if m else (lambda n, c=1: "")
    event = g(9, 2)
    cid = g(10)
    errors = [i for i in issues if i.severity == "error"]
    if code == "AA":
        text = ""
    elif code == "AR":
        text = RULES[errors[0].rule].title
    else:
        text = f"{len(errors)} error{'s' if len(errors) != 1 else ''}"
    head = [d.field, d.encoding, g(5), g(6), g(3), g(4), g(7), "",
            f"ACK{d.component}{event}{d.component}ACK" if event else "ACK",
            f"ACK{cid}" if cid else "ACK0", g(11) or "P", g(12) or "2.5"]
    segs = [_seg("MSH", d, head, 1),
            _seg("MSA", d, [code, escape(cid, d), escape(text, d)], 2)]
    if code != "AA":
        for i in errors:
            loc = d.component.join([i.segment, str(i.seg_no or ""), str(i.field or "")]) \
                if i.segment else ""
            code_txt = f"{i.rule}{d.component}{escape(RULES[i.rule].title, d)}"
            segs.append(_seg("ERR", d, ["", loc, code_txt, "E", "", "", escape(i.text, d)],
                             len(segs) + 1))
    return Message(segs, d, [], msg.number)
