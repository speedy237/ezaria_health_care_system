"""Connexion PostgreSQL et migrations SQL versionnees."""

from __future__ import annotations

import os
from importlib import resources

import psycopg
from psycopg.rows import dict_row


def database_url() -> str:
    url = os.environ.get("DATABASE_URL")
    if url:
        return url
    user = os.environ.get("POSTGRES_USER", "ezaria")
    pwd = os.environ.get("POSTGRES_PASSWORD")
    if not pwd:
        raise RuntimeError("POSTGRES_PASSWORD ou DATABASE_URL requis (voir .env, hors Git)")
    host = os.environ.get("POSTGRES_HOST", "127.0.0.1")
    port = os.environ.get("POSTGRES_PORT", "5432")
    db = os.environ.get("POSTGRES_DB", "ezaria")
    return f"postgresql://{user}:{pwd}@{host}:{port}/{db}"


def connect(url: str | None = None) -> psycopg.Connection:
    return psycopg.connect(url or database_url(), row_factory=dict_row, autocommit=False)


def migration_files() -> list[tuple[str, str]]:
    pkg = resources.files("ezaria_worker") / "migrations"
    files = sorted(p for p in pkg.iterdir() if p.name.endswith(".sql"))
    return [(p.name, p.read_text(encoding="utf-8")) for p in files]


def migrate(conn: psycopg.Connection) -> list[str]:
    """Applique les migrations manquantes, chacune dans sa transaction. Idempotent."""
    # Verrou consultatif de session : deux workers ne migrent pas en meme temps.
    conn.execute("SELECT pg_advisory_lock(424242)")
    conn.commit()
    try:
        with conn.transaction():
            conn.execute("""CREATE TABLE IF NOT EXISTS schema_migrations (
                                version text PRIMARY KEY,
                                applied_at timestamptz NOT NULL DEFAULT now())""")
        applied = {r["version"] for r in conn.execute("SELECT version FROM schema_migrations")}
        conn.commit()
        done = []
        for name, sql in migration_files():
            if name in applied:
                continue
            with conn.transaction():
                conn.execute(sql)
                conn.execute("INSERT INTO schema_migrations(version) VALUES (%s)", (name,))
            done.append(name)
        return done
    finally:
        conn.execute("SELECT pg_advisory_unlock(424242)")
        conn.commit()
