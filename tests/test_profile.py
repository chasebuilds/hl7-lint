import pytest

from hl7_lint.profile import POLICY_TOML, ProfileError, load_profile, parse_profile

KINDS = ["ADT^A01", "ADT^A02", "ADT^A03", "ADT^A04", "ADT^A08", "ADT^A11", "ADT^A13", "ORU^R01"]


def test_default_profile_loads():
    p = load_profile()
    assert p.name == "default" and sorted(p.messages) == sorted(KINDS)


@pytest.mark.parametrize("kind", KINDS)
def test_every_structure_starts_with_a_required_msh(kind):
    e = load_profile().messages[kind].entries
    assert e[0].segment == "MSH" and e[0].required


@pytest.mark.parametrize("kind", [k for k in KINDS if k.startswith("ADT")])
def test_adt_structures_require_evn_pid_pv1(kind):
    req = {e.segment for e in load_profile().messages[kind].entries if e.required}
    assert req == {"MSH", "EVN", "PID", "PV1"}


def test_oru_structure_and_group_starts():
    st = load_profile().messages["ORU^R01"]
    assert {e.segment for e in st.entries if e.required} == {"MSH", "PID", "OBR"}
    assert st.group_starts == {"ORC", "OBR", "OBX"}
    assert next(e for e in st.entries if e.segment == "OBR").repeating


def test_default_fields():
    p = load_profile()
    assert ("MSH", 10) in p.required and ("PID", 3) in p.required and ("PV1", 2) in p.required
    assert ("PID", 7) in p.datetime and p.max_length[("PID", 5)] == 48
    assert {"F", "C", "P"} <= p.result_status and "H" in p.abnormal_flags and "NM" in p.types


def test_by_segment_groups_fields():
    p = load_profile()
    assert 10 in p.by_segment(p.required)["MSH"]


def test_policy_text_is_plain_toml_with_no_tabs():
    assert "\t" not in POLICY_TOML and POLICY_TOML.endswith("\n")


def test_load_from_file(tmp_path):
    f = tmp_path / "p.toml"
    f.write_text('name = "mine"\n[message."ADT^A01"]\nstructure = ["MSH!", "PID!*"]\n',
                 encoding="utf-8")
    p = load_profile(f)
    assert p.name == "mine" and p.messages["ADT^A01"].entries[1].repeating


def test_name_defaults_to_custom():
    assert parse_profile("").name == "custom"


def test_missing_file(tmp_path):
    with pytest.raises(ProfileError, match="cannot read"):
        load_profile(tmp_path / "nope.toml")


@pytest.mark.parametrize("text,fragment", [
    ("name = [", "not valid TOML"),
    ('[message."X^Y"]\nfoo = 1\n', "needs a structure"),
    ('[message."X^Y"]\nstructure = ["PID!"]\n', "must start with MSH"),
    ('[message."X^Y"]\nstructure = []\n', "must start with MSH"),
    ('[message."X^Y"]\nstructure = ["MSH!", "pid"]\n', "bad structure token"),
    ('[message."X^Y"]\nstructure = ["MSH!", "PID!!"]\n', "bad structure token"),
    ('[message."X^Y"]\nstructure = ["MSH!", "PI"]\n', "bad structure token"),
    ('[message."X^Y"]\nstructure = ["MSH!", "PID*!"]\n', "bad structure token"),
    ('[message."X^Y"]\nstructure = "MSH!"\n', "list of strings"),
    ('[message."X^Y"]\nstructure = ["MSH!"]\ngroup_starts = "OBR"\n', "list of strings"),
    ('[fields]\nrequired = ["PID3"]\n', "field reference"),
    ('[fields]\nrequired = ["PID-0"]\n', "field reference"),
    ('[fields]\ndatetime = ["pid-3"]\n', "field reference"),
    ('[fields]\nrequired = "PID-3"\n', "list of strings"),
    ('[max_length]\n"PID-3" = 0\n', "positive integer"),
    ('[max_length]\n"PID-3" = "x"\n', "positive integer"),
    ('[max_length]\n"PID-3" = true\n', "positive integer"),
    ('[max_length]\n"PID" = 4\n', "field reference"),
    ('[values]\ntypes = [1]\n', "list of strings")])
def test_profile_errors(text, fragment):
    with pytest.raises(ProfileError, match=fragment):
        parse_profile(text)


@pytest.mark.parametrize("token,req,rep", [("PID", False, False), ("PID!", True, False),
                                           ("PID*", False, True), ("PID!*", True, True)])
def test_structure_tokens(token, req, rep):
    p = parse_profile(f'[message."X^Y"]\nstructure = ["MSH!", "{token}"]\n')
    e = p.messages["X^Y"].entries[1]
    assert (e.segment, e.required, e.repeating) == ("PID", req, rep)


def test_profile_error_is_a_value_error():
    assert issubclass(ProfileError, ValueError)
