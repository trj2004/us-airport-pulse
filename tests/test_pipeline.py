from __future__ import annotations

import csv
import gzip
import json
from pathlib import Path

import pipeline


def test_faa_source_becomes_common_columns() -> None:
    payload = [
        {
            "airportId": "ATL",
            "arrivalDelay": {"averageDelay": 24},
            "departureDelay": {"averageDelay": 18},
            "groundStop": None,
            "groundDelay": {"averageDelay": 20},
            "airportClosure": None,
            "airportConfig": {"arrivalRate": 42},
        }
    ]
    rows = pipeline.normalize_faa(payload, "2026-11-26")
    atl = next(row for row in rows if row["item_id"] == "ATL")
    assert set(pipeline.FIELDNAMES) == set(atl)
    assert atl["arrival_delay_minutes"] == 24
    assert atl["departure_delay_minutes"] == 18
    assert atl["ground_delay"] == 1
    assert atl["arrival_rate"] == 42


def test_opensky_source_counts_aircraft_near_each_airport() -> None:
    airport = pipeline.AIRPORT_BY_ID["ATL"]
    payload = {
        "states": [
            ["a", "A", "US", None, 0, airport["lon"], airport["lat"], 10000, False],
            ["b", "B", "US", None, 0, airport["lon"] + 0.1, airport["lat"] + 0.1, 0, True],
            ["c", "C", "US", None, 0, -100, 40, 0, True],
        ]
    }
    rows = pipeline.normalize_opensky(payload, "2026-11-26")
    atl = next(row for row in rows if row["item_id"] == "ATL")
    assert atl["aircraft_observed"] == 2
    assert atl["on_ground_aircraft"] == 1
    assert atl["airborne_aircraft"] == 1


def test_opensky_flight_details_keep_accessible_state_vector_fields() -> None:
    airport = pipeline.AIRPORT_BY_ID["DFW"]
    payload = {
        "time": 1795800000,
        "states": [[
            "ABC123", "DAL123 ", "United States", 1795799990, 1795799999,
            airport["lon"], airport["lat"], 9144, False, 230.5, 180.0,
            -1.2, [1, 2], 9200, "1234", False, 0, 3,
        ]],
    }
    details = pipeline.normalize_flight_details(payload, "2026-11-26")
    dfw = details["airports"]["DFW"]
    assert dfw["observed"] == 1
    assert dfw["flights"][0]["icao24"] == "abc123"
    assert dfw["flights"][0]["callsign"] == "DAL123"
    assert dfw["flights"][0]["baro_altitude"] == 9144
    assert dfw["flights"][0]["velocity"] == 230.5


def test_weather_normalization_keeps_metar_and_taf_fields() -> None:
    metar = [{
        "icaoId": "KDFW",
        "obsTime": 1795800000,
        "reportTime": "2026-11-26T12:00:00Z",
        "temp": 18.5,
        "wdir": 180,
        "wspd": 12,
        "visib": "10+",
        "fltCat": "VFR",
        "clouds": [{"cover": "BKN", "base": 4500}],
        "rawOb": "METAR KDFW 261200Z 18012KT 10SM BKN045 19/10 A2992",
        "name": "Dallas/Fort Worth Intl",
    }]
    taf = [{
        "icaoId": "KDFW",
        "issueTime": "2026-11-26T11:30:00Z",
        "validTimeFrom": 1795793400,
        "validTimeTo": 1795881600,
        "rawTAF": "TAF KDFW 261130Z 2612/2718 18012KT P6SM BKN045",
        "fcsts": [{"wdir": 180, "wspd": 12, "visib": "6+", "clouds": []}],
        "name": "Dallas/Fort Worth Intl",
    }]
    weather = pipeline.normalize_weather(metar, taf, "2026-11-26")
    dfw = weather["airports"]["DFW"]
    assert dfw["flight_category"] == "VFR"
    assert dfw["wind_speed_kt"] == 12
    assert dfw["ceiling_ft"] == 4500
    assert dfw["taf_raw"].startswith("TAF KDFW")


def test_moverule_uses_pressure_change_then_activity_change() -> None:
    rows = [
        {"date": "2026-11-25", "item_id": "ATL", "item": "Atlanta", "region": "Southeast", "source": "faa", "arrival_delay_minutes": "10", "departure_delay_minutes": "10", "ground_stop": "0", "ground_delay": "0", "closure": "0", "delay_events": "1", "aircraft_observed": "0"},
        {"date": "2026-11-25", "item_id": "DFW", "item": "Dallas", "region": "South Central", "source": "opensky", "aircraft_observed": "10"},
        {"date": "2026-11-26", "item_id": "ATL", "item": "Atlanta", "region": "Southeast", "source": "faa", "arrival_delay_minutes": "40", "departure_delay_minutes": "20", "ground_stop": "1", "ground_delay": "0", "closure": "0", "delay_events": "2", "aircraft_observed": "0"},
        {"date": "2026-11-26", "item_id": "DFW", "item": "Dallas", "region": "South Central", "source": "opensky", "aircraft_observed": "25"},
    ]
    moves = pipeline.biggest_moves(rows, "2026-11-26")
    assert moves[0]["item_id"] == "ATL"
    assert moves[0]["pressure_delta"] > 0
    assert moves[1]["item_id"] == "DFW"
    assert moves[1]["activity_delta"] == 15


