"""Integration checks against the docker compose stack. Run: pytest -m integration"""

import urllib.request

import pytest

from musaid.config import get_settings
from musaid.db import connect, pgvector_version

pytestmark = pytest.mark.integration


def test_postgres_has_pgvector():
    with connect() as conn:
        assert pgvector_version(conn) is not None


def test_vector_roundtrip():
    with connect() as conn:
        row = conn.execute("SELECT '[1,2,3]'::vector <-> '[1,2,4]'::vector").fetchone()
        assert row[0] == pytest.approx(1.0)


@pytest.mark.skipif(
    not get_settings().langfuse_public_key, reason="Langfuse not configured (no .env)"
)
def test_langfuse_healthy():
    url = f"{get_settings().langfuse_host}/api/public/health"
    with urllib.request.urlopen(url, timeout=5) as resp:
        assert resp.status == 200


def test_pgstore_search_and_filters():
    import numpy as np

    from musaid.retrieval import pgstore

    def chunk(i, countries, superseded_by=None):
        return {"chunk_id": f"t{i}", "countries": countries, "superseded_by": superseded_by}

    chunks = [chunk(0, ["SA", "AE"]), chunk(1, ["EG"]), chunk(2, ["SA"], "kb-0001")]
    vecs = np.eye(3, pgstore.DIM, dtype=np.float32) + 0.1
    vecs /= np.linalg.norm(vecs, axis=1, keepdims=True)
    # Rolled back at the end, so a real index in this database is left alone.
    with connect() as conn, conn.transaction(force_rollback=True):
        assert pgstore.load(conn, chunks, vecs) == 3
        assert next(iter(pgstore.search(conn, vecs[1]))) == "t1"
        assert set(pgstore.search(conn, vecs[1], country="SA")) == {"t0", "t2"}
        assert set(pgstore.search(conn, vecs[1], include_superseded=False)) == {"t0", "t1"}
