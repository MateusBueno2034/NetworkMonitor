import json
import os
import socket
import subprocess
from dataclasses import dataclass

import psutil


@dataclass(frozen=True, slots=True)
class Interface:
    name: str
    up: bool
    ipv4: tuple[str, ...]
    ipv6: tuple[str, ...]
    gateway: str = ""
    dns: tuple[str, ...] = ()


def windows_routes() -> tuple[dict[str, tuple[str, tuple[str, ...]]], str]:
    if os.name != "nt":
        return {}, ""
    script = """
    $ErrorActionPreference = 'Stop'
    $OutputEncoding = [Console]::OutputEncoding = [Text.UTF8Encoding]::new()
    $routes = Get-NetRoute -ErrorAction Stop | Where-Object {
        $_.DestinationPrefix -in @('0.0.0.0/0','::/0') -and $_.NextHop -notin @('0.0.0.0','::')
    } | Sort-Object @{Expression={ if ($_.AddressFamily -eq 'IPv4') {0} else {1} }} ,
        @{Expression={$_.RouteMetric + $_.InterfaceMetric}}
    $entries = @(Get-DnsClientServerAddress | Group-Object InterfaceAlias | ForEach-Object {
        $alias = $_.Name
        $route = $routes | Where-Object InterfaceAlias -eq $alias | Select-Object -First 1
        [PSCustomObject]@{ name=$alias; gateway=[string]$route.NextHop; dns=@($_.Group.ServerAddresses) }
    })
    [PSCustomObject]@{ preferred=[string]($routes | Select-Object -First 1).InterfaceAlias; entries=$entries } |
        ConvertTo-Json -Depth 4 -Compress
    """
    try:
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True, check=True, timeout=8, encoding="utf-8",
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        data = json.loads(result.stdout)
        return {
            row["name"]: (row["gateway"], tuple(filter(None, row["dns"])))
            for row in data["entries"]
        }, data["preferred"]
    except (OSError, subprocess.SubprocessError, UnicodeError, ValueError, KeyError, TypeError):
        return {}, ""


def discover(routes: dict[str, tuple[str, tuple[str, ...]]]) -> list[Interface]:
    states = psutil.net_if_stats()
    return [
        Interface(
            name, name in states and states[name].isup,
            tuple(a.address for a in addresses if a.family == socket.AF_INET),
            tuple(a.address for a in addresses if a.family == socket.AF_INET6),
            *routes.get(name, ("", ())),
        )
        for name, addresses in psutil.net_if_addrs().items()
    ]


def select(interfaces: list[Interface], manual: str, preferred: str) -> Interface | None:
    if manual:
        return next((item for item in interfaces if item.name == manual), None)
    active = [
        item for item in interfaces if item.up and
        any(not address.startswith(("127.", "169.254.", "fe80:", "::1")) for address in (*item.ipv4, *item.ipv6))
    ]
    return next((item for item in active if item.name == preferred), active[0] if active else None)

