from __future__ import annotations

import html
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

from pipeline import build_flight_history, build_weather_history


ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "site"
DIST = ROOT / "dist"


def _text(value: object) -> str:
    if value is None or value == "":
        return "-"
    return html.escape(str(value), quote=True)


def _number(value: object, digits: int = 0) -> str:
    if value is None or value == "":
        return "-"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "-"
    rendered = f"{number:,.{digits}f}" if digits else f"{number:,.0f}"
    return html.escape(rendered, quote=True)


def _epoch(value: object) -> str:
    if value is None or value == "":
        return "-"
    try:
        return datetime.fromtimestamp(float(value), timezone.utc).strftime("%b %d, %Y %H:%M:%S UTC")
    except (TypeError, ValueError, OSError, OverflowError):
        return "-"


def _field(label: str, value: str) -> str:
    return f'<div class="flight-field"><span>{html.escape(label)}</span><strong>{value}</strong></div>'


def _flight_vector(flight: dict[str, object]) -> str:
    altitude = flight.get("baro_altitude")
    heading = flight.get("true_track")
    try:
        altitude_percent = max(5, min(100, float(altitude) / 12000 * 100)) if altitude is not None else 0
    except (TypeError, ValueError):
        altitude_percent = 0
    try:
        heading_value = float(heading) if heading is not None else 0
    except (TypeError, ValueError):
        heading_value = 0
    heading_text = f"{heading_value:,.1f}°" if heading is not None else "—"
    altitude_text = "Unavailable" if altitude is None else f"{_number(altitude)} m / {_number(float(altitude) * 3.28084)} ft"
    return (
        '<div class="flight-vector-strip">'
        f'<div class="plane-vector" style="--heading:{heading_value}deg"><span aria-hidden="true">✈</span></div>'
        f'<div class="vector-readout"><span>Heading</span><strong>{html.escape(heading_text)}</strong></div>'
        f'<div class="vector-meter"><span><b>Altitude</b><strong>{html.escape(altitude_text)}</strong></span>'
        f'<i><em style="width:{altitude_percent:.1f}%"></em></i></div></div>'
    )


def _flight_key(flight: dict[str, object]) -> str | None:
    icao24 = str(flight.get("icao24") or "").strip().lower()
    callsign = str(flight.get("callsign") or "").strip().upper()
    if icao24:
        return f"icao24:{icao24}"
    if callsign:
        return f"callsign:{callsign}"
    return None


def _movement_note(flight: dict[str, object], history: dict[str, object]) -> str:
    key = _flight_key(flight)
    record = (history.get("aircraft") or {}).get(key, {}) if key else {}
    observations = record.get("observations", []) if isinstance(record, dict) else []
    if len(observations) < 2:
        copy = "Only one daily snapshot has matched this aircraft so far."
    else:
        timeline = []
        for observation in observations[-5:]:
            airports = ", ".join(observation.get("airports", []))
            timeline.append(f"{observation.get('date', '-')} · {airports or 'near tracked airspace'}")
        copy = "Observed near: " + " → ".join(timeline)
    return (
        '<div class="flight-card-intel">'
        '<strong>Observed movement</strong>'
        f'<span>{html.escape(copy, quote=True)}</span>'
        '<small>Movement is inferred from repeated snapshots of the same transponder. It is not a confirmed route, itinerary, or layover.</small>'
        '</div>'
    )


