from __future__ import annotations

import argparse
import csv
import gzip
import json
import math
import os
import re
import shutil
import subprocess
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
HISTORY_FILE = DATA_DIR / "history.csv"
STATUS_FILE = DATA_DIR / "status.json"
ISSUE_FILE = DATA_DIR / "daily_issue.md"
FLIGHTS_FILE = DATA_DIR / "flights_latest.json"
FLIGHTS_DIR = DATA_DIR / "flights"
FLIGHT_DATES_FILE = DATA_DIR / "flight_dates.json"
FLIGHT_HISTORY_FILE = DATA_DIR / "flight_history.json"
WEATHER_FILE = DATA_DIR / "weather_latest.json"
WEATHER_DIR = DATA_DIR / "weather"
WEATHER_DATES_FILE = DATA_DIR / "weather_dates.json"

FAA_URL = "https://nasstatus.faa.gov/api/airport-events"
OPENSKY_URL = (
    "https://opensky-network.org/api/states/all"
    "?lamin=18&lomin=-171&lamax=55&lomax=-60"
)
AWC_BASE_URL = "https://aviationweather.gov/api/site"

AIRPORTS = [
    {"id": "ATL", "item": "Hartsfield-Jackson Atlanta", "region": "Southeast", "lat": 33.6407, "lon": -84.4277},
    {"id": "DFW", "item": "Dallas Fort Worth", "region": "South Central", "lat": 32.8998, "lon": -97.0403},
    {"id": "DEN", "item": "Denver International", "region": "Mountain", "lat": 39.8561, "lon": -104.6737},
    {"id": "ORD", "item": "Chicago O'Hare", "region": "Midwest", "lat": 41.9742, "lon": -87.9073},
    {"id": "LAX", "item": "Los Angeles International", "region": "West", "lat": 33.9416, "lon": -118.4085},
    {"id": "CLT", "item": "Charlotte Douglas", "region": "Southeast", "lat": 35.2140, "lon": -80.9431},
    {"id": "MCO", "item": "Orlando International", "region": "Southeast", "lat": 28.4312, "lon": -81.3081},
    {"id": "LAS", "item": "Harry Reid International", "region": "West", "lat": 36.0840, "lon": -115.1537},
    {"id": "PHX", "item": "Phoenix Sky Harbor", "region": "Southwest", "lat": 33.4352, "lon": -112.0101},
    {"id": "MIA", "item": "Miami International", "region": "Southeast", "lat": 25.7959, "lon": -80.2870},
    {"id": "SEA", "item": "Seattle-Tacoma", "region": "Northwest", "lat": 47.4502, "lon": -122.3088},
    {"id": "IAH", "item": "George Bush Houston", "region": "South Central", "lat": 29.9902, "lon": -95.3368},
    {"id": "JFK", "item": "John F. Kennedy", "region": "Northeast", "lat": 40.6413, "lon": -73.7781},
    {"id": "EWR", "item": "Newark Liberty", "region": "Northeast", "lat": 40.6895, "lon": -74.1745},
    {"id": "SFO", "item": "San Francisco International", "region": "West", "lat": 37.6213, "lon": -122.3790},
    {"id": "BOS", "item": "Boston Logan", "region": "Northeast", "lat": 42.3656, "lon": -71.0096},
    {"id": "MSP", "item": "Minneapolis-Saint Paul", "region": "Midwest", "lat": 44.8848, "lon": -93.2223},
    {"id": "DTW", "item": "Detroit Metro", "region": "Midwest", "lat": 42.2162, "lon": -83.3554},
    {"id": "FLL", "item": "Fort Lauderdale", "region": "Southeast", "lat": 26.0742, "lon": -80.1506},
    {"id": "PHL", "item": "Philadelphia International", "region": "Northeast", "lat": 39.8744, "lon": -75.2424},
    {"id": "HNL", "item": "Daniel K. Inouye Honolulu", "region": "Pacific", "lat": 21.3325, "lon": -157.9196},
    {"id": "AUS", "item": "Austin-Bergstrom", "region": "South Central", "lat": 30.1975, "lon": -97.6664},
    {"id": "BWI", "item": "Baltimore/Washington", "region": "Northeast", "lat": 39.1754, "lon": -76.6682},
    {"id": "DAL", "item": "Dallas Love Field", "region": "South Central", "lat": 32.8471, "lon": -96.8518},
    {"id": "IAD", "item": "Washington Dulles", "region": "Northeast", "lat": 38.9531, "lon": -77.4565},
    {"id": "MDW", "item": "Chicago Midway", "region": "Midwest", "lat": 41.7868, "lon": -87.7522},
    {"id": "PDX", "item": "Portland International", "region": "Northwest", "lat": 45.5898, "lon": -122.5951},
    {"id": "RDU", "item": "Raleigh-Durham", "region": "Southeast", "lat": 35.8801, "lon": -78.7880},
    {"id": "SAN", "item": "San Diego International", "region": "West", "lat": 32.7338, "lon": -117.1933},
    {"id": "SLC", "item": "Salt Lake City", "region": "Mountain", "lat": 40.7899, "lon": -111.9791},
    {"id": "TPA", "item": "Tampa International", "region": "Southeast", "lat": 27.9755, "lon": -82.5332},
    {"id": "STL", "item": "St. Louis Lambert", "region": "Midwest", "lat": 38.7487, "lon": -90.3700},
    {"id": "BNA", "item": "Nashville International", "region": "Southeast", "lat": 36.1263, "lon": -86.6774},
    {"id": "MSY", "item": "Louis Armstrong New Orleans", "region": "South Central", "lat": 29.9934, "lon": -90.2580},
    {"id": "OAK", "item": "Oakland International", "region": "West", "lat": 37.7213, "lon": -122.2208},
    {"id": "RSW", "item": "Southwest Florida", "region": "Southeast", "lat": 26.5362, "lon": -81.7552},
]
AIRPORT_BY_ID = {airport["id"]: airport for airport in AIRPORTS}
WEATHER_STATION_OVERRIDES = {"HNL": "PHNL"}

