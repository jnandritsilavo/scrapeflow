import subprocess
import sys

from conftest import write_project

from scrapeflow.cli import main


def project(site, tmp_path):
    return write_project(tmp_path, {
        "settings": {"delay": 0.5, "database": "data/db.sqlite", "output_dir": "out", "log_file": "logs/run.log"},
        "jobs": [{
            "name": "shop", "type": "list", "start_urls": [site.base + "/shop/page1.html"], "item": "article.product",
            "fields": {"title": {"selector": "h3 a", "attr": "title"}, "price": {"selector": "p.price", "type": "price"},
                       "url": {"selector": "h3 a", "attr": "href", "type": "url"}},
            "key": "url", "next_page": "li.next a", "schedule": "@daily", "outputs": ["html", "sql"],
        }],
    })


def test_full_cycle(site, tmp_path, capsys):
    path = project(site, tmp_path)
    assert main(["validate", path]) == 0
    assert "shop: list" in capsys.readouterr().out

    assert main(["preview", path, "--job", "shop", "--limit", "2"]) == 0
    captured = capsys.readouterr()
    assert captured.out.count("\n") == 2 and "Alpha Book" in captured.out
    assert not (tmp_path / "data").exists() or main(["history", path]) == 0  # preview stores nothing

    assert main(["run", path, "--format", "csv"]) == 0
    out = capsys.readouterr().out
    assert "shop: ok - 4 item(s), 4 new" in out and ".csv" in out
    assert (tmp_path / "out" / "shop" / "shop-latest.csv").exists()
    assert (tmp_path / "logs" / "run.log").read_text(encoding="utf-8").count("job shop") >= 2

    assert main(["history", path]) == 0
    assert " shop " in capsys.readouterr().out

    report = tmp_path / "r.md"
    assert main(["report", path, "--job", "shop", "--format", "markdown", "--output", str(report)]) == 0
    assert "| Alpha Book" in report.read_text(encoding="utf-8")

    assert main(["schedule", path, "--list"]) == 0
    assert "shop  (@daily)" in capsys.readouterr().out
    assert main(["schedule", path, "--print", "cron"]) == 0
    assert "--job shop" in capsys.readouterr().out


def test_robots_command(site, capsys):
    assert main(["robots", site.base + "/private/a.html"]) == 1
    assert "NOT allowed" in capsys.readouterr().out
    assert main(["robots", site.base + "/blog/"]) == 0


def test_errors_and_init(tmp_path, capsys):
    assert main(["validate", str(tmp_path / "missing.yml")]) == 2
    assert "error:" in capsys.readouterr().err
    target = tmp_path / "new.yml"
    assert main(["init", str(target)]) == 0
    assert main(["init", str(target)]) == 2
    assert main(["validate", str(target)]) == 0


def test_python_dash_m(tmp_path):
    done = subprocess.run([sys.executable, "-m", "scrapeflow", "--version"], capture_output=True, text=True)
    assert done.returncode == 0 and done.stdout.startswith("scrapeflow ")
