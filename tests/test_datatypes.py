import pytest

from hl7_lint.datatypes import (
    check_date,
    check_datetime,
    check_time,
    check_value,
    is_numeric,
    iso,
)


@pytest.mark.parametrize("v", [
    "2026", "202601", "20260105", "2026010506", "202601050600", "20260105060000",
    "20260105060000.5", "20260105060000.1234", "20260105060000+0500", "20260105-0800",
    "202601050600-0530", "20240229", "20000229", "20261231235959", "00010101", "2026+0000",
    "20260105060000+1400", "20261130", "20260430", "20260101000000"])
def test_datetime_ok(v):
    assert check_datetime(v) is None


@pytest.mark.parametrize("v", [
    "", "2026-01-05", "2026/01/05", "20260105T0600", "20260105 0600", "202", "2026010",
    "202601050", "2026010506000", "abcd", "20260105060000.", "20260105060000.12345",
    "2026010506.5", "20260105+05", "20260105060000Z", "14FEB1980", " 20260105", "20260105 ",
    "1980-13", "2026O105"])
def test_datetime_bad_format(v):
    assert check_datetime(v) == "format"


@pytest.mark.parametrize("v", [
    "20261301", "20260001", "20260230", "20230229", "19000229", "20260431", "20260132",
    "20260100", "2026010524", "202601052360", "20260105236000", "20260105060060",
    "20260105+1500", "20260105+0560", "00000101", "2026130100"])
def test_datetime_bad_value(v):
    assert check_datetime(v) == "value"


@pytest.mark.parametrize("v,res", [("2026", None), ("202601", None), ("20260105", None),
                                   ("2026010", "format"), ("20260230", "value"),
                                   ("2026-01-05", "format"), ("", "format"),
                                   ("20261301", "value"), ("00000101", "value"),
                                   ("20260105060000", "format")])
def test_check_date(v, res):
    assert check_date(v) == res


@pytest.mark.parametrize("v,res", [("06", None), ("0600", None), ("060000", None),
                                   ("060000.5", None), ("0600+0100", None), ("6", "format"),
                                   ("06:00", "format"), ("2500", "value"), ("0660", "value"),
                                   ("060060", "value"), ("99", "value"), ("", "format")])
def test_check_time(v, res):
    assert check_time(v) == res


@pytest.mark.parametrize("v", ["1", "-1", "+1", "1.5", "0.001", ".5", "5.", "-.5", "007",
                               "123456789012345", "-0"])
def test_numeric_ok(v):
    assert is_numeric(v)


@pytest.mark.parametrize("v", ["", "abc", "1.2.3", "1e5", "--1", "1,5", " 1", "1 ", ".", "+-1",
                               "12..5", "HIGH", "1/2", "0x10"])
def test_numeric_bad(v):
    assert not is_numeric(v)


@pytest.mark.parametrize("t,v,ok", [
    ("NM", "12.5", True), ("NM", "abc", False), ("NM", "1^2", False),
    ("SN", "^12", True), ("SN", "<^12", True), ("SN", ">=^3.5", True), ("SN", "^1^:^2", True),
    ("SN", "~^12", False), ("SN", "12", False), ("SN", "^x", False),
    ("DT", "20260105", True), ("DT", "2026-01-05", False), ("DT", "20260230", False),
    ("TM", "0600", True), ("TM", "99", False),
    ("DTM", "20260105060000", True), ("DTM", "xx", False), ("TS", "2026", True),
    ("ST", "anything ^ goes", True), ("TX", "", True), ("CE", "A^B", True), ("ID", "Q", True)])
def test_check_value(t, v, ok):
    assert check_value(t, v) is ok


@pytest.mark.parametrize("v,out", [
    ("20260105", "2026-01-05"), ("202601", "2026-01"), ("2026", "2026"),
    ("20260105060000", "2026-01-05T06:00:00"), ("202601050630", "2026-01-05T06:30:00"),
    ("2026010506", "2026-01-05T06:00:00"), ("20260105060000-0500", "2026-01-05T06:00:00-0500"),
    ("14FEB1980", "14FEB1980"), ("20261301", "20261301"), ("", "")])
def test_iso(v, out):
    assert iso(v) == out
