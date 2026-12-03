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
