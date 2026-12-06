import sqlite3
from contextlib import closing, contextmanager
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Iterator


@dataclass(frozen=True, slots=True)
class Measurement:
    timestamp: float
    interface: str
    latency: float | None
    loss: float | None
    download: float
    upload: float
    status: str
    events: str = ""


COLUMNS = ", ".join(field.name for field in fields(Measurement))


class Storage:
    def __init__(self, path: Path) -> None:
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("""
                CREATE TABLE IF NOT EXISTS measurements (
                    timestamp REAL NOT NULL, interface TEXT NOT NULL, latency REAL,
                    loss REAL, download REAL NOT NULL, upload REAL NOT NULL,
                    status TEXT NOT NULL, events TEXT NOT NULL
                )
            """)
            db.execute("CREATE INDEX IF NOT EXISTS by_time ON measurements(timestamp)")

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        with closing(sqlite3.connect(self.path, timeout=3)) as db, db:
            yield db

    def record(self, row: Measurement) -> None:
        with self.connect() as db:
            db.execute(f"INSERT INTO measurements ({COLUMNS}) VALUES (?,?,?,?,?,?,?,?)",
                       tuple(getattr(row, field.name) for field in fields(row)))

    def history(self, start: float, end: float, interface: str = "",
                events_only: bool = False, limit: int = -1) -> list[Measurement]:
        with self.connect() as db:
            rows = db.execute(f"""
                SELECT {COLUMNS} FROM measurements
                WHERE timestamp >= ? AND timestamp < ?
                AND (? = '' OR interface = ?) AND (? = 0 OR events <> '')
                ORDER BY timestamp DESC LIMIT ?
            """, (start, end, interface, interface, events_only, limit))
            return [Measurement(*row) for row in rows]

    def summary(self, start: float, end: float, interface: str = "",
                events_only: bool = False) -> tuple[int, float | None, float | None, float | None]:
        with self.connect() as db:
            count, minimum, average, maximum = db.execute("""
                SELECT count(*), min(latency), avg(latency), max(latency) FROM measurements
                WHERE timestamp >= ? AND timestamp < ?
                AND (? = '' OR interface = ?) AND (? = 0 OR events <> '')
            """, (start, end, interface, interface, events_only)).fetchone()
            return count, minimum, average, maximum

    def prune(self, cutoff: float) -> None:
        with self.connect() as db:
            db.execute("DELETE FROM measurements WHERE timestamp < ?", (cutoff,))

    def clear(self) -> None:
        with self.connect() as db:
            db.execute("DELETE FROM measurements")

