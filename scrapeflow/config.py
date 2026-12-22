"""Loading and checking project files (YAML or JSON)."""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

from . import __version__

JOB_TYPES = ("list", "crawl", "feed")
FIELD_TYPES = ("text", "html", "int", "float", "number", "price", "url", "date", "bool")
OUTPUT_FORMATS = ("html", "markdown", "csv", "json", "sql", "sqlite")
SQL_DIALECTS = ("sqlite", "postgresql", "mysql")
NAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,62}$")

DEFAULT_USER_AGENT = f"scrapeflow/{__version__} (+https://github.com/jnandritsilavo/scrapeflow)"


class ConfigError(ValueError):
    """The project file is not valid."""


@dataclass
class FieldSpec:
    name: str
    selector: Optional[str] = None
    attr: Optional[str] = None
    type: str = "text"
    regex: Optional[str] = None
    all: bool = False
    default: Any = None
    required: bool = False


@dataclass
class Settings:
    user_agent: str = DEFAULT_USER_AGENT
    delay: float = 1.0
    timeout: float = 20.0
    retries: int = 3
    max_pages: int = 100
    max_bytes: int = 10 * 1024 * 1024
    database: str = "data/scrapeflow.db"
    output_dir: str = "output"
    timezone: Optional[str] = None
    headers: Dict[str, str] = field(default_factory=dict)
    log_file: Optional[str] = None


@dataclass
class Job:
    name: str
    type: str
    start_urls: List[str]
    item: Optional[str] = None
    fields: List[FieldSpec] = field(default_factory=list)
    key: Optional[str] = None
    next_page: Optional[str] = None
    max_pages: Optional[int] = None
    keywords: List[str] = field(default_factory=list)
    match: str = "any"
    follow: Optional[str] = None
    allow: List[str] = field(default_factory=list)
    deny: List[str] = field(default_factory=list)
    same_domain: bool = True
    max_depth: int = 2
    extract_products: bool = True
    products_only: bool = False
    schedule: Optional[str] = None
    outputs: List[str] = field(default_factory=lambda: ["html", "csv"])
    sql_dialect: str = "sqlite"
    description: str = ""
    enabled: bool = True


@dataclass
class Project:
    settings: Settings
    jobs: List[Job]
    path: Optional[Path] = None

    def job(self, name: str) -> Job:
        for job in self.jobs:
            if job.name == name:
                return job
        raise ConfigError(f"no job named {name!r} (known: {', '.join(j.name for j in self.jobs)})")

    def resolve(self, relative: str) -> Path:
        """Paths in the project file are relative to the file itself."""
        p = Path(os.path.expanduser(relative))
        if p.is_absolute() or self.path is None:
            return p
        return self.path.parent / p


def _as_list(value: Any, where: str) -> List[Any]:
    if value is None:
        return []
    if isinstance(value, (str, dict)):
        return [value]
    if isinstance(value, list):
        return value
    raise ConfigError(f"{where} must be a list")


def _check_keys(data: Dict[str, Any], allowed: set, where: str) -> None:
    unknown = set(data) - allowed
    if unknown:
        raise ConfigError(f"{where}: unknown option(s) {', '.join(sorted(unknown))}")


def _field(name: str, spec: Any, job_name: str) -> FieldSpec:
    where = f"job {job_name!r}, field {name!r}"
    if not NAME_RE.match(str(name)):
        raise ConfigError(f"{where}: field names use letters, digits and _ and start with a letter")
    if isinstance(spec, str):
        spec = {"selector": spec}
    if not isinstance(spec, dict):
        raise ConfigError(f"{where}: expected a CSS selector or a mapping")
    _check_keys(spec, {"selector", "attr", "type", "regex", "all", "default", "required"}, where)
    ftype = spec.get("type", "text")
    if ftype not in FIELD_TYPES:
        raise ConfigError(f"{where}: type must be one of {', '.join(FIELD_TYPES)}")
    regex = spec.get("regex")
    if regex:
        try:
            re.compile(regex)
        except re.error as exc:
            raise ConfigError(f"{where}: bad regex ({exc})") from exc
    return FieldSpec(
        name=name,
        selector=spec.get("selector"),
        attr=spec.get("attr"),
        type=ftype,
        regex=regex,
        all=bool(spec.get("all", False)),
        default=spec.get("default"),
        required=bool(spec.get("required", False)),
    )


