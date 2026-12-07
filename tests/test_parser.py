import pytest
from helpers import OBX, PID, PV1, clean, msh, text

from hl7_lint.demo import build
from hl7_lint.parser import (
    Delimiters,
    bad_escapes,
    detect_delimiters,
    escape,
    parse_file,
    parse_message,
    parse_segment,
    split_lines,
    unescape,
    unframe,
)

D = Delimiters()
DEMO = build()
DEMO_MESSAGES = [(n, m) for n, data in sorted(DEMO.files.items())
                 for m in parse_file(data).messages]


# --- delimiters ---------------------------------------------------------------------------
@pytest.mark.parametrize("line,expected", [
    ("MSH|^~\\&|A", ("|", "^", "~", "\\", "&")),
    ("MSH#*@!+#A", ("#", "*", "@", "!", "+")),
    ("MSH$%?|&$A", ("$", "%", "?", "|", "&")),
    ("MSH;,.:_;A", (";", ",", ".", ":", "_")),
    ("MSH|^~\\&", ("|", "^", "~", "\\", "&")),
    ("MSH|^~\\&|", ("|", "^", "~", "\\", "&")),
    ("MSH}[]{)}x", ("}", "[", "]", "{", ")")),
    ("MSH=-+*/=x", ("=", "-", "+", "*", "/"))])
def test_detect_custom_delimiters(line, expected):
    d, problems = detect_delimiters(line)
    assert (d.field, d.component, d.repetition, d.escape, d.subcomponent) == expected
    assert not problems


@pytest.mark.parametrize("line,fragment", [
    ("MSH|^~\\|A", "found 3"), ("MSH|^~|A", "found 2"), ("MSH||A", "found 0"),
    ("MSH|^~\\&&|A", "not all different"), ("MSH|^~\\&#!|A", "found 6"),
    ("MSH", "no field separator"),
    ("MSH|^^\\&|A", "not all different"), ("MSH|a~\\&|A", "letter, digit or space"),
    ("MSH|^ \\&|A", "letter, digit or space"), ("MSH|1~\\&|A", "letter, digit or space"),
    ("MSH||^\\&|A", "found 0")])
def test_detect_delimiter_problems(line, fragment):
    assert any(fragment in p for p in detect_delimiters(line)[1])


def test_encoding_property():
    assert D.encoding == "^~\\&"


def test_v27_truncation_character_is_accepted():
    d, problems = detect_delimiters("MSH|^~\\&#|A")
    assert not problems and d.truncation == "#" and d.encoding == "^~\\&#"
    m = parse_message("MSH|^~\\&#|A|B|C|D|20260105||ADT^A01|C1|P|2.7\rPID|1||M1||ONE\\P\\TWO\r")
    assert m.usable and m.type_key == "ADT^A01" and m.first("PID").get(5) == "ONE#TWO"


def test_truncation_escape_without_truncation_char_stays_broken():
    assert unescape("A\\P\\B", D) == "A\\P\\B" and bad_escapes("A\\P\\B", D)


def test_type_label_for_unreadable_msh():
    bad = parse_message("MSH|^^\\&|A|B|C|D|20260105||ADT^A08|C1|P|2.5\r")
    assert bad.type_label == "(unusable delimiters)"
    assert parse_message("PID|1\r").type_label == "(no MSH)"
    good = parse_message("MSH|^~\\&|A|B|C|D|20260105||ADT^A08|C1|P|2.5\r")
    assert good.type_label == "ADT^A08"


def test_custom_delimiter_message_fields():
    m = parse_message("MSH#*@!+#APP#FAC#X#X#20260105##ADT*A01#ID1#P#2.5\rPID#1##M1***AUTH@M2\r")
    assert m.delims.field == "#" and m.type_key == "ADT^A01" and m.control_id == "ID1"
    assert m.first("PID").reps(3) == ["M1***AUTH", "M2"]
    assert m.first("PID").get(3, 1, rep=1) == "M2"


def test_header_fields_are_numbered_like_the_standard():
    m = parse_message(text(clean()))
    assert m.msh.raw(1) == "|" and m.msh.raw(2) == "^~\\&" and m.msh.raw(3) == "TESTEMR"
    assert m.msh.raw(10) == "C1" and m.msh.raw(12) == "2.5"


