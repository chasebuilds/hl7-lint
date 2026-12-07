import pytest
from helpers import OBR, OBX, PID, PV1, TYPES, clean, msh, rules, run, text

from hl7_lint.analysis import analyze_files
from hl7_lint.profile import load_profile, parse_profile
from hl7_lint.rules import RULES


def _full(kind):
    return clean("ADT^A01", "C0") + clean(kind) if kind == "ADT^A08" else clean(kind)


@pytest.mark.parametrize("kind", TYPES)
def test_clean_message_of_every_type_is_clean(kind):
    assert rules(_full(kind)) == []


@pytest.mark.parametrize("term", ["\r", "\n", "\r\n"])
@pytest.mark.parametrize("kind", TYPES)
def test_clean_with_each_terminator(kind, term):
    assert run(_full(kind), term).issues == []


def test_rule_table_is_ordered_and_complete():
    assert list(RULES) == [f"HL{i:03d}" for i in range(1, 18)]
    assert {r.severity for r in RULES.values()} == {"error", "warning"}


# --- HL001 ---------------------------------------------------------------------------------
@pytest.mark.parametrize("lines", [[PID, PV1], ["EVN|A01", PID], ["ZZZ|1"]])
def test_hl001_no_msh(lines):
    assert rules(lines) == ["HL001"]


@pytest.mark.parametrize("enc", ["^~\\", "^~", "", "^~\\&&", "^^\\&", "^~~&", "a~\\&", "^ \\&"])
def test_hl001_bad_encoding_characters(enc):
    lines = clean()
    lines[0] = lines[0].replace("^~\\&", enc, 1)
    assert rules(lines) == ["HL001"]


def test_hl001_stops_other_checks():
    lines = [PID.replace("TM000001", ""), "BOGUS|1"]
    assert rules(lines) == ["HL001"]


def test_hl001_names_the_problem():
    lines = clean()
    lines[0] = lines[0].replace("^~\\&", "^~\\")
    assert "found 3" in run(lines).issues[0].text


# --- HL002 ---------------------------------------------------------------------------------
@pytest.mark.parametrize("mt", ["ADT^A99", "ORM^O01", "ACK", "XYZ^Q1", "ADT", "adt^a01", ""])
def test_hl002_unknown_message_type(mt):
    lines = clean()
    lines[0] = msh(mt)
    assert rules(lines) == ["HL002"]


def test_hl002_skips_structure_but_keeps_field_checks():
    lines = [msh("ADT^A99"), PID.replace("TM000001^^^TESTHOSP^MR", "")]
    assert rules(lines) == ["HL002", "HL006"]


# --- HL003, HL004, HL005, HL017 ------------------------------------------------------------
REQUIRED = {"ADT^A01": ["EVN", "PID", "PV1"], "ADT^A02": ["EVN", "PID", "PV1"],
            "ADT^A03": ["EVN", "PID", "PV1"], "ADT^A04": ["EVN", "PID", "PV1"],
            "ADT^A08": ["EVN", "PID", "PV1"], "ADT^A11": ["EVN", "PID", "PV1"],
            "ADT^A13": ["EVN", "PID", "PV1"], "ORU^R01": ["PID", "OBR"]}


@pytest.mark.parametrize("kind,seg", [(k, s) for k, v in REQUIRED.items() for s in v])
def test_hl003_each_required_segment(kind, seg):
    lines = [x for x in clean(kind) if not x.startswith(seg + "|")]
    lead = clean("ADT^A01", "C0") if kind == "ADT^A08" else []
    assert rules(lead + lines) == ["HL003"]


def test_hl003_message_names_the_segment():
    lines = [x for x in clean() if not x.startswith("PV1")]
    assert "PV1" in run(lines).issues[0].text


def test_hl003_reports_each_missing_segment_once():
    lines = [msh("ADT^A01")]
    assert rules(lines) == ["HL003", "HL003", "HL003"]


@pytest.mark.parametrize("order,n", [((0, 2, 1, 3), 1), ((0, 3, 2, 1), 2), ((0, 1, 3, 2), 1)])
def test_hl004_out_of_order(order, n):
    base = clean()
    lines = [base[i] for i in order]
    assert rules(lines) == ["HL004"] * n


def test_hl004_oru_pv1_after_results():
    base = clean("ORU^R01")
    lines = [base[0], base[1], base[3], base[4], base[2]]
    assert rules(lines) == ["HL004"]


@pytest.mark.parametrize("seg", ["ZXT|1", "IN1|1", "ROL|1", "GT1|1", "PIDX|1"])
def test_hl005_unexpected_segment(seg):
    lines = clean("ADT^A11") + [seg]
    assert rules(lines) == ["HL005"]


