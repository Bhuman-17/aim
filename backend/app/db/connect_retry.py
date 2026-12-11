"""
connect_retry.py — Retries opening a database connection a few times before giving up.

Called by: db/session.py (hooked into SQLAlchemy's "do_connect" event), db/checkpointer.py,
           tests/integration (connect_psycopg)
Calls:     nothing but the connect function it is given, and time.sleep
Tested in: tests/unit/db/test_connect_retry.py

Why: Neon (our hosted Postgres) can take a moment to wake up, and home networks sometimes fail a
DNS lookup once. Both show up as an OperationalError while *connecting*. Retrying only the
connect step is safe: no query has run yet, so nothing can be done twice.
Errors from queries are never retried here.

`ipv4_hostaddr` (DB_FORCE_IPV4=true): on a network where IPv6 is broken, libpq tries every IPv6
address of the host first and waits for each to time out (measured 11 Dec 2026: 45 s per connection
to Neon). This looks up the host's IPv4 address once and passes it as `hostaddr`; `host` stays, so
TLS still checks the real name and Neon still routes by it (SNI).
"""

from __future__ import annotations

import logging
import socket
import time
from collections.abc import Callable
from typing import Any

logger = logging.getLogger(__name__)

CONNECT_ATTEMPTS = 3
FIRST_DELAY_SECONDS = 0.5  # then 1.0, doubling each time


def connect_with_retry[T](
    connect: Callable[[], T],
    retry_on: tuple[type[BaseException], ...],
    attempts: int = CONNECT_ATTEMPTS,
    first_delay: float = FIRST_DELAY_SECONDS,
    sleep: Callable[[float], None] = time.sleep,
) -> T:
    """Call `connect()`; on one of `retry_on`, wait and try again, up to `attempts` times in total."""
    if attempts < 1:
        raise ValueError("attempts must be at least 1")
    delay = first_delay
    for attempt in range(1, attempts + 1):
        try:
            return connect()
        except retry_on as error:
            if attempt == attempts:
                raise
            # Only the error class is logged: the message can contain the host name.
            logger.warning(
                "Database connect failed (%s), retry %d/%d", type(error).__name__, attempt, attempts - 1
            )
            sleep(delay)
            delay *= 2
    raise AssertionError("unreachable")  # pragma: no cover


def ipv4_hostaddr(
    params: dict[str, Any],
    resolve: Callable[..., list[Any]] = socket.getaddrinfo,
) -> dict[str, Any]:
    """`params` plus hostaddr = the host's first IPv4 address (unchanged if there is none to find)."""
    host = params.get("host")
    if not host or params.get("hostaddr") or "," in str(host) or str(host).startswith("/"):
        return params
    try:
        infos = resolve(host, params.get("port") or 5432, socket.AF_INET, socket.SOCK_STREAM)
    except OSError:
        return params  # let the normal connect report the problem
    return {**params, "hostaddr": infos[0][4][0]} if infos else params


def connect_psycopg(url: str, **kwargs: Any) -> Any:
    """psycopg.connect(url) with the retry above, over IPv4 when DB_FORCE_IPV4 is on (scripts, tests)."""
    import psycopg
    from psycopg.conninfo import conninfo_to_dict

    from app.core.config import get_settings

    if get_settings().db_force_ipv4 and "hostaddr" not in kwargs:
        found = ipv4_hostaddr(conninfo_to_dict(url))
        if "hostaddr" in found:
            kwargs = {**kwargs, "hostaddr": found["hostaddr"]}
    return connect_with_retry(lambda: psycopg.connect(url, **kwargs), retry_on=(psycopg.OperationalError,))
