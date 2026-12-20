"""Cron expressions, the built-in scheduler and snippets for system schedulers."""

from __future__ import annotations

import logging
import os
import shlex
import signal
import sys
import threading
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable, Dict, List, Optional, Set, Tuple

log = logging.getLogger("scrapeflow.schedule")

MACROS = {
    "@yearly": "0 0 1 1 *",
    "@annually": "0 0 1 1 *",
    "@monthly": "0 0 1 * *",
    "@weekly": "0 0 * * 0",
    "@daily": "0 0 * * *",
    "@midnight": "0 0 * * *",
    "@hourly": "0 * * * *",
}
MONTHS = {m: i for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)}
DAYS = {d: i for i, d in enumerate("sun mon tue wed thu fri sat".split())}


def _parse_field(text: str, low: int, high: int, names: Dict[str, int], what: str) -> Tuple[Set[int], bool]:
    """Values allowed by one cron field, and whether the field was a bare '*'."""
    values: Set[int] = set()
    text = text.lower()
    star = text in ("*", "?")

    def number(token: str) -> int:
        if token in names:
            return names[token]
        if not token.isdigit():
            raise ValueError(f"{what}: {token!r} is not a number")
        return int(token)

    for part in text.split(","):
        if not part:
            raise ValueError(f"{what}: empty value")
        step = 1
        if "/" in part:
            part, step_text = part.split("/", 1)
            if not step_text.isdigit() or int(step_text) == 0:
                raise ValueError(f"{what}: bad step {step_text!r}")
            step = int(step_text)
        if part in ("*", "?"):
            start, end = low, high
        elif "-" in part:
            a, b = part.split("-", 1)
            start, end = number(a), number(b)
        else:
            start = number(part)
            end = high if step > 1 else start
        if not (low <= start <= high and low <= end <= high) or start > end:
            raise ValueError(f"{what}: {part!r} is outside {low}-{high}")
        values.update(range(start, end + 1, step))
    return values, star


class CronExpression:
    """A standard five-field cron expression: minute hour day-of-month month day-of-week.

    Supports ``*``, lists (``1,15``), ranges (``1-5``), steps (``*/15``, ``10-40/10``), month and
    day names (``jan``, ``mon-fri``) and the macros ``@hourly``, ``@daily``, ``@weekly``,
    ``@monthly`` and ``@yearly``. As in cron, when both day fields are restricted a day matches
    if either of them does.
    """

    def __init__(self, expression: str):
        self.expression = expression.strip()
        text = MACROS.get(self.expression.lower(), self.expression)
        parts = text.split()
        if len(parts) != 5:
            raise ValueError(f"{expression!r} must have 5 fields (minute hour day month weekday) or be a macro such as @daily")
        self.minutes, _ = _parse_field(parts[0], 0, 59, {}, "minute")
        self.hours, _ = _parse_field(parts[1], 0, 23, {}, "hour")
        self.days, self.days_star = _parse_field(parts[2], 1, 31, {}, "day of month")
        self.months, _ = _parse_field(parts[3], 1, 12, MONTHS, "month")
        self.weekdays, self.weekdays_star = _parse_field(parts[4], 0, 7, DAYS, "day of week")
        if 7 in self.weekdays:
            self.weekdays.discard(7)
            self.weekdays.add(0)

    def _day_ok(self, dt: datetime) -> bool:
        dom = dt.day in self.days
        dow = (dt.isoweekday() % 7) in self.weekdays
        if self.days_star or self.weekdays_star:
            return dom and dow
        return dom or dow

    def matches(self, dt: datetime) -> bool:
        return dt.minute in self.minutes and dt.hour in self.hours and dt.month in self.months and self._day_ok(dt)

    def next_after(self, after: datetime) -> datetime:
        """The first matching minute strictly after ``after`` (keeps ``after``'s tzinfo)."""
        dt = after.replace(second=0, microsecond=0) + timedelta(minutes=1)
        limit = dt + timedelta(days=366 * 5)
        while dt < limit:
            if dt.month not in self.months:
                year = dt.year + (dt.month == 12)
                month = dt.month % 12 + 1
                dt = dt.replace(year=year, month=month, day=1, hour=0, minute=0)
                continue
            if not self._day_ok(dt):
                dt = (dt + timedelta(days=1)).replace(hour=0, minute=0)
                continue
            if dt.hour not in self.hours:
                dt = (dt + timedelta(hours=1)).replace(minute=0)
                continue
            if dt.minute not in self.minutes:
                dt += timedelta(minutes=1)
                continue
            return dt
        raise ValueError(f"{self.expression!r} never matches")

    def __repr__(self) -> str:
        return f"CronExpression({self.expression!r})"


def tz_now(timezone_name: Optional[str]) -> datetime:
    if timezone_name:
        from zoneinfo import ZoneInfo

        return datetime.now(ZoneInfo(timezone_name))
    return datetime.now().astimezone()


