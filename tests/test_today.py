"""Regression checks for Today run counts and measurement deltas."""

import json
import ctypes
import shutil
from pathlib import Path
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[1]


def evaluate_today_data(expression):
    source = (ROOT / "js/today-data.js").read_text()
    # Evaluate this pure helper module without importing the app or touching data.
    source = source.replace("export const ", "const ").replace("export function ", "function ")
    exports = "\nconst module = {MEASUREMENT_FIELDS, previousHistoryDate, measurementChanges, formatMeasurementChange};\n"
    program = source + exports + "(() => {" + expression + "})()"
    node = shutil.which("node")
    if node:
        # Popen keeps this test compatible with suites that forbid subprocess.run.
        with subprocess.Popen(
            [node, "-e", "process.stdout.write(JSON.stringify(eval(require('fs').readFileSync(0,'utf8'))))"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        ) as process:
            output, error = process.communicate(program, timeout=30)
            if process.returncode:
                raise AssertionError(error)
        return json.loads(output)
    if sys.platform != "darwin":
        raise AssertionError("Today calculations need Node.js or macOS JavaScriptCore")

    library = ctypes.CDLL("/System/Library/Frameworks/JavaScriptCore.framework/JavaScriptCore")
    pointer = ctypes.c_void_p
    signatures = {
        "JSGlobalContextCreate": ([pointer], pointer), "JSGlobalContextRelease": ([pointer], None),
        "JSStringCreateWithUTF8CString": ([ctypes.c_char_p], pointer), "JSStringRelease": ([pointer], None),
        "JSEvaluateScript": ([pointer, pointer, pointer, pointer, ctypes.c_int, ctypes.POINTER(pointer)], pointer),
        "JSValueToStringCopy": ([pointer, pointer, ctypes.POINTER(pointer)], pointer),
        "JSStringGetMaximumUTF8CStringSize": ([pointer], ctypes.c_size_t),
        "JSStringGetUTF8CString": ([pointer, ctypes.c_char_p, ctypes.c_size_t], ctypes.c_size_t),
    }
    for name, (arguments, result) in signatures.items():
        function = getattr(library, name)
        function.argtypes, function.restype = arguments, result
    context = library.JSGlobalContextCreate(None)
    script = library.JSStringCreateWithUTF8CString(
        ("JSON.stringify(eval(" + json.dumps(program) + ")); ").encode()
    )
    try:
        error = pointer()
        value = library.JSEvaluateScript(context, script, None, None, 1, ctypes.byref(error))
        if error.value:
            raise AssertionError("JavaScriptCore evaluation failed")
        text = library.JSValueToStringCopy(context, value, None)
        try:
            size = library.JSStringGetMaximumUTF8CStringSize(text)
            buffer = ctypes.create_string_buffer(size)
            library.JSStringGetUTF8CString(text, buffer, size)
            return json.loads(buffer.value.decode())
        finally:
            library.JSStringRelease(text)
    finally:
        library.JSStringRelease(script)
        library.JSGlobalContextRelease(context)


def test_today_uses_all_four_latest_run_status_counts_and_source_counts():
    page = (ROOT / "index.html").read_text()
    script = (ROOT / "js/today.js").read_text()
    for element_id in (
        "days-with-success",
        "latest-item-count",
        "new-today-count",
        "gone-today-count",
    ):
        assert f'id="{element_id}"' in page
    for field in ("days_with_success", "items", "new_today", "gone_today"):
        assert f"status?.{field}" in script
    assert "source.count" in script
    assert "Count unavailable" in script


def test_complete_observations_calculate_all_six_changes_and_units():
    result = evaluate_today_data("""
const previous = {
  temperature_f: 50, dew_point_f: 40, relative_humidity_pct: 60,
  visibility_miles: 5, altimeter_inhg: 29.9, sea_level_pressure_mb: 1010
};
const current = {
  temperature_f: 51.2, dew_point_f: 38.5, relative_humidity_pct: 62.3,
  visibility_miles: 5.25, altimeter_inhg: 29.86, sea_level_pressure_mb: 1012
};
const changes = module.measurementChanges(current, previous);
return module.MEASUREMENT_FIELDS.map(field => [
  changes[field.key], module.formatMeasurementChange(changes[field.key], field)
]);
""")
    assert [item[1] for item in result] == [
        "+1.2 °F", "−1.5 °F", "+2.3 pp", "+0.25 mi", "−0.04 inHg", "+2.0 mb",
    ]
    assert [item[0] for item in result] == pytest.approx([1.2, -1.5, 2.3, 0.25, -0.04, 2])


def test_missing_current_or_previous_measurements_are_unavailable():
    result = evaluate_today_data("""
const current = {
  temperature_f: 51, dew_point_f: 41, relative_humidity_pct: 61,
  visibility_miles: 5, altimeter_inhg: null, sea_level_pressure_mb: 1011
};
const previous = {
  temperature_f: null, dew_point_f: 40, relative_humidity_pct: 60,
  visibility_miles: 4, altimeter_inhg: 29.8, sea_level_pressure_mb: undefined
};
const changes = module.measurementChanges(current, previous);
return module.MEASUREMENT_FIELDS.map(field => module.formatMeasurementChange(changes[field.key], field));
""")
    assert result == [
        "Unavailable",
        "+1.0 °F",
        "+1.0 pp",
        "+1.00 mi",
        "Unavailable",
        "Unavailable",
    ]


def test_partial_day_uses_status_date_and_marks_retained_rows_as_older():
    result = evaluate_today_data("""
const history = [
  {date: '2026-12-01', item_id: 'KXNA'},
  {date: '2026-12-02', item_id: 'KXNA'},
  {date: '2026-12-02', item_id: 'KLIT', temperature_f: 42, dew_point_f: 38,
   relative_humidity_pct: 80, visibility_miles: 10, altimeter_inhg: 30,
   sea_level_pressure_mb: 1015}
];
const runDate = '2026-12-03';
const older = history.find(row => row.item_id === 'KLIT');
const missingStationChanges = module.measurementChanges(undefined, older);
return {
  previous: module.previousHistoryDate(history, runDate),
  currentStations: history.filter(row => row.date === runDate).map(row => row.item_id),
  retainedDate: older.date,
  missingStationDeltas: module.MEASUREMENT_FIELDS.map(field =>
    module.formatMeasurementChange(missingStationChanges[field.key], field))
};
""")
    assert result == {
        "previous": "2026-12-02",
        "currentStations": [],
        "retainedDate": "2026-12-02",
        "missingStationDeltas": ["Unavailable"] * 6,
    }


def test_zero_change_is_available_and_prior_date_precedes_run_date():
    result = evaluate_today_data("""
const date = module.previousHistoryDate([
  {date: '2026-12-01'}, {date: '2026-12-03'}, {date: '2026-12-04'}
], '2026-12-04');
const change = module.measurementChanges(
  {temperature_f: 50}, {temperature_f: 50}
).temperature_f;
return [date, module.formatMeasurementChange(change, module.MEASUREMENT_FIELDS[0])];
""")
    assert result == ["2026-12-03", "0.0 °F"]
