"""A small web application to manage a scrapeflow project from the browser.

It only uses the Python standard library: ``http.server`` serves a JSON API and the
static files in ``scrapeflow/static``. Start it with ``scrapeflow web project.yml``.

By default it listens on 127.0.0.1 only. When it listens on another address it asks
for an access token, printed in the start-up message.
"""

from __future__ import annotations

import collections
import hmac
import ipaddress
import json
import logging
import mimetypes
import os
import re
import secrets
import tempfile
import threading
import time
from datetime import datetime, timezone
from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, quote, urlsplit

import yaml

from . import __version__
from .config import (
    FIELD_TYPES, JOB_TYPES, NAME_RE, OUTPUT_FORMATS, SAMPLE_PROJECT, SQL_DIALECTS, ConfigError, Project,
    load_project, parse_project,
)
from .fetcher import Fetcher
from .runner import Runner
from .schedule import CronExpression, Scheduler, SingleInstance, tz_now
from .store import Store

log = logging.getLogger("scrapeflow.web")

STATIC_DIR = Path(__file__).parent / "static"
MAX_BODY = 1_000_000
FILE_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,200}$")
LABEL_FIELDS = ("title", "name", "product_name", "h1", "headline", "text", "url")
TOKEN_COOKIE = "scrapeflow_token"

UI_CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; "
    "frame-src 'self'; frame-ancestors 'self'; base-uri 'none'; form-action 'self'; object-src 'none'"
)
# reports are self-contained HTML written by scrapeflow; still, they hold text from other sites
REPORT_CSP = "sandbox; default-src 'none'; style-src 'unsafe-inline'; img-src http: https: data:; frame-ancestors 'self'"
FILE_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".md": "text/plain; charset=utf-8",
    ".csv": "text/csv; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".sql": "text/plain; charset=utf-8",
    ".sqlite": "application/octet-stream",
    ".log": "text/plain; charset=utf-8",
}


class ApiError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def label_of(item: Optional[Dict[str, Any]]) -> str:
    if not item:
        return ""
    for f in LABEL_FIELDS:
        if item.get(f):
            return str(item[f])[:200]
    for v in item.values():
        if isinstance(v, str) and v:
            return v[:200]
    return ""


# -- reading and writing the project file ---------------------------------------------------


def _drop_empty(d: Dict[str, Any]) -> Dict[str, Any]:
    return {k: v for k, v in d.items() if v not in (None, "", [], {})}


def _str_list(value: Any) -> List[str]:
    if value is None:
        return []
    if isinstance(value, str):
        value = re.split(r"[\n,]", value)
    if not isinstance(value, list):
        raise ApiError(400, "expected a list of texts")
    return [str(v).strip() for v in value if str(v).strip()]


def _number(value: Any, kind: Callable[[Any], Any], what: str) -> Any:
    if value in (None, ""):
        return None
    try:
        return kind(value)
    except (TypeError, ValueError):
        raise ApiError(400, f"{what} must be a number")


def job_from_ui(data: Any) -> Dict[str, Any]:
    """Turn the form sent by the browser into a job mapping as written in the project file."""
    if not isinstance(data, dict):
        raise ApiError(400, "the job must be an object")
    jtype = data.get("type") or "list"
    if jtype not in JOB_TYPES:
        raise ApiError(400, f"type must be one of {', '.join(JOB_TYPES)}")
    job: Dict[str, Any] = {
        "name": str(data.get("name") or "").strip(),
        "description": str(data.get("description") or "").strip(),
        "type": jtype,
        "start_urls": _str_list(data.get("start_urls")),
    }
    fields: Dict[str, Any] = {}
    for row in data.get("fields") or []:
        if not isinstance(row, dict):
            raise ApiError(400, "each field must be an object")
        name = str(row.get("name") or "").strip()
        if not name:
            continue
        if name in fields:
            raise ApiError(400, f"two fields are named {name!r}")
        spec = _drop_empty({
            "selector": str(row.get("selector") or "").strip(),
            "attr": str(row.get("attr") or "").strip(),
            "type": row.get("type") if row.get("type") not in (None, "", "text") else None,
            "regex": str(row.get("regex") or ""),
            "all": True if row.get("all") else None,
            "required": True if row.get("required") else None,
            "default": row.get("default") if row.get("default") not in (None, "") else None,
        })
        fields[name] = spec["selector"] if list(spec) == ["selector"] else spec
    if jtype == "list":
        job.update({
            "item": str(data.get("item") or "").strip(),
            "next_page": str(data.get("next_page") or "").strip(),
        })
    if jtype == "crawl":
        job.update({
            "max_depth": _number(data.get("max_depth"), int, "max_depth"),
            "follow": str(data.get("follow") or "").strip(),
            "allow": _str_list(data.get("allow")),
            "deny": _str_list(data.get("deny")),
        })
        if data.get("same_domain") is False:
            job["same_domain"] = False
        if data.get("extract_products") is False:
            job["extract_products"] = False
        if data.get("products_only"):
            job["products_only"] = True
    if jtype != "feed":
        job["fields"] = fields
    job.update({
        "key": str(data.get("key") or "").strip(),
        "keywords": _str_list(data.get("keywords")),
        "max_pages": _number(data.get("max_pages"), int, "max_pages"),
        "schedule": str(data.get("schedule") or "").strip(),
        "outputs": [o for o in _str_list(data.get("outputs")) if o in OUTPUT_FORMATS] or ["html", "csv"],
    })
    if data.get("match") == "all":
        job["match"] = "all"
    if "sql" in job["outputs"] and data.get("sql_dialect") in SQL_DIALECTS and data.get("sql_dialect") != "sqlite":
        job["sql_dialect"] = data["sql_dialect"]
    if data.get("enabled") is False:
        job["enabled"] = False
    return _drop_empty(job)


