import psycopg
import pytest

from server.config import OWNER_DSN


@pytest.fixture(scope="session")
def db():
    try:
        connection = psycopg.connect(OWNER_DSN, connect_timeout=3)
    except psycopg.OperationalError:
        pytest.skip("no database")
    with connection:
        yield connection


@pytest.fixture(scope="session")
def world(db):
    """All links and all listed entities."""
    links = db.execute("SELECT owner, asset, share FROM link").fetchall()
    return links, {r[0] for r in db.execute("SELECT id FROM entity WHERE frozen")}
