"""Build deterministic daily GitHub issue content from history rows."""

from dataclasses import dataclass
from decimal import Decimal

from weather_tracker.sources import STATIONS


ISSUE_MARKER = "<!-- weather-data-tracker:daily-report -->"


@dataclass(frozen=True)
class TemperatureMove:
    item_id: str
    item: str
    old: Decimal
    new: Decimal
    change: Decimal


@dataclass(frozen=True)
class IssueReport:
    title: str
    body: str
    latest_successful_date: str | None
    previous_successful_date: str | None
    previous_run_date: str | None
    moves: tuple[TemperatureMove, ...]
    appeared: tuple[str, ...]
    gone: tuple[str, ...]
    failed_sources: tuple[str, ...]
    previous_failed_sources: tuple[str, ...]


def _temperature(row: dict) -> Decimal | None:
    value = row.get("temperature_f")
    return None if value is None or value == "" else Decimal(str(value))


def _station_list(rows: dict[str, dict]) -> list[str]:
    return [f"- {rows[item_id]['item']} ({item_id})" for item_id in sorted(rows)]


def build_issue_report(
    history_rows: list[dict],
    report_date: str | None = None,
    *,
    sources: list[dict] | None = None,
    previous_run_date: str | None = None,
    previous_successful_sources: set[str] | None = None,
) -> IssueReport:
    """Build a dated report, separating confirmed changes from source gaps."""
    dates = sorted({row["date"] for row in history_rows})
    if report_date is None:
        if not dates:
            raise ValueError("report_date is required when history has no rows")
        report_date = dates[-1]

    eligible_dates = [day for day in dates if day <= report_date]
    latest_successful_date = eligible_dates[-1] if eligible_dates else None
    earlier_dates = [day for day in dates if day < report_date]
    previous_successful_date = earlier_dates[-1] if earlier_dates else None

    current = {row["item_id"]: row for row in history_rows if row["date"] == report_date}
    if sources is None:
        current_success = set(current)
    else:
        current_success = {source["name"] for source in sources if source.get("ok")}
        current = {key: row for key, row in current.items() if key in current_success}
    failed_sources = tuple(sorted(set(STATIONS) - current_success)) if sources is not None else ()

    has_run_context = previous_run_date is not None or previous_successful_sources is not None
    if not has_run_context:
        previous_run_date = previous_successful_date
    if previous_successful_sources is None:
        previous_success = {
            row["item_id"] for row in history_rows
            if previous_run_date and row["date"] == previous_run_date
        }
    else:
        previous_success = set(previous_successful_sources)
    previous_failed_sources = (
        tuple(sorted(set(STATIONS) - previous_success))
        if previous_run_date and previous_successful_sources is not None else ()
    )

    previous = {
        row["item_id"]: row for row in history_rows
        if previous_run_date and row["date"] == previous_run_date
        and row["item_id"] in previous_success
    }
    source_status_known = sources is not None or previous_successful_sources is not None
    comparable_sources = current_success & previous_success
    if source_status_known:
        comparable_current = {key: row for key, row in current.items() if key in comparable_sources}
        comparable_previous = {key: row for key, row in previous.items() if key in comparable_sources}
    else:
        comparable_current = current
        comparable_previous = previous

    first_successful_run = (
        previous_run_date is None and previous_successful_date is None and bool(current)
    )
    if not current:
        appeared = gone = ()
    elif first_successful_run:
        appeared = tuple(sorted(current))
        gone = ()
    else:
        appeared = tuple(sorted(comparable_current.keys() - comparable_previous.keys()))
        gone = tuple(sorted(comparable_previous.keys() - comparable_current.keys()))

    moves = []
    for item_id in comparable_current.keys() & comparable_previous.keys():
        old = _temperature(comparable_previous[item_id])
        new = _temperature(comparable_current[item_id])
        if old is not None and new is not None:
            moves.append(TemperatureMove(
                item_id, comparable_current[item_id]["item"], old, new, new - old
            ))
    moves.sort(key=lambda move: (-abs(move.change), move.item_id))
    moves = tuple(moves[:5])

    body = [ISSUE_MARKER, f"## Observations for {report_date}", ""]
    if previous_run_date:
        body.append(f"Compared with previous dated run: {previous_run_date}.")
    elif first_successful_run:
        body.append(f"First successful observation date: {report_date}.")
    elif previous_successful_date:
        body.extend([
            "No previous dated issue was available to identify the previous run.",
            f"Most recent successful observation date: {previous_successful_date}.",
        ])

    body.extend(["", "### Source results"])
    if sources is None:
        body.append(f"Usable observations: {len(current_success)}.")
        body.append("Per-source result details were not supplied.")
    else:
        body.append(f"Sources with usable observations: {', '.join(sorted(current_success)) or 'None'}.")
    body.append(f"Failed or unusable sources: {', '.join(failed_sources) or 'None'}.")
    if not current:
        body.append("No successful observations for this UTC date.")
        body.append("No usable observations were available for this UTC date.")
        if previous_run_date:
            body.append(
                "No appeared or disappeared items are confirmed because this run had no usable data."
            )
    if latest_successful_date:
        body.append(f"Most recent successful observation date: {latest_successful_date}.")
    if previous_run_date and previous_failed_sources:
        body.append(
            "Previous-run sources without usable observations: "
            f"{', '.join(previous_failed_sources)}. Changes for those sources are unconfirmed."
        )
    if previous_run_date:
        unconfirmed = sorted((current_success | previous_success) - comparable_sources)
        if unconfirmed:
            body.append(
                "Changes not determined because a source failed in one of the compared runs: "
                f"{', '.join(unconfirmed)}."
            )
    elif current_success and previous_successful_date and not previous_run_date:
        body.append("Changes are unconfirmed because the previous dated run could not be identified.")

    body.extend(["", "### Appeared stations"])
    body.extend(_station_list({key: current[key] for key in appeared}) or ["None confirmed."])
    body.extend(["", "### Disappeared stations"])
    body.extend(_station_list({key: previous[key] for key in gone}) or ["None confirmed."])
    body.extend([
        "", "### Largest temperature moves", "",
        "| Station | Old (°F) | New (°F) | Change (°F) |",
        "| --- | ---: | ---: | ---: |",
    ])
    if moves:
        for move in moves:
            body.append(
                f"| {move.item} ({move.item_id}) | {move.old:g} | {move.new:g} | "
                f"{move.change:+g} |"
            )
    else:
        body.append("| No comparable temperatures | — | — | — |")

    if current:
        latest_successful_date = report_date
    return IssueReport(
        title=report_date,
        body="\n".join(body) + "\n",
        latest_successful_date=latest_successful_date,
        previous_successful_date=previous_successful_date,
        previous_run_date=previous_run_date,
        moves=moves,
        appeared=appeared,
        gone=gone,
        failed_sources=failed_sources,
        previous_failed_sources=previous_failed_sources,
    )
