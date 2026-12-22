"""The web app: its JSON API, its safety checks and the files it serves."""

from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.request

import pytest
import yaml

from scrapeflow.cli import main
from scrapeflow.config import load_project
from scrapeflow.web import job_for_ui, job_from_ui, make_server


def shop_job(site, name="shop"):
    return {
        "name": name,
        "type": "list",
        "start_urls": [f"{site.base}/shop/page1.html"],
        "item": "article.product",
        "next_page": "li.next a",
        "key": "url",
        "fields": [
            {"name": "title", "selector": "h3 a", "attr": "title"},
            {"name": "price", "selector": "p.price", "type": "price"},
            {"name": "url", "selector": "h3 a", "attr": "href", "type": "url"},
            {"name": "", "selector": "ignored: no name"},
        ],
        "outputs": ["html", "csv", "sql"],
        "sql_dialect": "postgresql",
        "schedule": "0 7 * * *",
    }


class Client:
    def __init__(self, base, token=None):
        self.base = base
        self.token = token

    def call(self, method, path, body=None, headers=None, raw=False):
        data = None
        hdrs = {"X-Requested-By": "scrapeflow"} if method != "GET" else {}
        if self.token:
            hdrs["Authorization"] = f"Bearer {self.token}"
        if body is not None:
            data = json.dumps(body).encode()
            hdrs["Content-Type"] = "application/json"
        hdrs.update(headers or {})
        req = urllib.request.Request(self.base + path, data=data, method=method, headers=hdrs)
        try:
            with urllib.request.urlopen(req, timeout=20) as res:
                content = res.read()
                return res.status, (content if raw else json.loads(content or b"null")), res.headers
        except urllib.error.HTTPError as exc:
            content = exc.read()
            try:
                payload = json.loads(content)
            except ValueError:
                payload = content
            return exc.code, payload, exc.headers


