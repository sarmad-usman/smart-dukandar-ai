"""Tests use a throw-away database, never the developer's dukandar.db.
Set DUKANDAR_TEST_PG=postgresql://user:pass@host/db to run the same suite on Postgres."""
import os
import tempfile

os.environ["DUKANDAR_DB"] = os.path.join(tempfile.mkdtemp(), "tests.db")
# Most tests are about shop features, so they skip the e-mail step. tests/test_email_links.py switches it back on.
os.environ["DUKANDAR_REQUIRE_VERIFY"] = "0"
os.environ["DUKANDAR_REQUIRE_TERMS"] = "0"
os.environ["DUKANDAR_REQUIRE_APPROVAL"] = "0"      # tests/test_admin_system.py turns this on
os.environ["DUKANDAR_SIGNUP_LIMIT"] = "100000"
os.environ.setdefault("DUKANDAR_SECRET", "test-secret-test-secret-test-secret-123")
_pg = os.environ.get("DUKANDAR_TEST_PG")
if _pg:
    import uuid
    import psycopg
    schema = "api_" + uuid.uuid4().hex[:10]
    with psycopg.connect(_pg, autocommit=True) as c:
        c.execute(f"CREATE SCHEMA {schema}")
    os.environ["DATABASE_URL"] = _pg + ("&" if "?" in _pg else "?") + f"options=-csearch_path%3D{schema}"


import pytest


@pytest.fixture(autouse=True)
def _clear_ml_cache():
    from app import reports
    reports._ML_CACHE.clear()
    yield
    reports._ML_CACHE.clear()