FIELDNAMES = [
    "date",
    "item_id",
    "item",
    "source",
    "region",
    "arrival_delay_minutes",
    "departure_delay_minutes",
    "ground_stop",
    "ground_delay",
    "closure",
    "delay_events",
    "aircraft_observed",
    "on_ground_aircraft",
    "airborne_aircraft",
    "arrival_rate",
]
NUMERIC_FIELDS = [field for field in FIELDNAMES if field not in {"date", "item_id", "item", "source", "region"}]


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def utc_date(value: datetime | None = None) -> str:
    return (value or utc_now()).date().isoformat()


def _as_number(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        match = re.search(r"-?\d+(?:\.\d+)?", value.replace(",", ""))
        if match:
            return float(match.group(0))
    return None


def _find_number(value: Any, preferred_keys: set[str]) -> float | None:
    if isinstance(value, dict):
        for key, child in value.items():
            if key in preferred_keys:
                number = _as_number(child)
                if number is not None:
                    return number
        for child in value.values():
            number = _find_number(child, preferred_keys)
            if number is not None:
                return number
    elif isinstance(value, list):
        for child in value:
            number = _find_number(child, preferred_keys)
            if number is not None:
                return number
    return None


def _number_or_zero(value: float | None) -> int | float:
    if value is None:
        return 0
    return int(value) if value.is_integer() else round(value, 2)


def _base_row(date: str, airport: dict[str, Any], source: str) -> dict[str, Any]:
    return {
        "date": date,
        "item_id": airport["id"],
        "item": airport["item"],
        "source": source,
        "region": airport["region"],
        **{field: "" for field in NUMERIC_FIELDS},
    }


def normalize_faa(payload: Any, date: str) -> list[dict[str, Any]]:
    records = payload if isinstance(payload, list) else payload.get("airports", []) if isinstance(payload, dict) else []
    by_id = {str(record.get("airportId", "")).upper(): record for record in records if isinstance(record, dict)}
    rows: list[dict[str, Any]] = []
    for airport in AIRPORTS:
        record = by_id.get(airport["id"], {})
        row = _base_row(date, airport, "faa")
        arrival = record.get("arrivalDelay")
        departure = record.get("departureDelay")
        ground_stop = record.get("groundStop")
        ground_delay = record.get("groundDelay")
        closure = record.get("airportClosure")
        row["arrival_delay_minutes"] = _number_or_zero(_find_number(arrival, {"averageDelay", "avgDelay", "delayMinutes", "delay"}))
        row["departure_delay_minutes"] = _number_or_zero(_find_number(departure, {"averageDelay", "avgDelay", "delayMinutes", "delay"}))
        row["ground_stop"] = int(ground_stop is not None)
        row["ground_delay"] = int(ground_delay is not None)
        row["closure"] = int(closure is not None)
        row["delay_events"] = sum(value is not None for value in (arrival, departure, ground_stop, ground_delay, closure, record.get("deicing")))
        row["arrival_rate"] = _number_or_zero(_find_number(record.get("airportConfig"), {"arrivalRate"}))
        rows.append(row)
    return rows


def _nearby(state: list[Any], airport: dict[str, Any]) -> bool:
    if len(state) < 9 or state[5] is None or state[6] is None:
        return False
    try:
        longitude = float(state[5])
        latitude = float(state[6])
    except (TypeError, ValueError):
        return False
    return abs(latitude - airport["lat"]) <= 0.55 and abs(longitude - airport["lon"]) <= 0.75


def normalize_opensky(payload: Any, date: str) -> list[dict[str, Any]]:
    states = payload.get("states", []) if isinstance(payload, dict) else []
    rows: list[dict[str, Any]] = []
    for airport in AIRPORTS:
        nearby_states = [state for state in states if isinstance(state, list) and _nearby(state, airport)]
        on_ground = sum(1 for state in nearby_states if len(state) > 8 and state[8] is True)
        row = _base_row(date, airport, "opensky")
        row["aircraft_observed"] = len(nearby_states)
        row["on_ground_aircraft"] = on_ground
        row["airborne_aircraft"] = len(nearby_states) - on_ground
        rows.append(row)
    return rows


def normalize_flight_details(payload: Any, date: str) -> dict[str, Any]:
    """Keep the usable flight-level fields from the latest OpenSky snapshot."""
    states = payload.get("states", []) if isinstance(payload, dict) else []
    snapshot_time = payload.get("time") if isinstance(payload, dict) else None
    by_airport: dict[str, list[dict[str, Any]]] = {airport["id"]: [] for airport in AIRPORTS}
    for state in states:
        if not isinstance(state, list) or len(state) < 9:
            continue
        nearby_airports = [airport for airport in AIRPORTS if _nearby(state, airport)]
        if not nearby_airports:
            continue
        detail = {
            "icao24": str(state[0]).strip().lower() if state[0] else None,
            "callsign": str(state[1]).strip() if state[1] else None,
            "origin_country": str(state[2]).strip() if state[2] else None,
            "time_position": state[3] if len(state) > 3 else None,
            "last_contact": state[4] if len(state) > 4 else None,
            "longitude": state[5] if len(state) > 5 else None,
            "latitude": state[6] if len(state) > 6 else None,
            "baro_altitude": state[7] if len(state) > 7 else None,
            "on_ground": state[8] is True,
            "velocity": state[9] if len(state) > 9 else None,
            "true_track": state[10] if len(state) > 10 else None,
            "vertical_rate": state[11] if len(state) > 11 else None,
            "sensors": state[12] if len(state) > 12 else None,
            "geo_altitude": state[13] if len(state) > 13 else None,
            "squawk": state[14] if len(state) > 14 else None,
            "spi": state[15] is True if len(state) > 15 else False,
            "position_source": state[16] if len(state) > 16 else None,
            "category": state[17] if len(state) > 17 else None,
        }
        for airport in nearby_airports:
            by_airport[airport["id"]].append({"airport_id": airport["id"], **detail})
    airports = {}
    for airport in AIRPORTS:
        flights = by_airport[airport["id"]]
        airports[airport["id"]] = {
            "airport_id": airport["id"],
            "airport": airport["item"],
            "observed": len(flights),
            "flights": flights,
        }
    return {
        "date": date,
        "source": "opensky",
        "snapshot_time": snapshot_time,
        "retrieved_at": utc_now().isoformat().replace("+00:00", "Z"),
        "airports": airports,
    }


def _flight_key(flight: dict[str, Any]) -> str | None:
    icao24 = str(flight.get("icao24") or "").strip().lower()
    callsign = str(flight.get("callsign") or "").strip().upper()
    if icao24:
        return f"icao24:{icao24}"
    if callsign:
        return f"callsign:{callsign}"
    return None


def write_flight_details(payload: Any, date: str, output: Path = FLIGHTS_FILE) -> dict[str, Any]:
    details = normalize_flight_details(payload, date)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(details, indent=2) + "\n", encoding="utf-8")
    if output == FLIGHTS_FILE:
        FLIGHTS_DIR.mkdir(parents=True, exist_ok=True)
        (FLIGHTS_DIR / f"{date}.json").write_text(json.dumps(details, indent=2) + "\n", encoding="utf-8")
    return details


