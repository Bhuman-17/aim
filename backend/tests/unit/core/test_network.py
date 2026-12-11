"""
test_network.py — NET_FORCE_IPV4: lookups keep IPv4 answers only (when there are any) and can be undone.

Tests: app/core/network.py
"""

import socket

import pytest

from app.core import network

V4 = (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("1.2.3.4", 443))
V6 = (socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("::1", 443, 0, 0))


def test_ipv4_only_when_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(network, "_lookup", lambda host, *a, **k: [V6, V4] if host == "both" else [V6])
    try:
        network.force_ipv4(True)
        assert socket.getaddrinfo("both", 443) == [V4]
        assert socket.getaddrinfo("only6", 443) == [V6]  # no IPv4 address: keep what there is
    finally:
        network.force_ipv4(False)
    assert socket.getaddrinfo is network._REAL  # off puts the REAL lookup back (no leak into other tests)
