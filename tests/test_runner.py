import json
import sqlite3

from scrapeflow.config import parse_project
from scrapeflow.runner import Runner
from scrapeflow.store import Store

SHOP_FIELDS = {
    "title": {"selector": "h3 a", "attr": "title"},
    "price": {"selector": "p.price", "type": "price"},
    "in_stock": {"selector": "p.stock", "type": "bool"},
    "tags": {"selector": "span.tag", "all": True},
    "url": {"selector": "h3 a", "attr": "href", "type": "url"},
}


def make_runner(tmp_path, fetcher, jobs):
    project = parse_project({
        "settings": {"database": str(tmp_path / "db.sqlite"), "output_dir": str(tmp_path / "out")},
        "jobs": jobs,
    })
    return Runner(project, fetcher=fetcher)


def shop_job(site, **extra):
    job = {"name": "shop", "type": "list", "start_urls": [site.base + "/shop/page1.html"], "item": "article.product",
           "fields": SHOP_FIELDS, "key": "url", "next_page": "li.next a", "outputs": ["html", "markdown", "csv", "json", "sql", "sqlite"]}
    job.update(extra)
    return job


def test_list_job_pages_dedupes_and_exports(site, fetcher, tmp_path):
    runner = make_runner(tmp_path, fetcher, [shop_job(site)])
    result = runner.run_job(runner.project.job("shop"))
    run = result.run
    assert run.status == "ok" and run.pages == 2
    assert [i["title"] for i in result.items] == ["Alpha Book <b>bold</b>", "Beta Book", "Gamma Book", "Delta Python Guide"]
    assert [i["price"] for i in result.items] == [10.0, 20.5, 1250.75, 1299.0]
    assert [i["in_stock"] for i in result.items] == [True, True, False, True]
    assert result.items[0]["tags"] == ["t1a", "t1b"]
    assert run.new_items == 4 and run.changed_items == 0

    names = sorted(p.name for p in result.outputs)
    assert any(n.endswith(".html") for n in names) and "shop.sqlite" in names
    out = tmp_path / "out" / "shop"
    for ext in ("html", "md", "csv", "json", "sql"):
        assert (out / f"shop-latest.{ext}").exists()

    page = (out / "shop-latest.html").read_text(encoding="utf-8")
    assert "Alpha Book &lt;b&gt;bold&lt;/b&gt;" in page and "<b>bold</b>" not in page  # escaped
    assert "Delta Python Guide" in page

    data = json.loads((out / "shop-latest.json").read_text(encoding="utf-8"))
    assert data["count"] == 4

    csv_text = (out / "shop-latest.csv").read_text(encoding="utf-8-sig")
    assert csv_text.splitlines()[0] == "title,price,in_stock,tags,url" and "t1a | t1b" in csv_text

    db = sqlite3.connect(out / "shop.sqlite")
    assert db.execute("SELECT COUNT(*), SUM(price) FROM shop").fetchone() == (4, 10.0 + 20.5 + 1250.75 + 1299.0)
    db.close()

    sql = (out / "shop-latest.sql").read_text(encoding="utf-8")
    mem = sqlite3.connect(":memory:")
    mem.executescript(sql)
    assert mem.execute("SELECT title FROM shop WHERE in_stock = 0").fetchone() == ("Gamma Book",)
    runner.close()


def test_change_detection_between_runs(site, fetcher, tmp_path):
    runner = make_runner(tmp_path, fetcher, [shop_job(site, outputs=["html", "sqlite"])])
    job = runner.project.job("shop")
    runner.run_job(job)
    site.prices[2] = "£18.00"
    second = runner.run_job(job)
    assert second.run.new_items == 0 and second.run.changed_items == 1
    changes = [c for c in runner.store.changes(second.run.run_id) if c["kind"] == "changed"]
    assert [(c["field"], c["old_value"], c["new_value"]) for c in changes] == [("price", "20.5", "18.0")]
    report = (tmp_path / "out" / "shop" / "shop-latest.html").read_text(encoding="utf-8")
    assert "Changes since the previous run (1)" in report and "Beta Book" in report
    # the stand-alone SQLite file is updated in place (upsert), not duplicated
    db = sqlite3.connect(tmp_path / "out" / "shop" / "shop.sqlite")
    assert db.execute("SELECT COUNT(*) FROM shop").fetchone()[0] == 4
    assert db.execute("SELECT price FROM shop WHERE title='Beta Book'").fetchone()[0] == 18.0
    db.close()
    assert len(runner.store.runs("shop")) == 2
    runner.close()


