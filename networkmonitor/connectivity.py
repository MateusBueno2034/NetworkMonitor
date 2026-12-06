import os
import re
import subprocess
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Probe:
    status: str
    latency: float | None = None


def ping(destination: str, source: str | None = None) -> Probe:
    if os.name != "nt":
        return Probe("indisponível")
    command = ["ping.exe", "-n", "1", "-w", "1000"]
    if source:
        command.extend(["-S", source])
    command.append(destination)
    try:
        result = subprocess.run(command, capture_output=True, timeout=3,
                                creationflags=subprocess.CREATE_NO_WINDOW)
    except subprocess.TimeoutExpired:
        return Probe("indisponível")
    except OSError:
        return Probe("indisponível")
    output = result.stdout.decode("ascii", errors="replace")
    match = re.search(r"([=<])\s*(\d+)\s*ms\b", output, re.IGNORECASE)
    if result.returncode == 0 and match:
        return Probe("resposta", float(match[2]) if match[1] == "=" else 0.5)
    if re.search(r"timed out|tempo limite|tempo de espera|unreachable|inacess.vel", output, re.I):
        return Probe("sem resposta")
    return Probe("indisponível")

