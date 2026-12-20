"""Turning HTML and feeds into records."""

from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Dict, Iterable, List, Optional
from urllib.parse import urldefrag, urljoin, urlsplit

from bs4 import BeautifulSoup, FeatureNotFound, Tag

from .config import FieldSpec

FALSE_WORDS = {"", "0", "no", "non", "false", "faux", "out of stock", "unavailable", "sold out", "épuisé", "rupture"}
SPACE_RE = re.compile(r"[\s\u00a0\u202f\u2009]+")


def make_soup(html: str) -> BeautifulSoup:
    try:
        return BeautifulSoup(html, "lxml")
    except FeatureNotFound:  # lxml is optional
        return BeautifulSoup(html, "html.parser")


def clean_text(value: Optional[str]) -> str:
    return SPACE_RE.sub(" ", value or "").strip()


# -- value conversion ---------------------------------------------------------


def parse_number(text: Any) -> Optional[float]:
    """Read a number written the English or the French way.

    "£51.77" -> 51.77, "1 250 000 Ar" -> 1250000, "1.234,56 €" -> 1234.56, "$1,299" -> 1299
    """
    if text is None:
        return None
    if isinstance(text, (int, float)):
        return float(text)
    s = SPACE_RE.sub("", str(text))
    m = re.search(r"-?\d[\d.,]*", s)
    if not m:
        return None
    num = m.group(0).rstrip(".,")
    negative = num.startswith("-")
    num = num.lstrip("-")
    if "," in num and "." in num:
        if num.rfind(",") > num.rfind("."):
            num = num.replace(".", "").replace(",", ".")
        else:
            num = num.replace(",", "")
    elif "," in num:
        parts = num.split(",")
        if len(parts) > 2 or len(parts[1]) == 3:
            num = num.replace(",", "")
        else:
            num = num.replace(",", ".")
    elif num.count(".") > 1:
        num = num.replace(".", "")
    try:
        value = float(num)
    except ValueError:
        return None
    return -value if negative else value


DATE_FORMATS = (
    "%Y-%m-%d", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%d/%m/%Y", "%d/%m/%Y %H:%M",
    "%d-%m-%Y", "%d.%m.%Y", "%B %d, %Y", "%b %d, %Y", "%d %B %Y", "%d %b %Y", "%Y/%m/%d",
)


def parse_date(text: Any) -> Optional[str]:
    """ISO 8601 text for a date found in ``text``, or None."""
    if text is None:
        return None
    s = clean_text(str(text))
    if not s:
        return None
    iso = s.replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(iso).isoformat()
    except ValueError:
        pass
    try:
        dt = parsedate_to_datetime(s)
        if dt is not None:
            return dt.isoformat()
    except (TypeError, ValueError, IndexError):
        pass
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(s, fmt).isoformat()
        except ValueError:
            continue
    return None


def convert(raw: Optional[str], ftype: str, base_url: str) -> Any:
    if raw is None:
        return None
    if ftype in ("text", "html"):
        return raw
    if ftype == "url":
        raw = raw.strip()
        return urljoin(base_url, raw) if raw else None
    if ftype in ("float", "number", "price"):
        return parse_number(raw)
    if ftype == "int":
        n = parse_number(raw)
        return int(round(n)) if n is not None else None
    if ftype == "date":
        return parse_date(raw)
    if ftype == "bool":
        return clean_text(raw).lower() not in FALSE_WORDS
    return raw


def _raw_value(el: Tag, spec: FieldSpec) -> Optional[str]:
    attr = spec.attr
    if attr in (None, "text"):
        if spec.type == "html":
            return el.decode_contents().strip()
        return clean_text(el.get_text(" "))
    if attr == "html":
        return el.decode_contents().strip()
    value = el.get(attr)
    if isinstance(value, list):  # class, rel...
        value = " ".join(value)
    return value


def extract_field(scope: Tag, spec: FieldSpec, base_url: str) -> Any:
    if spec.selector:
        elements = scope.select(spec.selector) if spec.all else [e for e in [scope.select_one(spec.selector)] if e]
    else:
        elements = [scope]
    values = []
    for el in elements:
        raw = _raw_value(el, spec)
        if raw is not None and spec.regex:
            m = re.search(spec.regex, raw)
            raw = (m.group(1) if m.groups() else m.group(0)) if m else None
        value = convert(raw, spec.type, base_url)
        if value is not None and value != "":
            values.append(value)
    if spec.type == "bool" and not spec.all:
        return bool(values and values[0])
    if spec.all:
        return values if values else spec.default
    return values[0] if values else spec.default


def extract_items(soup: BeautifulSoup, item_selector: str, fields: List[FieldSpec], base_url: str) -> List[Dict[str, Any]]:
    """One record per element matching ``item_selector``. Records missing a required field are dropped."""
    records = []
    for el in soup.select(item_selector):
        record = {spec.name: extract_field(el, spec, base_url) for spec in fields}
        if any(spec.required and record.get(spec.name) in (None, "", []) for spec in fields):
            continue
        if all(v in (None, "", [], False) for v in record.values()):
            continue
        records.append(record)
    return records


