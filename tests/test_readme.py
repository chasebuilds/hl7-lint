"""README claims are backed by real output: demo numbers, hand-worked examples, links, counts."""

import re
import shlex
import subprocess
import sys
from pathlib import Path

import pytest
from helpers import PID, clean, rules, run

from hl7_lint.flatten import rows_as_dicts
from hl7_lint.parser import Delimiters, escape, unescape
from hl7_lint.reports import to_text
from hl7_lint.rules import RULES

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "README.md").read_text(encoding="utf-8")
FLAT = " ".join(README.split())
PREFIXES = ("https://github.com/chasebuilds/", "https://img.shields.io/",
            "https://chasebuilds.github.io/")


def test_first_line():
    assert README.splitlines()[0] == "# hl7-lint"


def test_badge_line_is_second_block():
    badge = README.split("\n\n")[1]
    assert badge.startswith("[![ci](https://github.com/chasebuilds/hl7-lint/actions/workflows/"
                            "ci.yml/badge.svg)](https://github.com/chasebuilds/hl7-lint/actions)")
    assert "python-3.11%2B-blue" in badge and "license-MIT-green" in badge


def test_top_section_order():
    order = ["**Who it's for:**", "**All data in this repository is synthetic.**", "**Scope.**",
             "![Overview of the hl7-lint report, light theme](docs/overview-light.png)",
             "![Message viewer with the flagged field highlighted, dark theme]"
             "(docs/viewer-dark.png)",
             "[Live example report](https://chasebuilds.github.io/hl7-lint/example-report.html)",
             "## What it answers"]
    at_ = [README.index(s) for s in order]
    assert at_ == sorted(at_)


def test_who_its_for_names_the_audience():
    who = README.split("**Who it's for:**")[1].split("\n\n")[0].lower()
    assert "interface analysts" in who and "integration engineers" in who and "data teams" in who


@pytest.mark.parametrize("heading", [
    "## What it answers", "## Quickstart", "## Input", "## Profile file", "## Rules",
    "## Hand-worked examples", "## Sample output", "## Development", "## Honest limits",
    "## License"])
def test_sections_present(heading):
    assert f"\n{heading}\n" in README


@pytest.mark.parametrize("name", ["bed-census", "ed-flow", "denial-lab"])
def test_related_line_links_sibling_repos(name):
    assert f"[{name}](https://github.com/chasebuilds/{name})" in FLAT
    assert "- Related: " in README


@pytest.mark.parametrize("png", ["docs/overview-light.png", "docs/viewer-dark.png"])
def test_screenshots_exist_and_are_real_images(png):
    data = (ROOT / png).read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) > 50_000


def test_only_the_two_documented_screenshots_exist():
    assert sorted(p.name for p in (ROOT / "docs").glob("*.png")) == \
        ["overview-light.png", "viewer-dark.png"]


def test_every_url_is_allowlisted():
    for url in re.findall(r"https?://[^\s)\]>\"'`]+", README):
        assert url.startswith(PREFIXES), url


def test_what_it_answers_has_four_to_six_questions():
    sec = README.split("## What it answers")[1].split("\n\n- Stdlib")[0]
    questions = [ln for ln in sec.splitlines() if ln.startswith("- ") and "?" in ln]
    assert 4 <= len(questions) <= 6


def test_quickstart_commands_are_real():
    from hl7_lint.cli import build_parser

    block = README.split("## Quickstart")[1].split("```text\n")[1].split("```")[0]
    cmds = [ln for ln in block.splitlines() if ln.startswith("hl7-lint ")]
    assert len(cmds) == 10
    for ln in cmds:
        build_parser().parse_args(shlex.split(ln)[1:])


# What it answers: every number comes from the committed demo.
def test_answer_cleanliness(demo_an):
    t = demo_an.totals
    assert f"{t['messages']} messages in 3 files (one of them MLLP-framed) hold " \
           f"{t['segments']:,} segments" in FLAT
    assert f"{t['clean']} messages are clean and {t['flagged']} carry at least one finding" in FLAT
    assert f"{t['issues']} findings ({t['errors']} error, {t['warnings']} warning)" in FLAT
    assert "3 files, 5 batches, 198 messages" in FLAT and t["batches"] == 5


def test_answer_acks(demo_an):
    t = demo_an.totals
    assert f"{t['AA']} accept (AA), {t['AE']} application error (AE) and {t['AR']} reject (AR)" \
        in FLAT
    reject_rules = {i.rule for a in demo_an.acks if a[2] == "AR"
                    for i in demo_an.by_message[(a[0], a[1])]}
    assert reject_rules == {"HL001", "HL002"}
    assert demo_an.rule_counts["HL001"] == 3 and demo_an.rule_counts["HL002"] == 2