def _static_flight_board() -> tuple[str, int, int, str]:
    source = ROOT / "data" / "flights_latest.json"
    if not source.exists():
        return '<div class="empty-state">No flight snapshot is available yet.</div>', 0, 0, "-"
    payload = json.loads(source.read_text(encoding="utf-8"))
    history_path = ROOT / "data" / "flight_history.json"
    history = json.loads(history_path.read_text(encoding="utf-8")) if history_path.exists() else {}
    records: list[tuple[str, str, dict[str, object]]] = []
    for airport_id, airport in sorted((payload.get("airports") or {}).items()):
        for flight in airport.get("flights", []):
            records.append((airport_id, airport.get("airport", "Airport"), flight))
    cards = []
    for airport_id, airport_name, flight in records:
        callsign = flight.get("callsign") or "Unknown callsign"
        identity = f"{airport_id} / {airport_name} · {flight.get('icao24') or 'ICAO24 unavailable'} · {flight.get('origin_country') or 'Origin country unavailable'}"
        status = "On ground" if flight.get("on_ground") else "Airborne"
        status_class = "ground" if flight.get("on_ground") else "air"
        velocity = flight.get("velocity")
        velocity_text = "-" if velocity is None else f"{_number(velocity, 1)} m/s / {_number(float(velocity) * 1.94384, 1)} kt"
        sensors = flight.get("sensors")
        sensor_text = ", ".join(str(item) for item in sensors) if isinstance(sensors, list) else sensors
        fields = "".join([
            _field("Origin airport", _text("Not provided by this feed")),
            _field("Destination airport", _text("Not provided by this feed")),
            _field("Takeoff time", _text("Not provided by this feed")),
            _field("Layovers", _text("Not determinable from a snapshot")),
            _field("ICAO24", _text(flight.get("icao24"))),
            _field("Callsign", _text(callsign)),
            _field("Observed near", _text(f"{airport_id} / {airport_name}")),
            _field("Origin country", _text(flight.get("origin_country"))),
            _field("Position", f"{_number(flight.get('latitude'), 5)}, {_number(flight.get('longitude'), 5)}"),
            _field("Barometric altitude", f"{_number(flight.get('baro_altitude'))} m / {_number(float(flight['baro_altitude']) * 3.28084) if flight.get('baro_altitude') is not None else '-'} ft"),
            _field("Geometric altitude", f"{_number(flight.get('geo_altitude'))} m / {_number(float(flight['geo_altitude']) * 3.28084) if flight.get('geo_altitude') is not None else '-'} ft"),
            _field("Ground speed", velocity_text),
            _field("Heading", f"{_number(flight.get('true_track'), 1)}°" if flight.get("true_track") is not None else "-"),
            _field("Vertical rate", f"{_number(flight.get('vertical_rate'), 1)} m/s"),
            _field("Last contact", _text(_epoch(flight.get("last_contact")))),
            _field("Position time", _text(_epoch(flight.get("time_position")))),
            _field("Squawk", _text(flight.get("squawk"))),
            _field("Category", _text(flight.get("category"))),
            _field("Position source", _text(flight.get("position_source"))),
            _field("Sensors", _text(sensor_text)),
            _field("Special position", "Yes" if flight.get("spi") else "No"),
        ])
        cards.append(
            f'<details class="flight-card board-flight-card static-flight-card">'
            f'<summary><span class="flight-ident"><strong>{_text(callsign)}</strong><small>{html.escape(identity, quote=True)}</small></span>'
            f'<span class="flight-state {status_class}">{status}</span></summary>{_flight_vector(flight)}<div class="flight-fields">{fields}</div>{_movement_note(flight, history)}</details>'
        )
    if not cards:
        cards.append('<div class="empty-state">No individual aircraft were present in the latest snapshot.</div>')
    date = str(payload.get("date") or "-")
    return "".join(cards), len(records), len({record[0] for record in records}), date


def _inject_static_flights() -> None:
    board, count, airport_count, date = _static_flight_board()
    for filename in ("flights.html", "browse.html"):
        page = DIST / filename
        if not page.exists():
            continue
        content = page.read_text(encoding="utf-8")
        content = content.replace("<!-- STATIC_FLIGHT_BOARD -->", board)
        content = content.replace("<strong data-flight-total>-- flights</strong>", f"<strong data-flight-total>{count:,} observed aircraft</strong>")
        content = content.replace("<span data-flight-airports>Loading airports...</span>", f"<span data-flight-airports>{airport_count:,} airports represented</span>")
        content = content.replace("<span data-flight-updated>Loading snapshot...</span>", f"<span data-flight-updated>{html.escape(date)} snapshot</span>")
        page.write_text(content, encoding="utf-8")


def main() -> None:
    build_flight_history()
    build_weather_history()
    if DIST.exists():
        shutil.rmtree(DIST)
    shutil.copytree(SOURCE, DIST)
    data = DIST / "data"
    data.mkdir(parents=True, exist_ok=True)
    for filename in ("history.csv", "status.json", "flights_latest.json", "flight_dates.json", "flight_history.json", "weather_latest.json", "weather_dates.json"):
        source = ROOT / "data" / filename
        if source.exists():
            shutil.copy2(source, data / filename)
    flight_dir = ROOT / "data" / "flights"
    if flight_dir.exists():
        shutil.copytree(flight_dir, data / "flights")
    weather_dir = ROOT / "data" / "weather"
    if weather_dir.exists():
        shutil.copytree(weather_dir, data / "weather")
    _inject_static_flights()
    print(f"Built {DIST}")


if __name__ == "__main__":
    main()