def build_flight_history() -> dict[str, Any]:
    """Rebuild dated flight snapshots and a compact observed-aircraft timeline."""
    FLIGHTS_DIR.mkdir(parents=True, exist_ok=True)
    snapshots: list[dict[str, Any]] = []
    for date in _raw_dates():
        source = RAW_DIR / date / "opensky.json.gz"
        if not source.exists():
            continue
        try:
            details = normalize_flight_details(_read_raw(source), date)
        except (OSError, ValueError, json.JSONDecodeError):
            continue
        (FLIGHTS_DIR / f"{date}.json").write_text(json.dumps(details, indent=2) + "\n", encoding="utf-8")
        snapshots.append(details)

    snapshots.sort(key=lambda snapshot: snapshot.get("date", ""))
    if snapshots:
        FLIGHTS_FILE.write_text(json.dumps(snapshots[-1], indent=2) + "\n", encoding="utf-8")
    dates = [snapshot["date"] for snapshot in snapshots]
    FLIGHT_DATES_FILE.write_text(json.dumps({"dates": dates, "latest_date": dates[-1] if dates else None}, indent=2) + "\n", encoding="utf-8")

    aircraft: dict[str, dict[str, Any]] = {}
    for snapshot in snapshots:
        date = snapshot.get("date")
        for airport_id, airport in (snapshot.get("airports") or {}).items():
            for flight in airport.get("flights", []):
                key = _flight_key(flight)
                if not key:
                    continue
                record = aircraft.setdefault(key, {
                    "icao24": flight.get("icao24"),
                    "callsign": flight.get("callsign"),
                    "origin_country": flight.get("origin_country"),
                    "observations": [],
                })
                observations = record["observations"]
                existing = next((item for item in observations if item["date"] == date), None)
                if existing:
                    if airport_id not in existing["airports"]:
                        existing["airports"].append(airport_id)
                else:
                    observations.append({
                        "date": date,
                        "airports": [airport_id],
                        "on_ground": flight.get("on_ground"),
                        "latitude": flight.get("latitude"),
                        "longitude": flight.get("longitude"),
                        "last_contact": flight.get("last_contact"),
                    })
    for record in aircraft.values():
        record["observations"].sort(key=lambda item: item["date"] or "")
    history = {"source": "OpenSky state vectors", "dates": dates, "aircraft": aircraft}
    FLIGHT_HISTORY_FILE.write_text(json.dumps(history, indent=2) + "\n", encoding="utf-8")
    return history


