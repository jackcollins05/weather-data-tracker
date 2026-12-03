import json
from pathlib import Path
from subprocess import CompletedProcess

import pytest

from weather_tracker.publish_issue import (
    GitHubIssueError,
    _find_previous_report_issue,
    _successful_raw_sources,
    publish_report,
)
from weather_tracker.report import ISSUE_MARKER, build_issue_report
from weather_tracker.sources import STATIONS


def row(day, station_id, temperature):
    return {"date": day, "item_id": station_id, "item": station_id,
            "temperature_f": temperature}


def test_existing_dated_issue_is_updated_and_only_previous_marked_issue_closes():
    report = build_issue_report([
        row("2026-11-17", "KXNA", "41"), row("2026-11-18", "KXNA", "45")
    ])
    calls = []
    bodies = []

    def runner(args, **kwargs):
        calls.append(args)
        if args[1:3] == ["issue", "list"]:
            day = args[args.index("--search") + 1].split()[0]
            issues = (
                [{"number": 12, "title": day, "body": ISSUE_MARKER, "state": "OPEN"},
                 {"number": 99, "title": day, "body": "unrelated", "state": "OPEN"}]
                if day == "2026-11-18" else
                [{"number": 11, "title": day, "body": ISSUE_MARKER, "state": "OPEN"},
                 {"number": 98, "title": day, "body": "unrelated", "state": "OPEN"}]
            )
            return CompletedProcess(args, 0, json.dumps(issues), "")
        if "--body-file" in args:
            bodies.append(Path(args[args.index("--body-file") + 1]).read_text())
        return CompletedProcess(args, 0, "", "")

    result = publish_report(report, runner)

    assert result == {"date": "2026-11-18", "action": "updated", "closed_previous": 11}
    assert bodies == [report.body]
    assert [call[1:3] for call in calls] == [
        ["issue", "list"], ["issue", "edit"],
        ["issue", "list"], ["issue", "close"],
    ]
    assert calls[1][3] == "12"
    assert calls[-1][3] == "11"


def test_create_issue_when_missing_and_keep_unrelated_issue_open():
    report = build_issue_report([row("2026-11-17", "KXNA", "41")])
    calls = []

    def runner(args, **kwargs):
        calls.append(args)
        if args[1:3] == ["issue", "list"]:
            return CompletedProcess(args, 0, json.dumps([
                {"number": 90, "title": report.title, "body": "unrelated", "state": "OPEN"}
            ]), "")
        return CompletedProcess(args, 0, "https://github.com/example/issues/1\n", "")

    result = publish_report(report, runner)
    assert result["action"] == "created"
    assert result["closed_previous"] is None
    assert any(call[1:3] == ["issue", "create"] for call in calls)
    assert not any(call[1:3] == ["issue", "close"] for call in calls)


def test_gh_error_includes_exit_code_and_redacts_token(monkeypatch):
    monkeypatch.setenv("GH_TOKEN", "secret-test-token")
    report = build_issue_report([row("2026-11-17", "KXNA", "41")])

    def runner(args, **kwargs):
        return CompletedProcess(args, 4, "", "authentication secret-test-token failed")

    with pytest.raises(GitHubIssueError, match="gh issue list exited 4") as error:
        publish_report(report, runner)
    assert "secret-test-token" not in str(error.value)
    assert "[redacted]" in str(error.value)


def test_failed_day_closes_previous_dated_issue_and_rerun_updates_one_issue():
    report = build_issue_report(
        [row("2026-11-16", "KXNA", "41")],
        "2026-11-18",
        sources=[{"name": station_id, "ok": False, "count": 0} for station_id in STATIONS],
        previous_run_date="2026-11-17",
        previous_successful_sources=set(),
    )
    issues = {
        16: {"number": 16, "title": "2026-11-16", "body": ISSUE_MARKER, "state": "OPEN"},
        17: {"number": 17, "title": "2026-11-17", "body": ISSUE_MARKER, "state": "OPEN"},
        90: {"number": 90, "title": "2026-11-17", "body": "unrelated", "state": "OPEN"},
    }
    calls = []
    next_number = 18

    def runner(args, **kwargs):
        nonlocal next_number
        calls.append(args)
        if args[1:3] == ["issue", "list"]:
            day = args[args.index("--search") + 1].split()[0]
            found = [issue for issue in issues.values() if issue["title"] == day]
            return CompletedProcess(args, 0, json.dumps(found), "")
        if args[1:3] == ["issue", "create"]:
            body = Path(args[args.index("--body-file") + 1]).read_text()
            issue = {"number": next_number, "title": args[args.index("--title") + 1],
                     "body": body, "state": "OPEN"}
            issues[next_number] = issue
            next_number += 1
            return CompletedProcess(args, 0, "created", "")
        if args[1:3] == ["issue", "edit"]:
            issues[int(args[3])]["body"] = Path(args[args.index("--body-file") + 1]).read_text()
        elif args[1:3] == ["issue", "close"]:
            issues[int(args[3])]["state"] = "CLOSED"
        elif args[1:3] == ["issue", "reopen"]:
            issues[int(args[3])]["state"] = "OPEN"
        return CompletedProcess(args, 0, "", "")

    first = publish_report(report, runner)
    second = publish_report(report, runner)
    issues[18]["state"] = "CLOSED"
    third = publish_report(report, runner)

    assert report.previous_successful_date == "2026-11-16"
    assert first == {"date": "2026-11-18", "action": "created", "closed_previous": 17}
    assert second == {"date": "2026-11-18", "action": "updated", "closed_previous": None}
    assert third == {"date": "2026-11-18", "action": "updated", "closed_previous": None}
    assert len([call for call in calls if call[1:3] == ["issue", "create"]]) == 1
    assert issues[17]["state"] == "CLOSED"
    assert issues[16]["state"] == "OPEN"
    assert issues[90]["state"] == "OPEN"
    assert issues[18]["state"] == "OPEN"
    assert "No usable observations were available" in issues[18]["body"]


def test_previous_issue_lookup_uses_latest_prior_owned_dated_issue():
    def runner(args, **kwargs):
        return CompletedProcess(args, 0, json.dumps([
            {"number": 5, "title": "2026-11-16", "body": ISSUE_MARKER, "state": "CLOSED"},
            {"number": 8, "title": "2026-11-17", "body": ISSUE_MARKER, "state": "OPEN"},
            {"number": 9, "title": "2026-11-18", "body": ISSUE_MARKER, "state": "OPEN"},
            {"number": 99, "title": "2026-11-17", "body": "unrelated", "state": "OPEN"},
        ]), "")

    issue = _find_previous_report_issue("2026-11-18", runner)
    assert issue["number"] == 8


def test_previous_successful_sources_come_only_from_that_days_raw_files(tmp_path):
    raw_day = tmp_path / "raw" / "2026-11-17"
    raw_day.mkdir(parents=True)
    (raw_day / "KXNA.html.gz").touch()
    (raw_day / "KLIT.html.gz").touch()
    (raw_day / "XXXX.html.gz").touch()

    assert _successful_raw_sources(tmp_path / "raw", "2026-11-17") == {"KXNA", "KLIT"}
    assert _successful_raw_sources(tmp_path / "raw", "2026-11-18") == set()