# -- links ----------------------------------------------------------------------


def extract_links(soup: BeautifulSoup, base_url: str, selector: Optional[str] = None) -> List[str]:
    links: List[str] = []
    seen = set()
    for a in soup.select(selector or "a[href]"):
        href = a.get("href")
        if not href:
            continue
        href = href.strip()
        if href.startswith(("mailto:", "tel:", "javascript:", "data:")):
            continue
        url = normalize_url(urljoin(base_url, href))
        if url and url not in seen:
            seen.add(url)
            links.append(url)
    return links


def normalize_url(url: str) -> Optional[str]:
    url, _ = urldefrag(url)
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        return None
    return parts._replace(scheme=parts.scheme.lower(), netloc=parts.netloc.lower()).geturl()


def next_page_url(soup: BeautifulSoup, selector: str, base_url: str) -> Optional[str]:
    el = soup.select_one(selector)
    if el is None:
        return None
    href = el.get("href")
    if not href:
        inner = el.find("a", href=True)
        href = inner.get("href") if inner else None
    if not href:
        return None
    return normalize_url(urljoin(base_url, href))


# -- keywords -------------------------------------------------------------------


def keyword_pattern(keyword: str) -> re.Pattern:
    return re.compile(r"(?<!\w)" + re.escape(keyword.strip()) + r"(?!\w)", re.IGNORECASE)


def match_keywords(text: str, keywords: List[str]) -> List[str]:
    return [k for k in keywords if keyword_pattern(k).search(text or "")]


def keywords_ok(found: List[str], keywords: List[str], mode: str) -> bool:
    if not keywords:
        return True
    return len(found) == len(keywords) if mode == "all" else bool(found)


