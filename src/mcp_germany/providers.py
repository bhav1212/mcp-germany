import csv
import io
import json
import os
import re
import time
from datetime import date, datetime
from threading import Lock
from typing import Literal
from urllib.parse import urlencode, urlsplit

import httpx
from defusedxml import ElementTree

STATES = set("BW BY BE BB HB HH HE MV NI NW RP SL SN ST SH TH".split())
UA = "mcp-germany/0.1 (+https://github.com/bhav1212/mcp-germany)"
LOCK = Lock()
LAST = {}


def fetch(url, *, method="GET", params=None, data=None, json_body=None, headers=None):
    domain = urlsplit(url).hostname
    with LOCK:
        time.sleep(max(0, 1.05 - (time.monotonic() - LAST.get(domain, 0))))
        LAST[domain] = time.monotonic()
    try:
        with httpx.stream(
            method,
            url,
            params=params,
            data=data,
            json=json_body,
            headers={"User-Agent": UA, **(headers or {})},
            timeout=18,
            follow_redirects=False,
        ) as response:
            response.raise_for_status()
            body = bytearray()
            for block in response.iter_bytes():
                body.extend(block)
                if len(body) > 6_000_000:
                    raise ValueError("Provider response exceeds the local size limit.")
            return bytes(body)
    except httpx.HTTPStatusError as exc:
        raise ValueError(
            f"{domain} returned HTTP {exc.response.status_code}; check access and provider quotas."
        ) from exc
    except httpx.RequestError as exc:
        raise ValueError(
            f"{domain} is unavailable. No cached or simulated result was substituted."
        ) from exc


def holidays(state: str, start: date, end: date, school: bool = False):
    code = state.upper().removeprefix("DE-")
    if code not in STATES or not 0 <= (end - start).days <= 366:
        raise ValueError("Use a Bundesland code and a range of at most 367 days.")
    url = "https://openholidaysapi.org/" + (
        "SchoolHolidays" if school else "PublicHolidays"
    )
    rows = json.loads(
        fetch(
            url,
            params={
                "countryIsoCode": "DE",
                "subdivisionCode": "DE-" + code,
                "languageIsoCode": "EN",
                "validFrom": start.isoformat(),
                "validTo": end.isoformat(),
            },
        )
    )
    return {
        "source": url,
        "attribution": "OpenHolidays API / ODbL 1.0",
        "data": [
            {"name": r["name"][0]["text"], "start": r["startDate"], "end": r["endDate"]}
            for r in rows
        ],
    }


def observation(station: str):
    if not re.fullmatch(r"[0-9]{5}", station):
        raise ValueError("Use a five-digit DWD POI station code.")
    url = f"https://opendata.dwd.de/weather/weather_reports/poi/{station}-BEOB.csv"
    rows = list(csv.reader(io.StringIO(fetch(url).decode("latin1")), delimiter=";"))
    if len(rows) < 4:
        raise ValueError("DWD returned no observation rows.")
    # Prefer the newest row containing at least one actual measurement.
    row = next(
        (r for r in rows[3:] if any(v.strip() not in ("", "---") for v in r[2:])), None
    )
    if not row:
        raise ValueError("No measurements in the current station file.")
    metrics = {
        name: {"value": v, "unit": unit}
        for name, unit, v in zip(rows[0][2:], rows[1][2:], row[2:])
        if v.strip() not in ("", "---")
    }
    return {
        "source": url,
        "attribution": "Deutscher Wetterdienst, CC BY 4.0; selected observation fields",
        "station": station,
        "observed_utc": " ".join(row[:2]),
        "data": metrics,
    }


def warnings(region: str):
    if not re.fullmatch(r"\d{8,9}", region):
        raise ValueError("Use a numeric DWD warning region ID.")
    url = "https://www.dwd.de/DWD/warnungen/warnapp/json/warnings.json"
    payload = fetch(url).decode("utf-8-sig").strip()
    wrapped = re.fullmatch(r"warnWetter\.loadWarnings\((.*)\);?", payload, re.S)
    if not wrapped:
        raise ValueError("DWD warning response changed format.")
    obj = json.loads(wrapped[1])
    return {
        "source": url,
        "attribution": "Deutscher Wetterdienst, CC BY 4.0; selected warning fields",
        "feed_time_ms": obj["time"],
        "region": region,
        "data": [
            {k: r.get(k) for k in ("regionName", "headline", "level", "start", "end")}
            for r in obj["warnings"].get(region, [])
        ],
        "notice": "Not an emergency service. Empty means no entries for this ID in this feed.",
    }


