import json
import os
import re
from dataclasses import asdict, dataclass
from ipaddress import ip_address
from pathlib import Path

DATA_DIR = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "NetworkMonitor"


@dataclass(frozen=True, slots=True)
class Settings:
    destination: str = "1.1.1.1"
    interval: int = 5
    interface: str = ""
    latency: int = 150
    loss: int = 20
    retention: int = 30
    theme: str = "Escuro"

    def __post_init__(self) -> None:
        for value, minimum, maximum in (
            (self.interval, 3, 300), (self.latency, 1, 10000),
            (self.loss, 1, 100), (self.retention, 1, 3650),
        ):
            if type(value) is not int or not minimum <= value <= maximum:
                raise ValueError(f"Informe um inteiro entre {minimum} e {maximum}.")
        if not isinstance(self.destination, str):
            raise ValueError("Informe um endereço IP ou nome de host válido.")
        try:
            ip_address(self.destination)
        except ValueError:
            hostname = r"(?=.{1,253}\.?$)(?:[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\.)*[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\.?"
            if not re.fullmatch(hostname, self.destination):
                raise ValueError("Informe um endereço IP ou nome de host válido.") from None
        if not isinstance(self.interface, str) or self.theme not in ("Escuro", "Claro"):
            raise ValueError("Seleção de interface ou tema inválida.")

    @classmethod
    def load(cls, path: Path) -> "Settings":
        try:
            return cls(**json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError, TypeError):
            return cls()

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(path)

