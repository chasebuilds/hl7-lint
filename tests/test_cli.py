import csv
import io
import json

import pytest
from helpers import clean, text

from hl7_lint import __version__
from hl7_lint.cli import build_parser, main


def _out(capsys, *argv):
    code = main(list(argv))
    return code, capsys.readouterr()


def test_version(capsys):
    with pytest.raises(SystemExit) as e:
        main(["--version"])
    assert e.value.code == 0 and __version__ in capsys.readouterr().out


def test_no_command_is_an_error():
    with pytest.raises(SystemExit):
        build_parser().parse_args([])


def test_rules_lists_all_seventeen(capsys):
    code, cap = _out(capsys, "rules")
    assert code == 0 and len(cap.out.splitlines()) == 17 and cap.out.startswith("HL001")


def test_profile_prints_the_builtin_profile(capsys):
    from hl7_lint.profile import POLICY_TOML

    assert _out(capsys, "profile")[1].out == POLICY_TOML


def test_demo_writes_inputs_and_outputs(demo_dir):
    names = {p.name for p in demo_dir.iterdir()}
    assert {"admissions.hl7", "results.hl7", "framed.mllp", "profile.toml", "out"} <= names
    assert {p.name for p in (demo_dir / "out").iterdir()} == {
        "report.txt", "report.json", "report.html", "issues.csv", "acks.hl7", "patients.csv",
        "visits.csv", "events.csv", "observations.csv"}


def test_demo_inputs_only(tmp_path, capsys):
    assert _out(capsys, "demo", str(tmp_path / "d"), "--inputs-only")[0] == 0
    assert not (tmp_path / "d" / "out").exists()


def test_validate_exit_code_one_on_errors(demo_dir, capsys):
    code, cap = _out(capsys, "validate", str(demo_dir))
    assert code == 1
    rows = list(csv.DictReader(io.StringIO(cap.out)))
    assert len(rows) == 54 and rows[0]["rule"]


def test_validate_rule_filter(demo_dir, capsys):
    _, cap = _out(capsys, "validate", str(demo_dir), "--rule", "hl011")
    assert len(list(csv.DictReader(io.StringIO(cap.out)))) == 4


def test_validate_warnings_only_exits_zero(demo_dir, capsys):
    code, cap = _out(capsys, "validate", str(demo_dir), "--rule", "HL014")
    assert code == 0 and len(list(csv.DictReader(io.StringIO(cap.out)))) == 3


def test_validate_clean_file_exits_zero(tmp_path, capsys):
    f = tmp_path / "ok.hl7"
    f.write_bytes(text(clean()).encode())
    code, cap = _out(capsys, "validate", str(f))
    assert code == 0 and cap.out.strip() == "file,message,control_id,rule,severity,where,text"


def test_validate_to_file(demo_dir, tmp_path, capsys):
    out = tmp_path / "x.csv"
    assert _out(capsys, "validate", str(demo_dir), "-o", str(out))[1].out == ""
    assert out.read_bytes().startswith(b"file,message")


@pytest.mark.parametrize("fmt,start", [("text", "hl7-lint "), ("json", "{"), ("html", "<!doctype")])
def test_report_formats(demo_dir, capsys, fmt, start):
    code, cap = _out(capsys, "report", str(demo_dir), "--format", fmt)
    assert code == 0 and cap.out.startswith(start)


def test_report_json_is_valid(demo_dir, capsys):
    data = json.loads(_out(capsys, "report", str(demo_dir), "--format", "json")[1].out)
    assert data["totals"]["messages"] == 198 and len(data["rules"]) == 17
    assert len(data["issues"]) == 54 and "patients" in data and "observations" in data


@pytest.mark.parametrize("table,cols", [
    ("patients", "mrn,family_name"), ("visits", "visit_number,mrn"),
    ("events", "file,message"), ("observations", "file,message")])
def test_flatten_tables(demo_dir, capsys, table, cols):
    code, cap = _out(capsys, "flatten", str(demo_dir), "--table", table)
    assert code == 0 and cap.out.startswith(cols)


def test_flatten_default_is_observations(demo_dir, capsys):
    assert "test_code" in _out(capsys, "flatten", str(demo_dir))[1].out.splitlines()[0]


def test_flatten_json(demo_dir, capsys):
    data = json.loads(_out(capsys, "flatten", str(demo_dir), "--json")[1].out)
    assert len(data["patients"]) == 50 and len(data["observations"]) == 396


def test_ack_command(demo_dir, capsys):
    out = _out(capsys, "ack", str(demo_dir))[1].out
    assert out.count("MSA|AA") == 159 and out.count("MSA|AE") == 34 and out.count("MSA|AR") == 5


def test_parse_command(demo_dir, capsys):
    data = json.loads(_out(capsys, "parse", str(demo_dir / "framed.mllp"))[1].out)
    assert data[0]["file"] == "framed.mllp" and len(data[0]["messages"]) == 8


def test_single_file_input(demo_dir, capsys):
    code, cap = _out(capsys, "report", str(demo_dir / "results.hl7"))
    assert code == 0 and "56 messages" in cap.out.replace("1,", "1,")


def test_custom_profile_is_used(demo_dir, tmp_path, capsys):
    prof = tmp_path / "p.toml"
    prof.write_text('[message."ADT^A01"]\nstructure = ["MSH!"]\n', encoding="utf-8")
    code, cap = _out(capsys, "validate", str(demo_dir / "framed.mllp"), "--profile", str(prof))
    assert code == 1 and "HL002" in cap.out


@pytest.mark.parametrize("argv", [["validate", "/nonexistent/path"], ["report", "nope.hl7"],
                                  ["parse", "nope.hl7"]])
def test_missing_input_exits_two(capsys, argv):
    code, cap = _out(capsys, *argv)
    assert code == 2 and cap.err.startswith("error: ") and cap.out == ""


def test_empty_folder_exits_two(tmp_path, capsys):
    assert _out(capsys, "validate", str(tmp_path))[0] == 2


def test_bad_profile_exits_two(demo_dir, tmp_path, capsys):
    prof = tmp_path / "bad.toml"
    prof.write_text("name = [", encoding="utf-8")
    code, cap = _out(capsys, "validate", str(demo_dir), "--profile", str(prof))
    assert code == 2 and "not valid TOML" in cap.err


def test_missing_profile_exits_two(demo_dir, capsys):
    assert _out(capsys, "validate", str(demo_dir), "--profile", "nope.toml")[0] == 2


def test_folder_ignores_other_files(tmp_path, capsys):
    (tmp_path / "a.hl7").write_bytes(text(clean()).encode())
    (tmp_path / "notes.txt").write_text("not hl7", encoding="utf-8")
    assert _out(capsys, "validate", str(tmp_path))[0] == 0


def test_output_files_use_lf_for_text_and_cr_for_acks(demo_dir):
    out = demo_dir / "out"
    assert b"\r" not in (out / "report.txt").read_bytes()
    assert b"\r" not in (out / "issues.csv").read_bytes()
    acks = (out / "acks.hl7").read_bytes()
    assert b"\r" in acks and b"\n" not in acks


def test_python_dash_m_entry_point(demo_dir):
    import os
    import subprocess
    import sys
    from pathlib import Path

    src = str(Path(__file__).resolve().parents[1] / "src")
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(
        p for p in (src, os.environ.get("PYTHONPATH", "")) if p)}
    r = subprocess.run([sys.executable, "-m", "hl7_lint", "rules"], capture_output=True, text=True,
                       check=False, env=env)
    assert r.returncode == 0 and r.stdout.startswith("HL001")
