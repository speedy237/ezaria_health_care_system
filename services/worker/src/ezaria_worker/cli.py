"""CLI ezaria-worker : migrate, ingest (bronze -> silver), gold, inventory, run-all."""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import psycopg
from psycopg.types.json import Jsonb

from .db import connect, migrate
from .gold import build_gold
from .inventory import inventory
from .objectstore import open_store
from .silver import SOURCE_ORDER, index_bronze, new_run_id, process_source, sync_registry


def _repo_root() -> Path:
    """Racine du depot en execution locale (en conteneur, les variables d'env sont fournies)."""
    parents = Path(__file__).resolve().parents
    return parents[4] if len(parents) > 4 else Path("/")


def registry_path() -> Path:
    default = _repo_root() / "pipelines" / "acquisition" / "registry" / "sources.json"
    return Path(os.environ.get("EZARIA_REGISTRY", default))


def bronze_uri() -> str:
    return os.environ.get("EZARIA_BRONZE_URI", str(_repo_root() / "data" / "bronze"))


def _start_run(conn: psycopg.Connection, layer: str, source_id: str | None) -> str:
    run_id = new_run_id()
    with conn.transaction():
        conn.execute("INSERT INTO ingest_runs(run_id, layer, source_id) VALUES (%s,%s,%s)",
                     (run_id, layer, source_id))
    return run_id


def _end_run(conn: psycopg.Connection, run_id: str, metrics: dict[str, Any],
             error: str | None = None) -> None:
    conn.rollback()
    with conn.transaction():
        conn.execute("""UPDATE ingest_runs SET finished_at=now(), status=%s, metrics=%s, error=%s
                        WHERE run_id=%s""",
                     ("failed" if error else "success", Jsonb(metrics), error, run_id))


def cmd_ingest(conn: psycopg.Connection, sources: list[str] | None,
               max_files: int | None) -> dict[str, Any]:
    registry = json.loads(registry_path().read_text(encoding="utf-8"))
    sync_registry(conn, registry)
    status = {s["source_id"]: s for s in registry["sources"]}
    store = open_store(bronze_uri())
    report: dict[str, Any] = {}
    for sid in sources or SOURCE_ORDER:
        entry = status.get(sid)
        if entry is None:
            raise SystemExit(f"source inconnue : {sid}")
        run_id = _start_run(conn, "silver", sid)
        metrics: Counter = Counter()
        try:
            metrics.update(index_bronze(conn, store, sid))
            if entry["status"] != "APPROVED":
                metrics["skipped_not_approved"] = 1
            else:
                metrics.update(process_source(conn, store, sid, run_id,
                                              set(entry.get("allowed_licenses") or []), max_files))
        except Exception as exc:
            _end_run(conn, run_id, dict(metrics), f"{type(exc).__name__}: {exc}")
            raise
        _end_run(conn, run_id, dict(metrics))
        report[sid] = {"run_id": run_id, **metrics}
    return report


def cmd_gold(conn: psycopg.Connection) -> dict[str, Any]:
    run_id = _start_run(conn, "gold", None)
    try:
        metrics = build_gold(conn)
    except Exception as exc:
        _end_run(conn, run_id, {}, f"{type(exc).__name__}: {exc}")
        raise
    _end_run(conn, run_id, dict(metrics))
    return {"run_id": run_id, **metrics}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="ezaria-worker",
                                description="EZARIA data platform (pilote de recherche)")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("migrate")
    i = sub.add_parser("ingest", help="bronze -> silver (reprise automatique)")
    i.add_argument("--source", action="append")
    i.add_argument("--max-files", type=int, help="traiter au plus N fichiers par source")
    sub.add_parser("gold", help="silver -> gold (chunks + index lexical)")
    sub.add_parser("inventory")
    sub.add_parser("run-all", help="migrate + ingest + gold + inventory")
    args = p.parse_args(argv)

    with connect() as conn:
        out: dict[str, Any] = {}
        if args.cmd in ("migrate", "run-all"):
            out["migrations_applied"] = migrate(conn)
        if args.cmd == "ingest":
            out["ingest"] = cmd_ingest(conn, args.source, args.max_files)
        if args.cmd == "run-all":
            out["ingest"] = cmd_ingest(conn, None, None)
        if args.cmd in ("gold", "run-all"):
            out["gold"] = cmd_gold(conn)
        if args.cmd in ("inventory", "run-all"):
            out["inventory"] = inventory(conn)
    print(json.dumps(out, ensure_ascii=False, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
