const METRICS = {
  pressure_score: "Pressure score",
  arrival_delay_minutes: "Arrival delay minutes",
  departure_delay_minutes: "Departure delay minutes",
  ground_stop: "Ground stops",
  ground_delay: "Ground-delay programs",
  closure: "Closures",
  delay_events: "Delay events",
  aircraft_observed: "Aircraft observed",
  on_ground_aircraft: "On-ground aircraft",
  airborne_aircraft: "Airborne aircraft",
  arrival_rate: "Arrival rate"
};
const NUMERIC = Object.keys(METRICS).filter(key => key !== "pressure_score");
const COLORS = ["#0e8f86", "#d47743", "#6d63c7", "#a36a29", "#2d9d65", "#cc5d78", "#2876a9", "#8a8e35"];
const AIRPORT_COORDS = {
  ATL: [33.6407, -84.4277], DFW: [32.8998, -97.0403], DEN: [39.8561, -104.6737], ORD: [41.9742, -87.9073],
  LAX: [33.9416, -118.4085], CLT: [35.214, -80.9431], MCO: [28.4312, -81.3081], LAS: [36.084, -115.1537],
  PHX: [33.4352, -112.0101], MIA: [25.7959, -80.287], SEA: [47.4502, -122.3088], IAH: [29.9902, -95.3368],
  JFK: [40.6413, -73.7781], EWR: [40.6895, -74.1745], SFO: [37.6213, -122.379], BOS: [42.3656, -71.0096],
  MSP: [44.8848, -93.2223], DTW: [42.2162, -83.3554], FLL: [26.0742, -80.1506], PHL: [39.8744, -75.2424],
  HNL: [21.3325, -157.9196], AUS: [30.1975, -97.6664], BWI: [39.1754, -76.6682], DAL: [32.8471, -96.8518],
  IAD: [38.9531, -77.4565], MDW: [41.7868, -87.7522], PDX: [45.5898, -122.5951], RDU: [35.8801, -78.788],
  SAN: [32.7338, -117.1933], SLC: [40.7899, -111.9791], TPA: [27.9755, -82.5332], STL: [38.7487, -90.37],
  BNA: [36.1263, -86.6774], MSY: [29.9934, -90.258], OAK: [37.7213, -122.2208], RSW: [26.5362, -81.7552]
};
const state = { rows: [], status: {}, flights: {}, weather: {}, flightDates: [], flightHistory: {}, dates: [], latestDate: null, previousDate: null, current: {}, previous: {}, shortlist: new Set(), browse: { search: "", region: "all", signal: "all", sort: "pressure_score", direction: "desc", shortlist: false }, metric: "pressure_score", selectedItems: new Set(), flightPreviousFocus: null, flightBoard: { search: "", status: "all", airport: "all", date: null }, airspaceFrame: null };

document.addEventListener("DOMContentLoaded", init);

async function init() {
  registerServiceWorker();
  setupInstallPrompt();
  state.shortlist = new Set(JSON.parse(localStorage.getItem("airport-pulse-shortlist") || "[]"));
  try {
    const [rows, status, flights, weather, flightDates, flightHistory] = await Promise.all([
      loadCSV("data/history.csv"),
      loadJSON("data/status.json"),
      loadJSON("data/flights_latest.json").catch(() => ({})),
      loadJSON("data/weather_latest.json").catch(() => ({})),
      loadJSON("data/flight_dates.json").catch(() => ({})),
      loadJSON("data/flight_history.json").catch(() => ({}))
    ]);
    state.rows = rows;
    state.status = status || {};
    state.flights = flights || {};
    state.weather = weather || {};
    state.flightDates = Array.isArray(flightDates?.dates) ? flightDates.dates : [];
    state.flightHistory = flightHistory || {};
  } catch (error) {
    showError("Data is not available yet. Run the pipeline once, then reload this page.");
    return;
  }
  state.dates = [...new Set(state.rows.map(row => row.date).filter(Boolean))].sort();
  state.latestDate = state.dates.at(-1) || null;
  state.previousDate = state.dates.at(-2) || null;
  if (!state.flightDates.length && state.latestDate) state.flightDates = [...state.dates];
  state.flightBoard.date = state.flights?.date || state.flightDates.at(-1) || state.latestDate;
  state.current = combineRows(state.latestDate);
  state.previous = combineRows(state.previousDate);
  setupFlightPanel();
  if (document.body.dataset.page === "today") renderToday();
  if (document.body.dataset.page === "browse") { setupBrowse(); setupFlightsPage(); }
  if (document.body.dataset.page === "flights") setupFlightsPage();
  if (document.body.dataset.page === "trends") setupTrends();
}

async function loadJSON(path) {
  const key = `airport-pulse:${path}`;
  try {
    const response = await fetch(path, { cache: "no-store" });
    if (!response.ok) throw new Error(response.statusText);
    const data = await response.json();
    localStorage.setItem(key, JSON.stringify(data));
    return data;
  } catch (error) {
    const cached = localStorage.getItem(key);
    if (cached) return JSON.parse(cached);
    throw error;
  }
}

async function loadCSV(path) {
  const key = `airport-pulse:${path}`;
  try {
    const response = await fetch(path, { cache: "no-store" });
    if (!response.ok) throw new Error(response.statusText);
    const text = await response.text();
    localStorage.setItem(key, text);
    return parseCSV(text);
  } catch (error) {
    const cached = localStorage.getItem(key);
    if (cached) return parseCSV(cached);
    throw error;
  }
}

function parseCSV(text) {
  const lines = [];
  let row = [], value = "", quoted = false;
  for (let index = 0; index < text.length; index += 1) {
    const char = text[index];
    const next = text[index + 1];
    if (char === '"' && quoted && next === '"') { value += '"'; index += 1; continue; }
    if (char === '"') { quoted = !quoted; continue; }
    if (char === "," && !quoted) { row.push(value); value = ""; continue; }
    if ((char === "\n" || char === "\r") && !quoted) {
      if (char === "\r" && next === "\n") index += 1;
      row.push(value); value = "";
      if (row.some(cell => cell.length)) lines.push(row);
      row = [];
      continue;
    }
    value += char;
  }
  if (value.length || row.length) { row.push(value); lines.push(row); }
  const headers = lines.shift() || [];
  return lines.map(cells => Object.fromEntries(headers.map((header, index) => [header, cells[index] ?? ""])));
}

