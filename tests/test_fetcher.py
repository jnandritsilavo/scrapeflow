import time
from email.utils import formatdate

import pytest

from scrapeflow.fetcher import FetchError, Fetcher, RobotsDisallowed, parse_retry_after, robots_agent_token


def test_robots_blocks_private_pages(site, fetcher):
    assert fetcher.get(site.base + "/blog/").status == 200
    with pytest.raises(RobotsDisallowed):
        fetcher.get(site.base + "/private/secret.html")
    assert "/private/secret.html" not in site.hits
    assert site.hits["/robots.txt"] == 1  # read once per site
    assert fetcher.stats.robots_blocked == 1


def test_robots_is_checked_after_redirects(site, fetcher):
    with pytest.raises(RobotsDisallowed):
        fetcher.get(site.base + "/redirect")
    assert "/private/secret.html" not in site.hits
    page = fetcher.get(site.base + "/moved")
    assert page.url.endswith("/blog/b.html") and "Rice" in page.text


def test_agent_specific_rules(site):
    bad = Fetcher("badbot/2.0", delay=0, sleep=lambda s: None)
    with pytest.raises(RobotsDisallowed):
        bad.get(site.base + "/blog/")
    bad.close()


def test_crawl_delay_is_honoured(site):
    site.robots = "User-agent: *\nCrawl-delay: 7\n"
    sleeps = []
    now = [100.0]
    f = Fetcher("tester/1.0", delay=1.0, sleep=lambda s: (sleeps.append(s), now.__setitem__(0, now[0] + s)),
                clock=lambda: now[0])
    f.get(site.base + "/blog/")
    f.get(site.base + "/blog/b.html")
    f.close()
    assert f.host_delay(site.base) == 7
    assert sleeps and max(sleeps) >= 6.9


def test_requests_are_spaced(site):
    sleeps = []
    now = [0.0]

    def sleep(s):
        sleeps.append(s)
        now[0] += s

    f = Fetcher("tester/1.0", delay=2.0, sleep=sleep, clock=lambda: now[0])
    for path in ("/blog/", "/blog/a.html", "/blog/b.html"):
        f.get(site.base + path)
    f.close()
    # robots.txt + 3 pages = 4 requests on one host -> at least 3 waits of 2 s
    assert sum(sleeps) == pytest.approx(6.0)


def test_missing_robots_allows_everything(site, fetcher):
    site.routes["/robots.txt"] = lambda: (404, {}, "")
    assert fetcher.get(site.base + "/private/secret.html").status == 200


def test_broken_robots_blocks_everything(site, fetcher):
    site.routes["/robots.txt"] = lambda: (503, {}, "")
    with pytest.raises(RobotsDisallowed):
        fetcher.get(site.base + "/blog/")


def test_429_is_retried_and_slows_down(site, fetcher):
    page = fetcher.get(site.base + "/flaky")
    assert "finally" in page.text
    assert site.hits["/flaky"] == 3
    assert fetcher.stats.retries == 2
    assert fetcher.host_delay(site.base) >= 1.0


def test_server_errors_give_up(site, fetcher):
    with pytest.raises(FetchError) as err:
        fetcher.get(site.base + "/error500")
    assert err.value.status == 500
    assert site.hits["/error500"] == 3  # 1 try + 2 retries


def test_404_is_not_retried(site, fetcher):
    with pytest.raises(FetchError):
        fetcher.get(site.base + "/missing")
    assert site.hits["/missing"] == 1


def test_size_limit(site):
    f = Fetcher("tester/1.0", delay=0, max_bytes=1000, sleep=lambda s: None)
    with pytest.raises(FetchError, match="larger"):
        f.get(site.base + "/big")
    f.close()


def test_charset_from_meta_when_header_has_none(site, fetcher):
    assert "Café é" in fetcher.get(site.base + "/accents").text


def test_only_http(fetcher):
    with pytest.raises(FetchError):
        fetcher.get("file:///etc/passwd")


def test_network_error_after_retries(fetcher):
    with pytest.raises(FetchError):
        fetcher.get("http://127.0.0.1:9/never")


def test_helpers():
    assert robots_agent_token("scrapeflow/1.0 (+https://x)") == "scrapeflow"
    assert parse_retry_after("120") == 120
    assert parse_retry_after(None) is None
    assert parse_retry_after("garbage") is None
    future = formatdate(time.time() + 30, usegmt=True)
    assert 25 <= parse_retry_after(future) <= 31