def _weather_station(airport: dict[str, Any]) -> str:
    return WEATHER_STATION_OVERRIDES.get(airport["id"], f"K{airport['id']}")


def _weather_records(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [record for record in payload if isinstance(record, dict)]
    if isinstance(payload, dict):
        records = payload.get("data") or payload.get("features") or []
        return [record for record in records if isinstance(record, dict)]
    return []


def _latest_weather_record(records: list[dict[str, Any]], station: str, time_key: str) -> dict[str, Any] | None:
    matching = [record for record in records if str(record.get("icaoId") or "").upper() == station]
    return max(matching, key=lambda record: record.get(time_key) or record.get("obsTime") or "") if matching else None


def _weather_summary(metar: dict[str, Any] | None, taf: dict[str, Any] | None, date: str, station: str) -> dict[str, Any]:
    clouds = metar.get("clouds") if metar else []
    ceiling = next((cloud.get("base") for cloud in clouds if cloud.get("cover") in {"BKN", "OVC", "VV"}), None) if isinstance(clouds, list) else None
    forecast = taf.get("fcsts", []) if taf else []
    first_forecast = forecast[0] if forecast and isinstance(forecast[0], dict) else {}
    return {
        "date": date,
        "station": station,
        "name": (metar or taf or {}).get("name"),
        "observed_at": (metar or {}).get("obsTime"),
        "report_time": (metar or {}).get("reportTime"),
        "flight_category": (metar or {}).get("fltCat"),
        "temperature_c": (metar or {}).get("temp"),
        "dewpoint_c": (metar or {}).get("dewp"),
        "wind_direction": (metar or {}).get("wdir"),
        "wind_speed_kt": (metar or {}).get("wspd"),
        "wind_gust_kt": (metar or {}).get("wgst"),
        "visibility_sm": (metar or {}).get("visib"),
        "ceiling_ft": ceiling,
        "altimeter_hpa": (metar or {}).get("altim"),
        "raw_metar": (metar or {}).get("rawOb"),
        "taf_issued_at": (taf or {}).get("issueTime"),
        "taf_valid_from": (taf or {}).get("validTimeFrom"),
        "taf_valid_to": (taf or {}).get("validTimeTo"),
        "taf_raw": (taf or {}).get("rawTAF"),
        "taf_first": {
            "wind_direction": first_forecast.get("wdir"),
            "wind_speed_kt": first_forecast.get("wspd"),
            "visibility_sm": first_forecast.get("visib"),
            "clouds": first_forecast.get("clouds", []),
        } if first_forecast else None,
    }


def normalize_weather(metar_payload: Any, taf_payload: Any, date: str) -> dict[str, Any]:
    """Normalize current METAR observations and TAF forecasts for tracked airports."""
    metars = _weather_records(metar_payload)
    tafs = _weather_records(taf_payload)
    airports = {}
    for airport in AIRPORTS:
        station = _weather_station(airport)
        airports[airport["id"]] = _weather_summary(
            _latest_weather_record(metars, station, "obsTime"),
            _latest_weather_record(tafs, station, "issueTime"),
            date,
            station,
        )
    return {
        "date": date,
        "source": "Aviation Weather Center METAR + TAF",
        "retrieved_at": utc_now().isoformat().replace("+00:00", "Z"),
        "airports": airports,
    }


def write_weather_details(metar_payload: Any, taf_payload: Any, date: str, output: Path = WEATHER_FILE) -> dict[str, Any]:
    details = normalize_weather(metar_payload, taf_payload, date)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(details, indent=2) + "\n", encoding="utf-8")
    if output == WEATHER_FILE:
        WEATHER_DIR.mkdir(parents=True, exist_ok=True)
        (WEATHER_DIR / f"{date}.json").write_text(json.dumps(details, indent=2) + "\n", encoding="utf-8")
    return details