def test_hl005_is_a_warning():
    assert run(clean() + ["ZXT|1"]).issues[0].severity == "warning"


@pytest.mark.parametrize("seg", ["NK1|1", "OBX|1|ST|C^D||x||||||F", "AL1|1", "DG1|1", "IN1|1"])
def test_repeating_segments_may_repeat(seg):
    base = clean()
    lines = base[:3] + [seg, seg] + base[3:] if seg.startswith("NK1") else base + [seg, seg]
    assert rules(lines) == []


@pytest.mark.parametrize("dup", [1, 2, 3])
def test_hl017_repeated_single_segment(dup):
    base = clean()
    lines = base[:dup + 1] + [base[dup]] + base[dup + 1:]
    assert rules(lines) == ["HL017"]


def test_oru_with_two_groups_is_clean():
    base = clean("ORU^R01")
    lines = base + [OBR.replace("|1|", "|2|", 1), OBX.replace("|1|NM", "|2|NM")]
    assert rules(lines) == []


def test_oru_with_notes_after_obr_and_after_obx_is_clean():
    base = clean("ORU^R01")
    lines = base[:4] + ["NTE|1||note"] + [base[4], "NTE|1||note", base[4], "NTE|2||more"]
    assert rules(lines) == []


def test_oru_obx_before_obr_is_not_flagged_as_out_of_order():
    base = clean("ORU^R01")
    assert rules([base[0], base[1], OBX, OBR]) == []


# --- HL006 ---------------------------------------------------------------------------------
@pytest.mark.parametrize("kind,idx,field,newval", [
    ("ADT^A01", 0, 10, ""), ("ADT^A01", 0, 12, ""), ("ADT^A01", 2, 3, ""), ("ADT^A01", 2, 5, ""),
    ("ADT^A01", 3, 2, ""), ("ORU^R01", 3, 4, ""), ("ORU^R01", 4, 3, ""), ("ORU^R01", 4, 11, ""),
    ("ORU^R01", 4, 2, ""), ("ADT^A03", 2, 3, "   ")])
def test_hl006_required_field_empty(kind, idx, field, newval):
    from hl7_lint.parser import Delimiters, parse_segment

    lines = clean(kind)
    seg = parse_segment(lines[idx], Delimiters())
    seg.fields += [""] * (field - len(seg.fields))
    seg.fields[field - 1] = newval
    lines[idx] = seg.encode()
    assert "HL006" in rules(lines)
    assert rules(lines).count("HL006") == 1


def test_hl006_empty_control_id_is_not_a_duplicate():
    lines = clean(cid="") + clean(cid="")
    assert rules(lines) == ["HL006", "HL006"]


# --- HL007 and HL008 -----------------------------------------------------------------------
@pytest.mark.parametrize("v", ["2026-01-05", "20260105T0600", "14FEB1980", "2026010", "abc"])
@pytest.mark.parametrize("idx,field", [(0, 7), (1, 2), (2, 7)])
def test_hl007_bad_format_in_each_datetime_field(v, idx, field):
    from hl7_lint.parser import Delimiters, parse_segment

    lines = clean()
    seg = parse_segment(lines[idx], Delimiters())
    seg.fields[field - 1] = v
    lines[idx] = seg.encode()
    assert rules(lines) == ["HL007"]


@pytest.mark.parametrize("v", ["20261301", "20260230", "2026010524", "202601052360",
                               "20260105060060", "20260431"])
def test_hl008_invalid_value(v):
    lines = clean()
    lines[2] = PID.replace("19800214", v)
    assert rules(lines) == ["HL008"]


@pytest.mark.parametrize("v", ["1980", "198002", "19800214", "19800214060000",
                               "19800214060000.1234-0500", ""])
def test_valid_birth_dates_pass(v):
    lines = clean()
    lines[2] = PID.replace("19800214", v)
    assert rules(lines) == []


def test_datetime_uses_first_component_only():
    lines = clean()
    lines[0] = lines[0].replace("|20260105060000|", "|20260105060000^S|")
    assert rules(lines) == []


# --- HL009 ---------------------------------------------------------------------------------
def test_hl009_duplicate_control_id():
    lines = clean(cid="DUP") + clean("ADT^A03", cid="DUP")
    assert rules(lines) == ["HL009"]


def test_hl009_three_uses_two_findings():
    lines = clean(cid="D") + clean(cid="D") + clean(cid="D")
    assert rules(lines) == ["HL009", "HL009"]