# --- terminators and layout ---------------------------------------------------------------
@pytest.mark.parametrize("term", ["\r", "\n", "\r\n"])
@pytest.mark.parametrize("trailing", [True, False])
def test_terminators(term, trailing):
    body = term.join(clean()) + (term if trailing else "")
    m = parse_message(body)
    assert [s.name for s in m.segments] == ["MSH", "EVN", "PID", "PV1"]


def test_mixed_terminators():
    lines = clean()
    body = lines[0] + "\r" + lines[1] + "\n" + lines[2] + "\r\n" + lines[3]
    assert len(parse_message(body).segments) == 4


@pytest.mark.parametrize("body", ["\r\r\r", "", "\n\n", "   \r  \r"])
def test_blank_input_has_no_messages(body):
    assert parse_file(body).messages == []
    with pytest.raises(ValueError):
        parse_message(body)


def test_blank_lines_between_segments_are_ignored():
    body = "\r\r".join(clean()) + "\r\n\n"
    assert len(parse_message(body).segments) == 4


def test_split_lines_drops_empties():
    assert split_lines("A\r\n\r\nB\n") == ["A", "B"]


def test_segment_index_is_one_based_within_message():
    m = parse_message(text(clean()))
    assert [s.index for s in m.segments] == [1, 2, 3, 4]


def test_two_messages_split_at_msh():
    f = parse_file(text(clean(cid="A") + clean("ADT^A03", cid="B")))
    assert [m.control_id for m in f.messages] == ["A", "B"]
    assert [m.number for m in f.messages] == [1, 2]
    assert len(f.batches) == 1 and f.batches[0].header is None


def test_orphan_segments_become_a_message_without_msh():
    f = parse_file(text([PID, PV1] + clean()))
    assert not f.messages[0].has_msh and len(f.messages) == 2
    assert f.messages[0].type_key == "" and f.messages[0].control_id == ""


def test_unusable_when_delimiters_are_bad():
    f = parse_file("MSH|^~\\|A|B\rPID|1\r")
    assert f.messages[0].has_msh and not f.messages[0].usable


# --- segment access -----------------------------------------------------------------------
@pytest.mark.parametrize("n,comp,sub,rep,expected", [
    (3, 1, 0, 0, "TM000001"), (3, 4, 0, 0, "TESTHOSP"), (3, 5, 0, 0, "MR"),
    (5, 1, 0, 0, "TESTPATIENT"),
    (5, 2, 0, 0, "ALPHA"), (5, 3, 0, 0, ""), (7, 1, 0, 0, "19800214"), (99, 1, 0, 0, ""),
    (3, 1, 0, 1, ""), (8, 1, 0, 0, "F")])
def test_get(n, comp, sub, rep, expected):
    seg = parse_segment(PID, D, 3)
    assert seg.get(n, comp, sub, rep) == expected


def test_get_subcomponent_and_repetition():
    seg = parse_segment("PID|1||A&B&C^X~D&E^Y", D)
    assert seg.get(3, 1, 2) == "B" and seg.get(3, 1, 3) == "C" and seg.get(3, 1, 4) == ""
    assert seg.get(3, 2, rep=0) == "X" and seg.get(3, 1, 1, rep=1) == "D"
    assert seg.get(3, 2, rep=1) == "Y" and seg.reps(3) == ["A&B&C^X", "D&E^Y"]
    assert seg.components(3, 1) == ["D&E", "Y"]


def test_get_unescapes_the_piece():
    seg = parse_segment("NTE|1||a\\F\\b\\S\\c", D)
    assert seg.get(3) == "a|b^c" and seg.raw(3) == "a\\F\\b\\S\\c"


def test_obx_value_component_access():
    seg = parse_segment(OBX, D)
    assert seg.get(3, 2) == "Sodium" and seg.get(5) == "140" and seg.raw(11) == "F"


def test_header_encoding_field_is_not_split():
    seg = parse_segment(msh(), D)
    assert seg.reps(2) == ["^~\\&"] and seg.components(2) == ["^~\\&"]


def test_missing_field_is_empty_not_error():
    seg = parse_segment("PID|1", D)
    assert seg.raw(40) == "" and seg.get(40) == "" and seg.reps(40) == [""]


def test_segment_name_only():
    seg = parse_segment("ZZZ", D)
    assert seg.name == "ZZZ" and seg.fields == [] and seg.encode() == "ZZZ"


