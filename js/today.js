import { initMap } from "./weather-map.js";
import { formatMeasurementChange, MEASUREMENT_FIELDS, measurementChanges, previousHistoryDate } from "./today-data.js";
import {
  STATIONS, create, formatDelta, formatMetric, formatNumber, formatRunTime,
  latestByStation, latestDates, loadData, registerServiceWorker,
  rowsOn, showDataMessage, temperatureMoves,
} from "./common.js";

registerServiceWorker();

function renderCounts(status) {
  document.getElementById("last-run").textContent = formatRunTime(status?.run_time);
  document.getElementById("days-with-success").textContent = formatNumber(status?.days_with_success);
  document.getElementById("latest-item-count").textContent = formatNumber(status?.items);
  document.getElementById("new-today-count").textContent = formatNumber(status?.new_today);
  document.getElementById("gone-today-count").textContent = formatNumber(status?.gone_today);
  const ok = (status?.sources || []).filter(source => source.ok).length;
  document.getElementById("health-summary").textContent = status ? `${ok} / ${STATIONS.length} sources reporting · NWS observation pages` : "Collection status unavailable";
}

function renderSources(status) {
  const container = document.getElementById("source-status");
  container.replaceChildren();
  const sourceMap = new Map((status?.sources || []).map((source) => [source.name, source]));
  for (const station of STATIONS) {
    const source = sourceMap.get(station.id);
    const chip = create("div", "source-chip");
    chip.title = `${station.name}: ${source ? source.ok ? "fetched" : "fetch failed" : "no run yet"}`;
    chip.append(create("span", `status-dot ${source ? source.ok ? "ok" : "bad" : ""}`),
      create("strong", "", station.id), create("span", "", source ? source.ok ? "Healthy" : "Failed" : "Unknown"),
      create("span", "source-count", source ? `Count ${formatNumber(source.count)}` : "Count unavailable"));
    container.append(chip);
  }
}

function renderMoves(history) {
  const container = document.getElementById("biggest-moves");
  const context = document.getElementById("moves-context");
  const { latest, previous } = latestDates(history);
  const moves = temperatureMoves(history).slice(0, 5);
  container.replaceChildren();
  container.classList.remove("empty-state");
  context.textContent = previous
    ? `Largest temperature changes · ${previous} to ${latest}`
    : "Temperature moves appear after two successful observation dates.";
  if (!moves.length) {
    container.append(create("p", "empty-state", previous ? "No comparable temperature readings yet." : "Waiting for a second observation date."));
    return;
  }
  moves.forEach((move, index) => {
    const row = create("button", "move-row");
    row.type = "button"; row.dataset.station = move.id;
    const station = create("div");
    station.append(create("b", "move-code", move.id),
      create("span", "move-city", move.name));
    row.append(create("span", "move-rank", String(index + 1).padStart(2, "0")), station,
      create("span", move.change > 0 ? "positive" : "negative", formatDelta(move.change)));
    container.append(row);
  });
}

function renderTable(history, status) {
  const runDate = status?.run_time ? status.run_time.slice(0, 10) : null;
  const latest = runDate;
  const previous = runDate ? previousHistoryDate(history, runDate) : null;
  const latestRows = latestByStation(history);
  const todayRows = rowsOn(history, runDate);
  const priorRows = rowsOn(history, previous);
  const body = document.getElementById("today-table");
  document.getElementById("latest-date").textContent = latest ? `12 airport stations · Observations for ${latest}` : "No observation date yet";
  document.getElementById("table-date").textContent = latest ? `${latest} · UTC` : "NO DATA YET";
  body.replaceChildren();
  for (const station of STATIONS) {
    const row = latestRows.get(station.id);
    const current = todayRows.get(station.id);
    const previousRow = priorRows.get(station.id);
    const changes = measurementChanges(current, previousRow);
    const tr = create("tr");
    tr.dataset.station = station.id;
    const name = create("td");
    name.append(create("button", "station-code", station.id), create("span", "station-city", station.name));
    const asOf = create("td", "", row?.date || "—");
    if (row && row.date !== latest) asOf.append(create("span", "stale", "OLDER"));
    tr.append(name, asOf);
    const values = MEASUREMENT_FIELDS.flatMap((field) => [
        field.key === "relative_humidity_pct" && row?.[field.key] != null
          ? `${formatMetric(row[field.key], field.key)}%`
          : formatMetric(row?.[field.key], field.key),
        formatMeasurementChange(changes[field.key], field),
      ]);
    values.forEach((value, index) => {
      const cell = create("td", `num ${index === 0 ? "value-main" : ""}`, value);
      const isChange = index % 2 === 1;
      if (isChange) {
        const measurementIndex = Math.floor(index / 2);
        const change = changes[MEASUREMENT_FIELDS[measurementIndex].key];
        if (Number.isFinite(change)) cell.classList.add(change > 0 ? "positive" : change < 0 ? "negative" : "zero");
      }
      tr.append(cell);
    });
    body.append(tr);
  }
}

loadData().then((data) => {
  showDataMessage(data);
  renderCounts(data.status);
  renderSources(data.status);
  renderMoves(data.history);
  renderTable(data.history, data.status);
  initMap(data);
}).catch(() => {
  document.getElementById("data-message").textContent = "Observation data could not be loaded. Try again when a connection is available.";
});
