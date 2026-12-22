import os
from time import sleep

import psycopg


def connect(**kwargs):
    """Only retry opening the connection. Never automatically replay a write."""
    url = os.getenv("DATABASE_URL")
    if not url:
        raise psycopg.OperationalError("Missing database configuration")
    try:
        return _open(url, **kwargs)
    except psycopg.OperationalError as exc:
        if (
            exc.sqlstate
            and not exc.sqlstate.startswith("08")
            and exc.sqlstate != "57P03"
        ):
            raise
        sleep(0.1)
        return _open(url, **kwargs)


def _open(url, **kwargs):
    return psycopg.connect(
        url,
        connect_timeout=3,
        options="-c statement_timeout=5000 -c lock_timeout=2000",
        **kwargs,
    )
