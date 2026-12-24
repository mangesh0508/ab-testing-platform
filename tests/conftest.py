"""The API tests run in a database of their own, so they never touch the archive or anybody's tests."""
import os
import sys
import uuid
from pathlib import Path

import psycopg
import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))


@pytest.fixture(scope="module")
def empty_database():
    import db
    main = db.address()
    name = f"test_{uuid.uuid4().hex[:8]}"
    with psycopg.connect(main, autocommit=True) as con:
        con.execute(f"CREATE DATABASE {name}")
    before = os.environ.get("DATABASE_URL")
    db.close()
    os.environ["DATABASE_URL"] = psycopg.conninfo.make_conninfo(main, dbname=name)
    yield db
    db.close()
    os.environ.pop("DATABASE_URL") if before is None else os.environ.update(DATABASE_URL=before)
    with psycopg.connect(main, autocommit=True) as con:
        con.execute(f"DROP DATABASE {name} WITH (FORCE)")
