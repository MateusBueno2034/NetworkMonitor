from .metrics import Latency
from .settings import Settings


class Alerts:
    def __init__(self) -> None:
        self.disconnected: bool | None = None
        self.last_unstable = float("-inf")

    def update(self, now: float, disconnected: bool, metrics: Latency,
               samples: int, settings: Settings) -> tuple[str, ...]:
        events = []
        if disconnected and self.disconnected is not True:
            events.append("Desconexão")
        elif not disconnected and self.disconnected:
            events.append("Reconexão")
        self.disconnected = disconnected
        unstable = (
            metrics.average is not None and metrics.average >= settings.latency
        ) or (
            samples >= 5 and metrics.loss is not None and metrics.loss >= settings.loss
        )
        if not disconnected and unstable and now - self.last_unstable >= 120:
            events.append("Instabilidade")
            self.last_unstable = now
        return tuple(events)

