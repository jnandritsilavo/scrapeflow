"""Polite HTTP fetching: robots.txt, per-host rate limits, retries and size limits."""

from __future__ import annotations

import email.utils
import logging
import re
import threading
import time
import urllib.robotparser
from dataclasses import dataclass, field
from typing import Callable, Dict, Optional
from urllib.parse import urljoin, urlsplit

import requests

log = logging.getLogger("scrapeflow.fetcher")

RETRY_STATUSES = {429, 500, 502, 503, 504}
REDIRECT_STATUSES = {301, 302, 303, 307, 308}
CHARSET_RE = re.compile(r"""<meta[^>]+charset=["']?([\w.:-]+)|<\?xml[^>]+encoding=["']([\w.:-]+)""", re.I)


class FetchError(Exception):
    """A page could not be downloaded."""

    def __init__(self, url: str, message: str, status: Optional[int] = None):
        super().__init__(f"{url}: {message}")
        self.url = url
        self.status = status


class RobotsDisallowed(FetchError):
    """robots.txt does not allow this URL for our user agent."""

    def __init__(self, url: str):
        super().__init__(url, "blocked by robots.txt")


@dataclass
class Page:
    url: str
    status: int
    text: str
    headers: Dict[str, str]
    elapsed: float

    @property
    def content_type(self) -> str:
        return self.headers.get("Content-Type", "").split(";")[0].strip().lower()


@dataclass
class FetchStats:
    requests: int = 0
    pages: int = 0
    retries: int = 0
    robots_blocked: int = 0
    errors: int = 0
    bytes: int = 0


@dataclass
class _HostState:
    next_allowed: float = 0.0
    delay: float = 1.0
    robots: Optional[urllib.robotparser.RobotFileParser] = None
    robots_loaded: bool = False
    lock: threading.Lock = field(default_factory=threading.Lock)


def robots_agent_token(user_agent: str) -> str:
    """The product token robots.txt rules are matched against ("scrapeflow/1.0 (...)" -> "scrapeflow")."""
    token = user_agent.strip().split(" ")[0].split("/")[0]
    return token or "*"


def parse_retry_after(value: Optional[str], now: Optional[float] = None) -> Optional[float]:
    """Seconds to wait from a Retry-After header (delta seconds or HTTP date)."""
    if not value:
        return None
    value = value.strip()
    if value.isdigit():
        return float(value)
    try:
        parsed = email.utils.parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    if parsed is None:
        return None
    now = time.time() if now is None else now
    return max(0.0, parsed.timestamp() - now)