def station_board(
    eva: str,
    start: datetime,
    direction: Literal["departures", "arrivals"] = "departures",
):
    if (
        not re.fullmatch(r"\d{7}", eva)
        or start.utcoffset() is None
        or direction not in {"departures", "arrivals"}
    ):
        raise ValueError(
            "Use a seven-digit EVA ID, an offset-aware start time and a board direction."
        )
    if not os.getenv("DB_CLIENT_ID") or not os.getenv("DB_API_KEY"):
        raise ValueError("Configure your own subscribed DB OpenBoards credentials.")
    url = f"https://apis.deutschebahn.com/db-api-marketplace/apis/open-boards/v1/{direction}"
    board = json.loads(
        fetch(
            url,
            method="POST",
            headers={
                "DB-Client-Id": os.environ["DB_CLIENT_ID"],
                "DB-Api-Key": os.environ["DB_API_KEY"],
            },
            json_body={
                "stopPlaceOrStation": {"evaNumbers": [eva]},
                "timeWindow": {"timeStart": start.isoformat()},
                "maxViaStops": 1,
                "maxEntriesPerTransportType": 3,
                "languages": ["deu"],
            },
        )
    )
    if not isinstance(board, (dict, list)):
        raise ValueError("Unexpected OpenBoards response.")
    return {
        "source": url,
        "attribution": "Deutsche Bahn / DB InfraGO, OpenBoards; retain the provider's notices.",
        "direction": direction,
        "data": board,
    }


def timetable(eva: str, day: date, hour: int):
    if not re.fullmatch(r"\d{7}", eva) or not 0 <= hour <= 23:
        raise ValueError("Use a seven-digit EVA ID and a local hour 0..23.")
    if not os.getenv("DB_CLIENT_ID") or not os.getenv("DB_API_KEY"):
        raise ValueError("Configure your own subscribed DB Timetables credentials.")
    url = f"https://apis.deutschebahn.com/db-api-marketplace/apis/timetables/v1/plan/{eva}/{day:%y%m%d}/{hour:02}"
    root = ElementTree.fromstring(
        fetch(
            url,
            headers={
                "DB-Client-Id": os.environ["DB_CLIENT_ID"],
                "DB-Api-Key": os.environ["DB_API_KEY"],
            },
        )
    )
    if root.tag != "timetable":
        raise ValueError("Unexpected timetable response.")
    rows = []
    for stop in root.findall("s")[:100]:
        train = stop.find("tl")
        for kind in ("ar", "dp"):
            part = stop.find(kind)
            if part is not None:
                rows.append(
                    {
                        "kind": kind,
                        "train": (train.get("c", "") + " " + train.get("n", "")).strip()
                        if train is not None
                        else "",
                        "planned_local": part.get("pt"),
                        "platform": part.get("pp"),
                        "path": part.get("ppth", ""),
                    }
                )
    return {
        "source": url,
        "attribution": "Deutsche Bahn, CC BY 4.0; planned movements, not live delays",
        "data": rows,
    }


def statistics(table: str, year: int):
    if not re.fullmatch(r"\d{5}-\d{4}", table) or not 1900 <= year <= 2100:
        raise ValueError("Use a GENESIS table ID and calendar year.")
    if not os.getenv("GENESIS_TOKEN"):
        raise ValueError("Configure your own GENESIS_TOKEN.")
    url = "https://genesis.destatis.de/genesisWS/rest/2020/data/tablefile"
    raw = fetch(
        url,
        method="POST",
        headers={"username": os.environ["GENESIS_TOKEN"], "password": ""},
        data={
            "name": table,
            "startyear": year,
            "endyear": year,
            "format": "ffcsv",
            "language": "en",
            "compress": "false",
        },
    )
    text = raw.decode("utf-8-sig")
    if text.lstrip().startswith(("{", "<")) or ";" not in text:
        raise ValueError(
            "GENESIS did not return a flat CSV; check the table, year and token."
        )
    rows = list(csv.reader(io.StringIO(text), delimiter=";"))
    return {
        "source": url,
        "attribution": "Statistisches Bundesamt (Destatis), GENESIS-Online; selected rows",
        "table": table,
        "year": year,
        "truncated": len(rows) > 26,
        "data": rows[:26],
    }


def jobs_search(what: str, where: str):
    if not what.strip() or max(len(what), len(where)) > 120:
        raise ValueError(
            "Enter a job term and an optional town, each at most 120 characters."
        )
    return {
        "mode": "official search link, not retrieved listings",
        "source": "Bundesagentur für Arbeit",
        "url": "https://www.arbeitsagentur.de/jobsuche/suche?"
        + urlencode({"was": what, "wo": where, "angebotsart": "1"}),
    }


def connections(
    origin_lat: float, origin_lon: float, destination_lat: float, destination_lon: float
):
    origin = os.getenv("MOTIS_LOCAL_ORIGIN", "").rstrip("/")
    if not re.fullmatch(r"http://(?:127\.0\.0\.1|localhost)(?::\d{1,5})?", origin):
        raise ValueError("Configure a self-hosted loopback MOTIS origin first.")
    for lat, lon in [(origin_lat, origin_lon), (destination_lat, destination_lon)]:
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError("Invalid coordinates.")
    url = origin + "/api/v6/plan"
    response = json.loads(
        fetch(
            url,
            params={
                "fromPlace": f"{origin_lat},{origin_lon}",
                "toPlace": f"{destination_lat},{destination_lon}",
                "numItineraries": 2,
            },
        )
    )
    return {
        "source": "Operator-configured local MOTIS feed",
        "attribution": "Retain your feed providers' attributions.",
        "data": [
            {
                "start": i["startTime"],
                "end": i["endTime"],
                "legs": [
                    {
                        "mode": leg["mode"],
                        "from": leg["from"]["name"],
                        "to": leg["to"]["name"],
                    }
                    for leg in i["legs"]
                ],
            }
            for i in response["itineraries"][:2]
        ],
    }
