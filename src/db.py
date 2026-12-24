"""PostgreSQL. By default a private server that lives in data/postgres and needs no installation; set DATABASE_URL to use another one."""
import atexit
import os
import threading
from pathlib import Path

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from shared import ONLINE, ROOT

_pool, _lock = None, threading.Lock()


def address():
    if url := os.environ.get("DATABASE_URL"):
        return url
    if ONLINE:
        raise SystemExit("Set DATABASE_URL to the address of a PostgreSQL database.")
    import pixeltable_pgserver                                      # keeps running until the last program that uses it ends
    folder = Path(os.environ.get("AB_DATA", ROOT / "data")) / "postgres"
    folder.mkdir(parents=True, exist_ok=True)
    return pixeltable_pgserver.get_server(folder).get_uri()


def pool():
    global _pool
    with _lock:
        if _pool is None:
            url, settings, sizes = address(), {"row_factory": dict_row}, {"min_size": 1, "max_size": 12}
            if ONLINE:                                              # a free database sleeps and drops its connections, so test each one before use
                settings["prepare_threshold"] = None
                sizes = {"min_size": 0, "max_size": 6, "max_idle": 60, "check": ConnectionPool.check_connection}
            _pool = ConnectionPool(url, kwargs=settings, open=True, **sizes)
            with _pool.connection() as con:
                con.execute((ROOT / "sql/schema.sql").read_text(encoding="utf-8"))
            atexit.register(close)
        return _pool


def connect():
    """with connect() as con: ...   Commits at the end, or undoes everything after an error."""
    return pool().connection()


def close():
    global _pool
    with _lock:
        if _pool is not None:
            _pool.close()
            _pool = None