def build_weather_history() -> dict[str, Any]:
    """Rebuild dated weather summaries from compressed METAR and TAF raw files."""
    WEATHER_DIR.mkdir(parents=True, exist_ok=True)
    snapshots = []
    for date in _raw_dates():
        metar_path = RAW_DIR / date / "metar.json.gz"
        taf_path = RAW_DIR / date / "taf.json.gz"
        if not metar_path.exists() and not taf_path.exists():
            continue
        try:
            metar = _read_raw(metar_path) if metar_path.exists() else []
            taf = _read_raw(taf_path) if taf_path.exists() else []
            details = normalize_weather(metar, taf, date)
        except (OSError, ValueError, json.JSONDecodeError):
            continue
        (WEATHER_DIR / f"{date}.json").write_text(json.dumps(details, indent=2) + "\n", encoding="utf-8")
        snapshots.append(details)
    snapshots.sort(key=lambda snapshot: snapshot.get("date", ""))
    dates = [snapshot["date"] for snapshot in snapshots]
    if snapshots:
        WEATHER_FILE.write_text(json.dumps(snapshots[-1], indent=2) + "\n", encoding="utf-8")
    WEATHER_DATES_FILE.write_text(json.dumps({"dates": dates, "latest_date": dates[-1] if dates else None}, indent=2) + "\n", encoding="utf-8")
    return snapshots[-1] if snapshots else {"dates": dates, "airports": {}}