def test_history_rebuild_replaces_a_same_day_source_without_duplicates(tmp_path: Path) -> None:
    raw_root = tmp_path / "raw"
    date = "2026-11-26"
    faa_path = raw_root / date / "faa.json.gz"
    faa_path.parent.mkdir(parents=True)
    payload = [{"airportId": "ATL", "arrivalDelay": {"averageDelay": 11}}]
    with gzip.open(faa_path, "wb") as stream:
        stream.write(json.dumps(payload).encode())
    original_raw = pipeline.RAW_DIR
    try:
        pipeline.RAW_DIR = raw_root
        output = tmp_path / "history.csv"
        first = pipeline.build_history(output)
        assert len(first) == len(pipeline.AIRPORTS)
        payload[0]["arrivalDelay"]["averageDelay"] = 44
        with gzip.open(faa_path, "wb") as stream:
            stream.write(json.dumps(payload).encode())
        second = pipeline.build_history(output)
        assert len(second) == len(pipeline.AIRPORTS)
        with output.open(newline="", encoding="utf-8") as stream:
            rows = list(csv.DictReader(stream))
        atl = next(row for row in rows if row["item_id"] == "ATL")
        assert atl["arrival_delay_minutes"] == "44"
    finally:
        pipeline.RAW_DIR = original_raw


def test_flight_history_writes_dated_snapshots_and_observed_timeline(tmp_path: Path) -> None:
    raw_root = tmp_path / "raw"
    flights_root = tmp_path / "flights"
    dates = ["2026-11-26", "2026-11-27"]
    for index, date in enumerate(dates):
        airport = pipeline.AIRPORT_BY_ID["HNL" if index else "ATL"]
        payload = {
            "time": 1795800000 + index,
            "states": [[
                "ABC123", "DAL123 ", "United States", None, 0,
                airport["lon"], airport["lat"], 9144, False, 230.5, 180.0,
                -1.2, None, 9200, "1234", False, 0, 3,
            ]],
        }
        path = raw_root / date / "opensky.json.gz"
        path.parent.mkdir(parents=True)
        with gzip.open(path, "wb") as stream:
            stream.write(json.dumps(payload).encode())
    originals = {name: getattr(pipeline, name) for name in ("RAW_DIR", "FLIGHTS_DIR", "FLIGHTS_FILE", "FLIGHT_DATES_FILE", "FLIGHT_HISTORY_FILE")}
    try:
        pipeline.RAW_DIR = raw_root
        pipeline.FLIGHTS_DIR = flights_root
        pipeline.FLIGHTS_FILE = tmp_path / "flights_latest.json"
        pipeline.FLIGHT_DATES_FILE = tmp_path / "flight_dates.json"
        pipeline.FLIGHT_HISTORY_FILE = tmp_path / "flight_history.json"
        history = pipeline.build_flight_history()
        assert (flights_root / "2026-11-26.json").exists()
        assert (flights_root / "2026-11-27.json").exists()
        assert history["dates"] == dates
        record = history["aircraft"]["icao24:abc123"]
        assert [observation["airports"] for observation in record["observations"]] == [["ATL"], ["HNL"]]
    finally:
        for name, value in originals.items():
            setattr(pipeline, name, value)


def test_issue_body_reports_old_new_values_and_appeared_items() -> None:
    rows = [
        {"date": "2026-11-26", "item_id": "ATL", "item": "Atlanta", "region": "Southeast", "source": "faa", "arrival_delay_minutes": "10", "departure_delay_minutes": "5", "ground_stop": "0", "ground_delay": "0", "closure": "0", "delay_events": "1", "aircraft_observed": "12"},
        {"date": "2026-11-27", "item_id": "ATL", "item": "Atlanta", "region": "Southeast", "source": "faa", "arrival_delay_minutes": "20", "departure_delay_minutes": "15", "ground_stop": "1", "ground_delay": "0", "closure": "0", "delay_events": "2", "aircraft_observed": "18"},
        {"date": "2026-11-27", "item_id": "DFW", "item": "Dallas", "region": "South Central", "source": "faa", "arrival_delay_minutes": "0", "departure_delay_minutes": "0", "ground_stop": "0", "ground_delay": "0", "closure": "0", "delay_events": "0", "aircraft_observed": "7"},
    ]
    body = pipeline.issue_body(rows, {"items": 2, "days_with_success": 2}, "2026-11-27")
    assert "pressure score 20 -> 75" in body
    assert "aircraft observed 12 -> 18" in body
    assert "Appeared: DFW." in body
    assert "Disappeared: none." in body