class Fetcher:
    """Downloads pages the polite way.

    * robots.txt is read once per host and always obeyed, including its Crawl-delay
      and Request-rate lines and for every redirect target.
    * Requests to the same host are spaced by at least ``delay`` seconds.
    * 429 and 5xx answers are retried with exponential backoff; Retry-After is honoured
      and a 429 doubles the delay for that host for the rest of the run.
    """

    def __init__(
        self,
        user_agent: str,
        delay: float = 1.0,
        timeout: float = 20.0,
        retries: int = 3,
        backoff: float = 2.0,
        max_backoff: float = 120.0,
        max_bytes: int = 10 * 1024 * 1024,
        max_redirects: int = 5,
        headers: Optional[Dict[str, str]] = None,
        session: Optional[requests.Session] = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.user_agent = user_agent
        self.agent_token = robots_agent_token(user_agent)
        self.delay = max(0.0, float(delay))
        self.timeout = timeout
        self.retries = max(0, int(retries))
        self.backoff = backoff
        self.max_backoff = max_backoff
        self.max_bytes = max_bytes
        self.max_redirects = max_redirects
        self.session = session or requests.Session()
        self.session.headers.update(
            {
                "User-Agent": user_agent,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,"
                "application/rss+xml,application/atom+xml,application/json;q=0.8,*/*;q=0.5",
                "Accept-Language": "en,fr;q=0.8,*;q=0.5",
            }
        )
        if headers:
            self.session.headers.update(headers)
        self._sleep = sleep
        self._clock = clock
        self._hosts: Dict[str, _HostState] = {}
        self._hosts_lock = threading.Lock()
        self.stats = FetchStats()

    # -- hosts and robots.txt -------------------------------------------------

    @staticmethod
    def _origin(url: str) -> str:
        parts = urlsplit(url)
        return f"{parts.scheme}://{parts.netloc}".lower()

    def _host(self, url: str) -> _HostState:
        origin = self._origin(url)
        with self._hosts_lock:
            if origin not in self._hosts:
                self._hosts[origin] = _HostState(delay=self.delay)
            return self._hosts[origin]

    def _load_robots(self, url: str, state: _HostState) -> None:
        robots_url = self._origin(url) + "/robots.txt"
        parser = urllib.robotparser.RobotFileParser(robots_url)
        try:
            self._wait_turn(state)
            self.stats.requests += 1
            resp = self.session.get(robots_url, timeout=self.timeout, allow_redirects=True)
            status = resp.status_code
            if status >= 500 or status == 429:
                # RFC 9309: an unreachable robots.txt means "assume complete disallow".
                log.warning("robots.txt at %s answered %s; treating the site as disallowed", robots_url, status)
                parser.disallow_all = True
            elif status >= 400:
                # RFC 9309: robots.txt missing (4xx) means everything is allowed.
                parser.allow_all = True
            else:
                parser.parse(resp.text[: 512 * 1024].splitlines())
        except requests.RequestException as exc:
            log.warning("could not read %s (%s); treating the site as disallowed", robots_url, exc)
            parser.disallow_all = True
        parser.modified()
        state.robots = parser
        state.robots_loaded = True
        crawl_delay = parser.crawl_delay(self.agent_token)
        rate = parser.request_rate(self.agent_token)
        extra = 0.0
        if crawl_delay:
            extra = float(crawl_delay)
        if rate and rate.requests:
            extra = max(extra, rate.seconds / rate.requests)
        if extra > state.delay:
            log.info("%s asks for %.1fs between requests", self._origin(url), extra)
            state.delay = extra

    def allowed(self, url: str) -> bool:
        """True when robots.txt lets our user agent fetch ``url``."""
        state = self._host(url)
        with state.lock:
            if not state.robots_loaded:
                self._load_robots(url, state)
        assert state.robots is not None
        return state.robots.can_fetch(self.agent_token, url)

    def host_delay(self, url: str) -> float:
        return self._host(url).delay

    # -- rate limiting --------------------------------------------------------

    def _wait_turn(self, state: _HostState) -> None:
        now = self._clock()
        if state.next_allowed > now:
            self._sleep(state.next_allowed - now)
        state.next_allowed = max(now, state.next_allowed) + state.delay

    # -- fetching -------------------------------------------------------------

    def get(self, url: str) -> Page:
        """Download ``url`` (following redirects) or raise FetchError / RobotsDisallowed."""
        if urlsplit(url).scheme not in ("http", "https"):
            raise FetchError(url, "only http and https URLs are supported")
        current = url
        for _ in range(self.max_redirects + 1):
            if not self.allowed(current):
                self.stats.robots_blocked += 1
                raise RobotsDisallowed(current)
            resp = self._request(current)
            if resp.status_code in REDIRECT_STATUSES and resp.headers.get("Location"):
                current = urljoin(current, resp.headers["Location"])
                resp.close()
                continue
            return self._to_page(current, resp)
        raise FetchError(url, f"more than {self.max_redirects} redirects")

    def _request(self, url: str) -> requests.Response:
        state = self._host(url)
        attempt = 0
        while True:
            with state.lock:
                self._wait_turn(state)
            self.stats.requests += 1
            try:
                resp = self.session.get(url, timeout=self.timeout, allow_redirects=False, stream=True)
            except requests.RequestException as exc:
                if attempt >= self.retries:
                    self.stats.errors += 1
                    raise FetchError(url, f"network error: {exc}") from exc
                wait = self._backoff_for(attempt)
                log.warning("network error on %s (%s), retrying in %.1fs", url, exc, wait)
            else:
                if resp.status_code not in RETRY_STATUSES:
                    return resp
                retry_after = parse_retry_after(resp.headers.get("Retry-After"))
                status = resp.status_code
                resp.close()
                if status == 429:
                    state.delay = min(max(state.delay * 2, 1.0), self.max_backoff)
                    log.warning("%s rate limited us; delay for this site is now %.1fs", self._origin(url), state.delay)
                if attempt >= self.retries:
                    self.stats.errors += 1
                    raise FetchError(url, f"HTTP {status} after {attempt + 1} attempts", status)
                if retry_after is not None and retry_after > self.max_backoff:
                    self.stats.errors += 1
                    raise FetchError(url, f"HTTP {status}; server asks to wait {retry_after:.0f}s", status)
                wait = max(retry_after or 0.0, self._backoff_for(attempt))
                log.warning("HTTP %s on %s, retrying in %.1fs", status, url, wait)
            self.stats.retries += 1
            attempt += 1
            self._sleep(wait)
            # the wait already covers the politeness delay
            state.next_allowed = self._clock()

    def _backoff_for(self, attempt: int) -> float:
        return min(self.backoff * (2 ** attempt), self.max_backoff)

    def _to_page(self, url: str, resp: requests.Response) -> Page:
        try:
            if resp.status_code >= 400:
                self.stats.errors += 1
                raise FetchError(url, f"HTTP {resp.status_code}", resp.status_code)
            length = resp.headers.get("Content-Length")
            if length and length.isdigit() and int(length) > self.max_bytes:
                raise FetchError(url, f"page larger than {self.max_bytes} bytes")
            chunks = []
            size = 0
            for chunk in resp.iter_content(64 * 1024):
                size += len(chunk)
                if size > self.max_bytes:
                    raise FetchError(url, f"page larger than {self.max_bytes} bytes")
                chunks.append(chunk)
            body = b"".join(chunks)
            encoding = resp.encoding
            declared = "charset" in resp.headers.get("Content-Type", "").lower()
            if not encoding or (encoding.lower() == "iso-8859-1" and not declared):
                m = CHARSET_RE.search(body[:4096].decode("ascii", "ignore"))
                encoding = (m.group(1) or m.group(2)) if m else (resp.apparent_encoding or "utf-8")
            try:
                text = body.decode(encoding, errors="replace")
            except LookupError:
                text = body.decode("utf-8", errors="replace")
            self.stats.pages += 1
            self.stats.bytes += size
            elapsed = resp.elapsed.total_seconds() if resp.elapsed else 0.0
            return Page(url=url, status=resp.status_code, text=text, headers=dict(resp.headers), elapsed=elapsed)
        finally:
            resp.close()

    def close(self) -> None:
        self.session.close()