def test_hl009_points_at_the_later_message():
    an = run(clean(cid="D") + clean(cid="D"))
    assert an.issues[0].message == 2


def test_hl009_is_per_file():
    one = text(clean(cid="D"))
    an = analyze_files([("a.hl7", one), ("b.hl7", one)])
    assert an.issues == []


def test_hl009_is_case_sensitive():
    assert rules(clean(cid="d") + clean(cid="D")) == []


# --- HL010 ---------------------------------------------------------------------------------
def _batched(bts, fts="1", n=2, trailer=True, ftrailer=True):
    lines = ["FHS|^~\\&", "BHS|^~\\&"]
    for i in range(n):
        lines += clean(cid=f"M{i}")
    if trailer:
        lines.append(f"BTS|{bts}")
    if ftrailer:
        lines.append(f"FTS|{fts}")
    return lines


def test_hl010_matching_counts_are_clean():
    assert rules(_batched("2")) == []


@pytest.mark.parametrize("bts", ["1", "3", "0", "20"])
def test_hl010_bts_count_mismatch(bts):
    assert rules(_batched(bts)) == ["HL010"]


@pytest.mark.parametrize("bts", ["", "two", "-2", "2.0"])
def test_hl010_bts_not_a_count(bts):
    assert rules(_batched(bts)) == ["HL010"]


@pytest.mark.parametrize("fts", ["0", "2", "9", ""])
def test_hl010_fts_count_mismatch(fts):
    assert rules(_batched("2", fts)) == ["HL010"]


def test_hl010_missing_bts():
    assert rules(_batched("2", trailer=False)) == ["HL010"]


def test_hl010_missing_fts():
    assert rules(_batched("2", ftrailer=False)) == ["HL010"]


def test_hl010_both_trailers_wrong():
    assert rules(_batched("5", "5")) == ["HL010", "HL010"]


def test_hl010_batch_without_envelope_is_not_checked():
    assert rules(clean() + clean(cid="C2")) == []


@pytest.mark.parametrize("lines", [
    ["BTS|1"] + clean(),
    clean() + ["BTS|1"],
    ["BHS|^~\\&"] + clean() + ["BTS|1", "BTS|1"],
])
def test_hl010_bts_without_bhs(lines):
    assert rules(lines) == ["HL010"]


def test_hl010_counts_orphan_messages():
    lines = ["BHS|^~\\&", PID, PV1] + clean(cid="X") + ["BTS|2"]
    assert rules(lines) == ["HL001"]


# --- HL011, HL012, HL013 -------------------------------------------------------------------
def _obx(vtype, value, **kw):
    f = OBX.split("|")
    f[2], f[5] = vtype, value
    for k, v in kw.items():
        f[int(k[1:])] = v
    return "|".join(f)


def _oru(obx):
    return clean("ORU^R01")[:4] + [obx]


@pytest.mark.parametrize("vtype,value", [
    ("NM", "12.5"), ("NM", "-3"), ("NM", ".5"), ("NM", ""), ("ST", "text"), ("TX", "text"),
    ("FT", "text"), ("DT", "20260105"), ("TM", "0600"), ("DTM", "20260105060000"),
    ("TS", "2026"), ("SN", "<^5"), ("SN", "^5"), ("CE", "A^B^C"), ("CWE", "A^B"), ("ID", "Y"),
    ("IS", "Q")])
def test_obx_values_that_fit(vtype, value):
    assert rules(_oru(_obx(vtype, value, f6="", f7="", f8=""))) == []


@pytest.mark.parametrize("vtype,value", [
    ("NM", "HIGH"), ("NM", "12..5"), ("NM", "1,5"), ("NM", "5 mg"), ("NM", "1^2"),
    ("DT", "2026-01-05"), ("DT", "20260230"), ("TM", "99"), ("TM", "6am"),
    ("DTM", "tomorrow"), ("TS", "2026-01"), ("SN", "5"), ("SN", "^x")])
def test_hl011_value_does_not_fit_type(vtype, value):
    assert rules(_oru(_obx(vtype, value, f6="", f7="", f8=""))) == ["HL011"]


@pytest.mark.parametrize("vtype", ["XX", "nm", "NUM", "CX"])
def test_hl011_unknown_value_type(vtype):
    assert rules(_oru(_obx(vtype, "1"))) == ["HL011"]


def test_hl011_checks_every_repetition():
    assert rules(_oru(_obx("NM", "1~x"))) == ["HL011"]


