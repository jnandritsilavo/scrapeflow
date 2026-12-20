import sqlite3

import pytest

from scrapeflow.exporters import sql_identifier, sql_literal, to_csv, to_sql, write_sqlite

ITEMS = [
    {"url": "https://s.test/1", "title": "O'Brien \\ \"quoted\"", "price": 10.5, "qty": 3, "ok": True, "tags": ["a", "b"]},
    {"url": "https://s.test/2", "title": "Ünïcödé ✓", "price": 7, "qty": None, "ok": False, "tags": []},
]


def test_sqlite_script_runs_and_upserts():
    sql = to_sql("products", ITEMS, "sqlite", key="url", scraped_at="2026-12-20T10:00:00+00:00")
    db = sqlite3.connect(":memory:")
    db.executescript(sql)
    db.executescript(sql.replace("10.5", "11.0"))  # running it again updates instead of failing
    rows = db.execute("SELECT url, title, price, qty, ok, tags, scraped_at FROM products ORDER BY url").fetchall()
    assert rows == [
        ("https://s.test/1", "O'Brien \\ \"quoted\"", 11.0, 3, 1, '["a", "b"]', "2026-12-20T10:00:00+00:00"),
        ("https://s.test/2", "Ünïcödé ✓", 7.0, None, 0, "[]", "2026-12-20T10:00:00+00:00"),
    ]


def test_postgres_and_mysql_flavours():
    pg = to_sql("products", ITEMS, "postgres", key="url")
    assert '"price" DOUBLE PRECISION' in pg and '"qty" BIGINT' in pg and '"ok" BOOLEAN' in pg
    assert "ON CONFLICT (\"url\") DO UPDATE SET" in pg and "TRUE" in pg and "'O''Brien \\ \"quoted\"'" in pg
    my = to_sql("products", ITEMS, "mysql", key="url")
    assert "`url` VARCHAR(768) NOT NULL PRIMARY KEY" in my and "ENGINE=InnoDB" in my
    assert "ON DUPLICATE KEY UPDATE" in my and "'O''Brien \\\\ \"quoted\"'" in my
    assert my.startswith("-- Generated") and "START TRANSACTION;" in my and my.rstrip().endswith("COMMIT;")


def test_without_key_plain_inserts_and_empty_tables():
    sql = to_sql("t", ITEMS, "postgresql")
    assert "ON CONFLICT" not in sql and sql.count("INSERT INTO") == 2
    empty = to_sql("t", [], "sqlite")
    assert "CREATE TABLE" in empty and "INSERT" not in empty
    with pytest.raises(ValueError):
        to_sql("t", ITEMS, "oracle")


def test_literals_and_identifiers():
    assert sql_literal(None, "sqlite") == "NULL"
    assert sql_literal(float("nan"), "sqlite") == "NULL"
    assert sql_literal("a\x00b", "sqlite") == "'ab'"
    assert sql_literal(False, "postgresql") == "FALSE"
    assert sql_identifier("2nd price (€)") == "c_2nd_price"
    assert sql_identifier("drop table; --") == "drop_table"


def test_colliding_columns_are_refused():
    with pytest.raises(ValueError):
        to_sql("t", [{"a-b": 1, "a_b": 2}], "sqlite")


def test_write_sqlite_adds_new_columns(tmp_path):
    path = tmp_path / "x.sqlite"
    write_sqlite(path, "t", [{"url": "u1", "a": 1}], "url")
    write_sqlite(path, "t", [{"url": "u1", "a": 2, "b": "new"}], "url")
    db = sqlite3.connect(path)
    assert db.execute("SELECT url, a, b FROM t").fetchall() == [("u1", 2, "new")]
    db.close()


def test_csv():
    text = to_csv(ITEMS)
    lines = text.splitlines()
    assert lines[0] == "url,title,price,qty,ok,tags"
    assert lines[1].endswith(",10.5,3,True,a | b")