def fetch_json(url: str) -> tuple[bytes, Any]:
    request = urllib.request.Request(
        url,
        headers={
            "Accept": "application/json",
            "User-Agent": "US-Airport-Pulse/1.0 (course data tracker)",
        },
    )
    with urllib.request.urlopen(request, timeout=45) as response:
        body = response.read()
    return body, json.loads(body.decode("utf-8-sig"))


def write_raw(date: str, source: str, body: bytes) -> Path:
    path = RAW_DIR / date / f"{source}.json.gz"
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wb") as stream:
        stream.write(body)
    return path


def fetch_source(source: str, date: str) -> dict[str, Any]:
    weather_ids = ",".join(_weather_station(airport) for airport in AIRPORTS)
    urls = {
        "faa": FAA_URL,
        "opensky": OPENSKY_URL,
        "metar": f"{AWC_BASE_URL}/metar?ids={weather_ids}&format=json&hours=2",
        "taf": f"{AWC_BASE_URL}/taf?ids={weather_ids}&format=json",
    }
    url = urls[source]
    try:
        body, payload = fetch_json(url)
        write_raw(date, source, body)
        if source == "opensky":
            write_flight_details(payload, date)
        if source == "metar":
            count = len(_weather_records(payload))
        elif source == "taf":
            count = len(_weather_records(payload))
        else:
            rows = normalize_faa(payload, date) if source == "faa" else normalize_opensky(payload, date)
            count = len(rows)
        return {"name": source, "format": "json", "ok": True, "count": count, "error": None}
    except Exception as exc:  # A source failure must not stop the daily run.
        return {"name": source, "format": "json", "ok": False, "count": 0, "error": f"{type(exc).__name__}: {exc}"[:240]}


def _raw_dates() -> list[str]:
    return sorted(path.name for path in RAW_DIR.iterdir() if path.is_dir() and re.fullmatch(r"\d{4}-\d{2}-\d{2}", path.name)) if RAW_DIR.exists() else []


def _read_raw(path: Path) -> Any:
    with gzip.open(path, "rb") as stream:
        return json.loads(stream.read().decode("utf-8-sig"))


def build_history(output: Path = HISTORY_FILE) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    if RAW_DIR.exists():
        for date in _raw_dates():
            for path in sorted((RAW_DIR / date).glob("*.json.gz")):
                source = path.name.removesuffix(".json.gz")
                try:
                    payload = _read_raw(path)
                    if source == "faa":
                        rows.extend(normalize_faa(payload, date))
                    elif source == "opensky":
                        rows.extend(normalize_opensky(payload, date))
                except (OSError, ValueError, json.JSONDecodeError):
                    continue
    rows.sort(key=lambda row: (row["date"], row["item_id"], row["source"]))
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDNAMES)
        writer.writeheader()
        writer.writerows({field: row.get(field, "") for field in FIELDNAMES} for row in rows)
    return rows


def read_history(path: Path = HISTORY_FILE) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def _float(row: dict[str, Any], field: str) -> float:
    number = _as_number(row.get(field))
    return number if number is not None else 0.0


def pressure_score(row: dict[str, Any]) -> float:
    return (
        _float(row, "arrival_delay_minutes")
        + _float(row, "departure_delay_minutes")
        + 30 * _float(row, "ground_stop")
        + 15 * _float(row, "ground_delay")
        + 60 * _float(row, "closure")
        + 5 * _float(row, "delay_events")
    )


def _combine(rows: list[dict[str, Any]], date: str) -> dict[str, dict[str, Any]]:
    combined: dict[str, dict[str, Any]] = {}
    for row in rows:
        if row.get("date") != date:
            continue
        item_id = row["item_id"]
        current = combined.setdefault(item_id, {"date": date, "item_id": item_id, "item": row["item"], "region": row.get("region", ""), "sources": []})
        if row.get("source") not in current["sources"]:
            current["sources"].append(row.get("source"))
        for field in NUMERIC_FIELDS:
            value = _as_number(row.get(field))
            if value is not None and (field not in current or current[field] is None or current[field] == ""):
                current[field] = value
    for item in combined.values():
        for field in NUMERIC_FIELDS:
            item.setdefault(field, 0.0)
    return combined