# --- escapes ------------------------------------------------------------------------------
@pytest.mark.parametrize("raw,expected", [
    ("a\\F\\b", "a|b"), ("a\\S\\b", "a^b"), ("a\\T\\b", "a&b"), ("a\\R\\b", "a~b"),
    ("a\\E\\b", "a\\b"), ("\\F\\\\F\\", "||"), ("plain", "plain"), ("", ""),
    ("x\\X41\\y", "xAy"), ("\\X414243\\", "ABC"), ("\\X0D\\", "\r"), ("\\X0A\\", "\n"),
    ("\\XC3A9\\", "é"), ("\\XE9\\", "é"), ("a\\.br\\b", "a\nb"),
    ("\\H\\bold\\N\\", "bold"), ("\\Zlocal\\x", "x"), ("\\F\\\\S\\\\T\\\\R\\\\E\\", "|^&~\\")])
def test_unescape(raw, expected):
    assert unescape(raw, D) == expected


@pytest.mark.parametrize("raw", ["a\\Q\\b", "a\\", "\\", "\\F", "a\\XZZ\\b", "a\\X4\\b",
                                 "\\Fx", "\\X\\"])
def test_unescape_keeps_what_it_cannot_read(raw):
    assert unescape(raw, D) == raw or "\\" in unescape(raw, D)


def test_unescape_uses_the_messages_escape_character():
    d = Delimiters("|", "^", "~", "!", "&")
    assert unescape("a!F!b", d) == "a|b" and unescape("a\\F\\b", d) == "a\\F\\b"


@pytest.mark.parametrize("s", [
    "plain", "a|b", "a^b", "a&b", "a~b", "a\\b", "|^~\\&", "line\rbreak", "line\nbreak",
    "both\r\nends", "", "\\\\", "||||", "x\\F\\y", "café", "a b  c", "tab\there",
    "100% sure", "a;b,c.d", "\\E\\"])
def test_escape_roundtrip(s):
    assert unescape(escape(s, D), D) == s


@pytest.mark.parametrize("s", ["a|b", "a^b~c&d\\e"])
def test_escaped_text_has_no_bare_delimiters(s):
    e = escape(s, D)
    assert all(c not in e.replace("\\F\\", "").replace("\\S\\", "").replace("\\R\\", "")
               .replace("\\T\\", "").replace("\\E\\", "") for c in "|^~&")


@pytest.mark.parametrize("s,expected", [
    ("fine \\F\\ text", []), ("\\Q\\", ["\\Q\\"]), ("tail \\", ["\\"]),
    ("a\\Q pending", ["\\Q pending"]),
    ("\\X4G\\", ["\\X4G\\"]), ("\\X41\\", []), ("", []), ("no escapes", []),
    ("\\F\\ and \\Y\\", ["\\Y\\"])])
def test_bad_escapes(s, expected):
    assert bad_escapes(s, D) == expected


# --- MLLP framing -------------------------------------------------------------------------
def _frame(lines):
    return b"\x0b" + text(lines).encode() + b"\x1c\r"


def test_unframe_one_message():
    t, framed = unframe(_frame(clean()))
    assert framed and t.startswith("MSH|")


def test_unframe_plain_text_is_unchanged():
    t, framed = unframe(b"MSH|^~\\&|A\r")
    assert not framed and t == "MSH|^~\\&|A\r"


def test_unframe_several_frames():
    data = _frame(clean(cid="A")) + _frame(clean(cid="B"))
    f = parse_file(data)
    assert f.framed and [m.control_id for m in f.messages] == ["A", "B"]


def test_unframe_ignores_bytes_between_frames():
    data = b"noise" + _frame(clean(cid="A")) + b"\r\n junk " + _frame(clean(cid="B")) + b"tail"
    assert [m.control_id for m in parse_file(data).messages] == ["A", "B"]


def test_unframe_missing_end_byte():
    data = b"\x0b" + text(clean()).encode()
    assert len(parse_file(data).messages) == 1


def test_unframe_only_end_byte_missing_cr():
    data = b"\x0b" + text(clean()).encode() + b"\x1c"
    assert parse_file(data).messages[0].control_id == "C1"


def test_str_input_drops_framing_characters():
    assert parse_file("\x0b" + text(clean()) + "\x1c\r").messages[0].control_id == "C1"


def test_bytes_utf8_bom_and_latin1():
    body = text(clean()).replace("ALPHA", "ALPHÉ")
    assert parse_file(b"\xef\xbb\xbf" + body.encode("utf-8")).messages[0].segments[2].get(5, 2) \
        == "ALPHÉ"
    assert parse_file(body.encode("latin-1")).messages[0].segments[2].get(5, 2) == "ALPHÉ"


