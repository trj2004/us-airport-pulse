# US Airport Pulse

[![Tests](https://github.com/trj2004/us-airport-pulse/actions/workflows/test.yml/badge.svg)](https://github.com/trj2004/us-airport-pulse/actions/workflows/test.yml)

US Airport Pulse is a daily data tracker for the Financial Data Analytics course project. It follows 36 major U.S. airports, combines FAA delay events, OpenSky aircraft observations, and free Aviation Weather Center METAR/TAF conditions, rebuilds a reproducible history, and publishes a small installable dashboard.

The site is designed for analysis, not flight planning. FAA rows describe active airport events. OpenSky rows describe aircraft observed near the airport in a snapshot; they are not an airline schedule or a promise that a flight will arrive or depart. Weather cards show terminal observations and forecasts, not a guarantee of conditions along a route.

## Repository map

- `pipeline.py` - downloads FAA, OpenSky, and Aviation Weather Center data, writes compressed raw snapshots, rebuilds history/status/issues, and creates dated flight/weather snapshots.
- `build_site.py` - copies the fixed data files into `dist/` and renders the static flight-card fallback.
- `tests/test_pipeline.py` - pytest coverage for source conversion, move scoring, second same-day rebuilds, and dated flight history.
- `.github/workflows/daily.yml` - scheduled daily collection, tests, build, commit, and issue update.
- `.github/workflows/test.yml` - tests on pushes and pull requests.
- `.github/workflows/pages.yml` - publishes `dist/` to GitHub Pages after source/data updates.
- `.openai/hosting.json` - private hosted-Site identity and static directory.
- `pyproject.toml` - Python project metadata and runtime/development dependencies.
- `uv.lock` - locked dependency resolution used by local and GitHub Actions runs.
- `data/history.csv` - normalized one-row-per-item-per-source-per-day history.
- `data/status.json` - latest run status and source results.
- `data/daily_issue.md` - body template/report used for the dated GitHub Issue.
- `data/raw/<date>/` - compressed source responses used as the reproducible input.
- `data/flights_latest.json` - latest individual OpenSky aircraft snapshot.
- `data/flights/<date>.json` - dated individual-aircraft snapshots for Browse/Flights history.
- `data/flight_dates.json` - dates available to the flight-date selector.
- `data/flight_history.json` - compact repeated-transponder observations used for movement timelines.
- `data/weather_latest.json` - latest normalized METAR observation and TAF forecast for each tracked airport.
- `data/weather/<date>.json` - dated weather summaries rebuilt from raw METAR/TAF responses.
- `data/weather_dates.json` - dates available for weather snapshots.
- `submission.txt` - four-line course submission hand-in with the student, repository, and live-site details.
- `site/` - source HTML, CSS, JavaScript, manifest, icon, and service worker.
- `dist/` - generated GitHub Pages output, including copied data files.

## Pages

- `site/index.html` - Today page with source health, counts, current airport pressure, latest activity, and biggest moves.
- `site/browse.html` - Flight-level browser with individual aircraft cards plus the assignment-required airport filters, search, numeric sorting, and shortlist table.
- `site/flights.html` - Direct aircraft board with search, airborne/on-ground filters, and expandable individual flight details.
- `site/trends.html` - Browser-side calculations from `data/history.csv`, including a metric chart and four written findings with charts.
- `site/styles.css` - Shared responsive visual system.
- `site/app.js` - Shared data loading, calculations, table behavior, charts, favorites, and offline fallback.
- `site/manifest.webmanifest` - PWA install metadata.
- `site/sw.js` - Service worker for cached assets and last-loaded data while offline.
- `site/icon.svg` - App icon.
- `dist/` - The static deployment output assembled by `build_site.py`.

## Sources

| Source | Format | What is kept |
| --- | --- | --- |
| FAA NAS Status API (`https://nasstatus.faa.gov/api/airport-events`) | JSON | One normalized row for every tracked airport. Active arrival delays, departure delays, ground stops, ground-delay programs, closures, delay-event count, and arrival rate are retained. |
| OpenSky REST API (`https://opensky-network.org/api/states/all`) | JSON | One normalized row for every tracked airport, plus nearby state vectors in the latest and dated `data/flights*.json` files for individual flight inspection. |
| Aviation Weather Center Data API (`https://aviationweather.gov/api/site`) | JSON | Current METAR terminal observations and TAF terminal forecasts for the tracked airport weather stations, including flight category, temperature, wind, visibility, ceiling, altimeter, raw reports, and forecast validity. |

The FAA response can contain many airport events; the pipeline keeps only the 36 airports in `pipeline.py`. The OpenSky response can contain thousands of aircraft; the pipeline keeps only state vectors close to those 36 airports.

## History columns

The first four columns are fixed by the assignment: `date`, `item_id`, `item`, and `source`. Dates are UTC dates in `YYYY-MM-DD` format.

| Column | Meaning | Unit |
| --- | --- | --- |
| `date` | UTC date of the source snapshot | date |
| `item_id` | Stable IATA airport code | code |
| `item` | Airport display name | text |
| `source` | `faa` or `opensky` | text |
| `region` | Analysis region assigned in the tracker | text |
| `arrival_delay_minutes` | FAA average arrival delay when reported | minutes |
| `departure_delay_minutes` | FAA average departure delay when reported | minutes |
| `ground_stop` | Whether the FAA reports a ground stop | 0 or 1 |
| `ground_delay` | Whether the FAA reports a ground-delay program | 0 or 1 |
| `closure` | Whether the FAA reports an airport closure | 0 or 1 |
| `delay_events` | Count of active FAA delay or restriction objects | count |
| `aircraft_observed` | OpenSky aircraft state vectors near the airport | count |
| `on_ground_aircraft` | Observed aircraft marked on the ground | count |
| `airborne_aircraft` | Observed aircraft not marked on the ground | count |
| `arrival_rate` | FAA airport configuration arrival rate when reported | aircraft/hour |

Source-specific values that do not apply are blank. This keeps the common history schema honest while letting the browser combine the FAA and OpenSky rows by airport.

## Flight details

The Today and Browse tables are keyboard-accessible clickable rows. Each opens the latest OpenSky aircraft observed near that airport. The detail drawer keeps the fields exposed by the state-vector endpoint: ICAO24, callsign, origin country, position, position and contact timestamps, barometric and geometric altitude, ground speed, heading, vertical rate, squawk, category, position source, sensor IDs, and special-position status. The flight cards also expose explicit origin airport, destination airport, takeoff, and layover fields; these say when the free state-vector feed does not provide the value rather than presenting an invented itinerary. Values are kept in `data/flights_latest.json`, dated snapshots in `data/flights/`, and copied to the matching `dist/data/` paths during the static build. `data/flight_history.json` matches repeated ICAO24/callsign observations across successful dates so the browser can show observed movement without claiming a confirmed commercial route.

OpenSky state vectors do not reliably provide commercial route, schedule, gate, arrival/departure assignment, or airline metadata. The interface labels this clearly so an observed aircraft is not mistaken for a flight schedule. The free Aviation Weather Center layer adds aviation-relevant terminal context without pretending it is flight itinerary data.

## Move rule

The daily issue lists the largest changes since the previous successful date. The primary pressure score is:

```text
arrival delay minutes
+ departure delay minutes
+ 30 x ground stop
+ 15 x ground-delay program
+ 60 x closure
+ 5 x delay-event count
```

Airports are sorted by the absolute change in that pressure score. When the pressure score does not change, the tie-break metric is the absolute change in `aircraft_observed`. The README and the dashboard call out that aircraft activity is an observed snapshot.

## Rebuild the history

The history depends only on the compressed raw files, never on a previous history file:

```powershell
uv run python pipeline.py
uv run python build_site.py
```

For a clean first render before the first live GitHub Actions run, the repository includes a deterministic seven-day starter dataset:

```powershell
uv run python pipeline.py --seed-demo
uv run python build_site.py
```

The starter data is labeled in `data/status.json` and is replaced by the first live run.

## GitHub Actions

- `test.yml` runs pytest on every push and pull request.
- `daily.yml` runs once per day, saves each successful raw source as `data/raw/<UTC date>/<source>.json.gz`, rebuilds `data/history.csv`, dated flight snapshots, dated METAR/TAF weather summaries, writes `data/status.json`, updates a dated issue, and commits the data.
- `pages.yml` publishes `dist/` to GitHub Pages after a push to `main`.

Enable GitHub Pages with **Settings > Pages > Source: GitHub Actions** after the first push. The daily workflow needs `contents: write` and `issues: write`, which are declared in the workflow.

## Local checks

```powershell
uv sync
uv run pytest -q
uv run python pipeline.py --seed-demo
uv run python build_site.py
```

Open `dist/index.html` with a local static server for the best PWA and service-worker behavior.