def biggest_moves(rows: list[dict[str, Any]], date: str, limit: int = 5) -> list[dict[str, Any]]:
    dates = sorted({row.get("date") for row in rows if row.get("date")})
    if date not in dates:
        return []
    index = dates.index(date)
    previous_date = dates[index - 1] if index else None
    current = _combine(rows, date)
    previous = _combine(rows, previous_date) if previous_date else {}
    moves = []
    for item_id, snapshot in current.items():
        old = previous.get(item_id, {})
        pressure_delta = pressure_score(snapshot) - pressure_score(old)
        activity_delta = _float(snapshot, "aircraft_observed") - _float(old, "aircraft_observed")
        move = abs(pressure_delta) if pressure_delta else abs(activity_delta)
        moves.append({**snapshot, "pressure_delta": pressure_delta, "activity_delta": activity_delta, "move": move})
    return sorted(moves, key=lambda row: (-row["move"], row["item_id"]))[:limit]


def write_status(rows: list[dict[str, Any]], source_results: list[dict[str, Any]], run_time: datetime | None = None, sample_data: bool = False) -> dict[str, Any]:
    dates = sorted({row.get("date") for row in rows if row.get("date")})
    raw_dates = _raw_dates()
    latest_date = dates[-1] if dates else None
    previous_date = dates[-2] if len(dates) > 1 else None
    current_items = set(_combine(rows, latest_date)) if latest_date else set()
    previous_items = set(_combine(rows, previous_date)) if previous_date else set()
    status = {
        "run_time": (run_time or utc_now()).isoformat().replace("+00:00", "Z"),
        "first_run_date": raw_dates[0] if raw_dates else None,
        "days_with_success": len(raw_dates),
        "items": len(current_items),
        "new_today": len(current_items - previous_items),
        "gone_today": len(previous_items - current_items),
        "sources": source_results,
        "sample_data": sample_data,
    }
    STATUS_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATUS_FILE.write_text(json.dumps(status, indent=2) + "\n", encoding="utf-8")
    return status