class Scheduler:
    """Runs jobs at their cron times until stopped.

    ``run_job`` is called with the job name; overlapping runs of the same job are skipped.
    """

    def __init__(
        self,
        schedules: Dict[str, str],
        run_job: Callable[[str], None],
        timezone_name: Optional[str] = None,
        now: Optional[Callable[[], datetime]] = None,
    ):
        if not schedules:
            raise ValueError("no job has a 'schedule'")
        self.crons = {name: CronExpression(expr) for name, expr in schedules.items()}
        self.run_job = run_job
        self.timezone_name = timezone_name
        self._now = now or (lambda: tz_now(timezone_name))
        self._stop = threading.Event()
        start = self._now()
        self.next_runs: Dict[str, datetime] = {n: c.next_after(start) for n, c in self.crons.items()}

    def stop(self, *_args) -> None:
        self._stop.set()

    def upcoming(self) -> List[Tuple[datetime, str]]:
        return sorted((when, name) for name, when in self.next_runs.items())

    def run_pending(self) -> List[str]:
        """Run every job whose time has come; returns their names."""
        now = self._now()
        ran = []
        for name, when in sorted(self.next_runs.items(), key=lambda kv: kv[1]):
            if when <= now:
                try:
                    self.run_job(name)
                except Exception:  # never let one job kill the scheduler
                    log.exception("job %s failed", name)
                ran.append(name)
                # skip runs missed while this one was running
                self.next_runs[name] = self.crons[name].next_after(max(now, self._now()))
        return ran

    def run_forever(self, max_sleep: float = 30.0) -> None:
        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                signal.signal(sig, self.stop)
            except (ValueError, OSError):  # not in the main thread
                pass
        for when, name in self.upcoming():
            log.info("next run of %s: %s", name, when.isoformat(timespec="minutes"))
        while not self._stop.is_set():
            self.run_pending()
            soonest = min(self.next_runs.values())
            wait = (soonest - self._now()).total_seconds()
            self._stop.wait(timeout=max(0.5, min(wait, max_sleep)))
        log.info("scheduler stopped")


class SingleInstance:
    """A lock file so that two schedulers never run the same project at once."""

    def __init__(self, path: Path):
        self.path = path
        self._fh = None

    def __enter__(self) -> "SingleInstance":
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._fh = open(self.path, "a+")
        try:
            if os.name == "nt":
                import msvcrt

                self._fh.seek(0)
                msvcrt.locking(self._fh.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(self._fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self._fh.close()
            raise RuntimeError(f"another scheduler is already running for this project (lock: {self.path})")
        self._fh.seek(0)
        self._fh.truncate()
        self._fh.write(str(os.getpid()))
        self._fh.flush()
        return self

    def __exit__(self, *exc) -> None:
        if self._fh:
            try:
                if os.name == "nt":
                    import msvcrt

                    self._fh.seek(0)
                    msvcrt.locking(self._fh.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(self._fh.fileno(), fcntl.LOCK_UN)
            finally:
                self._fh.close()


# -- snippets for system schedulers ----------------------------------------------------


def _command() -> List[str]:
    return [sys.executable, "-m", "scrapeflow"]


def cron_lines(project_path: Path, schedules: Dict[str, str], log_file: Optional[Path] = None) -> str:
    cmd = " ".join(shlex.quote(p) for p in _command())
    workdir = shlex.quote(str(project_path.parent))
    proj = shlex.quote(str(project_path))
    lines = ["# scrapeflow jobs - add with: crontab -e"]
    for name, expr in schedules.items():
        expr = MACROS.get(expr.lower(), expr)
        redirect = f" >> {shlex.quote(str(log_file))} 2>&1" if log_file else ""
        lines.append(f"{expr} cd {workdir} && {cmd} run {proj} --job {name}{redirect}")
    return "\n".join(lines) + "\n"


def systemd_units(project_path: Path, user: Optional[str] = None) -> str:
    cmd = " ".join(shlex.quote(p) for p in _command())
    return f"""# /etc/systemd/system/scrapeflow.service  (or ~/.config/systemd/user/scrapeflow.service)
[Unit]
Description=scrapeflow scheduler for {project_path.name}
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
WorkingDirectory={project_path.parent}
ExecStart={cmd} schedule {shlex.quote(str(project_path))}
Restart=on-failure
RestartSec=60
{"User=" + user if user else "# User=scrapeflow"}

[Install]
WantedBy=multi-user.target

# Then: sudo systemctl daemon-reload && sudo systemctl enable --now scrapeflow
#       journalctl -u scrapeflow -f
"""


def windows_task(project_path: Path, task_name: str = "scrapeflow") -> str:
    exe = Path(sys.executable)
    pythonw = exe.with_name("pythonw.exe") if exe.name.lower() == "python.exe" else exe
    action = f'\\"{pythonw}\\" -m scrapeflow schedule \\"{project_path}\\"'
    return f"""REM Run the scheduler in the background each time you sign in (Windows Task Scheduler):
schtasks /Create /TN "{task_name}" /SC ONLOGON /RL LIMITED /TR "{action}"
REM Start it now without signing out:
schtasks /Run /TN "{task_name}"
REM Remove it:
schtasks /Delete /TN "{task_name}" /F
"""