def test_list_keywords_and_page_limit(site, fetcher, tmp_path):
    runner = make_runner(tmp_path, fetcher, [shop_job(site, keywords=["python", "beta"], max_pages=1)])
    result = runner.run_job(runner.project.job("shop"), write_outputs=False)
    assert result.run.pages == 1
    assert [(i["title"], i["matched_keywords"]) for i in result.items] == [("Beta Book", ["beta"])]
    runner.close()


def test_wrong_selector_is_reported(site, fetcher, tmp_path):
    runner = make_runner(tmp_path, fetcher, [shop_job(site, item="div.nothing")])
    result = runner.run_job(runner.project.job("shop"), write_outputs=False)
    assert result.items == [] and any("no item matched" in e for e in result.run.errors)
    runner.close()


def test_crawl_by_topic(site, fetcher, tmp_path):
    job = {"name": "topic", "type": "crawl", "start_urls": [site.base + "/blog/"], "keywords": ["python", "sql"],
           "max_depth": 1, "outputs": ["markdown"]}
    runner = make_runner(tmp_path, fetcher, [job])
    result = runner.run_job(runner.project.job("topic"))
    urls = {i["url"].replace(site.base, ""): i for i in result.items}
    assert set(urls) == {"/blog/a.html", "/product/1.html"}
    a = urls["/blog/a.html"]
    assert a["matched_keywords"] == ["python", "sql"] and a["published"] == "2026-12-01T08:00:00+00:00"
    assert "Python" in a["snippet"]
    lamp = urls["/product/1.html"]  # "python-free" contains the whole word python
    assert lamp["product_name"] == "Desk Lamp" and lamp["product_price"] == 45000 and lamp["product_currency"] == "MGA"
    assert lamp["product_availability"] == "InStock" and lamp["product_brand"] == "Lumo"
    # depth 1: deep.html not visited; robots.txt, PDF, mailto and other sites skipped
    assert "/blog/deep.html" not in site.hits and "/private/x.html" not in site.hits and "/files/doc.pdf" not in site.hits
    assert result.run.status == "ok"
    md = (tmp_path / "out" / "topic" / "topic-latest.md").read_text(encoding="utf-8")
    assert "## Keywords" in md and "| python | 2 |" in md
    runner.close()


def test_crawl_products_only_and_deny(site, fetcher, tmp_path):
    job = {"name": "products", "type": "crawl", "start_urls": [site.base + "/blog/"], "products_only": True,
           "deny": [r"/blog/b"], "max_depth": 2, "max_pages": 10}
    runner = make_runner(tmp_path, fetcher, [job])
    result = runner.run_job(runner.project.job("products"), write_outputs=False)
    assert [i["product_sku"] for i in result.items] == ["L-1"]
    assert "/blog/b.html" not in site.hits and "/blog/deep.html" in site.hits
    runner.close()


def test_feed_job_with_discovery(site, fetcher, tmp_path):
    job = {"name": "news", "type": "feed", "start_urls": [site.base + "/news.html", site.base + "/atom.xml"],
           "keywords": ["python"], "outputs": ["json"]}
    runner = make_runner(tmp_path, fetcher, [job])
    result = runner.run_job(runner.project.job("news"))
    titles = [i["title"] for i in result.items]
    assert titles == ["Python 4 released", "SQL tricks", "Atom entry"]
    first = result.items[0]
    assert first["summary"] == "Big news for developers" and first["author"] == "Ana" and first["categories"] == ["dev"]
    assert result.items[1]["url"] == site.base + "/sql"
    assert result.run.status == "ok"
    runner.close()


def test_errors_make_partial_or_failed_runs(site, fetcher, tmp_path):
    job = shop_job(site, start_urls=[site.base + "/shop/page2.html", site.base + "/error500"], next_page=None)
    runner = make_runner(tmp_path, fetcher, [job])
    result = runner.run_job(runner.project.job("shop"), write_outputs=False)
    assert result.run.status == "partial" and len(result.items) == 2
    stored = runner.store.last_run("shop")
    assert stored.status == "partial" and any("HTTP 500" in e for e in stored.errors)

    job2 = shop_job(site, name="dead", start_urls=[site.base + "/missing"])
    runner2 = make_runner(tmp_path / "b", fetcher, [job2])
    assert runner2.run_job(runner2.project.job("dead"), write_outputs=False).run.status == "failed"
    runner.close()
    runner2.close()


def test_report_from_store(site, fetcher, tmp_path):
    runner = make_runner(tmp_path, fetcher, [shop_job(site, outputs=["csv"])])
    job = runner.project.job("shop")
    runner.run_job(job)
    path = runner.report_from_store(job, "sql", tmp_path / "again.sql")
    assert "INSERT INTO" in path.read_text(encoding="utf-8")
    assert runner.report_from_store(job, "html").name.endswith(".html")
    runner.close()
    with Store(tmp_path / "db.sqlite") as store:
        assert len(store.items("shop")) == 4