def clear_seed_history_if_needed() -> None:
    """Remove starter dates automatically when the first live run begins."""
    if not STATUS_FILE.exists():
        return
    try:
        previous_status = json.loads(STATUS_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return
    if not previous_status.get("sample_data") or not RAW_DIR.exists():
        return
    for date_dir in RAW_DIR.iterdir():
        if date_dir.is_dir() and re.fullmatch(r"\d{4}-\d{2}-\d{2}", date_dir.name):
            shutil.rmtree(date_dir)


def issue_body(rows: list[dict[str, Any]], status: dict[str, Any], date: str) -> str:
    moves = biggest_moves(rows, date)
    dates = sorted({row.get("date") for row in rows if row.get("date")})
    previous_date = dates[dates.index(date) - 1] if date in dates and dates.index(date) else None
    current = _combine(rows, date)
    previous = _combine(rows, previous_date) if previous_date else {}
    lines = [f"# Airport Pulse for {date}", "", f"Tracked airports: **{status['items']}**", f"Successful days: **{status['days_with_success']}**", "", "## Biggest moves", ""]
    if not moves:
        lines.append("No comparison is available yet.")
    else:
        for move in moves:
            direction = "up" if move["pressure_delta"] > 0 else "down" if move["pressure_delta"] < 0 else "activity changed"
            old = previous.get(move["item_id"], {})
            lines.append(
                f"- **{move['item_id']} - {move['item']}**: {direction}; "
                f"pressure score {pressure_score(old):.0f} -> {pressure_score(move):.0f}; "
                f"aircraft observed {_float(old, 'aircraft_observed'):.0f} -> {_float(move, 'aircraft_observed'):.0f}."
            )
    appeared = sorted(set(current) - set(previous))
    disappeared = sorted(set(previous) - set(current))
    lines += ["", "## Items changed", ""]
    lines.append(f"Appeared: {', '.join(appeared) if appeared else 'none'}.")
    lines.append(f"Disappeared: {', '.join(disappeared) if disappeared else 'none'}.")
    lines += ["", "Sources: FAA NAS Status and OpenSky state vectors. Aircraft activity is an observed snapshot, not an airline schedule."]
    return "\n".join(lines) + "\n"


def update_github_issue(rows: list[dict[str, Any]], status: dict[str, Any], date: str) -> None:
    body = issue_body(rows, status, date)
    ISSUE_FILE.write_text(body, encoding="utf-8")
    if os.environ.get("GITHUB_ACTIONS") != "true" or not os.environ.get("GH_TOKEN"):
        return
    try:
        subprocess.run(["gh", "label", "create", "data-tracker-daily", "--color", "16A34A", "--force"], check=False, capture_output=True, text=True)
        open_issues = subprocess.run(["gh", "issue", "list", "--state", "open", "--label", "data-tracker-daily", "--json", "number"], check=False, capture_output=True, text=True)
        if open_issues.returncode == 0:
            for item in json.loads(open_issues.stdout or "[]"):
                subprocess.run(["gh", "issue", "close", str(item["number"])], check=False, capture_output=True)
        subprocess.run(["gh", "issue", "create", "--title", date, "--body-file", str(ISSUE_FILE), "--label", "data-tracker-daily"], check=False, capture_output=True)
    except (OSError, json.JSONDecodeError):
        pass


def run_live(date: str | None = None) -> dict[str, Any]:
    run_time = utc_now()
    run_date = date or utc_date(run_time)
    clear_seed_history_if_needed()
    results = [fetch_source(source, run_date) for source in ("faa", "opensky", "metar", "taf")]
    rows = build_history()
    build_flight_history()
    build_weather_history()
    status = write_status(rows, results, run_time=run_time, sample_data=False)
    update_github_issue(rows, status, run_date)
    return status


def _demo_faa(date_index: int) -> list[dict[str, Any]]:
    records = []
    for index, airport in enumerate(AIRPORTS):
        pressure = (index * 7 + date_index * 11) % 68
        delayed = pressure > 45
        records.append({
            "airportId": airport["id"],
            "arrivalDelay": {"averageDelay": pressure // 2 + 8} if delayed else None,
            "departureDelay": {"averageDelay": pressure // 3 + 5} if delayed else None,
            "groundStop": {"averageDelay": 30} if pressure > 62 else None,
            "groundDelay": {"averageDelay": 18} if pressure > 56 else None,
            "airportClosure": None,
            "deicing": None,
            "airportConfig": {"arrivalRate": max(18, 72 - index)},
        })
    return records


def _demo_opensky(date_index: int) -> dict[str, Any]:
    states = []
    for index, airport in enumerate(AIRPORTS):
        count = 12 + ((index * 5 + date_index * 3) % 28)
        for sequence in range(count):
            states.append([
                f"demo{index:02d}{sequence:02d}",
                f"PULSE{index:02d}",
                "United States",
                None,
                0,
                airport["lon"] + ((sequence % 5) - 2) * 0.07,
                airport["lat"] + ((sequence % 4) - 1.5) * 0.06,
                10000,
                sequence % 4 == 0,
            ])
    return {"time": 0, "states": states}


def seed_demo(days: int = 7, end_date: str | None = None) -> dict[str, Any]:
    final = datetime.fromisoformat(end_date).date() if end_date else utc_now().date()
    for offset in range(days - 1, -1, -1):
        current = final - timedelta(days=offset)
        date = current.isoformat()
        write_raw(date, "faa", json.dumps(_demo_faa(days - 1 - offset)).encode())
        write_raw(date, "opensky", json.dumps(_demo_opensky(days - 1 - offset)).encode())
    write_flight_details(_demo_opensky(days - 1), final.isoformat())
    rows = build_history()
    build_flight_history()
    status = write_status(
        rows,
        [
            {"name": "faa", "format": "json", "ok": True, "count": len(AIRPORTS), "error": None},
            {"name": "opensky", "format": "json", "ok": True, "count": len(AIRPORTS), "error": None},
        ],
        sample_data=True,
    )
    update_github_issue(rows, status, final.isoformat())
    return status


def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch airport data and rebuild the reproducible history.")
    parser.add_argument("--seed-demo", action="store_true", help="Create seven days of deterministic starter data for the first site render.")
    parser.add_argument("--date", help="UTC date to use for a run, YYYY-MM-DD.")
    args = parser.parse_args()
    status = seed_demo(end_date=args.date) if args.seed_demo else run_live(date=args.date)
    print(json.dumps(status, indent=2))


if __name__ == "__main__":
    main()
