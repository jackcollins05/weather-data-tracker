export const MEASUREMENT_FIELDS = [
  { key: "temperature_f", label: "Temperature change", digits: 1, unit: "°F" },
  { key: "dew_point_f", label: "Dew point change", digits: 1, unit: "°F" },
  { key: "relative_humidity_pct", label: "Humidity change", digits: 1, unit: "pp" },
  { key: "visibility_miles", label: "Visibility change", digits: 2, unit: "mi" },
  { key: "altimeter_inhg", label: "Altimeter change", digits: 2, unit: "inHg" },
  { key: "sea_level_pressure_mb", label: "Sea-level pressure change", digits: 1, unit: "mb" },
];

export function previousHistoryDate(history, runDate) {
  return [...new Set(history.map((row) => row.date).filter((date) => date < runDate))]
    .sort()
    .at(-1) ?? null;
}

export function measurementChanges(current, previous) {
  return Object.fromEntries(MEASUREMENT_FIELDS.map(({ key }) => {
    const currentValue = current?.[key];
    const previousValue = previous?.[key];
    const change = Number.isFinite(currentValue) && Number.isFinite(previousValue)
      ? currentValue - previousValue
      : null;
    return [key, change];
  }));
}

export function formatMeasurementChange(value, field) {
  if (!Number.isFinite(value)) return "Unavailable";
  const amount = new Intl.NumberFormat("en-US", {
    maximumFractionDigits: field.digits,
    minimumFractionDigits: field.digits,
  }).format(Math.abs(value));
  const sign = value > 0 ? "+" : value < 0 ? "−" : "";
  return `${sign}${amount} ${field.unit}`;
}
