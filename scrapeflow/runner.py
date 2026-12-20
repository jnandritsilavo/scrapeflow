"""Running jobs: collect pages, extract records, store them and write the outputs."""

from __future__ import annotations

import logging
import re
import shutil
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import urljoin, urlsplit

from . import exporters, report
from .config import Job, Project
from .extract import (
    clean_text, extract_field, extract_items, extract_links, keywords_ok, looks_like_feed, make_soup,
    match_keywords, next_page_url, normalize_url, page_metadata, parse_feed, products_from_jsonld,
    snippet, visible_text,
)
from .fetcher import Fetcher, FetchError, RobotsDisallowed
from .store import RunSummary, Store, item_hash

log = logging.getLogger("scrapeflow")

SKIP_EXTENSIONS = re.compile(
    r"\.(?:jpe?g|png|gif|webp|svg|ico|bmp|tiff?|pdf|zip|rar|7z|gz|tgz|bz2|xz|exe|msi|dmg|apk|iso|mp[34]|m4a|avi|mov|"
    r"mkv|webm|wav|ogg|flac|docx?|xlsx?|pptx?|odt|ods|csv|css|js|woff2?|ttf|eot)$",
    re.IGNORECASE,
)


@dataclass
class Collected:
    items: List[Dict[str, Any]] = field(default_factory=list)
    pages: int = 0
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    failed_pages: int = 0


@dataclass
class JobResult:
    job: Job
    run: RunSummary
    items: List[Dict[str, Any]]
    outputs: List[Path]


def make_fetcher(project: Project) -> Fetcher:
    s = project.settings
    return Fetcher(
        user_agent=s.user_agent, delay=s.delay, timeout=s.timeout, retries=s.retries,
        max_bytes=s.max_bytes, headers=s.headers,
    )


def _key_of(item: Dict[str, Any], key: Optional[str]) -> str:
    value = item.get(key) if key else None
    return str(value) if value not in (None, "") else item_hash(item)


def _dedupe(items: List[Dict[str, Any]], key: Optional[str]) -> List[Dict[str, Any]]:
    seen = set()
    out = []
    for item in items:
        k = _key_of(item, key)
        if k not in seen:
            seen.add(k)
            out.append(item)
    return out


def _searchable(item: Dict[str, Any]) -> str:
    parts = []
    for v in item.values():
        if isinstance(v, list):
            parts.extend(str(x) for x in v)
        elif isinstance(v, str):
            parts.append(v)
    return " ".join(parts)


