"""A small local web site used by the tests (no Internet access needed)."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable, Dict, Tuple

import pytest

from scrapeflow.fetcher import Fetcher

ROBOTS = """\
User-agent: badbot
Disallow: /

User-agent: *
Disallow: /private/
"""


def product_page(n: int, items) -> str:
    cards = "".join(
        f'<article class="product"><h3><a href="/product/{i}.html" title="{name}">{name[:10]}</a></h3>'
        f'<p class="price">{price}</p><p class="stock">{stock}</p>'
        f'<span class="tag">t{i}a</span><span class="tag">t{i}b</span></article>'
        for i, name, price, stock in items
    )
    nxt = f'<ul class="pager"><li class="next"><a href="page{n + 1}.html">next</a></li></ul>' if n == 1 else ""
    return f"<html><head><title>Shop page {n}</title></head><body>{cards}{nxt}</body></html>"


class Site:
    def __init__(self):
        self.hits: Dict[str, int] = {}
        self.prices = {1: "£10.00", 2: "£20.50", 3: "1 250,75 €"}
        self.routes: Dict[str, Callable[[], Tuple[int, Dict[str, str], str]]] = {}
        self.robots = ROBOTS
        self._install()

    def _install(self):
        html = {"Content-Type": "text/html; charset=utf-8"}
        r = self.routes
        r["/robots.txt"] = lambda: (200, {"Content-Type": "text/plain"}, self.robots)
        r["/shop/page1.html"] = lambda: (200, html, product_page(1, [
            (1, "Alpha Book <b>bold</b>", self.prices[1], "In stock"),
            (2, "Beta Book", self.prices[2], "In stock"),
            (3, "Gamma Book", self.prices[3], "Out of stock"),
        ]))
        r["/shop/page2.html"] = lambda: (200, html, product_page(2, [
            (3, "Gamma Book", self.prices[3], "Out of stock"),
            (4, "Delta Python Guide", "$1,299.00", "In stock"),
        ]))
        r["/private/secret.html"] = lambda: (200, html, "<html><body>secret python</body></html>")
        r["/blog/"] = lambda: (200, html, """<html lang="en"><head><title>Blog</title>
            <meta name="description" content="A blog about many things"></head><body><h1>Blog</h1>
            <a href="/blog/a.html">A</a> <a href="b.html#top">B</a> <a href="/private/x.html">hidden</a>
            <a href="http://other.invalid/page">elsewhere</a> <a href="/files/doc.pdf">pdf</a>
            <a href="mailto:a@b.c">mail</a> <a href="/product/1.html">product</a></body></html>""")
        r["/blog/a.html"] = lambda: (200, html, """<html><head><title>Python tips</title>
            <meta property="article:published_time" content="2026-12-01T08:00:00Z"></head>
            <body><h1>Learning Python</h1><p>Some words about Python and SQL databases.</p>
            <script>var python = 1;</script><a href="/blog/deep.html">deeper</a></body></html>""")
        r["/blog/b.html"] = lambda: (200, html, "<html><head><title>Cooking</title></head><body><p>Rice and beans.</p></body></html>")
        r["/blog/deep.html"] = lambda: (200, html, "<html><head><title>Deep python</title></head><body>python again</body></html>")
        r["/product/1.html"] = lambda: (200, html, """<html><head><title>Lamp</title>
            <script type="application/ld+json">{"@context":"https://schema.org","@graph":[{"@type":"WebSite","name":"x"},
            {"@type":"Product","name":"Desk Lamp","sku":"L-1","brand":{"@type":"Brand","name":"Lumo"},
             "image":["/img/lamp.jpg"],
             "offers":[{"@type":"Offer","price":"45000","priceCurrency":"MGA","availability":"https://schema.org/InStock"}],
             "aggregateRating":{"ratingValue":"4.5","reviewCount":"12"}}]}</script></head>
            <body><h1>Desk Lamp</h1><p>A python-free lamp.</p></body></html>""")
        r["/feed.xml"] = lambda: (200, {"Content-Type": "application/rss+xml"}, """<?xml version="1.0" encoding="utf-8"?>
            <rss version="2.0" xmlns:dc="http://purl.org/dc/elements/1.1/"><channel><title>News</title>
            <item><title>Python 4 released</title><link>https://news.invalid/p4</link>
              <description>&lt;p&gt;Big &lt;b&gt;news&lt;/b&gt; for developers&lt;/p&gt;</description>
              <pubDate>Mon, 14 Dec 2026 10:00:00 +0000</pubDate><category>dev</category><dc:creator>Ana</dc:creator></item>
            <item><title>Weather today</title><link>https://news.invalid/w</link><description>Sunny</description></item>
            <item><title>SQL tricks</title><link>/sql</link><description>Databases and Python</description></item>
            </channel></rss>""")
        r["/atom.xml"] = lambda: (200, {"Content-Type": "application/atom+xml"}, """<?xml version="1.0" encoding="utf-8"?>
            <feed xmlns="http://www.w3.org/2005/Atom"><title>Atom</title>
            <entry><title>Atom entry</title><link rel="alternate" href="https://atom.invalid/1"/>
            <id>urn:1</id><updated>2026-12-10T09:00:00Z</updated><summary>About python</summary>
            <author><name>Bo</name></author><category term="tech"/></entry></feed>""")
        r["/news.html"] = lambda: (200, html, '<html><head><link rel="alternate" type="application/rss+xml" href="/feed.xml"></head><body>news</body></html>')
        r["/redirect"] = lambda: (302, {"Location": "/private/secret.html"}, "")
        r["/moved"] = lambda: (301, {"Location": "/blog/b.html"}, "")
        r["/error500"] = lambda: (500, html, "boom")
        r["/missing"] = lambda: (404, html, "nope")
        r["/accents"] = lambda: (200, {"Content-Type": "text/html"},
                                 '<html><head><meta charset="utf-8"><title>Café é</title></head><body>Ok</body></html>')
        r["/big"] = lambda: (200, html, "x" * 5000)

        def flaky():
            n = self.hits.get("/flaky", 0)
            if n <= 2:
                return 429, {"Retry-After": "0"}, "slow down"
            return 200, html, "<html><body><p class='ok'>finally</p></body></html>"

        r["/flaky"] = flaky


class _Handler(BaseHTTPRequestHandler):
    site: Site = None  # set per server

    def do_GET(self):  # noqa: N802
        path = self.path.split("?")[0]
        self.site.hits[path] = self.site.hits.get(path, 0) + 1
        route = self.site.routes.get(path)
        if route is None:
            status, headers, body = 404, {"Content-Type": "text/html"}, "not found"
        else:
            status, headers, body = route()
        data = body.encode("utf-8")
        self.send_response(status)
        for k, v in headers.items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


@pytest.fixture
def site():
    s = Site()
    handler = type("Handler", (_Handler,), {"site": s})
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    s.base = f"http://127.0.0.1:{server.server_address[1]}"
    yield s
    server.shutdown()
    server.server_close()


@pytest.fixture(autouse=True)
def _reset_logging():
    yield
    import logging

    logging.getLogger().handlers.clear()


@pytest.fixture
def fetcher():
    sleeps = []
    f = Fetcher("scrapeflow-test/1.0 (+https://example.invalid)", delay=0.0, retries=2, backoff=0.01,
                sleep=sleeps.append)
    f.sleeps = sleeps
    yield f
    f.close()


def write_project(tmp_path, data) -> str:
    path = tmp_path / "project.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return str(path)
