import subprocess
from queue import Empty

import pytest

from networkmonitor import connectivity, monitor
from networkmonitor.alerts import Alerts
from networkmonitor.metrics import format_bytes, summarize
from networkmonitor.reports import export_csv
from networkmonitor.settings import Settings
from networkmonitor.storage import Measurement, Storage
from networkmonitor.traffic import TrafficMeter


def test_latency_loss_and_jitter():
    metrics = summarize([10, 14, None, 20, 22])
    assert (metrics.minimum, metrics.average, metrics.maximum) == (10, 16.5, 22)
    assert (metrics.loss, metrics.jitter) == (20, 3)
    assert summarize([]).loss is None
    assert summarize([None]).loss == 100


def test_traffic():
    meter = TrafficMeter()
    assert meter.read("A", 1, (100, 100)).download == 0
    assert meter.read("A", 3, (2148, 300)).download == 1024
    reset = meter.read("A", 4, (5, 350))
    assert (reset.download, reset.upload, reset.received, reset.sent) == (0, 50, 2048, 250)
    assert meter.read("B", 5, (9999, 9999)).download == 0
    assert format_bytes(1024, "/s") == "1,0 KiB/s"


@pytest.mark.parametrize("kwargs", [
    {"destination": "-a"}, {"destination": 123}, {"interval": 2}, {"loss": 101},
    {"theme": "Outro"}, {"retention": 0}, {"latency": 0},
])
def test_validation(kwargs):
    with pytest.raises(ValueError):
        Settings(**kwargs)


def test_settings_roundtrip(tmp_path):
    path = tmp_path / "settings.json"
    settings = Settings(destination="::1", theme="Claro")
    settings.save(path)
    assert Settings.load(path) == settings


def test_storage_history_and_export(tmp_path):
    db = Storage(tmp_path / "history.sqlite")
    first = Measurement(10, "Wi-Fi", 15, 0, 10, 20, "Acessível")
    second = Measurement(20, "=A", None, 20, 0, 0, "Desconectado", "Desconexão")
    db.record(first)
    db.record(second)
    assert db.history(0, 20) == [first]
    assert db.history(0, 30, events_only=True) == [second]
    assert db.history(0, 30, interface="' OR 1=1 --") == []
    assert db.summary(0, 30) == (2, 15, 15, 15)
    path = tmp_path / "export.csv"
    export_csv(path, db.history(0, 30))
    text = path.read_text(encoding="utf-8-sig")
    assert "latencia_ms" in text and "'=A" in text and "Desconexão" in text
    db.prune(15)
    assert db.history(0, 30) == [second]
    db.clear()
    assert db.history(0, 30) == []


def test_alerts_are_debounced():
    alerts = Alerts()
    metrics = summarize([200, None])
    settings = Settings()
    assert alerts.update(0, False, metrics, 2, settings) == ("Instabilidade",)
    assert alerts.update(1, False, metrics, 2, settings) == ()
    assert alerts.update(2, True, metrics, 2, settings) == ("Desconexão",)
    assert alerts.update(3, True, metrics, 2, settings) == ()
    assert alerts.update(4, False, metrics, 2, settings) == ("Reconexão",)


@pytest.mark.skipif(connectivity.os.name != "nt", reason="ping.exe do Windows")
@pytest.mark.parametrize(("output", "code", "expected"), [
    (b"Reply time<1ms TTL=128", 0, connectivity.Probe("resposta", 0.5)),
    (b"Request timed out.", 1, connectivity.Probe("sem resposta")),
    (b"Could not find host", 1, connectivity.Probe("indisponível")),
    (b"Destination host unreachable", 0, connectivity.Probe("sem resposta")),
])
def test_ping(monkeypatch, output, code, expected):
    monkeypatch.setattr(connectivity.subprocess, "run",
                        lambda *args, **kwargs: subprocess.CompletedProcess(args, code, output))
    assert connectivity.ping("example.test") == expected


def test_monitor_disconnect_and_shutdown(monkeypatch, tmp_path):
    monkeypatch.setattr(monitor, "windows_routes", lambda: ({}, ""))
    monkeypatch.setattr(monitor, "discover", lambda _: [])
    worker = monitor.Monitor(Settings(), Storage(tmp_path / "history.sqlite"))
    worker.start()
    try:
        snapshot = worker.updates.get(timeout=3)
        assert snapshot.row.status == "Desconectado"
        assert snapshot.row.events == "Desconexão"
    except Empty:
        pytest.fail("Nenhuma medição foi publicada.")
    finally:
        worker.stop_event.set()
        worker.thread.join(timeout=3)
    assert not worker.thread.is_alive()

