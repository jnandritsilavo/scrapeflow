import copy

import pytest
import yaml

from scrapeflow.config import SAMPLE_PROJECT, ConfigError, load_project, parse_project

GOOD = {
    "settings": {"delay": 1},
    "jobs": [{"name": "shop", "type": "list", "start_urls": ["https://s.test/"], "item": ".p",
              "fields": {"title": "h2", "price": {"selector": ".price", "type": "price"}}, "key": "title"}],
}


def with_job(**changes):
    data = copy.deepcopy(GOOD)
    data["jobs"][0].update(changes)
    return data


def test_sample_project_is_valid(tmp_path):
    path = tmp_path / "p.yml"
    path.write_text(SAMPLE_PROJECT, encoding="utf-8")
    project = load_project(path)
    assert [j.name for j in project.jobs] == ["books", "topic_watch", "news"]
    books = project.job("books")
    assert books.fields[1].type == "price" and books.sql_dialect == "postgresql"
    assert project.resolve("data/x.db") == tmp_path / "data" / "x.db"


def test_shorthand_fields_and_defaults():
    project = parse_project(GOOD)
    job = project.jobs[0]
    assert job.fields[0].selector == "h2" and job.fields[0].type == "text"
    assert job.outputs == ["html", "csv"] and job.enabled
    assert project.settings.user_agent.startswith("scrapeflow/")


@pytest.mark.parametrize("data,message", [
    ({"jobs": []}, "no jobs"),
    ({"settings": {"delay": 0.1}, "jobs": GOOD["jobs"]}, "at least 0.5"),
    ({"settings": {"respect_robots": False}, "jobs": GOOD["jobs"]}, "unknown option"),
    ({"settings": {"timezone": "Mars/Base"}, "jobs": GOOD["jobs"]}, "time zone"),
    (with_job(name="bad name"), "'name' is required"),
    (with_job(type="spider"), "type must be"),
    (with_job(start_urls=["ftp://x"]), "not an http"),
    (with_job(item=None), "need 'item'"),
    (with_job(fields={}), "at least one field"),
    (with_job(key="nope"), "not one of the fields"),
    (with_job(outputs=["pdf"]), "output 'pdf'"),
    (with_job(sql_dialect="oracle"), "sql_dialect"),
    (with_job(schedule="every day"), "schedule"),
    (with_job(allow=["("]), "bad allow/deny"),
    (with_job(fields={"t": {"selector": "a", "type": "money"}}), "type must be one of"),
    (with_job(fields={"t": {"selector": "a", "regex": "("}}), "bad regex"),
    (with_job(colour="red"), "unknown option"),
])
def test_errors(data, message):
    with pytest.raises(ConfigError, match=message):
        parse_project(data)


def test_duplicate_job_names():
    data = copy.deepcopy(GOOD)
    data["jobs"].append(copy.deepcopy(data["jobs"][0]))
    with pytest.raises(ConfigError, match="two jobs"):
        parse_project(data)


def test_unknown_job_and_bad_file(tmp_path):
    with pytest.raises(ConfigError, match="no job named"):
        parse_project(GOOD).job("other")
    bad = tmp_path / "bad.yml"
    bad.write_text("jobs: [unclosed", encoding="utf-8")
    with pytest.raises(ConfigError, match="not valid YAML"):
        load_project(bad)
    with pytest.raises(ConfigError, match="cannot read"):
        load_project(tmp_path / "missing.yml")


def test_yaml_and_json_give_the_same_project(tmp_path):
    (tmp_path / "a.yml").write_text(yaml.safe_dump(GOOD, sort_keys=False), encoding="utf-8")
    import json

    (tmp_path / "a.json").write_text(json.dumps(GOOD), encoding="utf-8")
    assert load_project(tmp_path / "a.yml").jobs == load_project(tmp_path / "a.json").jobs