def snippet(text: str, keywords: List[str], width: int = 160) -> str:
    text = clean_text(text)
    for k in keywords:
        m = keyword_pattern(k).search(text)
        if m:
            start = max(0, m.start() - width // 2)
            end = min(len(text), m.end() + width // 2)
            return ("…" if start else "") + text[start:end].strip() + ("…" if end < len(text) else "")
    return text[:width] + ("…" if len(text) > width else "")


# -- page metadata and products ---------------------------------------------------


def _meta(soup: BeautifulSoup, *names: str) -> Optional[str]:
    for name in names:
        el = soup.find("meta", attrs={"property": name}) or soup.find("meta", attrs={"name": name}) or soup.find(
            "meta", attrs={"itemprop": name}
        )
        if el and el.get("content"):
            return clean_text(el["content"])
    return None


def visible_text(soup: BeautifulSoup) -> str:
    body = soup.body or soup
    parts = []
    for el in body.find_all(string=True):
        if el.parent and el.parent.name in ("script", "style", "noscript", "template", "svg", "head"):
            continue
        parts.append(el)
    return clean_text(" ".join(parts))


def page_metadata(soup: BeautifulSoup, url: str) -> Dict[str, Any]:
    title = clean_text(soup.title.get_text()) if soup.title else None
    h1 = soup.find("h1")
    canonical = soup.find("link", rel="canonical")
    time_el = soup.find("time", attrs={"datetime": True})
    published = _meta(soup, "article:published_time", "datePublished", "date", "dc.date") or (
        time_el.get("datetime") if time_el else None
    )
    html_el = soup.find("html")
    return {
        "url": url,
        "title": title or _meta(soup, "og:title"),
        "description": _meta(soup, "description", "og:description", "twitter:description"),
        "h1": clean_text(h1.get_text(" ")) if h1 else None,
        "canonical": urljoin(url, canonical["href"]) if canonical and canonical.get("href") else None,
        "language": html_el.get("lang") if html_el else None,
        "published": parse_date(published) or published,
    }


def _first(value: Any) -> Any:
    if isinstance(value, list):
        return value[0] if value else None
    return value


def _jsonld_nodes(soup: BeautifulSoup) -> Iterable[Dict[str, Any]]:
    for script in soup.find_all("script", attrs={"type": re.compile(r"ld\+json", re.I)}):
        raw = script.string or script.get_text()
        if not raw or not raw.strip():
            continue
        try:
            data = json.loads(raw.strip())
        except ValueError:
            continue
        stack = [data]
        while stack:
            node = stack.pop()
            if isinstance(node, list):
                stack.extend(node)
            elif isinstance(node, dict):
                yield node
                for key in ("@graph", "itemListElement", "mainEntity", "item"):
                    if key in node:
                        stack.append(node[key])


def _is_type(node: Dict[str, Any], name: str) -> bool:
    t = node.get("@type")
    types = t if isinstance(t, list) else [t]
    return any(isinstance(x, str) and x.split("/")[-1].lower() == name.lower() for x in types)


def products_from_jsonld(soup: BeautifulSoup, base_url: str) -> List[Dict[str, Any]]:
    """schema.org Product records from JSON-LD blocks (used by most online shops)."""
    products = []
    for node in _jsonld_nodes(soup):
        if not (_is_type(node, "Product") or _is_type(node, "ProductGroup")):
            continue
        offers = node.get("offers") or {}
        if isinstance(offers, list):
            offers = offers[0] if offers else {}
        if not isinstance(offers, dict):
            offers = {}
        price = offers.get("price", offers.get("lowPrice"))
        if price is None and isinstance(offers.get("priceSpecification"), dict):
            price = offers["priceSpecification"].get("price")
        brand = node.get("brand")
        if isinstance(brand, dict):
            brand = brand.get("name")
        rating = node.get("aggregateRating") or {}
        if not isinstance(rating, dict):
            rating = {}
        availability = offers.get("availability")
        image = _first(node.get("image"))
        if isinstance(image, dict):
            image = image.get("url")
        url = node.get("url") or offers.get("url") or base_url
        products.append(
            {
                "name": clean_text(str(node.get("name") or "")) or None,
                "sku": node.get("sku") or node.get("gtin13") or node.get("mpn"),
                "brand": _first(brand),
                "price": parse_number(price),
                "currency": offers.get("priceCurrency"),
                "availability": availability.rstrip("/").split("/")[-1] if isinstance(availability, str) else None,
                "rating": parse_number(rating.get("ratingValue")),
                "review_count": parse_number(rating.get("reviewCount") or rating.get("ratingCount")),
                "image": urljoin(base_url, image) if isinstance(image, str) else None,
                "url": urljoin(base_url, url) if isinstance(url, str) else base_url,
            }
        )
    if not products:
        amount = _meta(soup, "product:price:amount", "og:price:amount")
        if amount:
            products.append(
                {
                    "name": _meta(soup, "og:title") or (clean_text(soup.title.get_text()) if soup.title else None),
                    "sku": None,
                    "brand": _meta(soup, "product:brand"),
                    "price": parse_number(amount),
                    "currency": _meta(soup, "product:price:currency", "og:price:currency"),
                    "availability": _meta(soup, "product:availability", "og:availability"),
                    "rating": None,
                    "review_count": None,
                    "image": _meta(soup, "og:image"),
                    "url": base_url,
                }
            )
    return products


# -- feeds --------------------------------------------------------------------------


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower() if isinstance(tag, str) else ""


def _child(el: ET.Element, *names: str) -> Optional[ET.Element]:
    for c in el:
        if _local(c.tag) in names:
            return c
    return None


def _children_text(el: ET.Element, name: str) -> List[str]:
    return [clean_text(c.text or c.get("term") or "") for c in el if _local(c.tag) == name and (c.text or c.get("term"))]


def _html_to_text(value: Optional[str]) -> str:
    if not value:
        return ""
    if "<" not in value:
        return clean_text(value)
    return clean_text(make_soup(value).get_text(" "))


def looks_like_feed(text: str) -> bool:
    head = text.lstrip()[:600].lower()
    return head.startswith("<?xml") and ("<rss" in head or "<feed" in head or "<rdf" in head) or head.startswith(
        ("<rss", "<feed", "<rdf")
    )


def parse_feed(xml_text: str, base_url: str) -> List[Dict[str, Any]]:
    """Entries of an RSS 0.9x/1.0/2.0 or Atom feed."""
    if "<!ENTITY" in xml_text[:4096].upper():
        raise ValueError("feeds that declare XML entities are refused")
    try:
        root = ET.fromstring(xml_text.encode("utf-8") if isinstance(xml_text, str) else xml_text)
    except ET.ParseError as exc:
        raise ValueError(f"not a valid feed: {exc}") from exc
    entries = []
    for el in root.iter():
        name = _local(el.tag)
        if name not in ("item", "entry"):
            continue
        title = _child(el, "title")
        link = None
        for c in el:
            if _local(c.tag) == "link":
                if c.get("href") and c.get("rel", "alternate") == "alternate":
                    link = c.get("href")
                    break
                if c.text and c.text.strip():
                    link = c.text.strip()
                    break
        summary = _child(el, "description", "summary", "content", "encoded")
        date_el = _child(el, "pubdate", "published", "updated", "date")
        guid = _child(el, "guid", "id")
        author = _child(el, "author", "creator")
        author_name = None
        if author is not None:
            name_el = _child(author, "name")
            author_name = clean_text((name_el.text if name_el is not None else author.text) or "") or None
        entries.append(
            {
                "title": _html_to_text(title.text if title is not None else ""),
                "url": urljoin(base_url, link) if link else None,
                "summary": _html_to_text(summary.text if summary is not None else "")[:1000],
                "published": parse_date(date_el.text) if date_el is not None else None,
                "author": author_name,
                "categories": _children_text(el, "category"),
                "guid": clean_text(guid.text) if guid is not None and guid.text else None,
            }
        )
    return entries


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()