@pytest.mark.parametrize("status", ["C", "D", "F", "I", "O", "P", "R", "S", "U", "W", "X"])
def test_allowed_result_status(status):
    assert rules(_oru(_obx("NM", "1", f11=status))) == []


@pytest.mark.parametrize("status", ["Z", "FINAL", "K", "f", "Q", "1"])
def test_hl012_result_status_not_allowed(status):
    assert rules(_oru(_obx("NM", "1", f11=status))) == ["HL012"]


@pytest.mark.parametrize("flag", ["", "N", "H", "L", "HH", "LL", "A", "AA", "<", ">", "U", "D",
                                  "B", "W", "S", "R", "I", "MS", "VS", "H~N"])
def test_allowed_abnormal_flags(flag):
    assert rules(_oru(_obx("NM", "1", f8=flag))) == []


@pytest.mark.parametrize("flag", ["X", "HIGH", "Q", "h", "N~Z", "LOW", "++"])
def test_hl013_abnormal_flag_not_allowed(flag):
    assert rules(_oru(_obx("NM", "1", f8=flag))) == ["HL013"]


# --- HL014 ---------------------------------------------------------------------------------
@pytest.mark.parametrize("value", ["Trace^bacteria", "Cells&debris", "a~b"])
@pytest.mark.parametrize("vtype", ["ST", "TX", "FT"])
def test_hl014_bare_delimiter_in_text_value(vtype, value):
    assert rules(_oru(_obx(vtype, value, f6="", f7="", f8=""))) == ["HL014"]


@pytest.mark.parametrize("value", ["Trace\\S\\bacteria", "Cells\\T\\debris", "a\\R\\b",
                                   "pipe\\F\\here", "back\\E\\slash", "line\\.br\\two"])
def test_properly_escaped_text_is_clean(value):
    assert rules(_oru(_obx("ST", value, f6="", f7="", f8=""))) == []


@pytest.mark.parametrize("note", ["Call back \\Q pending", "trailing \\", "\\Z", "bad \\X4G\\ hex",
                                  "unknown \\Y\\ code"])
def test_hl014_broken_escape_in_any_field(note):
    lines = clean("ORU^R01")
    lines.insert(4, f"NTE|1||{note}")
    assert rules(lines) == ["HL014"]


def test_hl014_is_a_warning_and_reported_once_per_field():
    an = run(_oru(_obx("ST", "a^b\\Q", f6="", f7="", f8="")))
    assert [i.rule for i in an.issues] == ["HL014"] and an.issues[0].severity == "warning"


def test_msh2_backslash_is_not_a_broken_escape():
    assert rules(clean()) == []


# --- HL015 ---------------------------------------------------------------------------------
def test_hl015_a08_without_admit():
    assert rules(clean("ADT^A08")) == ["HL015"]


@pytest.mark.parametrize("admit", ["ADT^A01", "ADT^A04"])
def test_a08_after_admit_is_fine(admit):
    lines = clean(admit, "C0") + clean("ADT^A08", "C1")
    assert rules(lines) == []


@pytest.mark.parametrize("other", ["ADT^A02", "ADT^A03", "ADT^A11", "ADT^A13", "ORU^R01"])
def test_only_a01_and_a04_count_as_an_admit(other):
    assert rules(clean(other, "C0") + clean("ADT^A08", "C1")) == ["HL015"]


def test_a08_before_the_admit_is_flagged():
    assert rules(clean("ADT^A08", "C0") + clean("ADT^A01", "C1")) == ["HL015"]


def test_a08_for_a_different_patient_is_flagged():
    other = PID.replace("TM000001", "TM000002")
    lines = clean("ADT^A01", "C0") + [msh("ADT^A08", "C1"), "EVN|A08", other, PV1]
    assert rules(lines) == ["HL015"]


def test_a08_matches_any_identifier_repetition():
    pid = PID.replace("TM000001^^^TESTHOSP^MR", "TM000009~TM000001")
    lines = clean("ADT^A01", "C0") + [msh("ADT^A08", "C1"), "EVN|A08", pid, PV1]
    assert rules(lines) == []


def test_a08_with_empty_identifier_is_only_hl006():
    pid = PID.replace("TM000001^^^TESTHOSP^MR", "")
    assert rules([msh("ADT^A08"), "EVN|A08", pid, PV1]) == ["HL006"]


def test_admit_state_is_per_file():
    an = analyze_files([("a.hl7", text(clean("ADT^A01", "C0"))),
                        ("b.hl7", text(clean("ADT^A08", "C1")))])
    assert [i.rule for i in an.issues] == ["HL015"]


