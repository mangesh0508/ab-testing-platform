"""PostgreSQL. By default a private server that lives in data/postgres and needs no installation; set DATABASE_URL to use another one."""
import atexit
import os
import threading
from pathlib import Path

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

ROOT = Path(__file__).resolve().parents[1]
_pool, _lock = None, threading.Lock()


def address():
    if url := os.environ.get("DATABASE_URL"):
        return url
    import pixeltable_pgserver                                      # keeps running until the last program that uses it ends
    folder = Path(os.environ.get("AB_DATA", ROOT / "data")) / "postgres"
    folder.mkdir(parents=True, exist_ok=True)
    return pixeltable_pgserver.get_server(folder).get_uri()


def pool():
    global _pool
    with _lock:
        if _pool is None:
            _pool = ConnectionPool(address(), min_size=1, max_size=12, kwargs={"row_factory": dict_row}, open=True)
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
