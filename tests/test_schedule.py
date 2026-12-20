from datetime import datetime, timedelta, timezone

import pytest

from scrapeflow.schedule import CronExpression, Scheduler, SingleInstance, cron_lines, systemd_units, windows_task


def nxt(expr, start):
    return CronExpression(expr).next_after(datetime.fromisoformat(start)).isoformat(timespec="minutes")


@pytest.mark.parametrize("expr,start,expected", [
    ("*/15 * * * *", "2026-12-20T10:07", "2026-12-20T10:15"),
    ("*/15 * * * *", "2026-12-20T10:45", "2026-12-20T11:00"),
    ("0 7 * * *", "2026-12-20T07:00", "2026-12-21T07:00"),
    ("30 8 * * mon-fri", "2026-12-19T09:00", "2026-12-21T08:30"),  # Saturday -> Monday
    ("0 0 1 * *", "2026-12-15T00:00", "2027-01-01T00:00"),
    ("0 12 29 feb *", "2026-03-01T00:00", "2028-02-29T12:00"),
    ("@weekly", "2026-12-20T00:00", "2026-12-27T00:00"),  # 20 Dec 2026 is a Sunday
    ("@hourly", "2026-12-20T10:59", "2026-12-20T11:00"),
    ("0 9 13 * 5", "2026-12-14T00:00", "2026-12-18T09:00"),  # day 13 OR Friday
    ("0 0 * * 7", "2026-12-21T00:00", "2026-12-27T00:00"),  # 7 = Sunday
    ("10-40/10 6 * jan,jul *", "2026-12-20T00:00", "2027-01-01T06:10"),
])
def test_next_after(expr, start, expected):
    assert nxt(expr, start) == expected


def test_next_after_keeps_timezone():
    tz = timezone(timedelta(hours=3))
    result = CronExpression("0 6 * * *").next_after(datetime(2026, 12, 20, 7, 0, tzinfo=tz))
    assert result == datetime(2026, 12, 21, 6, 0, tzinfo=tz)


@pytest.mark.parametrize("bad", ["", "* * * *", "61 * * * *", "* 24 * * *", "* * 0 * *", "*/0 * * * *",
                                 "5-1 * * * *", "* * * foo *", "@sometimes", "a b c d e"])
def test_bad_expressions(bad):
    with pytest.raises(ValueError):
        CronExpression(bad)


def test_matches():
    c = CronExpression("0 7 * * 1")
    assert c.matches(datetime(2026, 12, 21, 7, 0))
    assert not c.matches(datetime(2026, 12, 22, 7, 0))


def test_scheduler_runs_due_jobs_once_and_survives_errors():
    clock = [datetime(2026, 12, 20, 6, 59, tzinfo=timezone.utc)]
    ran = []

    def run(name):
        ran.append((name, clock[0].strftime("%H:%M")))
        if name == "broken":
            raise RuntimeError("boom")

    s = Scheduler({"daily": "0 7 * * *", "broken": "*/30 * * * *"}, run, now=lambda: clock[0])
    assert s.run_pending() == []
    clock[0] = datetime(2026, 12, 20, 7, 0, 30, tzinfo=timezone.utc)
    assert sorted(s.run_pending()) == ["broken", "daily"]
    assert s.run_pending() == []  # not twice in the same minute
    assert s.next_runs["daily"].isoformat() == "2026-12-21T07:00:00+00:00"
    assert s.next_runs["broken"].isoformat() == "2026-12-20T07:30:00+00:00"
    # a long sleep: the missed runs are not replayed one by one
    clock[0] = datetime(2026, 12, 20, 12, 5, tzinfo=timezone.utc)
    assert s.run_pending() == ["broken"]
    assert s.next_runs["broken"].isoformat() == "2026-12-20T12:30:00+00:00"


def test_scheduler_needs_schedules():
    with pytest.raises(ValueError):
        Scheduler({}, lambda n: None)


def test_single_instance(tmp_path):
    lock = tmp_path / "x.lock"
    with SingleInstance(lock):
        with pytest.raises(RuntimeError):
            with SingleInstance(lock):
                pass
    with SingleInstance(lock):  # released
        pass


def test_snippets(tmp_path):
    project = tmp_path / "my project.yml"
    cron = cron_lines(project, {"books": "@daily", "news": "*/30 * * * *"}, tmp_path / "log.txt")
    assert "0 0 * * * cd " in cron and "--job books" in cron and "'" in cron  # path with a space is quoted
    assert "*/30 * * * *" in cron and ">> " in cron
    assert "ExecStart=" in systemd_units(project) and "schedule" in systemd_units(project)
    assert "schtasks /Create" in windows_task(project)
