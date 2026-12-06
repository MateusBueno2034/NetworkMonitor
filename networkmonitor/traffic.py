from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Traffic:
    download: float = 0
    upload: float = 0
    received: int = 0
    sent: int = 0


class TrafficMeter:
    def __init__(self) -> None:
        self.previous: tuple[str, float, int, int] | None = None
        self.received = 0
        self.sent = 0

    def read(self, interface: str, now: float, counters: tuple[int, int] | None) -> Traffic:
        previous = self.previous
        self.previous = (interface, now, *counters) if counters is not None else None
        if previous is None or counters is None or previous[0] != interface or now <= previous[1]:
            return Traffic(received=self.received, sent=self.sent)
        received = max(0, counters[0] - previous[2])
        sent = max(0, counters[1] - previous[3])
        self.received += received
        self.sent += sent
        elapsed = now - previous[1]
        return Traffic(received / elapsed, sent / elapsed, self.received, self.sent)

