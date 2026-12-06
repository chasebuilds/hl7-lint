import pytest
from helpers import PID, clean, msh, run

from hl7_lint.ack import ack_code, make_ack
from hl7_lint.parser import parse_file
from hl7_lint.validate import Issue


def _ack(lines, i=0):
    an = run(lines)
    return an.acks[i]


def _issue(rule, sev="error"):
    return Issue(rule, sev, "f", 1, "C1", "PID", 3, 3, "text")


def test_clean_message_is_accepted():
    _, no, code, ack = _ack(clean())
    assert (no, code) == (1, "AA")
    assert [s.name for s in ack.segments] == ["MSH", "MSA"]
    assert ack.segments[1].raw(1) == "AA" and ack.segments[1].raw(2) == "C1"


def test_ack_header_swaps_sender_and_receiver():
    ack = _ack(clean())[3].msh
    assert ack.get(3) == "TESTRECV" and ack.get(5) == "TESTEMR"
    assert ack.get(9, 1) == "ACK" and ack.get(9, 2) == "A01"
    assert ack.get(10) == "ACKC1" and ack.get(12) == "2.5" and ack.get(7) == "20260105060000"


@pytest.mark.parametrize("rules,code", [
    ([], "AA"), ([("HL005", "warning")], "AA"), ([("HL014", "warning")], "AA"),
    ([("HL006", "error")], "AE"), ([("HL006", "error"), ("HL005", "warning")], "AE"),
    ([("HL010", "error")], "AE"), ([("HL001", "error")], "AR"), ([("HL002", "error")], "AR"),
    ([("HL001", "error"), ("HL006", "error")], "AR"), ([("HL011", "error")], "AE")])
def test_ack_code(rules, code):
    assert ack_code([_issue(r, s) for r, s in rules]) == code


def test_error_ack_has_err_segment_per_error():
    lines = clean()
    lines[2] = PID.replace("TM000001^^^TESTHOSP^MR", "").replace("19800214", "bad")
    ack = _ack(lines)[3]
    assert [s.name for s in ack.segments] == ["MSH", "MSA", "ERR", "ERR"]
    assert ack.segments[1].raw(1) == "AE" and ack.segments[1].raw(3) == "2 errors"
    assert ack.segments[2].get(3, 1) == "HL006" and ack.segments[2].raw(2) == "PID^3^3"


def test_single_error_wording():
    lines = clean()
    lines[2] = PID.replace("TM000001^^^TESTHOSP^MR", "")
    assert _ack(lines)[3].segments[1].raw(3) == "1 error"


def test_reject_for_unknown_type():
    lines = clean()
    lines[0] = msh("ADT^A99")
    _, _, code, ack = _ack(lines)
    assert code == "AR" and ack.segments[1].raw(3) == "Unknown or unsupported message type"


def test_missing_msh_gets_a_default_reject():
    _, _, code, ack = _ack([PID])
    assert code == "AR" and ack.msh.get(10) == "ACK0" and ack.segments[1].raw(2) == ""


def test_bad_delimiters_fall_back_to_defaults():
    lines = clean()
    lines[0] = lines[0].replace("^~\\&", "^~\\")
    ack = _ack(lines)[3]
    assert ack.delims.field == "|" and ack.segments[1].raw(1) == "AR"


def test_ack_uses_the_senders_delimiters():
    lines = ["MSH#*@!+#A#B#C#D#20260105##ADT*A01#X1#P#2.5", "EVN#A01", "PID#1", "PV1#1"]
    ack = run(lines).acks[0][3]
    assert ack.delims.field == "#" and ack.msh.raw(2) == "*@!+"


def test_error_text_is_escaped():
    lines = clean("ORU^R01")
    lines[4] = lines[4].replace("|140|", "|1^2|")
    ack = _ack(lines)[3]
    err = ack.segments[2]
    assert "^" not in err.raw(7) and "\\S\\" in err.raw(7)
    assert len(parse_file(ack.encode()).messages[0].segments) == 3


def test_every_ack_reparses_to_the_same_segments(demo_an):
    for _, _, _, ack in demo_an.acks:
        assert parse_file(ack.encode()).messages[0].encode() == ack.encode()


def test_ack_counts_add_up(demo_an):
    t = demo_an.totals
    assert t["AA"] + t["AE"] + t["AR"] == t["messages"] == len(demo_an.acks)


def test_demo_ack_codes(demo_an):
    codes = {(f, n): c for f, n, c, _ in demo_an.acks}
    ar = {k for k, v in codes.items() if v == "AR"}
    assert len(ar) == 5
    for (f, n), c in codes.items():
        rules = {i.rule for i in demo_an.by_message.get((f, n), [])}
        assert (c == "AR") == bool(rules & {"HL001", "HL002"})


def test_make_ack_direct_on_a_parsed_message():
    m = parse_file("\r".join(clean()) + "\r").messages[0]
    assert make_ack(m, []).segments[1].raw(1) == "AA"
