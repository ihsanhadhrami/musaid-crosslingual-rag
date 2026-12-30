"""Chunk vectors in Postgres + pgvector (spec §4), with the metadata filter in SQL.

uv run python -m musaid.retrieval.pgstore   # load data/kb/chunks.jsonl into the database

The service can search here or in memory (MUSAID_STORE). With 600 chunks both return the
same ranking; Postgres is for a larger KB or several API processes.
"""

import json
from pathlib import Path

import numpy as np
import psycopg

DIM = 1024
SCHEMA = f"""
CREATE EXTENSION IF NOT EXISTS vector;
CREATE TABLE IF NOT EXISTS chunks (
    chunk_id text PRIMARY KEY,
    countries text[] NOT NULL,
    superseded boolean NOT NULL,
    record jsonb NOT NULL,
    embedding vector({DIM}) NOT NULL
);
CREATE INDEX IF NOT EXISTS chunks_embedding_hnsw
    ON chunks USING hnsw (embedding vector_cosine_ops);
"""


def _vec(v: np.ndarray) -> str:
    return "[" + ",".join(f"{x:.8g}" for x in v) + "]"


def load(conn: psycopg.Connection, chunks: list[dict], matrix: np.ndarray) -> int:
    """Replace the table's content with these chunks, in one transaction."""
    with conn.transaction():
        conn.execute(SCHEMA)
        conn.execute("DELETE FROM chunks")
        with conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO chunks VALUES (%s, %s, %s, %s, %s::vector)",
                [
                    (c["chunk_id"], c["countries"], bool(c["superseded_by"]),
                     json.dumps(c, ensure_ascii=False), _vec(v))
                    for c, v in zip(chunks, matrix, strict=True)
                ],
            )  # fmt: skip
    return len(chunks)


def search(
    conn: psycopg.Connection,
    vector: np.ndarray,
    k: int = 20,
    country: str | None = None,
    include_superseded: bool = True,
) -> dict[str, float]:
    """Chunk IDs and cosine similarity, best first."""
    with conn.transaction():
        # Filters run after the index scan, so scan further than k to keep k results.
        conn.execute("SET LOCAL hnsw.ef_search = 200")
        rows = conn.execute(
            """
            SELECT chunk_id, 1 - (embedding <=> %(v)s::vector) AS score
            FROM chunks
            WHERE (%(country)s::text IS NULL OR %(country)s = ANY(countries))
              AND (%(old)s OR NOT superseded)
            ORDER BY embedding <=> %(v)s::vector
            LIMIT %(k)s
            """,
            {"v": _vec(vector), "country": country, "old": include_superseded, "k": k},
        ).fetchall()
    return {cid: float(s) for cid, s in rows}


def main() -> int:
    from musaid.db import connect
    from musaid.retrieval.bm25 import load_chunks
    from musaid.retrieval.dense import DenseRetriever

    root = Path(__file__).resolve().parents[3]
    chunks = load_chunks(root)
    dense = DenseRetriever(chunks, cache_dir=root / "data" / "cache")
    with connect() as conn:
        print(f"loaded {load(conn, chunks, dense.matrix)} chunks")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
