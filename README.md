# U.S. Weather Data Tracker

[![Tests](https://github.com/jackcollins05/weather-data-tracker/actions/workflows/tests.yml/badge.svg)](https://github.com/jackcollins05/weather-data-tracker/actions/workflows/tests.yml)

This project records daily weather observations for 12 U.S. airport stations. A scheduled GitHub Actions workflow downloads public National Weather Service observation-history pages, saves the original HTML as compressed raw data, rebuilds a reproducible CSV history, publishes a JSON status file, and opens a dated GitHub Issue summarizing the run. The website reads the published history and status files in the browser.

- Repository: [github.com/jackcollins05/weather-data-tracker](https://github.com/jackcollins05/weather-data-tracker)
- Live website: [jackcollins05.github.io/weather-data-tracker](https://jackcollins05.github.io/weather-data-tracker/)

## Website

- **Today** (`index.html`) shows the latest available station readings, six measurement changes from the previous run, station collection counts and status, a map, and the most recent run information.
- **Browse** (`browse.html`) lets you search and filter stations, sort their measurements, and save starred stations in browser storage.
- **Trends** (`trends.html`) charts the six measurements across the saved history and calculates four findings from `data/history.csv`.

All three pages share navigation, styles, and the published data files. The manifest and service worker support installation and offline access to pages and data previously loaded by the browser.

## Sources and retained observations

Each source is an unauthenticated NWS HTML observation-history page at `https://forecast.weather.gov/data/obhistory/<STATION>.html`. The source reports multiple time observations. For each station and UTC collection date, the parser retains the **first usable row in the page's table**, meaning the first row with a date and time and at least one numeric measurement. The parser extracts all six supported measurements from that row. It does not retain every hourly row as a separate history record. The original downloaded HTML is preserved unchanged inside gzip files.

| Station ID | Station | Source page |
|---|---|---|
| KXNA | Northwest Arkansas | [NWS observation history](https://forecast.weather.gov/data/obhistory/KXNA.html) |
| KLIT | Little Rock | [NWS observation history](https://forecast.weather.gov/data/obhistory/KLIT.html) |
| KDFW | Dallas/Fort Worth | [NWS observation history](https://forecast.weather.gov/data/obhistory/KDFW.html) |
| KIAH | Houston | [NWS observation history](https://forecast.weather.gov/data/obhistory/KIAH.html) |
| KORD | Chicago O'Hare | [NWS observation history](https://forecast.weather.gov/data/obhistory/KORD.html) |
| KJFK | New York JFK | [NWS observation history](https://forecast.weather.gov/data/obhistory/KJFK.html) |
| KLAX | Los Angeles | [NWS observation history](https://forecast.weather.gov/data/obhistory/KLAX.html) |
| KDEN | Denver | [NWS observation history](https://forecast.weather.gov/data/obhistory/KDEN.html) |
| KMIA | Miami | [NWS observation history](https://forecast.weather.gov/data/obhistory/KMIA.html) |
| KSEA | Seattle | [NWS observation history](https://forecast.weather.gov/data/obhistory/KSEA.html) |
| KBOS | Boston | [NWS observation history](https://forecast.weather.gov/data/obhistory/KBOS.html) |
| KATL | Atlanta | [NWS observation history](https://forecast.weather.gov/data/obhistory/KATL.html) |

## Collection and history

The scheduled workflow has four UTC schedule entries: 09:17, 12:17, 15:47, and 19:47. Later scheduled entries skip collection when `data/status.json` already records a run for that UTC date. A manual workflow dispatch bypasses that scheduled-run guard. Workflow concurrency prevents overlapping daily runs. Each station request is handled independently. HTTP/network failures are reported in the run summary and source status, and a failed fetch does not create a raw file for that station. A run rebuilds history and status, publishes a date-titled GitHub Issue, and commits generated data files to the repository.

Raw pages are stored in the original HTML format compressed with gzip at:

```text
data/raw/YYYY-MM-DD/<STATION_ID>.html.gz
```

The date is the UTC date when the run starts. A same-day rerun removes that day's configured station files before saving the new fetch results, rebuilds the history, and updates the date's Issue. `days_with_success` counts distinct UTC date directories containing at least one configured raw station file.

`data/history.csv` is rebuilt from the dated raw files alone. Each successfully parsed station file contributes one row for its directory date and station ID. Rows are ordered by `date`, then `item_id`. Missing measurements are blank. The fixed columns are:

| Column | Meaning | Unit or format |
|---|---|---|
| `date` | UTC date assigned from the raw-file directory | `YYYY-MM-DD` |
| `item_id` | Stable NWS airport station identifier | Station ID, such as `KXNA` |
| `item` | Human-readable station name | Text |
| `source` | Source key identifying the observation-history dataset | `nws_obhistory` |
| `temperature_f` | Air temperature | Degrees Fahrenheit (°F) |
| `dew_point_f` | Dew-point temperature | Degrees Fahrenheit (°F) |
| `relative_humidity_pct` | Relative humidity | Percent (%) |
| `visibility_miles` | Visibility | Miles (mi) |
| `altimeter_inhg` | Altimeter pressure | Inches of mercury (inHg) |
| `sea_level_pressure_mb` | Sea-level pressure | Millibars (mb) |

`data/status.json` describes the latest run. It records the UTC `run_time`, earliest raw date (`first_run_date`), distinct raw-bearing dates (`days_with_success`), current run's parsed row count (`items`), appeared and disappeared item counts (`new_today` and `gone_today`), and one `sources` entry per station with its `name`, `ok` flag, and fetch `count`.

### Daily Issue movement rule

Each dated Issue represents a UTC run date, including a run with no usable station observations. The report compares the current run with the previous earlier dated Issue produced by this workflow, even when that earlier run had no successful observations. Temperature movement is calculated only for stations with usable observations in both runs and numeric temperatures in both history rows: `new temperature − old temperature` in °F. The report lists up to five stations ordered by the absolute size of the change, with ties ordered by station ID, and shows old temperature, new temperature, and signed change. Appeared and disappeared stations are reported only when the comparison confirms the change; a failed source in either run makes that station's change unconfirmed. A first successful observation date is the station baseline. A run with no usable observations gets a dated Issue that reports the failed or unusable sources and makes no appeared/disappeared claims.

The daily workflow creates or updates the Issue for the run date, then closes the previous earlier workflow-owned dated Issue when it is open. The current date's Issue stays open. A same-day rerun updates its existing Issue rather than creating a duplicate; if that dated Issue was closed, publishing reopens it.

## Rebuild history from raw data

From the repository root, run this command to build a temporary history file entirely from the compressed archive and fail if any raw file cannot be parsed:

```sh
uv run python -c "from weather_tracker.history import build_history; result = build_history('data/raw', '/tmp/weather-history-rebuilt.csv'); print(f'{len(result.rows)} rows, {len(result.errors)} errors'); raise SystemExit(bool(result.errors))"
```

To compare that file byte-for-byte with the committed history:

```sh
cmp data/history.csv /tmp/weather-history-rebuilt.csv
```

The rebuild command writes only to `/tmp`; it does not run collection or overwrite the committed history. `build_history(raw_root, output_path)` is implemented in `weather_tracker/history.py`.

## Tests

Python 3.12 is used by GitHub Actions. With `uv` installed, run the offline test suite from the repository root:

```sh
uv run pytest -q
```

The suite uses fixtures and mocks for source requests. GitHub Actions runs it on pushes and pull requests. The badge at the top links to the `Tests` workflow.

## Installability and offline use

The site includes `manifest.webmanifest`, PNG app icons, and `service-worker.js`. Its service worker caches the site shell and last-loaded data. Online data requests use the network first and use cached data if the request fails. After the site has loaded successfully while online, its pages and last cached history/status can be opened offline in a supported browser. Offline data can be stale. Clearing browser site data removes the saved copy.

## Limitations

- Each station contributes one parsed observation per UTC collection date, selected as the first usable row in the returned HTML page. It is not an hourly history.
- The source is one provider, the National Weather Service, with 12 station pages. It requires no login or API key.
- The retained historical measurements are in the units documented above. The current Trends page reports temperature shifts, temperature spreads and ranges, and average relative humidity.
- A failed HTTP fetch or an HTTP response with no usable observation creates no raw file for that station. The run reports the source as failed or unusable with count zero; other usable station responses are still retained. The history builder also reports malformed files it encounters in an existing raw archive and excludes them from history. For the daily workflow, malformed current responses are rejected before they are saved, so current source success counts reflect usable responses.
- The scheduled date guard skips later scheduled attempts after any run has recorded the current UTC date, including a partial run. A manual dispatch can rerun the day.
- Issue movement and appearance/disappearance comparisons cover only sources usable in both the current and previous dated runs. Failed or unusable sources are reported, and changes for those sources are explicitly unconfirmed. The Issue publisher identifies prior reports by its marker and dated title; this behavior is covered by offline tests, while a real failed-day and recovery cycle has not been verified here.
- Trends and the Today view use the available history and latest status. Incomplete collection days can affect comparisons; consult the source status shown on Today.

## Project files

| Path | Purpose |
|---|---|
| `.github/workflows/daily.yml` | Scheduled/manual collection, tests before collection, Issue publishing, and generated-data commits. |
| `.github/workflows/tests.yml` | Runs pytest on pushes and pull requests. |
| `.github/workflows/pages.yml` | Builds and deploys the static site to GitHub Pages. |
| `weather_tracker/sources.py` | Station IDs and display names. |
| `weather_tracker/fetch.py` | Public NWS HTML requests, per-station results, and gzip saving. |
| `weather_tracker/parser.py` | Extracts the first usable observation and six numeric measurements from source HTML. |
| `weather_tracker/history.py` | Defines CSV columns and rebuilds sorted history from raw files. |
| `weather_tracker/status.py` | Calculates and writes latest-run status. |
| `weather_tracker/daily.py` | Runs collection, replaces same-day station files, and rebuilds history/status. |
| `weather_tracker/report.py` | Formats the dated Issue, temperature moves, and appeared/disappeared station lists. |
| `weather_tracker/publish_issue.py` | Creates or updates the dated GitHub Issue and closes a prior Issue. |
| `tests/test_fetch.py` | Tests fetch behavior, request failures, and gzip storage with mocks. |
| `tests/test_parser.py` | Tests parsing source HTML into station measurements. |
| `tests/test_history.py` | Tests raw-only history construction and ordering. |
| `tests/test_daily.py` | Tests daily-run behavior and same-day replacement with temporary data. |
| `tests/test_report.py` | Tests movement and appearance/disappearance report calculations. |
| `tests/test_publish_issue.py` | Tests dated Issue creation, updates, and closure behavior. |
| `tests/test_site.py` | Tests page structure, local assets, and site contracts. |
| `tests/test_today.py` | Tests Today page status, measurements, and movement rendering data. |
| `index.html` | Today page. |
| `browse.html` | Browse and station shortlist page. |
| `trends.html` | Historical charts and findings page. |
| `js/common.js` | Shared station/metric definitions, loading, CSV parsing, formatting, and data helpers. |
| `js/today.js` | Today page rendering and observation movement view. |
| `js/today-data.js` | Today page status parsing, measurement deltas, and retained observation selection. |
| `js/browse.js` | Browse filters, numeric sorting, search, and saved stars. |
| `js/trends.js` | History-based time series and analytical findings. |
| `js/charts.js` | SVG chart rendering. |
| `js/weather-map.js` | Station map and map interactions on Today. |
| `css/styles.css` | Shared site layout, typography, colors, and responsive styles. |
| `css/today.css` | Today page-specific styles. |
| `assets/conus.svg` | Contiguous United States map illustration. |
| `assets/icon.svg` | Vector site icon. |
| `assets/icon-192.png`, `assets/icon-512.png` | Installable app icons referenced by the manifest. |
| `manifest.webmanifest` | App name, scope, start page, display mode, theme, and icons. |
| `service-worker.js` | Site-shell and last-loaded data caching for offline use. |
| `pyproject.toml` | Python project metadata, pytest configuration, and development dependency group. |
| `uv.lock` | Locked Python development dependency versions. |
| `.gitignore` | Files and local artifacts Git should ignore. |
| `data/history.csv` | Generated one-row-per-station-per-date history. |
| `data/status.json` | Generated latest-run and station status. |
| `data/raw/YYYY-MM-DD/<STATION_ID>.html.gz` | Generated compressed original NWS HTML response for each fetched station and UTC date. |

