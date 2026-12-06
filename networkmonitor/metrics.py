from dataclasses import dataclass
from statistics import fmean


@dataclass(frozen=True, slots=True)
class Latency:
    minimum: float | None
    average: float | None
    maximum: float | None
    loss: float | None
    jitter: float | None


def summarize(attempts: list[float | None]) -> Latency:
    replies = [value for value in attempts if value is not None]
    differences = [
        abs(a - b) for a, b in zip(attempts, attempts[1:])
        if a is not None and b is not None
    ]
    return Latency(
        min(replies, default=None), fmean(replies) if replies else None,
        max(replies, default=None),
        100 * (len(attempts) - len(replies)) / len(attempts) if attempts else None,
        fmean(differences) if differences else None,
    )


def format_bytes(value: float, suffix: str = "") -> str:
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if value < 1024 or unit == "TiB":
            return f"{value:.1f} {unit}{suffix}".replace(".", ",")
        value /= 1024
    raise AssertionError("Unidades esgotadas.")