function number(value) {
  if (value === null || value === undefined || value === "") return null;
  const result = Number(value);
  return Number.isFinite(result) ? result : null;
}

function combineRows(date) {
  if (!date) return {};
  const combined = {};
  state.rows.filter(row => row.date === date).forEach(row => {
    const item = combined[row.item_id] ||= { date, item_id: row.item_id, item: row.item, region: row.region, sources: [] };
    if (!item.sources.includes(row.source)) item.sources.push(row.source);
    NUMERIC.forEach(field => {
      const value = number(row[field]);
      if (value !== null && item[field] === undefined) item[field] = value;
    });
  });
  Object.values(combined).forEach(item => NUMERIC.forEach(field => { if (item[field] === undefined) item[field] = 0; }));
  return combined;
}

function pressureScore(item) {
  return (item.arrival_delay_minutes || 0) + (item.departure_delay_minutes || 0) + (item.ground_stop || 0) * 30 + (item.ground_delay || 0) * 15 + (item.closure || 0) * 60 + (item.delay_events || 0) * 5;
}

function setText(selector, value) { const element = document.querySelector(selector); if (element) element.textContent = value; }
function fmt(value, digits = 0) { return value === null || value === undefined || Number.isNaN(Number(value)) ? "-" : Number(value).toLocaleString(undefined, { maximumFractionDigits: digits }); }
function fmtMinutes(value) { return value ? `${fmt(value)}m` : "0m"; }
function fmtSigned(value, suffix = "") { return `${value > 0 ? "+" : ""}${fmt(value)}${suffix}`; }
function esc(value) { return String(value ?? "").replace(/[&<>"']/g, char => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[char])); }
function formatDate(value) { return value ? new Date(`${value}T12:00:00Z`).toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" }) : "-"; }
function formatTime(value) { return value ? new Date(value).toLocaleString(undefined, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit", timeZoneName: "short" }) : "-"; }

function signalFor(item) {
  const pressure = pressureScore(item);
  if (pressure >= 90) return { label: "High pressure", className: "high" };
  if (pressure >= 25) return { label: "Pressure", className: "pressure" };
  if ((item.aircraft_observed || 0) > 0) return { label: "Active", className: "" };
  return { label: "Clear", className: "" };
}

function flightsFor(airportId) { return state.flights?.airports?.[airportId]?.flights || []; }
function flightCountFor(item) { return flightsFor(item.item_id).length || item.aircraft_observed || 0; }
function flightStatus(flight) { return flight.on_ground ? "On ground" : "Airborne"; }
function formatFlightEpoch(value) {
  const seconds = number(value);
  return seconds === null ? "-" : new Date(seconds * 1000).toLocaleString(undefined, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit", second: "2-digit", timeZoneName: "short" });
}
function formatMeters(value) {
  const meters = number(value);
  return meters === null ? "-" : `${fmt(meters)} m / ${fmt(meters * 3.28084)} ft`;
}
function formatMps(value) {
  const metersPerSecond = number(value);
  return metersPerSecond === null ? "-" : `${fmt(metersPerSecond, 1)} m/s / ${fmt(metersPerSecond * 1.94384, 1)} kt`;
}
function formatVerticalRate(value) {
  const metersPerSecond = number(value);
  return metersPerSecond === null ? "-" : `${fmt(metersPerSecond, 1)} m/s`;
}
function formatCoordinate(value) {
  const coordinate = number(value);
  return coordinate === null ? "-" : coordinate.toFixed(5);
}
function flightField(label, value) { return `<div class="flight-field"><span>${esc(label)}</span><strong>${esc(value)}</strong></div>`; }
function flightReportField(label, value) { return `<div class="flight-field flight-report-field"><span>${esc(label)}</span><strong>${esc(value)}</strong></div>`; }

function weatherFor(airportId) { return state.weather?.airports?.[airportId] || null; }
function weatherWind(weather) {
  if (!weather || weather.wind_speed_kt === null || weather.wind_speed_kt === undefined) return "Wind unavailable";
  const direction = weather.wind_direction === null || weather.wind_direction === undefined ? "VRB" : `${fmt(weather.wind_direction, 0)}°`;
  const gust = weather.wind_gust_kt ? ` G${fmt(weather.wind_gust_kt, 0)}` : "";
  return `${direction} / ${fmt(weather.wind_speed_kt, 0)} kt${gust}`;
}
function weatherLabel(weather) {
  if (!weather || (!weather.flight_category && weather.temperature_c == null)) return "No METAR";
  const category = weather.flight_category || "N/A";
  const temperature = weather.temperature_c === null || weather.temperature_c === undefined ? "—" : `${fmt(weather.temperature_c, 0)}°C`;
  const visibility = weather.visibility_sm ? `${weather.visibility_sm} SM` : "vis —";
  return `${category} · ${temperature} · ${visibility}`;
}
function weatherCell(airportId) {
  const weather = weatherFor(airportId);
  const category = weather?.flight_category || "unknown";
  return `<span class="weather-cell ${esc(category.toLowerCase())}"><strong>${esc(weatherLabel(weather))}</strong><small>${esc(weatherWind(weather))}</small></span>`;
}
function changeCell(item) {
  const previous = state.previous[item.item_id];
  if (!previous) return `<span class="change-cell neutral"><strong>First snapshot</strong><small>No prior day</small></span>`;
  const pressureDelta = pressureScore(item) - pressureScore(previous);
  const activityDelta = (item.aircraft_observed || 0) - (previous.aircraft_observed || 0);
  const trend = pressureDelta > 0 ? "up" : pressureDelta < 0 ? "down" : "neutral";
  return `<span class="change-cell ${trend}"><strong>${esc(fmtSigned(pressureDelta))} pressure</strong><small>${esc(fmtSigned(activityDelta))} aircraft</small></span>`;
}

function flightVectorMarkup(flight) {
  const altitude = number(flight.baro_altitude);
  const altitudePercent = altitude === null ? 0 : Math.max(5, Math.min(100, altitude / 12000 * 100));
  const heading = number(flight.true_track) === null ? 0 : number(flight.true_track);
  return `<div class="flight-vector-strip"><div class="plane-vector" style="--heading:${heading}deg"><span aria-hidden="true">✈</span></div><div class="vector-readout"><span>Heading</span><strong>${heading ? `${fmt(heading, 1)}°` : "—"}</strong></div><div class="vector-meter"><span><b>Altitude</b><strong>${altitude === null ? "Unavailable" : formatMeters(altitude)}</strong></span><i><em style="width:${altitudePercent}%"></em></i></div></div>`;
}

function setupFlightPanel() {
  const overlay = document.querySelector("[data-flight-overlay]");
  if (!overlay) return;
  overlay.querySelectorAll("[data-flight-close]").forEach(button => button.addEventListener("click", closeFlightPanel));
  document.addEventListener("keydown", event => {
    if (event.key === "Escape" && !overlay.hidden) closeFlightPanel();
  });
  ["[data-airport-table]", "[data-browse-table]"].forEach(selector => {
    const table = document.querySelector(selector);
    if (!table) return;
    table.addEventListener("click", event => {
      if (event.target.closest("[data-star]")) return;
      const row = event.target.closest("[data-flight-airport]");
      if (row) openFlightPanel(row.dataset.flightAirport);
    });
    table.addEventListener("keydown", event => {
      if (event.key !== "Enter" && event.key !== " ") return;
      const row = event.target.closest("[data-flight-airport]");
      if (!row) return;
      event.preventDefault();
      openFlightPanel(row.dataset.flightAirport);
    });
  });
}

function openFlightPanel(airportId) {
  const overlay = document.querySelector("[data-flight-overlay]");
  if (!overlay) return;
  state.flightPreviousFocus = document.activeElement;
  renderFlightPanel(airportId);
  overlay.hidden = false;
  document.body.classList.add("panel-open");
  overlay.querySelector(".panel-close")?.focus();
  refreshFlightSnapshot().then(() => renderFlightPanel(airportId)).catch(() => {});
}

async function loadFlightDate(date, refresh = false) {
  const latestDate = state.flightDates.at(-1) || state.latestDate;
  const path = date && date !== latestDate ? `data/flights/${date}.json` : "data/flights_latest.json";
  const response = await fetch(`${path}${refresh ? `?refresh=${Date.now()}` : ""}`, { cache: "no-store" });
  if (!response.ok) throw new Error(response.statusText);
  state.flights = await response.json();
  state.flightBoard.date = state.flights?.date || date || latestDate;
  populateFlightAirportFilter();
  return state.flights;
}

async function refreshFlightSnapshot() {
  await loadFlightDate(state.flightDates.at(-1) || state.latestDate, true);
}

function allFlights() {
  return Object.values(state.flights?.airports || {}).flatMap(airport => (airport.flights || []).map(flight => ({
    ...flight,
    airport_id: airport.airport_id || flight.airport_id,
    airport_name: airport.airport || "Airport"
  })));
}

function flightHistoryRecord(flight) {
  const icao24 = String(flight.icao24 || "").trim().toLowerCase();
  const callsign = String(flight.callsign || "").trim().toUpperCase();
  const key = icao24 ? `icao24:${icao24}` : callsign ? `callsign:${callsign}` : null;
  return key ? state.flightHistory?.aircraft?.[key] || null : null;
}

function flightMovementMarkup(flight) {
  const record = flightHistoryRecord(flight);
  const observations = record?.observations || [];
  const timeline = observations.slice(-5).map(observation => {
    const airports = (observation.airports || []).join(", ") || "tracked airspace";
    return `<span><strong>${esc(formatDate(observation.date))}</strong>${esc(airports)}</span>`;
  }).join("");
  const summary = observations.length > 1
    ? `${observations.length} daily snapshot${observations.length === 1 ? "" : "s"} matched this aircraft`
    : "No repeated daily match yet";
  return `<div class="flight-card-intel"><div class="flight-intel-head"><strong>Observed movement</strong><span>${esc(summary)}</span></div>${timeline ? `<div class="flight-timeline">${timeline}</div>` : ""}<p>Repeated observations can show where the same transponder was seen near tracked airports. This is not a confirmed route, destination, itinerary, or layover.</p><div class="flight-limit-grid"><span><strong>Route / destination</strong>Not in this free state-vector feed</span><span><strong>Passenger count</strong>Not published in this feed</span></div></div>`;
}

function flightFieldsMarkup(flight) {
  const airport = flight.airport_name || state.flights?.airports?.[flight.airport_id]?.airport || flight.airport_id || "Tracked airspace";
  const weather = weatherFor(flight.airport_id);
  return [
    flightField("Origin airport", "Not provided by this feed"),
    flightField("Destination airport", "Not provided by this feed"),
    flightField("Takeoff time", "Not provided by this feed"),
    flightField("Layovers", "Not determinable from a snapshot"),
    flightField("ICAO24", flight.icao24 || "-"),
    flightField("Callsign", flight.callsign || "Unknown callsign"),
    flightField("Observed near", airport),
    flightField("Airport weather", weatherLabel(weather)),
    flightReportField("Latest METAR", weather?.raw_metar || "No METAR report"),
    flightReportField("Terminal forecast (TAF)", weather?.taf_raw || "No TAF report"),
    flightField("Origin country", flight.origin_country || "-"),
    flightField("Position", `${formatCoordinate(flight.latitude)}, ${formatCoordinate(flight.longitude)}`),
    flightField("Barometric altitude", formatMeters(flight.baro_altitude)),
    flightField("Geometric altitude", formatMeters(flight.geo_altitude)),
    flightField("Ground speed", formatMps(flight.velocity)),
    flightField("Heading", number(flight.true_track) === null ? "-" : `${fmt(flight.true_track, 1)}°`),
    flightField("Vertical rate", formatVerticalRate(flight.vertical_rate)),
    flightField("Last contact", formatFlightEpoch(flight.last_contact)),
    flightField("Position time", formatFlightEpoch(flight.time_position)),
    flightField("Squawk", flight.squawk || "-"),
    flightField("Category", flight.category ?? "-"),
    flightField("Position source", flight.position_source ?? "-"),
    flightField("Sensors", Array.isArray(flight.sensors) ? flight.sensors.join(", ") : flight.sensors ?? "-"),
    flightField("Special position", flight.spi ? "Yes" : "No")
  ].join("");
}

function setupFlightsPage() {
  const search = document.querySelector("[data-flight-search]");
  const status = document.querySelector("[data-flight-status]");
  const airport = document.querySelector("[data-flight-airport-filter]");
  const date = document.querySelector("[data-flight-date]");
  const refresh = document.querySelector("[data-flight-refresh]");
  populateFlightDateFilter();
  populateFlightAirportFilter();
  search?.addEventListener("input", event => { state.flightBoard.search = event.target.value.toLowerCase(); renderFlightsPage(); });
  status?.addEventListener("change", event => { state.flightBoard.status = event.target.value; renderFlightsPage(); });
  airport?.addEventListener("change", event => { state.flightBoard.airport = event.target.value; renderFlightsPage(); });
  date?.addEventListener("change", async event => {
    date.disabled = true;
    try { await loadFlightDate(event.target.value); renderFlightsPage(); } catch (error) { showFlightBoardError("That dated flight snapshot is not available yet."); }
    date.disabled = false;
  });
  refresh?.addEventListener("click", async () => {
    refresh.disabled = true;
    refresh.textContent = "Refreshing...";
    try { await refreshFlightSnapshot(); renderFlightsPage(); } catch (error) { showFlightBoardError("The latest flight snapshot could not be loaded. Try again in a moment."); }
    refresh.disabled = false;
    refresh.textContent = "Refresh snapshot";
  });
  renderFlightsPage();
  refreshFlightSnapshot().then(renderFlightsPage).catch(() => {});
}

function populateFlightDateFilter() {
  const select = document.querySelector("[data-flight-date]");
  if (!select) return;
  const current = state.flightBoard.date || state.flightDates.at(-1);
  select.innerHTML = state.flightDates.length
    ? state.flightDates.slice().reverse().map(date => `<option value="${esc(date)}">${esc(formatDate(date))}${date === state.flightDates.at(-1) ? " · latest" : ""}</option>`).join("")
    : `<option value="">No dated snapshots yet</option>`;
  if (current && state.flightDates.includes(current)) select.value = current;
}

function populateFlightAirportFilter() {
  const select = document.querySelector("[data-flight-airport-filter]");
  if (!select) return;
  const current = state.flightBoard.airport;
  const airports = Object.values(state.flights?.airports || {}).sort((a, b) => (a.airport_id || "").localeCompare(b.airport_id || ""));
  select.innerHTML = `<option value="all">All airports</option>${airports.map(airport => `<option value="${esc(airport.airport_id)}">${esc(airport.airport_id)} / ${esc(airport.airport || "Airport")}</option>`).join("")}`;
  select.value = airports.some(airport => airport.airport_id === current) ? current : "all";
}

function renderFlightsPage() {
  const { search, status, airport } = state.flightBoard;
  const records = allFlights().filter(flight => {
    const haystack = `${flight.callsign || ""} ${flight.icao24 || ""} ${flight.airport_id || ""} ${flight.airport_name || ""} ${flight.origin_country || ""}`.toLowerCase();
    const searchMatch = !search || haystack.includes(search);
    const statusMatch = status === "all" || (status === "ground" && flight.on_ground) || (status === "air" && !flight.on_ground);
    const airportMatch = airport === "all" || flight.airport_id === airport;
    return searchMatch && statusMatch && airportMatch;
  }).sort((a, b) => `${a.airport_id} ${a.callsign || a.icao24 || ""}`.localeCompare(`${b.airport_id} ${b.callsign || b.icao24 || ""}`));
  const airports = new Set(records.map(flight => flight.airport_id).filter(Boolean));
  setText("[data-flight-total]", `${fmt(records.length)} observed aircraft`);
  setText("[data-flight-airports]", `${fmt(airports.size)} airports represented`);
  setText("[data-flight-updated]", `${formatDate(state.flights?.date || state.latestDate)} snapshot · ${formatTimeFromEpoch(state.flights?.snapshot_time)}`);
  populateFlightDateFilter();
  renderAirspaceVisual(records);
  const board = document.querySelector("[data-flight-board]");
  if (!board) return;
  board.innerHTML = records.map(flight => {
    const callsign = flight.callsign || "Unknown callsign";
    const airportLabel = `${flight.airport_id || "Airport"} / ${flight.airport_name || ""}`;
    return `<details class="flight-card board-flight-card"><summary><span class="flight-ident"><strong>${esc(callsign)}</strong><small>${esc(airportLabel)} · ${esc(flight.icao24 || "ICAO24 unavailable")} · ${esc(flight.origin_country || "Origin country unavailable")}</small></span><span class="flight-state ${flight.on_ground ? "ground" : "air"}">${flightStatus(flight)}</span></summary>${flightVectorMarkup(flight)}<div class="flight-fields">${flightFieldsMarkup(flight)}</div>${flightMovementMarkup(flight)}</details>`;
  }).join("") || `<div class="empty-state">No individual aircraft match these filters. Refresh the snapshot or clear the search.</div>`;
}

function renderAirspaceVisual(records = allFlights()) {
  const canvas = document.querySelector("[data-airspace-canvas]");
  if (!canvas) return;
  const plotted = records.filter(flight => number(flight.latitude) !== null && number(flight.longitude) !== null).slice(0, 900);
  setText("[data-airspace-total]", fmt(plotted.length));
  if (state.airspaceFrame) cancelAnimationFrame(state.airspaceFrame);
  const bounds = canvas.getBoundingClientRect();
  const width = Math.max(320, Math.floor(bounds.width || 700));
  const height = Math.max(220, Math.floor(bounds.height || 360));
  const scale = Math.min(window.devicePixelRatio || 1, 2);
  canvas.width = width * scale;
  canvas.height = height * scale;
  canvas.style.height = `${height}px`;
  const ctx = canvas.getContext("2d");
  ctx.setTransform(scale, 0, 0, scale, 0, 0);
  const project = (lat, lon) => ({ x: (lon + 125) / 59 * width, y: (50 - lat) / 30 * height });
  const visible = point => point.x >= -12 && point.x <= width + 12 && point.y >= -12 && point.y <= height + 12;
  const reduceMotion = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
  const draw = timestamp => {
    ctx.clearRect(0, 0, width, height);
    ctx.fillStyle = "#07111f";
    ctx.fillRect(0, 0, width, height);
    ctx.strokeStyle = "rgba(88,224,212,.13)";
    ctx.lineWidth = 1;
    for (let column = 1; column < 8; column += 1) { const x = width * column / 8; ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, height); ctx.stroke(); }
    for (let row = 1; row < 6; row += 1) { const y = height * row / 6; ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(width, y); ctx.stroke(); }
    const sweep = reduceMotion ? 0.35 : (timestamp % 5200) / 5200;
    const center = { x: width * .56, y: height * .53 };
    const sweepAngle = sweep * Math.PI * 2;
    const sweepX = center.x + Math.cos(sweepAngle) * width;
    const sweepY = center.y + Math.sin(sweepAngle) * height;
    const sweepGradient = ctx.createLinearGradient(center.x, center.y, sweepX, sweepY);
    sweepGradient.addColorStop(0, "rgba(88,224,212,.7)");
    sweepGradient.addColorStop(1, "rgba(88,224,212,0)");
    ctx.strokeStyle = sweepGradient;
    ctx.lineWidth = 2;
    ctx.beginPath(); ctx.moveTo(center.x, center.y); ctx.lineTo(sweepX, sweepY); ctx.stroke();
    Object.entries(AIRPORT_COORDS).forEach(([code, coordinates]) => {
      const point = project(coordinates[0], coordinates[1]);
      if (!visible(point)) return;
      ctx.fillStyle = "#58e0d4";
      ctx.beginPath(); ctx.arc(point.x, point.y, 2.2, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = "rgba(243,245,242,.46)";
      ctx.font = "9px Inter, sans-serif";
      ctx.fillText(code, point.x + 5, point.y + 3);
    });
    plotted.forEach(flight => {
      const point = project(number(flight.latitude), number(flight.longitude));
      if (!visible(point)) return;
      const heading = ((number(flight.true_track) || 0) - 90) * Math.PI / 180;
      const color = flight.on_ground ? "#f1a15c" : "#a7f36c";
      ctx.save();
      ctx.translate(point.x, point.y);
      ctx.rotate(heading);
      ctx.shadowColor = color;
      ctx.shadowBlur = 9;
      ctx.fillStyle = color;
      ctx.beginPath();
      ctx.moveTo(7, 0); ctx.lineTo(-5, -3); ctx.lineTo(-2, 0); ctx.lineTo(-5, 3); ctx.closePath(); ctx.fill();
      ctx.restore();
    });
    ctx.fillStyle = "rgba(243,245,242,.42)";
    ctx.font = "10px Inter, sans-serif";
    ctx.fillText("NORTH AMERICA / OBSERVED VECTORS", 16, 20);
    if (!reduceMotion) state.airspaceFrame = requestAnimationFrame(draw);
  };
  state.airspaceFrame = requestAnimationFrame(draw);
}

function showFlightBoardError(message) {
  const board = document.querySelector("[data-flight-board]");
  if (board) board.innerHTML = `<div class="empty-state">${esc(message)}</div>`;
}

function closeFlightPanel() {
  const overlay = document.querySelector("[data-flight-overlay]");
  if (!overlay || overlay.hidden) return;
  overlay.hidden = true;
  document.body.classList.remove("panel-open");
  if (state.flightPreviousFocus?.focus) state.flightPreviousFocus.focus();
}

function renderFlightPanel(airportId) {
  const item = state.current[airportId] || {};
  const records = flightsFor(airportId);
  const airport = state.flights?.airports?.[airportId] || {};
  setText("[data-flight-airport-title]", `${airportId} / ${item.item || airport.airport || "Airport"}`);
  setText("[data-flight-airport-subtitle]", `${fmt(records.length)} aircraft observed near ${formatDate(state.flights?.date || state.latestDate)} · ${formatTimeFromEpoch(state.flights?.snapshot_time)}`);
  const list = document.querySelector("[data-flight-list]");
  if (!list) return;
  if (!records.length) {
    list.innerHTML = `<div class="empty-state">No flight-level records are available for this airport in the latest snapshot.</div>`;
    return;
  }
  list.innerHTML = records.map((flight, index) => {
    const callsign = flight.callsign || "Unknown callsign";
    const identity = `${flight.icao24 || "ICAO24 unavailable"} · ${flight.origin_country || "Origin country unavailable"}`;
    const details = flightFieldsMarkup(flight);
    return `<details class="flight-card" ${index === 0 ? "open" : ""}><summary><span class="flight-ident"><strong>${esc(callsign)}</strong><small>${esc(identity)}</small></span><span class="flight-state ${flight.on_ground ? "ground" : "air"}">${flightStatus(flight)}</span></summary>${flightVectorMarkup(flight)}<div class="flight-fields">${details}</div>${flightMovementMarkup(flight)}</details>`;
  }).join("");
}

function formatTimeFromEpoch(value) {
  const seconds = number(value);
  return seconds === null ? "time unavailable" : new Date(seconds * 1000).toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit", second: "2-digit", timeZoneName: "short" });
}

function renderToday() {
  const items = Object.values(state.current).sort((a, b) => pressureScore(b) - pressureScore(a) || b.aircraft_observed - a.aircraft_observed);
  const sourceByName = Object.fromEntries((state.status.sources || []).map(source => [source.name, source]));
  const aircraft = items.reduce((sum, item) => sum + (item.aircraft_observed || 0), 0);
  const events = items.reduce((sum, item) => sum + (item.delay_events || 0), 0);
  setText("[data-items]", fmt(state.status.items || items.length));
  setText("[data-aircraft]", fmt(aircraft));
  setText("[data-events]", fmt(events));
  setText("[data-days]", fmt(state.status.days_with_success || state.dates.length));
  setText("[data-radar-value]", fmt(state.status.items || items.length));
  setText("[data-last-run]", formatTime(state.status.run_time));
  setText("[data-signal]", sourceByName.faa?.ok && sourceByName.opensky?.ok ? "strong" : "partial");
  setText("[data-live-note]", `${formatDate(state.latestDate)} snapshot / ${fmt(state.status.items || items.length)} airports tracked`);
  const sampleBadge = document.querySelector("[data-sample-badge]");
  if (sampleBadge) sampleBadge.hidden = !state.status.sample_data;
  ["faa", "opensky"].forEach(name => {
    const result = sourceByName[name];
    setText(`[data-source-${name}]`, result ? `${result.ok ? "OK" : "Failed"} / ${result.count || 0} rows` : "No result");
    const dot = document.querySelector(`[data-source-dot-${name}]`);
      if (dot) dot.className = `source-status ${result?.ok ? "good" : "warn"}`;
  });
  const weatherOk = sourceByName.metar?.ok && sourceByName.taf?.ok;
  const weatherCount = sourceByName.metar?.count || 0;
  setText("[data-source-weather]", sourceByName.metar ? `${weatherOk ? "OK" : "Partial"} / ${weatherCount} METAR reports` : "No result");
  const weatherDot = document.querySelector("[data-source-dot-weather]");
  if (weatherDot) weatherDot.className = `source-status ${weatherOk ? "good" : "warn"}`;
  const table = document.querySelector("[data-airport-table]");
  if (table) table.innerHTML = items.map(item => {
    const signal = signalFor(item);
    return `<tr class="interactive-row" data-flight-airport="${esc(item.item_id)}" tabindex="0"><td><span class="airport-code">${esc(item.item_id)}</span><span class="airport-name">${esc(item.item)}</span></td><td class="muted">${esc(item.region)}</td><td class="number"><strong>${fmt(pressureScore(item))}</strong></td><td>${changeCell(item)}</td><td class="number">${fmtMinutes(item.arrival_delay_minutes)}</td><td class="number">${fmtMinutes(item.departure_delay_minutes)}</td><td class="number">${fmt(item.aircraft_observed)}</td><td>${weatherCell(item.item_id)}</td><td><span class="signal-pill ${signal.className}"><span class="status-dot"></span>${signal.label}</span></td><td><button class="table-action" data-flight-button>View ${fmt(flightCountFor(item))}</button></td></tr>`;
  }).join("") || `<tr><td colspan="9" class="empty-state">No airport rows for the latest date.</td></tr>`;
  const moves = biggestMoves();
  const moveList = document.querySelector("[data-move-list]");
  if (moveList) moveList.innerHTML = moves.map((move, index) => {
    const hasPressure = move.pressureDelta !== 0;
    const value = hasPressure ? `${fmtSigned(move.pressureDelta)} pressure` : `${fmtSigned(move.activityDelta)} aircraft`;
    const cls = (hasPressure ? move.pressureDelta : move.activityDelta) > 0 ? "trend-up" : "trend-down";
    return `<div class="move-row"><span class="move-rank">0${index + 1}</span><div><strong>${esc(move.item_id)} / ${esc(move.item)}</strong><small>${hasPressure ? "FAA pressure score" : "OpenSky activity"} vs ${formatDate(state.previousDate)}</small></div><span class="move-value ${cls}">${value}</span></div>`;
  }).join("") || `<div class="empty-state">A second successful date is needed for day-over-day moves.</div>`;
}

function biggestMoves() {
  if (!state.previousDate) return [];
  return Object.values(state.current).map(item => {
    const old = state.previous[item.item_id] || {};
    const pressureDelta = pressureScore(item) - pressureScore(old);
    const activityDelta = (item.aircraft_observed || 0) - (old.aircraft_observed || 0);
    return { ...item, pressureDelta, activityDelta, move: Math.abs(pressureDelta) || Math.abs(activityDelta) };
  }).sort((a, b) => b.move - a.move || a.item_id.localeCompare(b.item_id)).slice(0, 5);
}

function setupBrowse() {
  const regions = [...new Set(Object.values(state.current).map(item => item.region).filter(Boolean))].sort();
  const regionSelect = document.querySelector("[data-region]");
  regions.forEach(region => regionSelect?.insertAdjacentHTML("beforeend", `<option value="${esc(region)}">${esc(region)}</option>`));
  document.querySelector("[data-search]")?.addEventListener("input", event => { state.browse.search = event.target.value.toLowerCase(); renderBrowse(); });
  document.querySelector("[data-region]")?.addEventListener("change", event => { state.browse.region = event.target.value; renderBrowse(); });
  document.querySelector("[data-signal-filter]")?.addEventListener("change", event => { state.browse.signal = event.target.value; renderBrowse(); });
  document.querySelector("[data-sort]")?.addEventListener("change", event => { state.browse.sort = event.target.value; renderBrowse(); });
  document.querySelector("[data-direction]")?.addEventListener("click", () => { state.browse.direction = state.browse.direction === "desc" ? "asc" : "desc"; renderBrowse(); });
  document.querySelector("[data-shortlist]")?.addEventListener("click", event => { state.browse.shortlist = !state.browse.shortlist; event.currentTarget.setAttribute("aria-pressed", state.browse.shortlist); renderBrowse(); });
  document.querySelector("[data-browse-table]")?.addEventListener("click", event => {
    const button = event.target.closest("[data-star]");
    if (!button) return;
    const id = button.dataset.star;
    if (state.shortlist.has(id)) state.shortlist.delete(id); else state.shortlist.add(id);
    localStorage.setItem("airport-pulse-shortlist", JSON.stringify([...state.shortlist]));
    renderBrowse();
  });
  renderBrowse();
}

function renderBrowse() {
  const { search, region, signal, sort, direction, shortlist } = state.browse;
  let items = Object.values(state.current).filter(item => {
    const signalInfo = signalFor(item);
    const searchMatch = !search || `${item.item} ${item.item_id} ${item.region}`.toLowerCase().includes(search);
    const regionMatch = region === "all" || item.region === region;
    const signalMatch = signal === "all" || (signal === "pressure" && pressureScore(item) >= 25) || (signal === "activity" && item.aircraft_observed > 0) || (signal === "clear" && pressureScore(item) < 25);
    return searchMatch && regionMatch && signalMatch && (!shortlist || state.shortlist.has(item.item_id));
  });
  items.sort((a, b) => {
    const first = sort === "pressure_score" ? pressureScore(a) : sort === "item" ? a.item.localeCompare(b.item) : (a[sort] || 0);
    const second = sort === "pressure_score" ? pressureScore(b) : sort === "item" ? b.item.localeCompare(a.item) : (b[sort] || 0);
    return sort === "item" ? (direction === "desc" ? second : first) : (direction === "desc" ? second - first : first - second);
  });
  setText("[data-browse-count]", `${items.length} airport${items.length === 1 ? "" : "s"}`);
  setText("[data-sort-label]", METRICS[sort] || sort);
  setText("[data-browse-date]", `${formatDate(state.latestDate)} snapshot`);
  setText("[data-direction]", direction === "desc" ? "↓" : "↑");
  const table = document.querySelector("[data-browse-table]");
  if (table) table.innerHTML = items.map(item => {
    const signalInfo = signalFor(item);
    return `<tr class="interactive-row" data-flight-airport="${esc(item.item_id)}" tabindex="0"><td><button class="star-button" data-star="${esc(item.item_id)}" aria-label="${state.shortlist.has(item.item_id) ? "Remove" : "Add"} ${esc(item.item_id)} ${state.shortlist.has(item.item_id) ? "from" : "to"} shortlist" aria-pressed="${state.shortlist.has(item.item_id)}">${state.shortlist.has(item.item_id) ? "★" : "☆"}</button></td><td><span class="airport-code">${esc(item.item_id)}</span><span class="airport-name">${esc(item.item)}</span></td><td class="muted">${esc(item.region)}</td><td class="number"><strong>${fmt(pressureScore(item))}</strong></td><td class="number">${fmtMinutes(item.arrival_delay_minutes)}</td><td class="number">${fmtMinutes(item.departure_delay_minutes)}</td><td class="number">${fmt(item.aircraft_observed)}</td><td class="number">${fmt(item.delay_events)}</td><td>${weatherCell(item.item_id)}</td><td><span class="signal-pill ${signalInfo.className}">${signalInfo.label}</span></td><td><button class="table-action" data-flight-button>View ${fmt(flightCountFor(item))}</button></td></tr>`;
  }).join("") || `<tr><td colspan="11" class="empty-state">No airports match those filters.</td></tr>`;
}

function setupTrends() {
  const metricSelect = document.querySelector("[data-metric]");
  Object.entries(METRICS).forEach(([key, label]) => metricSelect?.insertAdjacentHTML("beforeend", `<option value="${key}">${label}</option>`));
  const items = Object.values(state.current).sort((a, b) => a.item.localeCompare(b.item));
  state.selectedItems = new Set(items.slice(0, 5).map(item => item.item_id));
  const controls = document.querySelector("[data-item-controls]");
  if (controls) controls.innerHTML = items.map(item => `<label class="checkbox-chip"><input type="checkbox" value="${esc(item.item_id)}" ${state.selectedItems.has(item.item_id) ? "checked" : ""}>${esc(item.item_id)}</label>`).join("");
  metricSelect?.addEventListener("change", event => { state.metric = event.target.value; renderTrends(); });
  controls?.addEventListener("change", event => { if (event.target.type !== "checkbox") return; if (event.target.checked) state.selectedItems.add(event.target.value); else state.selectedItems.delete(event.target.value); renderTrends(); });
  renderTrends();
}

function renderTrends() {
  setText("[data-chart-title]", `${METRICS[state.metric]} over time`);
  setText("[data-trend-date]", `${state.dates.length} day${state.dates.length === 1 ? "" : "s"} in history / through ${formatDate(state.latestDate)}`);
  const selected = [...state.selectedItems];
  const series = selected.map((id, index) => ({ name: id, color: COLORS[index % COLORS.length], values: state.dates.map(date => number(combineRows(date)[id]?.[state.metric === "pressure_score" ? "pressure_score" : state.metric]) ?? (state.metric === "pressure_score" && combineRows(date)[id] ? pressureScore(combineRows(date)[id]) : null)) }));
  drawLineChart(document.querySelector("[data-main-chart]"), series, state.dates);
  const legend = document.querySelector("[data-main-legend]");
  if (legend) legend.innerHTML = series.map(item => `<span><i style="background:${item.color}"></i>${esc(item.name)}</span>`).join("");
  renderFindings();
}

function renderFindings() {
  const items = Object.values(state.current);
  const firstDate = state.dates[0];
  const snapshots = date => combineRows(date);
  const pressureChange = items.map(item => ({ label: item.item_id, value: pressureScore(item) - pressureScore(snapshots(firstDate)[item.item_id] || {}) })).sort((a, b) => Math.abs(b.value) - Math.abs(a.value));
  const busiest = items.map(item => ({ label: item.item_id, value: average(state.dates.map(date => snapshots(date)[item.item_id]?.aircraft_observed || 0)) })).sort((a, b) => b.value - a.value);
  const spread = items.map(item => { const values = state.dates.map(date => pressureScore(snapshots(date)[item.item_id] || {})); return { label: item.item_id, value: Math.max(...values) - Math.min(...values) }; }).sort((a, b) => b.value - a.value);
  const dayPressure = state.dates.map(date => ({ label: date.slice(5), value: Object.values(snapshots(date)).reduce((sum, item) => sum + pressureScore(item), 0) })).sort((a, b) => b.value - a.value);
  const delayWinner = pressureChange[0] || { label: "-", value: 0 };
  const activityWinner = busiest[0] || { label: "-", value: 0 };
  const spreadWinner = spread[0] || { label: "-", value: 0 };
  const dayWinner = dayPressure[0] || { label: "-", value: 0 };
  setText("[data-finding-title-delay]", `${delayWinner.label} moved ${delayWinner.value >= 0 ? "up" : "down"} the most`);
  setText("[data-finding-copy-delay]", `${delayWinner.label} changed by ${fmtSigned(delayWinner.value)} pressure points between ${formatDate(firstDate)} and ${formatDate(state.latestDate)}. The score adds delay minutes to weighted ground stops, ground-delay programs, closures, and event counts.`);
  setText("[data-finding-title-activity]", `${activityWinner.label} had the busiest airspace`);
  setText("[data-finding-copy-activity]", `${activityWinner.label} averaged ${fmt(activityWinner.value)} observed aircraft per recorded day. The average is calculated from OpenSky snapshots near the tracked airport.`);
  setText("[data-finding-title-spread]", `${spreadWinner.label} had the widest pressure range`);
  setText("[data-finding-copy-spread]", `${spreadWinner.label} covered ${fmt(spreadWinner.value)} pressure points from its lowest to highest day. A larger range means a more variable FAA event picture in this history.`);
  setText("[data-finding-title-day]", `${dayWinner.label} was the highest-pressure day`);
  setText("[data-finding-copy-day]", `The network totaled ${fmt(dayWinner.value)} pressure points on ${formatDate(state.dates.find(date => date.slice(5) === dayWinner.label) || state.latestDate)}. Each day is the sum of every tracked airport's pressure score.`);
  drawBars(document.querySelector("[data-finding-chart-delay]"), pressureChange.slice(0, 8));
  drawBars(document.querySelector("[data-finding-chart-activity]"), busiest.slice(0, 8));
  drawBars(document.querySelector("[data-finding-chart-spread]"), spread.slice(0, 8));
  drawBars(document.querySelector("[data-finding-chart-day]"), [...dayPressure].reverse());
}

function average(values) { return values.length ? values.reduce((sum, value) => sum + value, 0) / values.length : 0; }

function drawLineChart(canvas, series, labels) {
  if (!canvas) return;
  const { ctx, width, height } = chartContext(canvas, 300);
  const values = series.flatMap(item => item.values.filter(value => value !== null));
  const max = Math.max(1, ...values); const min = Math.min(0, ...values); const range = max - min || 1;
  const pad = { left: 43, right: 18, top: 16, bottom: 31 }; const plotWidth = width - pad.left - pad.right; const plotHeight = height - pad.top - pad.bottom;
  ctx.font = "10px Inter, sans-serif"; ctx.lineWidth = 1; ctx.strokeStyle = "#e6ece8"; ctx.fillStyle = "#82908e";
  for (let step = 0; step <= 4; step += 1) { const y = pad.top + plotHeight * step / 4; ctx.beginPath(); ctx.moveTo(pad.left, y); ctx.lineTo(width - pad.right, y); ctx.stroke(); ctx.fillText(fmt(max - range * step / 4), 2, y + 3); }
  labels.forEach((label, index) => { if (index === 0 || index === labels.length - 1 || index === Math.floor(labels.length / 2)) { const x = pad.left + (labels.length === 1 ? 0 : plotWidth * index / (labels.length - 1)); ctx.fillText(label.slice(5), x - 15, height - 8); } });
  series.forEach(item => {
    ctx.strokeStyle = item.color; ctx.lineWidth = 2.4; ctx.beginPath(); let started = false;
    item.values.forEach((value, index) => { if (value === null) { started = false; return; } const x = pad.left + (labels.length === 1 ? plotWidth / 2 : plotWidth * index / (labels.length - 1)); const y = pad.top + (max - value) / range * plotHeight; if (!started) ctx.moveTo(x, y); else ctx.lineTo(x, y); started = true; });
    ctx.stroke();
    item.values.forEach((value, index) => { if (value === null) return; const x = pad.left + (labels.length === 1 ? plotWidth / 2 : plotWidth * index / (labels.length - 1)); const y = pad.top + (max - value) / range * plotHeight; ctx.fillStyle = item.color; ctx.beginPath(); ctx.arc(x, y, 3, 0, Math.PI * 2); ctx.fill(); });
  });
}

function drawBars(canvas, entries) {
  if (!canvas) return;
  const { ctx, width, height } = chartContext(canvas, 120); const max = Math.max(1, ...entries.map(entry => Math.abs(entry.value))); const rowHeight = Math.min(20, (height - 8) / Math.max(1, entries.length));
  ctx.font = "10px Inter, sans-serif";
  entries.forEach((entry, index) => { const y = 5 + index * rowHeight; const barWidth = Math.abs(entry.value) / max * Math.max(50, width - 100); ctx.fillStyle = index === 0 ? "#0e8f86" : "#b8d9d3"; ctx.fillRect(55, y + 2, barWidth, Math.max(7, rowHeight - 7)); ctx.fillStyle = "#627171"; ctx.fillText(entry.label, 0, y + 11); ctx.fillText(fmt(entry.value), Math.min(width - 27, 61 + barWidth), y + 11); });
}

function chartContext(canvas, fallbackHeight) {
  const width = Math.max(300, Math.floor(canvas.getBoundingClientRect().width || 700)); const height = fallbackHeight; const scale = Math.min(window.devicePixelRatio || 1, 2); canvas.width = width * scale; canvas.height = height * scale; canvas.style.height = `${height}px`; const ctx = canvas.getContext("2d"); ctx.setTransform(scale, 0, 0, scale, 0, 0); ctx.clearRect(0, 0, width, height); return { ctx, width, height };
}

function showError(message) { document.querySelectorAll(".empty-state").forEach(element => { element.textContent = message; }); }

function registerServiceWorker() { if ("serviceWorker" in navigator && location.protocol !== "file:") navigator.serviceWorker.register("sw.js?version=9").catch(() => {}); }

function setupInstallPrompt() {
  let deferred;
  window.addEventListener("beforeinstallprompt", event => { event.preventDefault(); deferred = event; document.querySelectorAll("[data-install]").forEach(button => { button.hidden = false; button.onclick = async () => { deferred.prompt(); await deferred.userChoice; deferred = null; button.hidden = true; }; }); });
}