JOB_KEYS = {
    "name", "type", "start_urls", "url", "item", "fields", "key", "next_page", "max_pages",
    "keywords", "match", "follow", "allow", "deny", "same_domain", "max_depth",
    "extract_products", "products_only", "schedule", "outputs", "sql_dialect", "description", "enabled",
}
SETTINGS_KEYS = {
    "user_agent", "delay", "timeout", "retries", "max_pages", "max_bytes", "database",
    "output_dir", "timezone", "headers", "log_file",
}


def parse_project(data: Any, path: Optional[Path] = None, allow_empty: bool = False) -> Project:
    """Check a project read from YAML or JSON. ``allow_empty`` accepts a file without jobs (used by the web app)."""
    from .schedule import CronExpression  # local import: avoids a cycle

    if not isinstance(data, dict):
        raise ConfigError("the project file must be a mapping with 'settings' and 'jobs'")
    _check_keys(data, {"settings", "jobs"}, "project")
    raw_settings = data.get("settings") or {}
    if not isinstance(raw_settings, dict):
        raise ConfigError("settings must be a mapping")
    _check_keys(raw_settings, SETTINGS_KEYS, "settings")
    settings = Settings(**raw_settings)
    try:
        settings.delay = float(settings.delay)
        settings.timeout = float(settings.timeout)
        settings.retries = int(settings.retries)
        settings.max_pages = int(settings.max_pages)
        settings.max_bytes = int(settings.max_bytes)
    except (TypeError, ValueError) as exc:
        raise ConfigError(f"settings: {exc}") from exc
    if settings.delay < 0.5:
        raise ConfigError("settings.delay must be at least 0.5 seconds (be gentle with the sites you visit)")
    if not settings.user_agent.strip():
        raise ConfigError("settings.user_agent must not be empty")
    if settings.timezone:
        try:
            from zoneinfo import ZoneInfo

            ZoneInfo(settings.timezone)
        except Exception as exc:  # ZoneInfoNotFoundError, ValueError
            raise ConfigError(f"settings.timezone: unknown time zone {settings.timezone!r}") from exc

    raw_jobs = _as_list(data.get("jobs"), "jobs")
    if not raw_jobs and not allow_empty:
        raise ConfigError("the project file has no jobs")
    jobs: List[Job] = []
    seen = set()
    for index, raw in enumerate(raw_jobs, 1):
        if not isinstance(raw, dict):
            raise ConfigError(f"job #{index} must be a mapping")
        name = raw.get("name")
        where = f"job {name or '#' + str(index)!r}"
        _check_keys(raw, JOB_KEYS, where)
        if not name or not NAME_RE.match(str(name)):
            raise ConfigError(f"{where}: 'name' is required (letters, digits, _; starts with a letter)")
        if name in seen:
            raise ConfigError(f"{where}: two jobs have this name")
        seen.add(name)
        jtype = raw.get("type", "list")
        if jtype not in JOB_TYPES:
            raise ConfigError(f"{where}: type must be one of {', '.join(JOB_TYPES)}")
        urls = _as_list(raw.get("start_urls", raw.get("url")), f"{where}.start_urls")
        if not urls:
            raise ConfigError(f"{where}: start_urls is required")
        for u in urls:
            if not isinstance(u, str) or not re.match(r"^https?://[^/\s]+", u):
                raise ConfigError(f"{where}: {u!r} is not an http(s) URL")
        fields_raw = raw.get("fields") or {}
        if not isinstance(fields_raw, dict):
            raise ConfigError(f"{where}: fields must be a mapping of name -> selector")
        fields = [_field(k, v, name) for k, v in fields_raw.items()]
        if jtype == "list":
            if not raw.get("item"):
                raise ConfigError(f"{where}: list jobs need 'item' (the CSS selector of one record)")
            if not fields:
                raise ConfigError(f"{where}: list jobs need at least one field")
        key = raw.get("key")
        if key and jtype == "list" and key not in {f.name for f in fields}:
            raise ConfigError(f"{where}: key {key!r} is not one of the fields")
        outputs = [str(o).lower() for o in _as_list(raw.get("outputs", ["html", "csv"]), f"{where}.outputs")]
        for o in outputs:
            if o not in OUTPUT_FORMATS:
                raise ConfigError(f"{where}: output {o!r} must be one of {', '.join(OUTPUT_FORMATS)}")
        dialect = raw.get("sql_dialect", "sqlite")
        if dialect == "postgres":
            dialect = "postgresql"
        if dialect not in SQL_DIALECTS:
            raise ConfigError(f"{where}: sql_dialect must be one of {', '.join(SQL_DIALECTS)}")
        for pattern in _as_list(raw.get("allow"), "allow") + _as_list(raw.get("deny"), "deny"):
            try:
                re.compile(pattern)
            except re.error as exc:
                raise ConfigError(f"{where}: bad allow/deny pattern {pattern!r} ({exc})") from exc
        match = raw.get("match", "any")
        if match not in ("any", "all"):
            raise ConfigError(f"{where}: match must be 'any' or 'all'")
        schedule = raw.get("schedule")
        if schedule:
            try:
                CronExpression(str(schedule))
            except ValueError as exc:
                raise ConfigError(f"{where}: schedule: {exc}") from exc
        try:
            max_pages = int(raw["max_pages"]) if raw.get("max_pages") is not None else None
            max_depth = int(raw.get("max_depth", 2))
        except (TypeError, ValueError) as exc:
            raise ConfigError(f"{where}: {exc}") from exc
        jobs.append(
            Job(
                name=name,
                type=jtype,
                start_urls=urls,
                item=raw.get("item"),
                fields=fields,
                key=key,
                next_page=raw.get("next_page"),
                max_pages=max_pages,
                keywords=[str(k) for k in _as_list(raw.get("keywords"), f"{where}.keywords")],
                match=match,
                follow=raw.get("follow"),
                allow=_as_list(raw.get("allow"), "allow"),
                deny=_as_list(raw.get("deny"), "deny"),
                same_domain=bool(raw.get("same_domain", True)),
                max_depth=max_depth,
                extract_products=bool(raw.get("extract_products", True)),
                products_only=bool(raw.get("products_only", False)),
                schedule=str(schedule) if schedule else None,
                outputs=outputs,
                sql_dialect=dialect,
                description=str(raw.get("description", "")),
                enabled=bool(raw.get("enabled", True)),
            )
        )
    return Project(settings=settings, jobs=jobs, path=path)


