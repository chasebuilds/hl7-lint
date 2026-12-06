import csv
import io
import json

import pytest
from helpers import PID, PV1, clean, msh, run

from hl7_lint.flatten import (
    EVENT_COLS,
    OBS_COLS,
    PATIENT_COLS,
    VISIT_COLS,
    message_tree,
    rows_as_dicts,
    to_csv,
)
from hl7_lint.parser import parse_message


def _rows(an, name):
    return rows_as_dicts(an.tables[name])


@pytest.mark.parametrize("name,cols", [("patients", PATIENT_COLS), ("visits", VISIT_COLS),
                                       ("events", EVENT_COLS), ("observations", OBS_COLS)])
def test_table_headers(demo_an, name, cols):
    assert demo_an.tables[name][0] == cols
    assert all(len(r) == len(cols) for r in demo_an.tables[name][1])


@pytest.mark.parametrize("name", ["patients", "visits", "events", "observations"])
def test_csv_roundtrips_through_csv_module(demo_an, name):
    text = to_csv(demo_an.tables[name])
    back = list(csv.reader(io.StringIO(text)))
    assert back[0] == demo_an.tables[name][0] and back[1:] == demo_an.tables[name][1]
    assert "\r" not in text


def test_patient_row_from_one_message():
    an = run(clean())
    assert _rows(an, "patients") == [{
        "mrn": "TM000001", "family_name": "TESTPATIENT", "given_name": "ALPHA",
        "birth_date": "1980-02-14", "sex": "F", "messages": "1"}]


def test_patients_are_merged_across_messages():
    an = run(clean("ADT^A01", "C1") + clean("ADT^A03", "C2"))
    rows = _rows(an, "patients")
    assert len(rows) == 1 and rows[0]["messages"] == "2"


def test_visit_row():
    an = run(clean())
    v = _rows(an, "visits")[0]
    assert v["visit_number"] == "V0000001" and v["unit"] == "4W" and v["room"] == "101"
    assert v["bed"] == "A" and v["patient_class"] == "I" and v["events"] == "1"
    assert v["last_event"] == "A01" and v["attending"] == "TESTDOC ALPHA"


def test_visit_collects_events_and_last_event():
    an = run(clean("ADT^A01", "C1") + clean("ADT^A03", "C2"))
    v = _rows(an, "visits")[0]
    assert v["events"] == "2" and v["last_event"] == "A03"


def test_visits_skip_oru_messages():
    assert _rows(run(clean("ORU^R01")), "visits") == []


def test_event_row_carries_flags():
    lines = clean()
    lines[2] = PID.replace("19800214", "bad")
    e = _rows(run(lines), "events")[0]
    assert e["flags"] == "HL007" and e["message_type"] == "ADT^A01" and e["unit"] == "4W"
    assert e["event_time"] == "2026-01-05T06:00:00" and e["mrn"] == "TM000001"


def test_event_time_falls_back_to_msh7_without_evn():
    lines = [x for x in clean() if not x.startswith("EVN")]
    assert _rows(run(lines), "events")[0]["event_time"] == "2026-01-05T06:00:00"


def test_observation_row():
    o = _rows(run(clean("ORU^R01")), "observations")[0]
    assert (o["test_code"], o["test_name"], o["value_type"], o["value"], o["numeric"]) == \
        ("NA", "Sodium", "NM", "140", "140")
    assert (o["units"], o["ref_range"], o["abnormal_flag"], o["status"]) == \
        ("mmol/L", "135-145", "N", "F")
    assert o["order_id"] == "ORD1" and o["mrn"] == "TM000001" and o["visit_number"] == "V0000001"
    assert o["observed_time"] == "2026-01-05T06:00:00"


def test_observation_text_and_coded_values():
    lines = clean("ORU^R01") + ["OBX|2|ST|COM^Comment^L||a\\F\\b||||||F",
                                "OBX|3|CE|P^Preg^L||NEG^Negative^L||||||F"]
    obs = _rows(run(lines), "observations")
    assert obs[1]["value"] == "a|b" and obs[1]["numeric"] == ""
    assert obs[2]["value"] == "Negative"


def test_non_numeric_nm_value_has_empty_numeric():
    lines = clean("ORU^R01")
    lines[4] = lines[4].replace("|140|", "|HIGH|")
    assert _rows(run(lines), "observations")[0]["numeric"] == ""


def test_unusable_messages_are_left_out_of_tables():
    lines = clean()
    lines[0] = lines[0].replace("^~\\&", "^~\\")
    an = run(lines)
    assert all(not t[1] for t in an.tables.values())


def test_orphan_messages_are_left_out():
    an = run([PID, PV1])
    assert all(not t[1] for t in an.tables.values())


def test_patient_rows_are_sorted_by_mrn(demo_an):
    mrns = [r[0] for r in demo_an.tables["patients"][1]]
    assert mrns == sorted(mrns) and len(set(mrns)) == len(mrns)


def test_demo_tables_have_no_blank_mrn(demo_an):
    assert all(r[0] for r in demo_an.tables["patients"][1])


def test_demo_observation_flags_agree_with_values(demo_an):
    for r in rows_as_dicts(demo_an.tables["observations"]):
        if r["value_type"] != "NM" or not r["numeric"] or r["abnormal_flag"] not in ("L", "H", "N"):
            continue
        lo, hi = (float(x) for x in r["ref_range"].split("-"))
        v = float(r["numeric"])
        if r["abnormal_flag"] == "N":
            assert lo <= v <= hi
        elif r["abnormal_flag"] == "L":
            assert v < lo
        else:
            assert v > hi


def test_message_tree_shapes():
    m = parse_message("MSH|^~\\&|A|B\rPID|1||X^Y~Z\r")
    t = message_tree(m)
    assert t["type"] == "" and t["segments"][0]["fields"][1] == "^~\\&"
    pid = t["segments"][1]
    assert pid["fields"][2] == [["X", "Y"], ["Z"]]


def test_message_tree_is_json_serializable(demo_an):
    _, m = demo_an.messages[0]
    assert json.loads(json.dumps(message_tree(m)))["control_id"] == m.control_id


def test_empty_demo_input_makes_empty_tables():
    an = run([msh("ADT^A99")])
    assert an.tables["patients"][1] == []
