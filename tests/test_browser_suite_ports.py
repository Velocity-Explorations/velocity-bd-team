"""The browser suites (tests/test_dashboard_*.py) each start a throwaway Postgres and the built dashboard on fixed ports.
Windows reserves port ranges for Hyper-V at boot (`netsh interface ipv4 show excludedportrange protocol=tcp`), and a
suite whose port falls inside one cannot start its database: on 2 Dec 2026 the range 53880 to 54479 covered every
suite's Postgres port. These checks keep the ports distinct and, on Windows, outside the reserved ranges."""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parent
PORTS = re.compile(r"^DB_PORT, WEB_PORT = (\d+), (\d+)$", flags=re.M)


def _suite_ports() -> dict[str, tuple[int, int]]:
    found: dict[str, tuple[int, int]] = {}
    for path in sorted(TESTS.glob("test_dashboard_*.py")):
        match = PORTS.search(path.read_text(encoding="utf-8"))
        if match:
            found[path.name] = (int(match.group(1)), int(match.group(2)))
    return found


def test_every_suite_has_its_own_ports() -> None:
    ports = _suite_ports()
    assert ports, "no browser suite found"
    every = [port for pair in ports.values() for port in pair]
    assert sorted(every) == sorted(set(every)), ports


@pytest.mark.skipif(sys.platform != "win32", reason="Windows reserves port ranges for Hyper-V")
def test_no_suite_port_is_reserved_by_windows() -> None:
    shown = subprocess.run(["netsh", "interface", "ipv4", "show", "excludedportrange", "protocol=tcp"],
                           capture_output=True, text=True, timeout=30).stdout
    ranges = [(int(low), int(high)) for low, high in re.findall(r"^\s*(\d+)\s+(\d+)", shown, flags=re.M)]
    reserved = {name: pair for name, pair in _suite_ports().items()
                if any(low <= port <= high for port in pair for low, high in ranges)}
    assert reserved == {}, f"reserved by Windows: {reserved}"