# --- HL016 ---------------------------------------------------------------------------------
@pytest.mark.parametrize("n,limit", [(30, 30), (48, 48)])
def test_length_at_the_limit_is_fine(n, limit):
    field = 3 if limit == 30 else 5
    parts = PID.split("|")
    parts[field] = "X" * n
    lines = clean()
    lines[2] = "|".join(parts)
    assert rules(lines) == []


@pytest.mark.parametrize("field,n", [(3, 31), (5, 49), (11, 61)])
def test_hl016_over_the_limit(field, n):
    parts = PID.split("|") + [""] * 6
    parts[field] = "X" * n
    lines = clean()
    lines[2] = "|".join(parts)
    assert rules(lines) == ["HL016"]


def test_hl016_counts_the_whole_field():
    lines = clean()
    lines[2] = PID.replace("TM000001^^^TESTHOSP^MR", "TM000001^^^TESTHOSP^MR~TM0000AA^^^OTHER^PI")
    assert rules(lines) == ["HL016"]


# --- profile-driven behavior ---------------------------------------------------------------
def _with_profile(extra: str, lines):
    base = load_profile()
    assert base.name == "default"
    prof = parse_profile(extra)
    return analyze_files([("t.hl7", text(lines))], prof)


def test_custom_structure_changes_what_is_required():
    prof = '[message."ADT^A01"]\nstructure = ["MSH!", "PID!"]\n'
    an = _with_profile(prof, [msh(), PID])
    assert an.issues == []
    an = _with_profile(prof, [msh(), PID, PV1])
    assert [i.rule for i in an.issues] == ["HL005"]


def test_custom_required_field():
    prof = ('[message."ADT^A01"]\nstructure = ["MSH!", "PID!"]\n[fields]\nrequired = ["PID-8"]\n')
    an = _with_profile(prof, [msh(), PID.replace("|F", "|")])
    assert [i.rule for i in an.issues] == ["HL006"]


def test_custom_max_length():
    prof = '[message."ADT^A01"]\nstructure = ["MSH!", "PID!"]\n[max_length]\n"PID-5" = 5\n'
    assert [i.rule for i in _with_profile(prof, [msh(), PID]).issues] == ["HL016"]


def test_custom_allowed_status():
    prof = ('[message."ORU^R01"]\nstructure = ["MSH!", "PID!", "OBR!*", "OBX*"]\n'
            '[values]\ntypes = ["NM"]\nresult_status = ["Z"]\nabnormal_flags = ["N"]\n')
    an = _with_profile(prof, [msh("ORU^R01"), PID, OBR, OBX])
    assert [i.rule for i in an.issues] == ["HL012"]


def test_issue_fields_locate_the_problem():
    an = run([x if not x.startswith("PID") else PID.replace("TM000001^^^TESTHOSP^MR", "")
              for x in clean()])
    i = an.issues[0]
    assert (i.rule, i.file, i.message, i.segment, i.seg_no, i.field, i.where) == \
        ("HL006", "t.hl7", 1, "PID", 3, 3, "PID-3")
    assert i.control_id == "C1"


def test_issues_are_sorted_by_position_within_a_message():
    lines = clean()
    lines[2] = PID.replace("TM000001^^^TESTHOSP^MR", "").replace("19800214", "bad")
    an = run(lines)
    assert [(i.field, i.rule) for i in an.issues] == [(3, "HL006"), (7, "HL007")]


# HL7 explicit null ("") is a value, not a malformed one.
@pytest.mark.parametrize("obx", [
    'OBX|1|NM|NA^Sodium^TESTLAB||""|mmol/L|135-145|N|||F',
    'OBX|1|NM|NA^Sodium^TESTLAB||140|mmol/L|135-145|""|||F',
    'OBX|1|NM|NA^Sodium^TESTLAB||140|mmol/L|135-145|N|||F|||""'])
def test_explicit_null_is_not_a_format_error(obx):
    assert rules(clean("ORU^R01")[:4] + [obx]) == []


def test_explicit_null_datetime_is_accepted():
    lines = clean()
    lines[2] = lines[2].replace("19800214", '""')
    assert rules(lines) == []


@pytest.mark.parametrize("pid5", ["^^", "^~^", " ^ "])
def test_delimiter_only_required_field_is_empty(pid5):
    lines = clean()
    lines[2] = lines[2].replace("TESTPATIENT^ALPHA", pid5)
    assert rules(lines) == ["HL006"]


def test_required_field_with_some_data_is_present():
    lines = clean()
    lines[2] = lines[2].replace("TESTPATIENT^ALPHA", "^ALPHA")
    assert rules(lines) == []
