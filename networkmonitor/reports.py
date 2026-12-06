import csv
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from .storage import Measurement


def csv_text(value: str) -> str:
    if value.startswith(("\t", "\r", "\n")) or value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def export_csv(path: Path, rows: Iterable[Measurement]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream, delimiter=";")
        writer.writerow(("data_hora", "interface", "latencia_ms", "perda_pct",
                         "download_Bps", "upload_Bps", "estado", "eventos"))
        for row in rows:
            writer.writerow((datetime.fromtimestamp(row.timestamp, timezone.utc).isoformat(),
                             csv_text(row.interface), row.latency, row.loss, row.download,
                             row.upload, csv_text(row.status), csv_text(row.events)))