def job_for_ui(raw: Dict[str, Any]) -> Dict[str, Any]:
    """The opposite of :func:`job_from_ui`: a job of the project file as the form expects it."""
    out = dict(raw)
    urls = raw.get("start_urls", raw.get("url")) or []
    out["start_urls"] = [urls] if isinstance(urls, str) else list(urls)
    out.pop("url", None)
    rows = []
    for name, spec in (raw.get("fields") or {}).items():
        if isinstance(spec, str):
            spec = {"selector": spec}
        rows.append({"name": name, **(spec or {})})
    out["fields"] = rows
    for k in ("keywords", "allow", "deny", "outputs"):
        v = raw.get(k)
        out[k] = [v] if isinstance(v, str) else list(v or [])
    if not raw.get("outputs"):
        out["outputs"] = ["html", "csv"]
    out.setdefault("type", "list")
    return out


def settings_from_ui(data: Any, current: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(data, dict):
        raise ApiError(400, "settings must be an object")
    out = dict(current)
    for key in ("user_agent", "database", "output_dir", "timezone", "log_file"):
        if key in data:
            value = str(data[key] or "").strip()
            if value:
                out[key] = value
            else:
                out.pop(key, None)
    for key, kind in (("delay", float), ("timeout", float), ("retries", int), ("max_pages", int)):
        if key in data:
            value = _number(data[key], kind, key)
            if value is None:
                out.pop(key, None)
            else:
                out[key] = value
    return out


class ProjectFile:
    """The project file on disk. Every change is checked before it is written."""

    def __init__(self, path: Path):
        self.path = Path(path).resolve()
        self.lock = threading.RLock()
        self._backed_up = False
        self.on_change: List[Callable[[], None]] = []

    @property
    def is_json(self) -> bool:
        return self.path.suffix.lower() == ".json"

    def read_raw(self) -> Dict[str, Any]:
        with self.lock:
            text = self.path.read_text(encoding="utf-8")
            data = json.loads(text) if self.is_json else yaml.safe_load(text)
        if data is None:
            data = {}
        if not isinstance(data, dict):
            raise ConfigError("the project file must be a mapping with 'settings' and 'jobs'")
        data.setdefault("settings", {})
        if data["settings"] is None:
            data["settings"] = {}
        jobs = data.get("jobs")
        data["jobs"] = [] if jobs is None else ([jobs] if isinstance(jobs, dict) else jobs)
        return data

    def load(self) -> Project:
        return load_project(self.path, allow_empty=True)

    def write_raw(self, data: Dict[str, Any]) -> Project:
        """Check ``data`` and write it; the file is not touched when it is not valid."""
        with self.lock:
            project = parse_project(data, self.path, allow_empty=True)
            if self.is_json:
                text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
            else:
                text = (
                    "# scrapeflow project file, saved by the web app. Every option is described in the README.\n"
                    + yaml.safe_dump(data, sort_keys=False, allow_unicode=True, default_flow_style=False, width=120)
                )
            if not self._backed_up and self.path.exists():
                backup = self.path.with_name(self.path.name + ".bak")
                backup.write_bytes(self.path.read_bytes())
                self._backed_up = True
            fd, tmp = tempfile.mkstemp(prefix=".scrapeflow-", dir=str(self.path.parent))
            try:
                with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
                    fh.write(text)
                os.replace(tmp, self.path)
            except BaseException:
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
                raise
        for callback in self.on_change:
            try:
                callback()
            except Exception:  # pragma: no cover - a callback must not break saving
                log.exception("after saving the project")
        return project


# -- running jobs in the background ---------------------------------------------------------


class _JobLogHandler(logging.Handler):
    """Copies scrapeflow log lines into the live log of the job running in the same thread."""

    def __init__(self, manager: "JobManager"):
        super().__init__(logging.INFO)
        self.manager = manager
        self.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s", "%H:%M:%S"))

    def emit(self, record: logging.LogRecord) -> None:
        buffer = self.manager.thread_logs.get(threading.get_ident())
        if buffer is not None:
            try:
                buffer.append(self.format(record))
            except Exception:  # pragma: no cover
                self.handleError(record)


class JobManager:
    """Runs jobs in background threads, one run at a time per job."""

    def __init__(self, project_file: ProjectFile):
        self.project_file = project_file
        self.lock = threading.Lock()
        self.running: Dict[str, Dict[str, Any]] = {}
        self.finished: Dict[str, Dict[str, Any]] = {}
        self.thread_logs: Dict[int, collections.deque] = {}
        self.handler = _JobLogHandler(self)
        logging.getLogger("scrapeflow").addHandler(self.handler)
        if logging.getLogger("scrapeflow").getEffectiveLevel() > logging.INFO:
            logging.getLogger("scrapeflow").setLevel(logging.INFO)

    def close(self) -> None:
        logging.getLogger("scrapeflow").removeHandler(self.handler)

    def is_running(self, name: str) -> bool:
        with self.lock:
            return name in self.running

    def start(self, name: str, max_pages: Optional[int] = None, origin: str = "web") -> bool:
        """Start ``name`` in the background; False when it is already running."""
        project = self.project_file.load()
        project.job(name)  # raises ConfigError for an unknown job
        with self.lock:
            if name in self.running:
                return False
            self.running[name] = {"job": name, "started_at": _now_iso(), "origin": origin, "log": collections.deque(maxlen=300)}
        thread = threading.Thread(target=self._run, args=(name, max_pages), name=f"scrapeflow-{name}", daemon=True)
        thread.start()
        return True

    def run_now(self, name: str, origin: str = "schedule") -> None:
        """Run ``name`` in this thread (used by the scheduler); skipped when it is already running."""
        with self.lock:
            if name in self.running:
                log.info("job %s is already running, scheduled run skipped", name)
                return
            self.running[name] = {"job": name, "started_at": _now_iso(), "origin": origin, "log": collections.deque(maxlen=300)}
        self._run(name, None)

    def _run(self, name: str, max_pages: Optional[int]) -> None:
        entry = self.running[name]
        ident = threading.get_ident()
        self.thread_logs[ident] = entry["log"]
        summary: Dict[str, Any] = {"job": name, "started_at": entry["started_at"], "origin": entry["origin"]}
        try:
            project = self.project_file.load()  # the file as it is now
            with Runner(project) as runner:
                result = runner.run_job(project.job(name), max_pages=max_pages)
            summary.update(status=result.run.status, run_id=result.run.run_id, items=result.run.items,
                           new_items=result.run.new_items, changed_items=result.run.changed_items,
                           outputs=[p.name for p in result.outputs])
        except Exception as exc:
            log.exception("job %s could not run", name)
            summary.update(status="failed", error=str(exc))
        finally:
            summary["finished_at"] = _now_iso()
            summary["log"] = list(entry["log"])
            self.thread_logs.pop(ident, None)
            with self.lock:
                self.running.pop(name, None)
                self.finished[name] = summary

    def status(self) -> Dict[str, Any]:
        with self.lock:
            running = {n: {k: (list(v) if k == "log" else v) for k, v in e.items()} for n, e in self.running.items()}
            finished = {n: dict(e) for n, e in self.finished.items()}
        return {"running": running, "finished": finished}

    def wait(self, name: str, timeout: float = 60.0) -> bool:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if not self.is_running(name):
                return True
            time.sleep(0.05)
        return False


class SchedulerControl:
    """The built-in scheduler, started and stopped from the browser."""

    def __init__(self, project_file: ProjectFile, manager: JobManager):
        self.project_file = project_file
        self.manager = manager
        self.lock = threading.Lock()
        self.scheduler: Optional[Scheduler] = None
        self.thread: Optional[threading.Thread] = None
        self.error: Optional[str] = None
        project_file.on_change.append(self.reload)

    @property
    def active(self) -> bool:
        return self.thread is not None and self.thread.is_alive()

    def start(self) -> None:
        with self.lock:
            if self.active:
                return
            project = self.project_file.load()
            schedules = {j.name: j.schedule for j in project.jobs if j.enabled and j.schedule}
            if not schedules:
                raise ApiError(409, "no enabled job has a schedule")
            lock = SingleInstance(project.resolve(project.settings.database).with_suffix(".lock"))
            try:
                lock.__enter__()
            except RuntimeError as exc:
                raise ApiError(409, str(exc))
            self.scheduler = Scheduler(schedules, self.manager.run_now, project.settings.timezone)
            self.error = None

            def loop(scheduler=self.scheduler, lock=lock):
                try:
                    scheduler.run_forever(max_sleep=5.0)
                except Exception as exc:  # pragma: no cover
                    log.exception("scheduler stopped")
                    self.error = str(exc)
                finally:
                    lock.__exit__(None, None, None)

            self.thread = threading.Thread(target=loop, name="scrapeflow-scheduler", daemon=True)
            self.thread.start()
            log.info("scheduler started (%d job(s))", len(schedules))

    def stop(self) -> None:
        with self.lock:
            if self.scheduler:
                self.scheduler.stop()
            thread = self.thread
        if thread:
            thread.join(timeout=10)
        with self.lock:
            self.scheduler = None
            self.thread = None

    def reload(self) -> None:
        """Pick up new or changed schedules after the project file was saved."""
        if not self.active:
            return
        self.stop()
        try:
            self.start()
        except ApiError as exc:
            self.error = exc.message

    def state(self) -> Dict[str, Any]:
        upcoming = []
        if self.active and self.scheduler:
            upcoming = [{"job": n, "at": w.isoformat(timespec="minutes")} for w, n in self.scheduler.upcoming()]
        return {"active": self.active, "upcoming": upcoming, "error": self.error}


# -- the application ---------------------------------------------------------------------------


class WebApp:
    def __init__(self, project_path: Path, token: Optional[str] = None, allowed_hosts: Optional[List[str]] = None):
        self.project_file = ProjectFile(project_path)
        self.manager = JobManager(self.project_file)
        self.scheduler = SchedulerControl(self.project_file, self.manager)
        self.token = token
        self.allowed_hosts = allowed_hosts  # None: any Host header (then a token is required)

    def close(self) -> None:
        self.scheduler.stop()
        self.manager.close()

    # helpers ------------------------------------------------------------------------------

    def project(self) -> Project:
        try:
            return self.project_file.load()
        except ConfigError as exc:
            raise ApiError(409, f"the project file has a problem: {exc}")

    def store(self, project: Project) -> Store:
        return Store(project.resolve(project.settings.database))

    def _job(self, project: Project, name: str):
        try:
            return project.job(name)
        except ConfigError:
            raise ApiError(404, f"no job named {name!r}")

    def _raw_job_index(self, data: Dict[str, Any], name: str) -> int:
        for i, raw in enumerate(data["jobs"]):
            if isinstance(raw, dict) and raw.get("name") == name:
                return i
        raise ApiError(404, f"no job named {name!r}")

    def _save(self, data: Dict[str, Any]) -> Project:
        try:
            return self.project_file.write_raw(data)
        except ConfigError as exc:
            raise ApiError(400, str(exc))

    # API ----------------------------------------------------------------------------------

    def api_meta(self, _q) -> Dict[str, Any]:
        return {
            "version": __version__,
            "project": str(self.project_file.path),
            "field_types": list(FIELD_TYPES),
            "job_types": list(JOB_TYPES),
            "outputs": list(OUTPUT_FORMATS),
            "sql_dialects": list(SQL_DIALECTS),
        }

    def api_project(self, _q) -> Dict[str, Any]:
        problem = None
        try:
            raw = self.project_file.read_raw()
        except (OSError, ValueError, yaml.YAMLError) as exc:
            raise ApiError(409, f"cannot read the project file: {exc}")
        try:
            self.project_file.load()
        except ConfigError as exc:
            problem = str(exc)
        return {
            "path": str(self.project_file.path),
            "settings": raw["settings"],
            "jobs": [job_for_ui(j) for j in raw["jobs"] if isinstance(j, dict)],
            "problem": problem,
        }

    def api_overview(self, _q) -> Dict[str, Any]:
        project = self.project()
        status = self.manager.status()
        jobs = []
        now = tz_now(project.settings.timezone)
        with self.store(project) as store:
            for job in project.jobs:
                last = store.last_run(job.name)
                next_run = None
                if job.schedule and job.enabled:
                    next_run = CronExpression(job.schedule).next_after(now).isoformat(timespec="minutes")
                jobs.append({
                    "name": job.name, "type": job.type, "description": job.description, "enabled": job.enabled,
                    "schedule": job.schedule, "next_run": next_run, "start_urls": job.start_urls,
                    "outputs": job.outputs, "last_run": _run_dict(last) if last else None,
                    "running": status["running"].get(job.name),
                    "last_web_run": status["finished"].get(job.name),
                })
            recent = [_run_dict(r) for r in store.runs(None, 15)]
        return {
            "path": str(self.project_file.path),
            "jobs": jobs,
            "recent_runs": recent,
            "scheduler": self.scheduler.state(),
            "timezone": project.settings.timezone,
            "now": now.isoformat(timespec="minutes"),
        }

    def api_status(self, _q) -> Dict[str, Any]:
        return {**self.manager.status(), "scheduler": self.scheduler.state()}

    def api_save_job(self, body: Any, name: Optional[str] = None) -> Dict[str, Any]:
        job = job_from_ui(body)
        data = self.project_file.read_raw()
        if name is None:
            if any(isinstance(j, dict) and j.get("name") == job.get("name") for j in data["jobs"]):
                raise ApiError(400, f"a job named {job.get('name')!r} already exists")
            data["jobs"].append(job)
        else:
            if self.manager.is_running(name):
                raise ApiError(409, f"job {name!r} is running; save again when it has finished")
            index = self._raw_job_index(data, name)
            data["jobs"][index] = job
        self._save(data)
        return {"saved": job["name"], "job": job_for_ui(job)}

    def api_delete_job(self, name: str) -> Dict[str, Any]:
        if self.manager.is_running(name):
            raise ApiError(409, f"job {name!r} is running")
        data = self.project_file.read_raw()
        del data["jobs"][self._raw_job_index(data, name)]
        self._save(data)
        return {"deleted": name}

    def api_save_settings(self, body: Any) -> Dict[str, Any]:
        data = self.project_file.read_raw()
        data["settings"] = settings_from_ui(body, data["settings"])
        self._save(data)
        return {"settings": data["settings"]}

    def api_preview(self, body: Any) -> Dict[str, Any]:
        if not isinstance(body, dict):
            raise ApiError(400, "expected an object")
        job_raw = job_from_ui(body.get("job"))
        pages = _number(body.get("pages", 1), int, "pages") or 1
        pages = max(1, min(pages, 5))
        settings = self.project_file.read_raw()["settings"]
        try:
            project = parse_project({"settings": settings, "jobs": [job_raw]}, self.project_file.path)
        except ConfigError as exc:
            raise ApiError(400, str(exc))
        job = project.jobs[0]
        started = time.monotonic()
        with Runner(project, store=Store(":memory:")) as runner:
            collected = runner.collect(job, max_pages=pages)
        return {
            "count": len(collected.items),
            "pages": collected.pages,
            "items": collected.items[:50],
            "columns": _columns(collected.items[:50]),
            "warnings": collected.warnings,
            "errors": collected.errors,
            "seconds": round(time.monotonic() - started, 1),
        }

    def api_run(self, name: str, body: Any) -> Dict[str, Any]:
        max_pages = _number((body or {}).get("max_pages"), int, "max_pages") if isinstance(body, dict) else None
        project = self.project()
        self._job(project, name)
        started = self.manager.start(name, max_pages=max_pages)
        if not started:
            raise ApiError(409, f"job {name!r} is already running")
        return {"started": name}

    def api_runs(self, q) -> Dict[str, Any]:
        project = self.project()
        job = _q1(q, "job")
        limit = max(1, min(_number(_q1(q, "limit"), int, "limit") or 30, 500))
        with self.store(project) as store:
            return {"runs": [_run_dict(r) for r in store.runs(job, limit)]}

    def api_items(self, name: str, q) -> Dict[str, Any]:
        project = self.project()
        self._job(project, name)
        scope = _q1(q, "scope") or "last"
        search = (_q1(q, "q") or "").strip().lower()
        offset = max(0, _number(_q1(q, "offset"), int, "offset") or 0)
        limit = max(1, min(_number(_q1(q, "limit"), int, "limit") or 50, 500))
        with self.store(project) as store:
            last = store.last_run(name)
            items = store.all_items(name) if scope == "all" else store.items(name)
        if search:
            items = [i for i in items if search in json.dumps(i, ensure_ascii=False, default=str).lower()]
        page = items[offset: offset + limit]
        return {"total": len(items), "offset": offset, "limit": limit, "columns": _columns(items),
                "items": page, "last_run": _run_dict(last) if last else None}

    def api_changes(self, name: str, q) -> Dict[str, Any]:
        project = self.project()
        self._job(project, name)
        limit = max(1, min(_number(_q1(q, "limit"), int, "limit") or 100, 1000))
        with self.store(project) as store:
            rows = store.db.execute(
                "SELECT c.run_id, c.item_key, c.kind, c.field, c.old_value, c.new_value, c.at, i.data "
                "FROM changes c LEFT JOIN items i ON i.job = c.job AND i.item_key = c.item_key "
                "WHERE c.job = ? ORDER BY c.id DESC LIMIT ?", (name, limit)).fetchall()
        changes = []
        for r in rows:
            item = json.loads(r["data"]) if r["data"] else None
            changes.append({"run_id": r["run_id"], "kind": r["kind"], "field": r["field"], "old": r["old_value"],
                            "new": r["new_value"], "at": r["at"], "key": r["item_key"], "label": label_of(item) or r["item_key"],
                            "url": (item or {}).get("url") if isinstance((item or {}).get("url"), str) else None})
        return {"changes": changes}

    def api_outputs(self, name: str, _q) -> Dict[str, Any]:
        project = self.project()
        job = self._job(project, name)
        folder = project.resolve(project.settings.output_dir) / job.name
        files = []
        if folder.is_dir():
            for p in folder.iterdir():
                if p.is_file() and FILE_NAME_RE.match(p.name):
                    st = p.stat()
                    files.append({"name": p.name, "size": st.st_size,
                                  "modified": datetime.fromtimestamp(st.st_mtime, timezone.utc).isoformat(timespec="seconds"),
                                  "url": f"/files/{quote(job.name)}/{quote(p.name)}"})
        latest = [f for f in files if f["name"].startswith(f"{job.name}-latest") or f["name"] == f"{job.name}.sqlite"]
        others = sorted((f for f in files if f not in latest), key=lambda f: f["modified"], reverse=True)
        return {"folder": str(folder), "files": latest + others}

    def api_export(self, name: str, body: Any) -> Dict[str, Any]:
        fmt = (body or {}).get("format") if isinstance(body, dict) else None
        if fmt not in OUTPUT_FORMATS:
            raise ApiError(400, f"format must be one of {', '.join(OUTPUT_FORMATS)}")
        project = self.project()
        job = self._job(project, name)
        try:
            with Runner(project) as runner:
                path = runner.report_from_store(job, fmt)
        except ValueError as exc:
            raise ApiError(409, str(exc))
        return {"file": path.name, "url": f"/files/{quote(job.name)}/{quote(path.name)}"}

    def api_cron(self, q) -> Dict[str, Any]:
        expr = (_q1(q, "expr") or "").strip()
        project = self.project()
        try:
            cron = CronExpression(expr)
        except ValueError as exc:
            raise ApiError(400, str(exc))
        when = tz_now(project.settings.timezone)
        upcoming = []
        for _ in range(3):
            when = cron.next_after(when)
            upcoming.append(when.isoformat(timespec="minutes"))
        return {"expr": expr, "next": upcoming}

    def api_robots(self, q) -> Dict[str, Any]:
        url = (_q1(q, "url") or "").strip()
        if not re.match(r"^https?://[^/\s]+", url):
            raise ApiError(400, "give an http(s) address")
        project = self.project()
        fetcher = Fetcher(user_agent=project.settings.user_agent, delay=0.5, timeout=project.settings.timeout)
        try:
            allowed = fetcher.allowed(url)
            delay = max(fetcher.host_delay(url), project.settings.delay)
        finally:
            fetcher.close()
        return {"url": url, "allowed": allowed, "delay": delay, "user_agent": project.settings.user_agent}

    def api_scheduler(self, body: Any) -> Dict[str, Any]:
        action = (body or {}).get("action") if isinstance(body, dict) else None
        if action == "start":
            self.scheduler.start()
        elif action == "stop":
            self.scheduler.stop()
        else:
            raise ApiError(400, "action must be 'start' or 'stop'")
        return self.scheduler.state()

    def output_file(self, job_name: str, file_name: str) -> Path:
        if not NAME_RE.match(job_name) or not FILE_NAME_RE.match(file_name):
            raise ApiError(404, "not found")
        project = self.project()
        folder = (project.resolve(project.settings.output_dir) / job_name).resolve()
        path = (folder / file_name).resolve()
        if path.parent != folder or not path.is_file():
            raise ApiError(404, "not found")
        return path


def _q1(q: Dict[str, List[str]], key: str) -> Optional[str]:
    values = q.get(key)
    return values[0] if values else None


def _columns(items: List[Dict[str, Any]]) -> List[str]:
    cols: List[str] = []
    for item in items:
        for k in item:
            if k not in cols:
                cols.append(k)
    return cols


def _run_dict(run) -> Dict[str, Any]:
    errors = [e for e in run.errors if not e.startswith("warning:")]
    warnings = [e[len("warning: "):] for e in run.errors if e.startswith("warning:")]
    return {"id": run.run_id, "job": run.job, "started_at": run.started_at, "finished_at": run.finished_at,
            "status": run.status, "pages": run.pages, "items": run.items, "new_items": run.new_items,
            "changed_items": run.changed_items, "errors": errors[:50], "warnings": warnings[:50],
            "duration": run.duration}


# -- HTTP -----------------------------------------------------------------------------------------


ROUTES: List[Tuple[str, "re.Pattern[str]", str]] = [
    ("GET", re.compile(r"^/api/meta$"), "meta"),
    ("GET", re.compile(r"^/api/project$"), "project"),
    ("GET", re.compile(r"^/api/overview$"), "overview"),
    ("GET", re.compile(r"^/api/status$"), "status"),
    ("GET", re.compile(r"^/api/runs$"), "runs"),
    ("GET", re.compile(r"^/api/cron$"), "cron"),
    ("GET", re.compile(r"^/api/robots$"), "robots"),
    ("GET", re.compile(r"^/api/jobs/(?P<name>[^/]+)/items$"), "items"),
    ("GET", re.compile(r"^/api/jobs/(?P<name>[^/]+)/changes$"), "changes"),
    ("GET", re.compile(r"^/api/jobs/(?P<name>[^/]+)/outputs$"), "outputs"),
    ("POST", re.compile(r"^/api/jobs$"), "create_job"),
    ("PUT", re.compile(r"^/api/jobs/(?P<name>[^/]+)$"), "update_job"),
    ("DELETE", re.compile(r"^/api/jobs/(?P<name>[^/]+)$"), "delete_job"),
    ("POST", re.compile(r"^/api/jobs/(?P<name>[^/]+)/run$"), "run"),
    ("POST", re.compile(r"^/api/jobs/(?P<name>[^/]+)/export$"), "export"),
    ("POST", re.compile(r"^/api/preview$"), "preview"),
    ("PUT", re.compile(r"^/api/settings$"), "settings"),
    ("POST", re.compile(r"^/api/scheduler$"), "scheduler"),
]


class Handler(BaseHTTPRequestHandler):
    server_version = f"scrapeflow/{__version__}"
    app: WebApp = None  # set on the subclass made by make_server
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # quieter than the default
        log.debug("%s %s", self.address_string(), fmt % args)

    # -- responses ----------------------------------------------------------------------------

    def _common_headers(self) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-store")

    def send_json(self, status: int, payload: Any, extra: Optional[Dict[str, str]] = None) -> None:
        data = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self._common_headers()
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def send_error_json(self, status: int, message: str) -> None:
        # the request body may not have been read: do not reuse the connection
        self.close_connection = True
        self.send_json(status, {"error": message}, {"Connection": "close"})

    def send_bytes(self, status: int, data: bytes, content_type: str, headers: Optional[Dict[str, str]] = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self._common_headers()
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    # -- checks -------------------------------------------------------------------------------

    def _host_ok(self) -> bool:
        if self.app.allowed_hosts is None:
            return True
        host = (self.headers.get("Host") or "").strip().lower()
        if host.startswith("["):
            name = host[1:].split("]")[0]
        else:
            name = host.rsplit(":", 1)[0] if ":" in host else host
        return name in self.app.allowed_hosts

    def _token_ok(self) -> bool:
        if not self.app.token:
            return True
        auth = self.headers.get("Authorization") or ""
        if auth.startswith("Bearer ") and hmac.compare_digest(auth[7:].strip(), self.app.token):
            return True
        cookie = SimpleCookie()
        try:
            cookie.load(self.headers.get("Cookie") or "")
        except Exception:
            return False
        morsel = cookie.get(TOKEN_COOKIE)
        return bool(morsel and hmac.compare_digest(morsel.value, self.app.token))

    def _same_origin(self) -> bool:
        origin = self.headers.get("Origin")
        if not origin:
            return True
        return urlsplit(origin).netloc.lower() == (self.headers.get("Host") or "").lower()

    def _read_body(self) -> Any:
        length = int(self.headers.get("Content-Length") or 0)
        if length > MAX_BODY:
            raise ApiError(413, "request too large")
        if not length:
            return None
        ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if ctype != "application/json":
            raise ApiError(415, "send JSON")
        try:
            return json.loads(self.rfile.read(length).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            raise ApiError(400, "the request is not valid JSON")

    # -- dispatch -------------------------------------------------------------------------------

    def do_GET(self):  # noqa: N802
        self._handle("GET")

    def do_HEAD(self):  # noqa: N802
        self._handle("GET")

    def do_POST(self):  # noqa: N802
        self._handle("POST")

    def do_PUT(self):  # noqa: N802
        self._handle("PUT")

    def do_DELETE(self):  # noqa: N802
        self._handle("DELETE")

    def _handle(self, method: str) -> None:
        try:
            parts = urlsplit(self.path)
            path, query = parts.path, parse_qs(parts.query)
            if not self._host_ok():
                raise ApiError(421, "unexpected Host header (open the address printed when scrapeflow web started)")
            if self.app.token and method == "GET" and path == "/" and _q1(query, "token"):
                given = _q1(query, "token") or ""
                if hmac.compare_digest(given, self.app.token):
                    self.send_response(303)
                    self.send_header("Location", "/")
                    self.send_header("Set-Cookie", f"{TOKEN_COOKIE}={self.app.token}; Path=/; HttpOnly; SameSite=Strict")
                    self.send_header("Content-Length", "0")
                    self._common_headers()
                    self.end_headers()
                    return
            if not self._token_ok():
                if path.startswith("/api/") or path.startswith("/files/"):
                    raise ApiError(401, "open the address with the access token printed when scrapeflow web started")
                self.send_bytes(401, LOCKED_PAGE.encode("utf-8"), "text/html; charset=utf-8",
                                {"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'"})
                return
            if method != "GET":
                if self.headers.get("X-Requested-By") != "scrapeflow" or not self._same_origin():
                    raise ApiError(403, "requests must come from the scrapeflow page")
            if path.startswith("/api/"):
                self._api(method, path, query)
            elif path.startswith("/files/") and method == "GET":
                self._file(path, query)
            elif method == "GET":
                self._static(path)
            else:
                raise ApiError(405, "method not allowed")
        except ApiError as exc:
            self.send_error_json(exc.status, exc.message)
        except ConfigError as exc:
            self.send_error_json(400, str(exc))
        except (BrokenPipeError, ConnectionResetError):  # the browser went away
            pass
        except Exception as exc:  # pragma: no cover - report bugs as JSON, keep serving
            log.exception("error while answering %s %s", method, self.path)
            try:
                self.send_error_json(500, f"unexpected error: {exc}")
            except Exception:
                pass

    def _api(self, method: str, path: str, query) -> None:
        app = self.app
        for m, pattern, name in ROUTES:
            match = pattern.match(path)
            if not match or m != method:
                continue
            job = match.groupdict().get("name")
            if name in ("meta", "project", "overview", "status", "runs", "cron", "robots"):
                result = getattr(app, f"api_{name}")(query)
            elif name in ("items", "changes", "outputs"):
                result = getattr(app, f"api_{name}")(job, query)
            elif name == "create_job":
                result = app.api_save_job(self._read_body())
            elif name == "update_job":
                result = app.api_save_job(self._read_body(), job)
            elif name == "delete_job":
                result = app.api_delete_job(job)
            elif name == "run":
                result = app.api_run(job, self._read_body())
                self.send_json(202, result)
                return
            elif name == "export":
                result = app.api_export(job, self._read_body())
            elif name == "preview":
                result = app.api_preview(self._read_body())
            elif name == "settings":
                result = app.api_save_settings(self._read_body())
            else:
                result = app.api_scheduler(self._read_body())
            self.send_json(200, result)
            return
        if any(p.match(path) for _, p, _ in ROUTES):
            raise ApiError(405, "method not allowed")
        raise ApiError(404, "unknown API address")

    def _file(self, path: str, query) -> None:
        pieces = path.split("/")
        if len(pieces) != 4:
            raise ApiError(404, "not found")
        from urllib.parse import unquote

        file_path = self.app.output_file(unquote(pieces[2]), unquote(pieces[3]))
        suffix = file_path.suffix.lower()
        ctype = FILE_TYPES.get(suffix, "application/octet-stream")
        headers = {"Content-Security-Policy": REPORT_CSP}
        if _q1(query, "download") or suffix == ".sqlite":
            headers["Content-Disposition"] = f"attachment; filename=\"{file_path.name}\""
        self.send_bytes(200, file_path.read_bytes(), ctype, headers)

    def _static(self, path: str) -> None:
        name = "index.html" if path in ("/", "/index.html") else path.lstrip("/")
        if not re.match(r"^[a-z0-9][a-z0-9_.-]*$", name):
            raise ApiError(404, "not found")
        file_path = STATIC_DIR / name
        if not file_path.is_file():
            raise ApiError(404, "not found")
        ctype = mimetypes.guess_type(name)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "image/svg+xml"):
            ctype += "; charset=utf-8"
        self.send_bytes(200, file_path.read_bytes(), ctype,
                        {"Content-Security-Policy": UI_CSP, "X-Frame-Options": "SAMEORIGIN"})


LOCKED_PAGE = """<!doctype html><meta charset="utf-8"><title>scrapeflow</title>
<body style="font-family:system-ui,sans-serif;max-width:36rem;margin:4rem auto;padding:0 1rem;line-height:1.5">
<h1>scrapeflow</h1><p>This page needs the access token. Open the full address printed in the terminal where
<code>scrapeflow web</code> started (it ends with <code>?token=...</code>).</p>
<p lang="fr">Cette page demande le jeton d'accès. Ouvrez l'adresse complète affichée dans le terminal où
<code>scrapeflow web</code> a démarré (elle finit par <code>?token=...</code>).</p></body>"""


def _is_loopback(host: str) -> bool:
    if host in ("localhost", ""):
        return host == "localhost"
    try:
        return ipaddress.ip_address(host.strip("[]")).is_loopback
    except ValueError:
        return False


def make_server(project_path: Path, host: str = "127.0.0.1", port: int = 8750,
                token: Optional[str] = None) -> Tuple[ThreadingHTTPServer, WebApp, str]:
    """Build the server. Returns the server, the app and the address to open in a browser."""
    project_path = Path(project_path)
    if not project_path.exists():
        project_path.parent.mkdir(parents=True, exist_ok=True)
        project_path.write_text(SAMPLE_PROJECT, encoding="utf-8")
        log.info("created %s with three sample jobs", project_path)
    loopback = _is_loopback(host)
    if not loopback and not token:
        token = secrets.token_urlsafe(24)
    if loopback:
        allowed: Optional[List[str]] = ["localhost", "127.0.0.1", "::1", host.strip("[]").lower()]
    elif host in ("0.0.0.0", "::"):
        allowed = None  # any name may reach it; the token protects it
    else:
        allowed = [host.strip("[]").lower()]
    app = WebApp(project_path, token=token, allowed_hosts=allowed)
    handler = type("BoundHandler", (Handler,), {"app": app})
    import socket

    # on Windows, SO_REUSEADDR would let two programs share the port: keep it for POSIX only
    attrs: Dict[str, Any] = {"allow_reuse_address": os.name != "nt", "daemon_threads": True}
    if ":" in host:
        attrs["address_family"] = socket.AF_INET6
    server_class = type("WebServer", (ThreadingHTTPServer,), attrs)
    server = server_class((host.strip("[]"), port), handler)
    bound_port = server.server_address[1]
    shown = "127.0.0.1" if host in ("0.0.0.0", "") else ("localhost" if host == "::" else host)
    if ":" in shown and not shown.startswith("["):
        shown = f"[{shown}]"
    url = f"http://{shown}:{bound_port}/"
    if token:
        url += f"?token={token}"
    return server, app, url