class Runner:
    def __init__(self, project: Project, fetcher: Optional[Fetcher] = None, store: Optional[Store] = None):
        self.project = project
        self.fetcher = fetcher or make_fetcher(project)
        self.store = store or Store(project.resolve(project.settings.database))

    def close(self) -> None:
        self.fetcher.close()
        self.store.close()

    def __enter__(self) -> "Runner":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    # -- collecting ---------------------------------------------------------------------

    def _page_limit(self, job: Job, override: Optional[int]) -> int:
        if override:
            return override
        return job.max_pages or self.project.settings.max_pages

    def _fetch(self, url: str, out: Collected):
        try:
            page = self.fetcher.get(url)
        except RobotsDisallowed:
            out.warnings.append(f"skipped (robots.txt): {url}")
            log.info("robots.txt forbids %s, skipped", url)
            return None
        except FetchError as exc:
            out.errors.append(str(exc))
            out.failed_pages += 1
            log.warning("%s", exc)
            return None
        out.pages += 1
        return page

    def collect(self, job: Job, max_pages: Optional[int] = None) -> Collected:
        limit = self._page_limit(job, max_pages)
        if job.type == "list":
            out = self._collect_list(job, limit)
        elif job.type == "crawl":
            out = self._collect_crawl(job, limit)
        else:
            out = self._collect_feed(job, limit)
        key = job.key or ("url" if job.type in ("crawl", "feed") else None)
        out.items = _dedupe(out.items, key)
        return out

    def _collect_list(self, job: Job, limit: int) -> Collected:
        out = Collected()
        visited = set()
        for start in job.start_urls:
            url: Optional[str] = start
            while url and out.pages + out.failed_pages < limit and url not in visited:
                visited.add(url)
                page = self._fetch(url, out)
                if page is None:
                    break
                soup = make_soup(page.text)
                records = extract_items(soup, job.item, job.fields, page.url)
                if not records:
                    out.warnings.append(f"no item matched {job.item!r} on {page.url}")
                for r in records:
                    if job.keywords:
                        found = match_keywords(_searchable(r), job.keywords)
                        if not keywords_ok(found, job.keywords, job.match):
                            continue
                        r["matched_keywords"] = found
                    out.items.append(r)
                url = next_page_url(soup, job.next_page, page.url) if job.next_page else None
        return out

    def _collect_crawl(self, job: Job, limit: int) -> Collected:
        out = Collected()
        domains = {urlsplit(u).netloc.lower() for u in job.start_urls}
        allow = [re.compile(p) for p in job.allow]
        deny = [re.compile(p) for p in job.deny]
        queue = deque((normalize_url(u) or u, 0) for u in job.start_urls)
        queued = {u for u, _ in queue}
        while queue and out.pages + out.failed_pages < limit:
            url, depth = queue.popleft()
            page = self._fetch(url, out)
            if page is None:
                continue
            if page.content_type and "html" not in page.content_type and "xml" not in page.content_type:
                continue
            soup = make_soup(page.text)
            text = visible_text(soup)
            meta = page_metadata(soup, page.url)
            found = match_keywords(" ".join(filter(None, [meta.get("title"), meta.get("description"), text])), job.keywords)
            products = products_from_jsonld(soup, page.url) if job.extract_products else []
            if keywords_ok(found, job.keywords, job.match) and (products or not job.products_only):
                item: Dict[str, Any] = dict(meta)
                if job.keywords:
                    item["matched_keywords"] = found
                    item["snippet"] = snippet(text, found or job.keywords)
                else:
                    item["snippet"] = snippet(text, [])
                item["word_count"] = len(text.split())
                item["depth"] = depth
                for spec in job.fields:
                    item[spec.name] = extract_field(soup, spec, page.url)
                if products:
                    for k, v in products[0].items():
                        item[f"product_{k}"] = v
                out.items.append(item)
            if depth >= job.max_depth:
                continue
            for link in extract_links(soup, page.url, job.follow):
                if link in queued:
                    continue
                parts = urlsplit(link)
                if job.same_domain and parts.netloc.lower() not in domains:
                    continue
                if SKIP_EXTENSIONS.search(parts.path):
                    continue
                if allow and not any(p.search(link) for p in allow):
                    continue
                if any(p.search(link) for p in deny):
                    continue
                queued.add(link)
                queue.append((link, depth + 1))
        return out

    def _collect_feed(self, job: Job, limit: int) -> Collected:
        out = Collected()
        for start in job.start_urls[:limit]:
            page = self._fetch(start, out)
            if page is None:
                continue
            text, feed_url = page.text, page.url
            if not looks_like_feed(text):
                # an ordinary web page: look for the feed it advertises
                soup = make_soup(text)
                link = soup.find("link", attrs={"rel": "alternate", "type": re.compile(r"(rss|atom)\+xml", re.I)})
                if not link or not link.get("href"):
                    out.errors.append(f"{start}: not an RSS/Atom feed and no feed link found")
                    continue
                feed_url = normalize_url(urljoin(page.url, link["href"]))
                page = self._fetch(feed_url, out) if feed_url else None
                if page is None:
                    continue
                text = page.text
            try:
                entries = parse_feed(text, feed_url)
            except ValueError as exc:
                out.errors.append(f"{feed_url}: {exc}")
                continue
            for e in entries:
                e["feed"] = feed_url
                if job.keywords:
                    found = match_keywords(" ".join([e["title"], e["summary"], " ".join(e["categories"])]), job.keywords)
                    if not keywords_ok(found, job.keywords, job.match):
                        continue
                    e["matched_keywords"] = found
                for spec in job.fields:
                    e[spec.name] = None  # fields are for HTML jobs; keep the column for a stable schema
                out.items.append(e)
        return out

    # -- running ------------------------------------------------------------------------------

    def run_job(self, job: Job, write_outputs: bool = True, max_pages: Optional[int] = None) -> JobResult:
        log.info("job %s: starting (%s, %d start URL(s))", job.name, job.type, len(job.start_urls))
        run = self.store.start_run(job.name)
        try:
            collected = self.collect(job, max_pages=max_pages)
        except Exception as exc:  # a bug or an unexpected page must not leave the run open
            log.exception("job %s crashed", job.name)
            run.status = "failed"
            run.errors = [f"unexpected error: {exc!r}"]
            self.store.finish_run(run)
            return JobResult(job, run, [], [])
        run.pages = collected.pages
        run.errors = collected.errors + [f"warning: {w}" for w in collected.warnings]
        key = job.key or ("url" if job.type in ("crawl", "feed") else None)
        self.store.save_items(run, collected.items, key)
        if collected.errors and collected.pages == 0:
            run.status = "failed"
        elif collected.errors:
            run.status = "partial"
        else:
            run.status = "ok"
        self.store.finish_run(run)
        outputs = self.write_outputs(job, run, collected.items) if write_outputs else []
        log.info(
            "job %s: %s, %d page(s), %d item(s), %d new, %d changed, %d error(s)",
            job.name, run.status, run.pages, run.items, run.new_items, run.changed_items, len(collected.errors),
        )
        return JobResult(job, run, collected.items, outputs)

    def output_dir(self, job: Job) -> Path:
        return self.project.resolve(self.project.settings.output_dir) / job.name

    def write_outputs(self, job: Job, run: RunSummary, items: List[Dict[str, Any]], formats: Optional[List[str]] = None) -> List[Path]:
        folder = self.output_dir(job)
        stamp = datetime.fromisoformat(run.started_at).astimezone().strftime("%Y%m%d-%H%M%S")
        key = job.key or ("url" if job.type in ("crawl", "feed") else None)
        written: List[Path] = []
        ctx = None
        for fmt in formats or job.outputs:
            if fmt == "sqlite":
                written.append(exporters.write_sqlite(folder / f"{job.name}.sqlite", job.name, items, key))
                continue
            ext = {"markdown": "md"}.get(fmt, fmt)
            path = folder / f"{job.name}-{stamp}.{ext}"
            if fmt in ("html", "markdown"):
                if ctx is None:
                    ctx = report.build_context(job, run, items, self.store.changes(run.run_id),
                                               lambda k: self.store.item_by_key(job.name, k))
                report.write_report(path, fmt, ctx)
            elif fmt == "csv":
                exporters.write_csv(path, items)
            elif fmt == "json":
                exporters.write_json(path, items, {"job": job.name, "run_id": run.run_id, "status": run.status})
            elif fmt == "sql":
                exporters.write_sql(path, job.name, items, job.sql_dialect, key)
            latest = folder / f"{job.name}-latest.{ext}"
            shutil.copyfile(path, latest)
            written.append(path)
        return written

    def report_from_store(self, job: Job, fmt: str, path: Optional[Path] = None) -> Path:
        """Rebuild a report or export from the last finished run, without downloading anything."""
        run = self.store.last_run(job.name)
        if run is None:
            raise ValueError(f"job {job.name!r} has never run")
        items = self.store.items(job.name, run.run_id)
        if path is None:
            return self.write_outputs(job, run, items, [fmt])[0]
        key = job.key or ("url" if job.type in ("crawl", "feed") else None)
        if fmt in ("html", "markdown"):
            ctx = report.build_context(job, run, items, self.store.changes(run.run_id), lambda k: self.store.item_by_key(job.name, k))
            return report.write_report(path, fmt, ctx)
        if fmt == "csv":
            return exporters.write_csv(path, items)
        if fmt == "json":
            return exporters.write_json(path, items, {"job": job.name, "run_id": run.run_id})
        if fmt == "sql":
            return exporters.write_sql(path, job.name, items, job.sql_dialect, key)
        return exporters.write_sqlite(path, job.name, items, key)


def describe(item: Dict[str, Any]) -> str:
    return clean_text(" · ".join(f"{k}={v}" for k, v in item.items() if v not in (None, "", []))[:300])
