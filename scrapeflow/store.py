"""SQLite storage: every item ever seen, its history of changes, and every run."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from .extract import now_iso

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    job           TEXT NOT NULL,
    started_at    TEXT NOT NULL,
    finished_at   TEXT,
    status        TEXT NOT NULL DEFAULT 'running',
    pages         INTEGER NOT NULL DEFAULT 0,
    items         INTEGER NOT NULL DEFAULT 0,
    new_items     INTEGER NOT NULL DEFAULT 0,
    changed_items INTEGER NOT NULL DEFAULT 0,
    errors        TEXT NOT NULL DEFAULT '[]'
);
CREATE INDEX IF NOT EXISTS runs_job ON runs(job, id);

CREATE TABLE IF NOT EXISTS items (
    job         TEXT NOT NULL,
    item_key    TEXT NOT NULL,
    data        TEXT NOT NULL,
    hash        TEXT NOT NULL,
    first_seen  TEXT NOT NULL,
    last_seen   TEXT NOT NULL,
    first_run   INTEGER NOT NULL,
    last_run    INTEGER NOT NULL,
    PRIMARY KEY (job, item_key)
);
CREATE INDEX IF NOT EXISTS items_last_run ON items(job, last_run);

CREATE TABLE IF NOT EXISTS changes (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id     INTEGER NOT NULL REFERENCES runs(id),
    job        TEXT NOT NULL,
    item_key   TEXT NOT NULL,
    kind       TEXT NOT NULL,          -- 'new' or 'changed'
    field      TEXT,
    old_value  TEXT,
    new_value  TEXT,
    at         TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS changes_run ON changes(run_id);
"""


