import asyncio
from datetime import date
from pathlib import Path

import pytest

from mcp_germany import providers as p
from mcp_germany.server import inspect


@pytest.mark.parametrize(
    "school,expected", [(False, "New Year's Day"), (True, "Christmas Holidays")]
)
def test_recorded_holiday(school, expected, monkeypatch):
    def fetch(url, params):
        assert params["subdivisionCode"] == "DE-BW" and ("School" in url) == school
        return (
            Path(__file__).parent
            / "fixtures"
            / ("school-holiday.json" if school else "public-holiday.json")
        ).read_bytes()

    monkeypatch.setattr(p, "fetch", fetch)
    assert (
        p.holidays("BW", date(2025, 1, 1), date(2025, 1, 1), school)["data"][0]["name"]
        == expected
    )


def test_real_stdio_round_trip(capsys):
    asyncio.run(inspect())
    out = capsys.readouterr().out
    assert "Connected over MCP" in out and "angebotsart=1" in out


def test_protected_tools_do_not_fetch_without_credentials(monkeypatch):
    for k in ("DB_CLIENT_ID", "DB_API_KEY", "GENESIS_TOKEN", "MOTIS_LOCAL_ORIGIN"):
        monkeypatch.delenv(k, raising=False)
    with pytest.raises(ValueError, match="credentials"):
        p.timetable("8011160", date.today(), 12)
    with pytest.raises(ValueError, match="TOKEN"):
        p.statistics("12411-0001", 2024)
    with pytest.raises(ValueError, match="MOTIS"):
        p.connections(52, 13, 51, 12)


def test_contract_responses_and_limits(monkeypatch):
    monkeypatch.setenv("DB_CLIENT_ID", "fixture")
    monkeypatch.setenv("DB_API_KEY", "fixture")
    monkeypatch.setattr(
        p,
        "fetch",
        lambda *a, **kw: (
            b'<timetable><s><tl c="RE" n="4"/><dp pt="3012011000" pp="2"/></s></timetable>'
        ),
    )
    assert p.timetable("8011160", date(2030, 12, 1), 10)["data"][0]["platform"] == "2"
    monkeypatch.setenv("GENESIS_TOKEN", "fixture")
    monkeypatch.setattr(
        p, "fetch", lambda *a, **kw: b"year;value\n" + b"2025;10\n" * 40
    )
    assert p.statistics("12411-0001", 2025)["truncated"]
    monkeypatch.setattr(
        p,
        "fetch",
        lambda *a, **kw: (
            b"date;time;temp\nid;Unit;C\nDatum;UTC;Temperatur\n13.12.26;11:00;---\n13.12.26;10:00;3\n"
        ),
    )
    assert p.observation("10382")["data"]["temp"] == {"value": "3", "unit": "C"}
    monkeypatch.setattr(
        p,
        "fetch",
        lambda *a, **kw: (
            b'warnWetter.loadWarnings({"time":1,"warnings":{"12345678":[{"headline":"Example"}]}});'
        ),
    )
    assert p.warnings("12345678")["data"][0]["headline"] == "Example"