def test_answer_batches(demo_an):
    texts = [i.text for i in demo_an.issues if i.rule == "HL010"]
    assert "two batches say 46 and 42 messages but hold 45 and 43" in FLAT
    assert "BTS-1 says 46 messages, the batch holds 45" in texts
    assert "BTS-1 says 42 messages, the batch holds 43" in texts
    assert "the file trailer says 4 batches for 3" in FLAT
    assert "FTS-1 says 4 batches, the file holds 3" in texts


def test_answer_patients_and_events(demo_an):
    t = demo_an.totals
    ev = demo_an.tables["events"][1]
    assert f"flatten to {t['patients']} patients and {t['visits']} visits across {len(ev)} events" \
        in FLAT
    types = [e[3] for e in ev]
    assert f"({types.count('ADT^A01')} A01, {types.count('ADT^A04')} A04 and " \
           f"{types.count('ADT^A03')} A03 among them)" in FLAT
    assert f"{demo_an.rule_counts['HL015']} A08 updates arrive" in FLAT


def test_answer_observations(demo_an):
    obs = [o for o in rows_as_dicts(demo_an.tables["observations"]) if o["value_type"] == "NM"]
    flagged = [o for o in obs if o["abnormal_flag"] in ("L", "LL", "H", "HH")]
    names: dict[str, int] = {}
    for o in flagged:
        names[o["test_name"]] = names.get(o["test_name"], 0) + 1
    top = max(names, key=lambda k: names[k])
    assert f"{demo_an.totals['observations']} observations, {len(obs)} of them numeric" in FLAT
    assert f"flagged {len(flagged)} numeric results low or high" in FLAT
    assert top == "Creatinine"
    assert f"creatinine is flagged most often ({names[top]} results)" in FLAT


def test_demo_header_numbers(demo_an):
    assert demo_an.totals["messages"] == 198 and demo_an.totals["files"] == 3


# Hand-worked examples.
def test_escape_example():
    d = Delimiters()
    assert unescape("Smith\\F\\Jones \\T\\ Co", d) == "Smith|Jones & Co"
    assert escape("Smith|Jones & Co", d) == "Smith\\F\\Jones \\T\\ Co"
    assert "`Smith\\F\\Jones \\T\\ Co` reads as `Smith|Jones & Co`" in FLAT


def test_date_examples():
    for value, rule in (("2026-02-30", "HL007"), ("20260230", "HL008")):
        lines = clean()
        lines[2] = PID.replace("19800214", value)
        assert rules(lines) == [rule]
    assert "`2026-02-30` is `HL007`" in FLAT and "`20260230` is `HL008`" in FLAT


def test_order_example():
    base = clean()
    assert rules([base[0], base[2], base[1], base[3]]) == ["HL004"]
    assert "PID before EVN is one `HL004` finding on EVN" in FLAT


def test_batch_example():
    lines = ["BHS|^~\\&"] + clean(cid="A") + clean(cid="B") + ["BTS|3"]
    an = run(lines)
    assert [i.rule for i in an.issues] == ["HL010"]
    assert [a[2] for a in an.acks] == ["AA", "AA"]
    assert "`BTS|3` over a batch of 2 messages is `HL010`" in FLAT


def test_numeric_example():
    obx = "OBX|1|NM|NA^Sodium^TESTLAB||HIGH|mmol/L|135-145|N|||F"
    assert rules(clean("ORU^R01")[:4] + [obx]) == ["HL011"]
    assert rules(clean("ORU^R01")[:4] + [obx.replace("|NM|", "|ST|")]) == []
    assert "`HIGH` is not a number" in FLAT


def test_sample_block_matches_the_real_report(demo_an):
    block = README.split("<!-- sample-start -->")[1].split("<!-- sample-end -->")[0]
    body = block.strip().removeprefix("```text").removesuffix("```").strip("\n")
    assert body.splitlines() == to_text(demo_an).splitlines()[:10]


@pytest.mark.parametrize("rule", list(RULES))
def test_rule_table_lists_every_rule(rule):
    r = RULES[rule]
    assert f"| {r.id} | {r.severity} | {r.title} |" in README


def test_profile_block_matches_the_builtin_profile():
    from hl7_lint.profile import POLICY_TOML

    block = README.split("## Profile file")[1].split("```toml\n")[1].split("```")[0]
    assert block == POLICY_TOML


def test_test_count_claim_is_honest():
    m = re.search(r"The suite has (\d[\d,]*) tests", README)
    assert m
    claimed = int(m.group(1).replace(",", ""))
    r = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q"], cwd=ROOT,
                       capture_output=True, text=True, check=False)
    found = re.search(r"(\d+) tests? collected", r.stdout)
    assert found and int(found.group(1)) >= claimed >= 500
