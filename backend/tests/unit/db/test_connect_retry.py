"""Tests for db/connect_retry.py: transient connect errors are retried, others are not."""

import pytest

from app.db.connect_retry import connect_with_retry


class TransientError(Exception):
    pass


def flaky(failures: int):
    calls = {"n": 0}

    def connect() -> str:
        calls["n"] += 1
        if calls["n"] <= failures:
            raise TransientError("dns hiccup")
        return "connection"

    return connect, calls


def test_succeeds_after_transient_failures():
    connect, calls = flaky(2)
    waits: list[float] = []
    assert connect_with_retry(connect, (TransientError,), attempts=3, sleep=waits.append) == "connection"
    assert calls["n"] == 3
    assert waits == [0.5, 1.0]


def test_gives_up_after_the_last_attempt():
    connect, calls = flaky(5)
    with pytest.raises(TransientError):
        connect_with_retry(connect, (TransientError,), attempts=3, sleep=lambda _: None)
    assert calls["n"] == 3


def test_other_errors_are_not_retried():
    calls = {"n": 0}

    def connect() -> str:
        calls["n"] += 1
        raise ValueError("bad password")

    with pytest.raises(ValueError):
        connect_with_retry(connect, (TransientError,), sleep=lambda _: None)
    assert calls["n"] == 1


def test_attempts_must_be_positive():
    with pytest.raises(ValueError):
        connect_with_retry(lambda: "x", (TransientError,), attempts=0)


def test_ipv4_hostaddr_adds_the_ipv4_address_and_keeps_the_host():
    from app.db.connect_retry import ipv4_hostaddr

    seen = {}

    def resolve(host, port, family, kind):
        seen.update(host=host, port=port, family=family)
        return [(family, kind, 6, "", ("203.0.113.7", port))]

    params = {"host": "ep-x.neon.tech", "port": 5432, "dbname": "pilot"}
    out = ipv4_hostaddr(params, resolve=resolve)
    assert out == {**params, "hostaddr": "203.0.113.7"}
    assert seen["family"] == __import__("socket").AF_INET


def test_ipv4_hostaddr_leaves_sockets_lists_and_failures_alone():
    from app.db.connect_retry import ipv4_hostaddr

    def boom(*_args):
        raise OSError("no dns")

    for params in ({"host": "/tmp/pg"}, {"host": "a,b"}, {"host": "h", "hostaddr": "1.2.3.4"}, {}):
        assert ipv4_hostaddr(params, resolve=boom) == params
    assert ipv4_hostaddr({"host": "h"}, resolve=boom) == {"host": "h"}
