import pytest

from hl7_lint.analysis import analyze_files
from hl7_lint.demo import PLANTED, SEED, build, write_demo
from hl7_lint.parser import parse_file
from hl7_lint.rules import RULES


def test_every_rule_is_planted():
    assert set(PLANTED) == set(RULES) and all(v >= 2 for v in PLANTED.values())


@pytest.mark.parametrize("rule", sorted(PLANTED))
def test_rule_fires_exactly_its_planted_count(demo_an, rule):
    assert demo_an.rule_counts[rule] == PLANTED[rule]


@pytest.mark.parametrize("rule", sorted(PLANTED))
def test_generator_counts_every_plant(demo, rule):
    assert demo.planted[rule] == PLANTED[rule]


def test_nothing_fires_that_was_not_planted(demo_an):
    assert set(demo_an.rule_counts) == set(PLANTED)
    assert sum(demo_an.rule_counts.values()) == sum(PLANTED.values()) == len(demo_an.issues)


def test_each_flagged_message_has_one_finding_except_batch_level(demo_an):
    per = {k: len(v) for k, v in demo_an.by_message.items()}
    assert max(per.values()) == 1
    assert len(per) == sum(PLANTED.values()) - PLANTED["HL010"]


def test_batch_level_findings_have_no_message(demo_an):
    assert all(i.message == 0 for i in demo_an.issues if i.rule == "HL010")


def test_generation_is_deterministic():
    assert build().files == build().files


def test_different_seeds_differ_but_stay_valid():
    a = build(SEED + 1)
    assert a.files != build().files
    an = analyze_files(list(a.files.items()))
    assert {i.rule for i in an.issues} == set(PLANTED)


@pytest.mark.parametrize("seed", [1, 7, 99, 12345])
def test_plants_hold_for_other_seeds(seed):
    d = build(seed)
    an = analyze_files(list(d.files.items()))
    assert dict(an.rule_counts) == PLANTED == dict(d.planted)


def test_message_counts(demo_an):
    assert demo_an.totals["messages"] == 198 and demo_an.totals["files"] == 3
    assert demo_an.totals["batches"] == 5


def test_all_eight_types_appear_clean_in_the_framed_file(demo):
    f = parse_file(demo.files["framed.mllp"])
    assert {m.type_key for m in f.messages} == {"ADT^A01", "ADT^A02", "ADT^A03", "ADT^A04",
                                               "ADT^A08", "ADT^A11", "ADT^A13", "ORU^R01"}


def test_framed_file_is_clean(demo_an):
    assert not [i for i in demo_an.issues if i.file == "framed.mllp"]


def test_results_file_uses_crlf_and_admissions_uses_cr(demo):
    assert b"\r\n" in demo.files["results.hl7"] and b"\r\n" not in demo.files["admissions.hl7"]
    assert b"\n" not in demo.files["admissions.hl7"]


def test_demo_data_is_plainly_fictional(demo):
    text = b"".join(demo.files.values()).decode("utf-8", "replace")
    for s in ("TESTPATIENT", "TESTHOSP", "TESTLAB", "TESTDOC", "NOWHERE LANE", "FAKETOWN"):
        assert s in text
    assert "@" not in text


def test_mrns_are_fake_and_prefixed(demo_an):
    import re

    assert all(re.fullmatch(r"T[MXFO]\d{6}", r[0]) for r in demo_an.tables["patients"][1])


def test_control_ids_are_unique_except_the_planted_duplicates(demo_an):
    ids = [m.control_id for n, m in demo_an.messages if n == "admissions.hl7" and m.control_id]
    assert len(ids) - len(set(ids)) == PLANTED["HL009"]


def test_write_demo_writes_inputs(tmp_path):
    d = write_demo(tmp_path / "x")
    for name, data in d.files.items():
        assert (tmp_path / "x" / name).read_bytes() == data
    assert (tmp_path / "x" / "profile.toml").is_file()


def test_generator_never_uses_the_clock():
    from pathlib import Path

    import hl7_lint.demo as demo_mod

    text = Path(demo_mod.__file__).read_text(encoding="utf-8")
    assert "datetime.now" not in text and "today(" not in text and "import time" not in text
    assert "random.Random(seed)" in text
