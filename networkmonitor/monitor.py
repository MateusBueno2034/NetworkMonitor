import sqlite3
import threading
import time
from collections import deque
from dataclasses import dataclass
from ipaddress import ip_address
from queue import Empty, Full, Queue

import psutil

from .alerts import Alerts
from .connectivity import Probe, ping
from .interfaces import Interface, discover, select, windows_routes
from .metrics import Latency, summarize
from .settings import Settings
from .storage import Measurement, Storage
from .traffic import Traffic, TrafficMeter


@dataclass(frozen=True, slots=True)
class Snapshot:
    row: Measurement
    latency: Latency
    traffic: Traffic
    interfaces: tuple[Interface, ...]
    elapsed: float
    notice: str = ""


def source_address(interface: Interface, destination: str) -> str | None:
    try:
        ipv6 = ip_address(destination).version == 6
    except ValueError:
        ipv6 = not interface.ipv4
    addresses = interface.ipv6 if ipv6 else interface.ipv4
    return next((address for address in addresses if not address.startswith(("fe80:", "127.", "::1"))),
                addresses[0] if addresses else None)


class Monitor:
    def __init__(self, settings: Settings, storage: Storage) -> None:
        self.settings = settings
        self.storage = storage
        self.updates: Queue[Snapshot | str] = Queue(maxsize=64)
        self.stop_event = threading.Event()
        self.thread = threading.Thread(target=self.run, name="NetworkMonitor")

    def start(self) -> None:
        self.thread.start()

    def publish(self, update: Snapshot | str) -> None:
        try:
            self.updates.put_nowait(update)
        except Full:
            try:
                self.updates.get_nowait()
            except Empty:
                pass
            self.updates.put_nowait(update)

    def run(self) -> None:
        started = time.monotonic()
        refresh = float("-inf")
        meter = TrafficMeter()
        alerts = Alerts()
        attempts: deque[float | None] = deque(maxlen=30)
        previous = ""
        routes, preferred = {}, ""
        while not self.stop_event.is_set():
            tick = time.monotonic()
            try:
                notice = ""
                if tick >= refresh:
                    routes, preferred = windows_routes()
                    refresh = tick + 60
                    try:
                        self.storage.prune(time.time() - self.settings.retention * 86400)
                    except sqlite3.Error:
                        notice = "Falha ao aplicar a retenção."
                if self.stop_event.is_set():
                    break
                items = discover(routes)
                selected = select(items, self.settings.interface, preferred)
                name = selected.name if selected else self.settings.interface
                if name != previous:
                    attempts.clear()
                    previous = name
                counters = psutil.net_io_counters(pernic=True, nowrap=False).get(name)
                disconnected = not selected or not selected.up or not (selected.ipv4 or selected.ipv6)
                traffic = meter.read(name, time.monotonic(), (counters.bytes_recv, counters.bytes_sent)
                                     if counters and not disconnected else None)
                source = source_address(selected, self.settings.destination) if selected and not disconnected else None
                probe = ping(self.settings.destination, source) if source else Probe("indisponível")
                if disconnected:
                    attempts.clear()
                elif probe.status != "indisponível":
                    attempts.append(probe.latency)
                metrics = summarize(list(attempts))
                status = "Desconectado" if disconnected else {
                    "resposta": "Destino acessível", "sem resposta": "Destino sem resposta",
                    "indisponível": "Sondagem indisponível",
                }[probe.status]
                events = alerts.update(tick, disconnected, metrics, len(attempts), self.settings)
                row = Measurement(time.time(), name, probe.latency, metrics.loss, traffic.download,
                                  traffic.upload, status, ", ".join(events))
                try:
                    self.storage.record(row)
                except sqlite3.Error:
                    notice = "Não foi possível salvar a medição."
                self.publish(Snapshot(row, metrics, traffic, tuple(items), tick - started, notice))
            except (OSError, psutil.Error) as error:
                self.publish(f"Falha ao consultar a rede ({type(error).__name__}).")
            self.stop_event.wait(max(0, self.settings.interval - (time.monotonic() - tick)))

