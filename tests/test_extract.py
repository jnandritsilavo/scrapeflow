import pytest

from scrapeflow.config import FieldSpec
from scrapeflow.extract import (
    convert, extract_items, extract_links, looks_like_feed, make_soup, match_keywords, next_page_url,
    page_metadata, parse_date, parse_feed, parse_number, products_from_jsonld, snippet, visible_text,
)


@pytest.mark.parametrize("text,expected", [
    ("£51.77", 51.77),
    ("1 250 000 Ar", 1250000),
    ("1\u202f250\u00a0000 MGA", 1250000),
    ("1.234,56 €", 1234.56),
    ("$1,299.00", 1299.0),
    ("$1,299", 1299.0),
    ("12,50 €", 12.5),
    ("1.250.000", 1250000),
    ("-3.5", -3.5),
    ("Price: 7.", 7.0),
    ("free", None),
    (None, None),
    (42, 42.0),
])
def test_parse_number(text, expected):
    assert parse_number(text) == expected


@pytest.mark.parametrize("text,expected", [
    ("2026-12-01", "2026-12-01T00:00:00"),
    ("2026-12-01T08:00:00Z", "2026-12-01T08:00:00+00:00"),
    ("Mon, 14 Dec 2026 10:00:00 +0000", "2026-12-14T10:00:00+00:00"),
    ("14/12/2026", "2026-12-14T00:00:00"),
    ("December 3, 2026", "2026-12-03T00:00:00"),
    ("someday", None),
    ("", None),
])
def test_parse_date(text, expected):
    assert parse_date(text) == expected


def test_convert_types():
    base = "https://site.test/a/b.html"
    assert convert("../c.html", "url", base) == "https://site.test/c.html"
    assert convert("3 items", "int", base) == 3
    assert convert("In stock", "bool", base) is True
    assert convert("Out of stock", "bool", base) is False
    assert convert(None, "text", base) is None


HTML = """
<div class="card"><a class="t" href="/p/1" title="One">One</a><span class="p">£1.50</span>
  <span class="tag">a</span><span class="tag">b</span><span class="sku">SKU: AB-12</span></div>
<div class="card"><a class="t" href="/p/2" title="Two">Two</a><span class="tag">c</span></div>
<div class="card"></div>
"""


def test_extract_items_fields_regex_all_required():
    soup = make_soup(HTML)
    fields = [
        FieldSpec("title", "a.t", attr="title"),
        FieldSpec("url", "a.t", attr="href", type="url"),
        FieldSpec("price", "span.p", type="price", default=0),
        FieldSpec("tags", "span.tag", all=True),
        FieldSpec("sku", "span.sku", regex=r"SKU:\s*(\S+)"),
    ]
    items = extract_items(soup, "div.card", fields, "https://shop.test/list")
    assert items == [
        {"title": "One", "url": "https://shop.test/p/1", "price": 1.5, "tags": ["a", "b"], "sku": "AB-12"},
        {"title": "Two", "url": "https://shop.test/p/2", "price": 0, "tags": ["c"], "sku": None},
    ]
    fields[2].required = True
    fields[2].default = None
    assert [i["title"] for i in extract_items(soup, "div.card", fields, "https://shop.test/")] == ["One"]


def test_links_and_next_page():
    soup = make_soup('<a href="/x#frag">x</a><a href="/x">dup</a><a href="mailto:a@b">m</a>'
                     '<a href="javascript:void(0)">j</a><a href="HTTPS://Other.TEST/y">y</a>'
                     '<li class="next"><a href="?page=2">next</a></li>')
    assert extract_links(soup, "https://s.test/list") == [
        "https://s.test/x", "https://other.test/y", "https://s.test/list?page=2"]
    assert next_page_url(soup, "li.next", "https://s.test/list") == "https://s.test/list?page=2"
    assert next_page_url(soup, "li.prev a", "https://s.test/list") is None


def test_keywords_are_whole_words_and_case_insensitive():
    text = "Pythonic code. PYTHON rocks. Café au lait."
    assert match_keywords(text, ["python", "java", "café", "lait"]) == ["python", "café", "lait"]
    assert match_keywords("pythonic", ["python"]) == []
    assert "PYTHON" in snippet("a " * 200 + "PYTHON rocks " + "b " * 200, ["python"], width=40)


def test_metadata_and_visible_text():
    soup = make_soup('<html lang="fr"><head><title> T </title><meta name="description" content="D">'
                     '<link rel="canonical" href="/c"></head><body><h1>H <b>1</b></h1><script>hidden()</script>'
                     '<time datetime="2026-01-02">2 Jan</time><p>Visible</p></body></html>')
    meta = page_metadata(soup, "https://s.test/p")
    assert meta["title"] == "T" and meta["description"] == "D" and meta["h1"] == "H 1"
    assert meta["canonical"] == "https://s.test/c" and meta["language"] == "fr"
    assert meta["published"] == "2026-01-02T00:00:00"
    assert "hidden" not in visible_text(soup) and "Visible" in visible_text(soup)


def test_products_from_jsonld_variants():
    soup = make_soup("""<script type="application/ld+json">[{"@type":["Thing","Product"],"name":"Mug",
      "offers":{"@type":"AggregateOffer","lowPrice":"9,90","priceCurrency":"EUR"}}]</script>
      <script type="application/ld+json">{ not json }</script>""")
    [p] = products_from_jsonld(soup, "https://s.test/mug")
    assert p["name"] == "Mug" and p["price"] == 9.9 and p["currency"] == "EUR" and p["url"] == "https://s.test/mug"

    soup = make_soup('<meta property="og:title" content="Chair"><meta property="product:price:amount" content="120000">'
                     '<meta property="product:price:currency" content="MGA">')
    [p] = products_from_jsonld(soup, "https://s.test/chair")
    assert (p["name"], p["price"], p["currency"]) == ("Chair", 120000, "MGA")
    assert products_from_jsonld(make_soup("<p>nothing</p>"), "https://s.test/") == []


def test_parse_rss_and_atom():
    rss = """<?xml version="1.0"?><rss version="2.0"><channel><item><title>A &amp; B</title><link>/a</link>
      <description>&lt;p&gt;Hello &lt;i&gt;world&lt;/i&gt;&lt;/p&gt;</description><guid>g1</guid>
      <pubDate>Tue, 01 Dec 2026 07:00:00 GMT</pubDate></item></channel></rss>"""
    assert looks_like_feed(rss)
    [e] = parse_feed(rss, "https://f.test/feed")
    assert e["title"] == "A & B" and e["url"] == "https://f.test/a" and e["summary"] == "Hello world"
    assert e["guid"] == "g1" and e["published"].startswith("2026-12-01T07:00:00")

    atom = """<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>T</title>
      <link rel="self" href="https://x.test/self"/><link href="https://x.test/alt"/>
      <published>2026-12-02T00:00:00Z</published><content type="html">&lt;b&gt;Body&lt;/b&gt;</content></entry></feed>"""
    [e] = parse_feed(atom, "https://x.test/")
    assert e["url"] == "https://x.test/alt" and e["summary"] == "Body"


def test_feed_with_entities_is_refused():
    evil = '<?xml version="1.0"?><!DOCTYPE r [<!ENTITY a "aaaa">]><rss><channel><item><title>&a;</title></item></channel></rss>'
    with pytest.raises(ValueError):
        parse_feed(evil, "https://x.test/")
    with pytest.raises(ValueError):
        parse_feed("<rss><channel>", "https://x.test/")