def load_project(path: str | os.PathLike, allow_empty: bool = False) -> Project:
    p = Path(path)
    try:
        text = p.read_text(encoding="utf-8")
    except OSError as exc:
        raise ConfigError(f"cannot read {p}: {exc}") from exc
    try:
        if p.suffix.lower() == ".json":
            data = json.loads(text)
        else:
            data = yaml.safe_load(text)
    except (yaml.YAMLError, json.JSONDecodeError) as exc:
        raise ConfigError(f"{p} is not valid {'JSON' if p.suffix.lower() == '.json' else 'YAML'}: {exc}") from exc
    return parse_project(data, p.resolve(), allow_empty=allow_empty)


SAMPLE_PROJECT = """\
# scrapeflow project file. Every option is described in the README.
settings:
  # Say who you are: site owners can then contact you instead of blocking you.
  user_agent: "scrapeflow/1.0 (+https://github.com/your-name/your-project)"
  delay: 2            # seconds between two requests to the same site (minimum 0.5)
  timeout: 20
  retries: 3
  max_pages: 100      # safety limit per job and per run
  database: data/scrapeflow.db
  output_dir: output
  # timezone: Indian/Antananarivo   # time zone used by the schedules (default: this computer's)

jobs:
  # 1. Products from a listing, page after page.
  - name: books
    description: Book prices on a site built for scraping practice
    type: list
    start_urls:
      - https://books.toscrape.com/catalogue/category/books/travel_2/index.html
    item: article.product_pod
    fields:
      title: {selector: "h3 a", attr: title}
      price: {selector: "p.price_color", type: price}
      in_stock: {selector: "p.instock.availability", type: text}
      url: {selector: "h3 a", attr: href, type: url}
    key: url
    next_page: li.next a
    max_pages: 5
    schedule: "0 7 * * *"          # every day at 07:00
    outputs: [html, csv, sql]
    sql_dialect: postgresql

  # 2. Pages about a subject: follow links and keep the pages that mention the keywords.
  - name: topic_watch
    type: crawl
    start_urls:
      - https://quotes.toscrape.com/
    keywords: [inspirational, humor]
    max_depth: 2
    max_pages: 30
    allow: ["/tag/", "/page/"]
    schedule: "@weekly"
    outputs: [markdown, json]

  # 3. News from RSS or Atom feeds, filtered by keywords.
  - name: news
    type: feed
    start_urls:
      - https://hnrss.org/frontpage
    keywords: [python, database]
    schedule: "*/30 * * * *"       # every 30 minutes
    outputs: [html, sqlite]
"""