def item_hash(data: Dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()


def _as_text(value: Any) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, (list, dict)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


@dataclass
class RunSummary:
    run_id: int
    job: str
    started_at: str
    finished_at: Optional[str] = None
    status: str = "running"
    pages: int = 0
    items: int = 0
    new_items: int = 0
    changed_items: int = 0
    errors: List[str] = field(default_factory=list)

    @property
    def duration(self) -> Optional[float]:
        if not self.finished_at:
            return None
        from datetime import datetime

        return (datetime.fromisoformat(self.finished_at) - datetime.fromisoformat(self.started_at)).total_seconds()


class Store:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        if str(path) != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(path), timeout=30)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL") if str(path) != ":memory:" else None
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.executescript(SCHEMA)

    def close(self) -> None:
        self.db.close()

    def __enter__(self) -> "Store":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    # -- runs ----------------------------------------------------------------

    def start_run(self, job: str) -> RunSummary:
        started = now_iso()
        cur = self.db.execute("INSERT INTO runs(job, started_at) VALUES (?, ?)", (job, started))
        self.db.commit()
        return RunSummary(run_id=cur.lastrowid, job=job, started_at=started)

    def finish_run(self, run: RunSummary) -> None:
        run.finished_at = now_iso()
        self.db.execute(
            "UPDATE runs SET finished_at=?, status=?, pages=?, items=?, new_items=?, changed_items=?, errors=? WHERE id=?",
            (
                run.finished_at, run.status, run.pages, run.items, run.new_items, run.changed_items,
                json.dumps(run.errors[:200], ensure_ascii=False), run.run_id,
            ),
        )
        self.db.commit()

    def _row_to_run(self, row: sqlite3.Row) -> RunSummary:
        return RunSummary(
            run_id=row["id"], job=row["job"], started_at=row["started_at"], finished_at=row["finished_at"],
            status=row["status"], pages=row["pages"], items=row["items"], new_items=row["new_items"],
            changed_items=row["changed_items"], errors=json.loads(row["errors"] or "[]"),
        )

    def runs(self, job: Optional[str] = None, limit: int = 20) -> List[RunSummary]:
        if job:
            rows = self.db.execute("SELECT * FROM runs WHERE job=? ORDER BY id DESC LIMIT ?", (job, limit))
        else:
            rows = self.db.execute("SELECT * FROM runs ORDER BY id DESC LIMIT ?", (limit,))
        return [self._row_to_run(r) for r in rows]

    def last_run(self, job: str, finished_only: bool = True) -> Optional[RunSummary]:
        sql = "SELECT * FROM runs WHERE job=?" + (" AND finished_at IS NOT NULL" if finished_only else "") + " ORDER BY id DESC LIMIT 1"
        row = self.db.execute(sql, (job,)).fetchone()
        return self._row_to_run(row) if row else None

    # -- items -----------------------------------------------------------------

    def save_items(self, run: RunSummary, items: List[Dict[str, Any]], key_field: Optional[str]) -> None:
        """Insert or update items, recording what is new and what changed since the last run."""
        at = now_iso()
        new = changed = 0
        with self.db:
            for item in items:
                key = item.get(key_field) if key_field else None
                key = _as_text(key) if key not in (None, "") else item_hash(item)[:32]
                digest = item_hash(item)
                row = self.db.execute("SELECT data, hash FROM items WHERE job=? AND item_key=?", (run.job, key)).fetchone()
                payload = json.dumps(item, ensure_ascii=False, default=str)
                if row is None:
                    self.db.execute(
                        "INSERT INTO items(job, item_key, data, hash, first_seen, last_seen, first_run, last_run)"
                        " VALUES (?,?,?,?,?,?,?,?)",
                        (run.job, key, payload, digest, at, at, run.run_id, run.run_id),
                    )
                    self.db.execute(
                        "INSERT INTO changes(run_id, job, item_key, kind, at) VALUES (?,?,?,?,?)",
                        (run.run_id, run.job, key, "new", at),
                    )
                    new += 1
                    continue
                if row["hash"] != digest:
                    old = json.loads(row["data"])
                    for name in sorted(set(old) | set(item)):
                        if old.get(name) != item.get(name):
                            self.db.execute(
                                "INSERT INTO changes(run_id, job, item_key, kind, field, old_value, new_value, at)"
                                " VALUES (?,?,?,?,?,?,?,?)",
                                (run.run_id, run.job, key, "changed", name, _as_text(old.get(name)), _as_text(item.get(name)), at),
                            )
                    changed += 1
                self.db.execute(
                    "UPDATE items SET data=?, hash=?, last_seen=?, last_run=? WHERE job=? AND item_key=?",
                    (payload, digest, at, run.run_id, run.job, key),
                )
        run.items = len(items)
        run.new_items = new
        run.changed_items = changed

    def items(self, job: str, run_id: Optional[int] = None) -> List[Dict[str, Any]]:
        """Items seen in ``run_id`` (default: the job's latest finished run)."""
        if run_id is None:
            last = self.last_run(job)
            if last is None:
                return []
            run_id = last.run_id
        rows = self.db.execute(
            "SELECT data FROM items WHERE job=? AND last_run=? ORDER BY first_seen, rowid", (job, run_id)
        )
        return [json.loads(r["data"]) for r in rows]

    def all_items(self, job: str) -> List[Dict[str, Any]]:
        rows = self.db.execute("SELECT data FROM items WHERE job=? ORDER BY first_seen, rowid", (job,))
        return [json.loads(r["data"]) for r in rows]

    def changes(self, run_id: int) -> List[Dict[str, Any]]:
        rows = self.db.execute("SELECT * FROM changes WHERE run_id=? ORDER BY id", (run_id,))
        return [dict(r) for r in rows]

    def item_by_key(self, job: str, key: str) -> Optional[Dict[str, Any]]:
        row = self.db.execute("SELECT data FROM items WHERE job=? AND item_key=?", (job, key)).fetchone()
        return json.loads(row["data"]) if row else None

    def jobs(self) -> List[str]:
        return [r[0] for r in self.db.execute("SELECT DISTINCT job FROM runs ORDER BY job")]
