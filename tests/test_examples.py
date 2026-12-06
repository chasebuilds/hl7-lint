"""The committed examples are exactly what the generator writes, byte for byte."""

import json
from pathlib import Path

import pytest

from hl7_lint.cli import main

ROOT = Path(__file__).resolve().parents[1]
EX = ROOT / "examples" / "demo"
COMMITTED = sorted(p.relative_to(EX).as_posix() for p in EX.rglob("*") if p.is_file())


def test_expected_files_are_committed():
    assert COMMITTED == sorted([
        "admissions.hl7", "framed.mllp", "profile.toml", "results.hl7",
        *(f"out/{n}" for n in ("acks.hl7", "events.csv", "issues.csv", "observations.csv",
                               "patients.csv", "report.html", "report.json", "report.txt",
                               "visits.csv"))])


@pytest.fixture(scope="module")
def fresh(tmp_path_factory):
    d = tmp_path_factory.mktemp("fresh") / "demo"
    assert main(["demo", str(d)]) == 0
    return d


@pytest.mark.parametrize("name", COMMITTED)
def test_committed_file_matches_regenerated_bytes(fresh, name):
    assert (EX / name).read_bytes() == (fresh / name).read_bytes()


def test_docs_report_is_the_demo_report():
    assert (ROOT / "docs" / "example-report.html").read_bytes() == \
        (EX / "out" / "report.html").read_bytes()


def test_report_json_parses():
    data = json.loads((EX / "out" / "report.json").read_text(encoding="utf-8"))
    assert data["totals"]["messages"] == 198


def test_input_line_endings_are_what_the_docs_say():
    adm = (EX / "admissions.hl7").read_bytes()
    res = (EX / "results.hl7").read_bytes()
    assert b"\n" not in adm and adm.count(b"\r") > 500
    assert res.count(b"\r\n") == res.count(b"\r") == res.count(b"\n")


def test_framed_file_has_mllp_bytes():
    data = (EX / "framed.mllp").read_bytes()
    assert data.count(b"\x0b") == data.count(b"\x1c\r") == 8 and data[0] == 0x0B


def test_gitattributes_keeps_hl7_files_binary():
    attrs = (ROOT / ".gitattributes").read_text(encoding="utf-8")
    assert "*.hl7 binary" in attrs and "*.mllp binary" in attrs and "*.png binary" in attrs


def test_text_outputs_have_no_carriage_returns():
    for name in COMMITTED:
        if name.endswith((".csv", ".json", ".txt", ".html", ".toml")):
            assert b"\r" not in (EX / name).read_bytes(), name


def test_inputs_have_no_em_dash_bytes():
    for name in ("admissions.hl7", "results.hl7", "framed.mllp"):
        assert chr(0x2014).encode("utf-8") not in (EX / name).read_bytes()


def test_example_copy_validates_with_the_cli(example_copy, capsys):
    assert main(["validate", str(example_copy)]) == 1
    assert capsys.readouterr().out.count("\n") == 55