def test_framed_demo_file_has_eight_messages(demo):
    f = parse_file(demo.files["framed.mllp"])
    assert f.framed and len(f.messages) == 8


# --- batches ------------------------------------------------------------------------------
def _batch(n_msgs=2, bts="2", fts="1"):
    lines = ["FHS|^~\\&|TESTEMR|TESTHOSP", "BHS|^~\\&|TESTEMR|TESTHOSP"]
    for i in range(n_msgs):
        lines += clean(cid=f"M{i}")
    lines += [f"BTS|{bts}", f"FTS|{fts}"]
    return lines


def test_batch_structure():
    f = parse_file(text(_batch()))
    assert f.header.name == "FHS" and f.trailer.name == "FTS"
    assert len(f.batches) == 1 and f.batches[0].header.name == "BHS"
    assert f.batches[0].trailer.get(1) == "2" and len(f.batches[0].messages) == 2


def test_two_batches():
    lines = ["FHS|^~\\&", "BHS|^~\\&"] + clean(cid="A") + ["BTS|1", "BHS|^~\\&"] \
        + clean(cid="B") + ["BTS|1", "FTS|2"]
    f = parse_file(text(lines))
    assert [len(b.messages) for b in f.batches] == [1, 1]


def test_bare_messages_after_a_batch_get_an_implicit_batch():
    lines = ["BHS|^~\\&"] + clean(cid="A") + ["BTS|1"] + clean(cid="B")
    f = parse_file(text(lines))
    assert len(f.batches) == 2 and f.batches[1].header is None


def test_batch_without_trailer_ends_at_next_header():
    lines = ["BHS|^~\\&"] + clean(cid="A") + ["BHS|^~\\&"] + clean(cid="B") + ["BTS|1"]
    f = parse_file(text(lines))
    assert f.batches[0].trailer is None and f.batches[1].trailer is not None


def test_bts_without_bhs_is_kept_and_counted():
    alone = parse_file(text(["BTS|0"] + clean()))
    assert alone.batches[0].header is None and alone.batches[0].trailer.get(1) == "0"
    assert alone.segment_count == 1 + 4
    closing = parse_file(text(clean() + ["BTS|1"]))
    assert len(closing.batches) == 1 and closing.batches[0].trailer.get(1) == "1"
    assert closing.segment_count == 4 + 1
    assert closing.encode().split("\r")[-2] == "BTS|1"


def test_segment_count_includes_envelope():
    f = parse_file(text(_batch()))
    assert f.segment_count == 2 * 4 + 4


def test_batch_headers_use_their_own_delimiters():
    f = parse_file(text(["BHS#*@!+#TESTEMR"] + clean() + ["BTS#1"]))
    assert f.batches[0].header.delims.field == "#" and f.batches[0].trailer.get(1) == "1"


# --- encode and round trip ----------------------------------------------------------------
@pytest.mark.parametrize("lines", [clean(), clean("ORU^R01"), [msh()], [PID], ["ZZZ"],
                                   ["MSH|^~\\&|A||B|"], ["PID|1|||", "PV1|"]])
def test_encode_is_exact(lines):
    assert parse_file(text(lines)).encode() == text(lines)


def test_encode_crlf_roundtrip():
    assert parse_file(text(clean(), "\r\n")).encode("\r\n") == text(clean(), "\r\n")


def test_batch_file_roundtrip():
    t = text(_batch())
    assert parse_file(t).encode() == t


@pytest.mark.parametrize("name", sorted(DEMO.files))
def test_demo_files_roundtrip_exactly(name):
    data = DEMO.files[name]
    f = parse_file(data)
    if f.framed:
        assert len(f.messages) == data.count(b"\x0b")
    else:
        term = "\r\n" if b"\r\n" in data else "\r"
        assert f.encode(term).encode("utf-8") == data


@pytest.mark.parametrize("i", range(len(DEMO_MESSAGES)))
def test_every_demo_message_reencodes_and_reparses_the_same(i):
    name, m = DEMO_MESSAGES[i]
    again = parse_file(m.encode()).messages
    assert len(again) == 1 or not m.has_msh
    for a, b in zip(m.segments, again[0].segments, strict=True):
        assert (a.name, a.fields) == (b.name, b.fields)
    assert again[0].encode() == m.encode()
