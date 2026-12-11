"""
network.py — NET_FORCE_IPV4: on a network where IPv6 is broken, every outbound HTTPS call (OpenAI, Tavily,
Unsplash, OpenStreetMap...) first waits ~40 s for the IPv6 connection to time out. curl falls back fast;
Python's httpx does not. When the setting is on, name lookups return IPv4 addresses only (when the name has
any), so connections go straight over IPv4. Off by default; for local development on such networks
(the database has its own switch, DB_FORCE_IPV4).

Called by: main.py (at start-up), evaluation/run_evals.py
Calls:     socket
Tested in: tests/unit/core/test_network.py
"""

from __future__ import annotations

import socket
from typing import Any

_REAL = socket.getaddrinfo  # the real lookup: "off" always puts exactly this back
_lookup = _REAL  # what _ipv4_first asks (tests replace it)


def _ipv4_first(host: Any, *args: Any, **kwargs: Any) -> list[Any]:
    results = _lookup(host, *args, **kwargs)
    ipv4 = [r for r in results if r[0] == socket.AF_INET]
    return ipv4 or results  # a name with only IPv6 addresses still works


def force_ipv4(enabled: bool) -> None:
    """Turn IPv4-only name lookups on or off for this process."""
    socket.getaddrinfo = _ipv4_first if enabled else _REAL  # type: ignore[assignment]
