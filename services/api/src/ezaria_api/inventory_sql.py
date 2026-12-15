"""Inventaire (copie en lecture seule de ezaria_worker.inventory ; egalite verifiee par test)."""

from __future__ import annotations

from typing import Any

import psycopg

INVENTORY_SQL = """
SELECT s.source_id, s.status, s.category,
  (SELECT count(*) FROM bronze_files b WHERE b.source_id = s.source_id)            AS bronze_files,
  (SELECT coalesce(sum(bytes), 0) FROM bronze_files b WHERE b.source_id = s.source_id) AS bronze_bytes,
  (SELECT count(*) FROM bronze_records r WHERE r.source_id = s.source_id)          AS bronze_records,
  CASE s.source_id
    WHEN 'ctgov'   THEN (SELECT count(*) FROM trials)
    WHEN 'synthea' THEN (SELECT count(*) FROM synthetic_patients)
    ELSE (SELECT count(*) FROM document_sources ds WHERE ds.source_id = s.source_id)
  END                                                                              AS silver_records,
  (SELECT count(*) FROM quarantine q WHERE q.source_id = s.source_id)              AS quarantined
FROM sources s
ORDER BY s.status, s.source_id
"""


def fetch_inventory(conn: psycopg.Connection) -> dict[str, Any]:
    sources = conn.execute(INVENTORY_SQL).fetchall()
    totals = conn.execute(
        """SELECT (SELECT count(*) FROM documents) AS documents,
                  (SELECT count(*) FROM documents WHERE has_fulltext) AS documents_fulltext,
                  (SELECT count(*) FROM document_sources) AS document_source_links,
                  (SELECT count(*) FROM trials) AS trials,
                  (SELECT count(*) FROM synthetic_patients) AS synthetic_patients,
                  (SELECT count(*) FROM chunks) AS chunks,
                  (SELECT count(*) FROM chunks WHERE parent_type='document') AS document_chunks,
                  (SELECT count(*) FROM chunks WHERE parent_type='trial') AS trial_chunks,
                  (SELECT count(*) FROM quarantine) AS quarantined""").fetchone()
    by_status = conn.execute(
        "SELECT status, count(*) AS n FROM sources GROUP BY status ORDER BY status").fetchall()
    runs = conn.execute(
        """SELECT run_id, layer, source_id, status, started_at, finished_at, metrics
           FROM ingest_runs ORDER BY started_at DESC LIMIT 10""").fetchall()
    conn.commit()
    return {
        "sources": [dict(r) for r in sources],
        "totals": dict(totals),
        "sources_by_status": {r["status"]: r["n"] for r in by_status},
        "recent_runs": [dict(r) for r in runs],
        "data_notice": "Donnees publiques autorisees et patients SYNTHETIQUES uniquement. "
                       "Pilote de recherche, pas un dispositif medical.",
    }