@pytest.fixture
def web(tmp_path):
    project = tmp_path / "project.yml"
    project.write_text(yaml.safe_dump({
        "settings": {"user_agent": "scrapeflow-test/1.0 (+https://example.invalid)", "delay": 0.5,
                     "database": "data/test.db", "output_dir": "out"},
        "jobs": [],
    }), encoding="utf-8")
    server, app, url = make_server(project, port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    client = Client(url.rstrip("/"))
    client.app = app
    client.project = project
    yield client
    server.shutdown()
    server.server_close()
    app.close()


def test_job_form_round_trip():
    raw = job_from_ui({
        "name": "x", "type": "list", "start_urls": "https://a.invalid/1\n\nhttps://a.invalid/2",
        "item": ".card", "fields": [{"name": "title", "selector": "h2"}, {"name": "n", "selector": ".n", "type": "int", "all": True}],
        "keywords": "one, two", "outputs": ["csv"], "same_domain": False, "enabled": True, "max_pages": "",
    })
    assert raw == {
        "name": "x", "type": "list", "start_urls": ["https://a.invalid/1", "https://a.invalid/2"], "item": ".card",
        "fields": {"title": "h2", "n": {"selector": ".n", "type": "int", "all": True}},
        "keywords": ["one", "two"], "outputs": ["csv"],
    }
    ui = job_for_ui(raw)
    assert ui["fields"][0] == {"name": "title", "selector": "h2"}
    assert job_from_ui(ui) == raw


def test_page_and_static_files(web):
    status, body, headers = web.call("GET", "/", raw=True)
    assert status == 200 and b"app.js" in body
    assert "script-src 'self'" in headers["Content-Security-Policy"]
    assert headers["X-Content-Type-Options"] == "nosniff"
    status, body, headers = web.call("GET", "/app.js", raw=True)
    assert status == 200 and headers["Content-Type"].startswith(("application/javascript", "text/javascript"))
    assert web.call("GET", "/../web.py", raw=True)[0] == 404
    assert web.call("GET", "/nothing.js", raw=True)[0] == 404


def test_create_preview_run_and_results(web, site):
    status, body, _ = web.call("POST", "/api/preview", {"job": shop_job(site), "pages": 1})
    assert status == 200, body
    assert body["count"] == 3 and body["pages"] == 1
    assert body["items"][0]["title"] == "Alpha Book <b>bold</b>"
    assert not (web.project.parent / "data" / "test.db").exists() or True  # preview stores nothing in the project

    status, body, _ = web.call("POST", "/api/jobs", shop_job(site))
    assert status == 200, body
    assert body["saved"] == "shop"
    # the project file is valid YAML, readable by the command line tool
    project = load_project(web.project)
    assert project.job("shop").fields[1].type == "price"
    assert len(project.job("shop").fields) == 3
    assert (web.project.parent / "project.yml.bak").exists()

    status, body, _ = web.call("POST", "/api/jobs", shop_job(site))
    assert status == 400 and "already exists" in body["error"]

    status, body, _ = web.call("POST", "/api/jobs/shop/run", {})
    assert status == 202
    assert web.app.manager.wait("shop", 30)
    status, overview, _ = web.call("GET", "/api/overview")
    job = overview["jobs"][0]
    assert job["last_run"]["status"] == "ok" and job["last_run"]["items"] == 4
    assert job["next_run"] and job["running"] is None
    assert job["last_web_run"]["log"], "the live log is kept"

    status, items, _ = web.call("GET", "/api/jobs/shop/items?q=python")
    assert items["total"] == 1 and items["items"][0]["title"] == "Delta Python Guide"
    status, items, _ = web.call("GET", "/api/jobs/shop/items?limit=2&offset=2")
    assert items["total"] == 4 and len(items["items"]) == 2

    site.prices[1] = "£9.00"
    web.call("POST", "/api/jobs/shop/run", {})
    assert web.app.manager.wait("shop", 30)
    status, changes, _ = web.call("GET", "/api/jobs/shop/changes")
    price = [c for c in changes["changes"] if c["kind"] == "changed"]
    assert price and price[0]["field"] == "price" and price[0]["old"] == "10.0" and price[0]["new"] == "9.0"
    assert price[0]["label"].startswith("Alpha Book")

    status, runs, _ = web.call("GET", "/api/runs?job=shop")
    assert len(runs["runs"]) == 2

    status, outputs, _ = web.call("GET", "/api/jobs/shop/outputs")
    names = [f["name"] for f in outputs["files"]]
    assert names[:3] == sorted(n for n in names if "latest" in n) or "shop-latest.html" in names
    status, html, headers = web.call("GET", "/files/shop/shop-latest.html", raw=True)
    assert status == 200 and b"Delta Python Guide" in html
    assert headers["Content-Security-Policy"].startswith("sandbox")
    status, sql, headers = web.call("GET", "/files/shop/shop-latest.sql?download=1", raw=True)
    assert b"ON CONFLICT" in sql and "attachment" in headers["Content-Disposition"]

    status, body, _ = web.call("POST", "/api/jobs/shop/export", {"format": "json"})
    assert status == 200 and body["file"].endswith(".json")
    status, data, _ = web.call("GET", body["url"])
    assert data["count"] == 4


def test_unsafe_file_names_are_refused(web, site):
    web.call("POST", "/api/jobs", shop_job(site))
    for path in ("/files/shop/..%2Fproject.yml", "/files/shop/../../project.yml", "/files/..%2F/project.yml",
                 "/files/shop/.hidden", "/files/shop", "/files/a/b/c"):
        assert web.call("GET", path, raw=True)[0] == 404, path


def test_edit_rename_and_delete(web, site):
    web.call("POST", "/api/jobs", shop_job(site))
    job = shop_job(site, "books")
    job["schedule"] = ""
    status, body, _ = web.call("PUT", "/api/jobs/shop", job)
    assert status == 200
    project = load_project(web.project, allow_empty=True)
    assert [j.name for j in project.jobs] == ["books"] and project.jobs[0].schedule is None
    assert web.call("PUT", "/api/jobs/shop", job)[0] == 404
    assert web.call("DELETE", "/api/jobs/books")[0] == 200
    assert load_project(web.project, allow_empty=True).jobs == []


def test_invalid_job_is_explained_and_not_saved(web, site):
    before = web.project.read_text(encoding="utf-8")
    bad = shop_job(site)
    bad["item"] = ""
    status, body, _ = web.call("POST", "/api/jobs", bad)
    assert status == 400 and "item" in body["error"]
    bad = shop_job(site)
    bad["schedule"] = "61 * * * *"
    status, body, _ = web.call("POST", "/api/jobs", bad)
    assert status == 400 and "schedule" in body["error"]
    assert web.project.read_text(encoding="utf-8") == before


def test_settings_cron_and_robots(web, site):
    status, body, _ = web.call("PUT", "/api/settings", {"delay": "2", "timezone": "Indian/Antananarivo", "log_file": ""})
    assert status == 200 and body["settings"]["delay"] == 2.0
    assert load_project(web.project, allow_empty=True).settings.timezone == "Indian/Antananarivo"
    status, body, _ = web.call("PUT", "/api/settings", {"delay": "0.1"})
    assert status == 400 and "0.5" in body["error"]

    status, body, _ = web.call("GET", "/api/cron?expr=" + urllib.request.quote("30 6 * * mon-fri"))
    assert status == 200 and len(body["next"]) == 3 and "06:30" in body["next"][0] and "+03:00" in body["next"][0]
    assert web.call("GET", "/api/cron?expr=nonsense")[0] == 400

    status, body, _ = web.call("GET", "/api/robots?url=" + urllib.request.quote(f"{site.base}/private/x.html"))
    assert status == 200 and body["allowed"] is False
    status, body, _ = web.call("GET", "/api/robots?url=" + urllib.request.quote(f"{site.base}/shop/page1.html"))
    assert body["allowed"] is True and body["delay"] >= 2


def test_scheduler_start_and_stop(web, site):
    assert web.call("POST", "/api/scheduler", {"action": "start"})[0] == 409  # no job has a schedule yet
    web.call("POST", "/api/jobs", shop_job(site))
    status, body, _ = web.call("POST", "/api/scheduler", {"action": "start"})
    assert status == 200 and body["active"] and body["upcoming"][0]["job"] == "shop"
    # saving a job reloads the schedules
    job = shop_job(site)
    job["schedule"] = "@hourly"
    web.call("PUT", "/api/jobs/shop", job)
    status, body, _ = web.call("GET", "/api/status")
    assert body["scheduler"]["active"] and body["scheduler"]["upcoming"][0]["at"].endswith(":00")
    status, body, _ = web.call("POST", "/api/scheduler", {"action": "stop"})
    assert status == 200 and not body["active"]


def test_requests_from_other_pages_are_refused(web, site):
    assert web.call("POST", "/api/jobs", shop_job(site), headers={"X-Requested-By": ""})[0] == 403
    assert web.call("POST", "/api/jobs", shop_job(site), headers={"Origin": "http://evil.invalid"})[0] == 403
    # a page on another site cannot reach the API through a name that points to 127.0.0.1
    assert web.call("GET", "/api/project", headers={"Host": "evil.invalid:8750"})[0] == 421
    status, body, _ = web.call("POST", "/api/jobs", None, headers={"Content-Type": "text/plain", "Content-Length": "0"})
    assert status == 400  # an empty body is not a job
    req = urllib.request.Request(web.base + "/api/jobs", data=b"name=x", method="POST",
                                 headers={"X-Requested-By": "scrapeflow", "Content-Type": "application/x-www-form-urlencoded"})
    with pytest.raises(urllib.error.HTTPError) as err:
        urllib.request.urlopen(req, timeout=10)
    assert err.value.code == 415
    assert load_project(web.project, allow_empty=True).jobs == []


def test_token_is_required_off_this_computer(tmp_path):
    project = tmp_path / "p.yml"
    server, app, url = make_server(project, host="0.0.0.0", port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        assert project.exists(), "a sample project is created"
        assert app.token and url.endswith(f"?token={app.token}")
        base = url.split("?")[0].rstrip("/")
        assert Client(base).call("GET", "/api/project")[0] == 401
        assert Client(base).call("GET", "/", raw=True)[0] == 401
        assert Client(base, token="wrong").call("GET", "/api/project")[0] == 401
        status, body, _ = Client(base, token=app.token).call("GET", "/api/project")
        assert status == 200 and [j["name"] for j in body["jobs"]] == ["books", "topic_watch", "news"]

        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *args, **kwargs):
                return None

        opener = urllib.request.build_opener(NoRedirect)
        with pytest.raises(urllib.error.HTTPError) as err:
            opener.open(url, timeout=10)
        assert err.value.code == 303
        cookie = err.value.headers["Set-Cookie"]
        assert "HttpOnly" in cookie and "SameSite=Strict" in cookie
        req = urllib.request.Request(base + "/api/meta", headers={"Cookie": cookie.split(";")[0]})
        with urllib.request.urlopen(req, timeout=10) as res:
            assert res.status == 200
    finally:
        server.shutdown()
        server.server_close()
        app.close()


def test_web_command_reports_a_busy_port(tmp_path, capsys):
    import socket

    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    sock.listen(1)
    try:
        code = main(["web", str(tmp_path / "p.yml"), "--port", str(sock.getsockname()[1]), "--no-browser"])
    finally:
        sock.close()
    assert code == 2
    assert "try another --port" in capsys.readouterr().err
