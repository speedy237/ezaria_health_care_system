"""Bronze -> Silver : inventaire, validation, normalisation, deduplication, quarantaine.

Reprise : chaque fichier bronze est traite dans sa propre transaction et marque dans
processed_files (couche, source, chemin, sha256). Une interruption ne laisse aucun etat partiel ;
une nouvelle execution reprend au premier fichier non traite. Retraiter un fichier est sans effet
(upserts idempotents).
"""

from __future__ import annotations

import hashlib
import json
import re
import uuid
from collections import Counter
from datetime import UTC, datetime
from typing import Any

import psycopg
from psycopg.types.json import Jsonb

from .objectstore import LocalBronzeStore
from .parsers import (
    LitRecord,
    ParseError,
    parse_ctgov,
    parse_europepmc,
    parse_jats,
    parse_pubmed,
    summarize_bundle,
    validate_trial,
)

SOURCE_ORDER = ["pubmed", "europepmc", "pmc_oa", "ctgov", "synthea"]
# Priorite de fusion des champs : texte integral PMC > PubMed > Europe PMC.
RANK = {"pmc_oa": 3, "pubmed": 2, "europepmc": 1}
FILE_PATTERNS = {
    "pubmed": re.compile(r".*/efetch_\d+\.xml$"),
    "europepmc": re.compile(r".*/page_\d+\.json$"),
    "pmc_oa": re.compile(r"^PMC\d+\.\d+/PMC\d+\.\d+\.xml$"),
    "ctgov": re.compile(r".*/studies_\d+\.json$"),
    "synthea": re.compile(r".*/fhir/(?!hospitalInformation|practitionerInformation)[^/]+\.json$"),
}
LIT_FIELDS = ["title", "abstract", "journal", "pub_year", "pub_date", "language", "pub_types"]


def new_run_id() -> str:
    return datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:6]


def content_hash(*parts: Any) -> str:
    return hashlib.sha256(json.dumps(parts, sort_keys=True, ensure_ascii=False,
                                     default=str).encode()).hexdigest()


# --- registre et inventaire bronze ------------------------------------------------------
def sync_registry(conn: psycopg.Connection, registry: dict[str, Any]) -> int:
    with conn.transaction():
        for s in registry["sources"]:
            conn.execute(
                """INSERT INTO sources(source_id, name, status, category, license, purposes,
                                       registry_entry, synced_at)
                   VALUES (%s,%s,%s,%s,%s,%s,%s, now())
                   ON CONFLICT (source_id) DO UPDATE SET name=EXCLUDED.name,
                     status=EXCLUDED.status, category=EXCLUDED.category, license=EXCLUDED.license,
                     purposes=EXCLUDED.purposes, registry_entry=EXCLUDED.registry_entry,
                     synced_at=now()""",
                (s["source_id"], s["name"], s["status"], s["category"], s.get("license"),
                 Jsonb(s["purposes"]), Jsonb(s)))
    return len(registry["sources"])


def index_bronze(conn: psycopg.Connection, store: LocalBronzeStore, source_id: str) -> dict[str, int]:
    files = records = 0
    with conn.transaction():
        for e in store.manifest(source_id):
            if e.get("kind") == "file":
                conn.execute(
                    """INSERT INTO bronze_files(source_id, path, sha256, bytes, fetched_at, run_id)
                       VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT (source_id, path) DO NOTHING""",
                    (source_id, e["path"], e["sha256"], e["bytes"], e.get("fetched_at"),
                     e.get("run_id")))
                files += 1
            elif e.get("kind") == "record":
                meta = {k: v for k, v in e.items()
                        if k not in ("kind", "source_id", "record_id", "file")}
                conn.execute(
                    """INSERT INTO bronze_records(source_id, record_id, path, meta)
                       VALUES (%s,%s,%s,%s) ON CONFLICT (source_id, record_id) DO NOTHING""",
                    (source_id, e["record_id"], e["file"], Jsonb(meta)))
                records += 1
    return {"manifest_files": files, "manifest_records": records}


def quarantine(conn: psycopg.Connection, source_id: str, path: str, record_id: str | None,
               reason: str, run_id: str) -> None:
    conn.execute(
        """INSERT INTO quarantine(source_id, record_id, path, reason, run_id)
           VALUES (%s,%s,%s,%s,%s)
           ON CONFLICT (source_id, path, record_id, reason) DO NOTHING""",
        (source_id, record_id or "", path, reason[:500], run_id))


# --- litterature ------------------------------------------------------------------------
def _doc_row(conn: psycopg.Connection, doc_id: str) -> dict[str, Any] | None:
    return conn.execute("SELECT * FROM documents WHERE doc_id=%s", (doc_id,)).fetchone()


def _refresh_hash(conn: psycopg.Connection, doc_id: str) -> None:
    d = _doc_row(conn, doc_id)
    h = content_hash(d["title"], d["abstract"], d["body_sections"], d["license"])
    conn.execute("UPDATE documents SET content_hash=%s, updated_at=now() WHERE doc_id=%s "
                 "AND content_hash IS DISTINCT FROM %s", (h, doc_id, h))


def _merge_docs(conn: psycopg.Connection, target: str, other: str, metrics: Counter) -> None:
    """Fusionne other dans target (meme article reconnu par un identifiant commun)."""
    t, o = _doc_row(conn, target), _doc_row(conn, other)
    if o["best_rank"] > t["best_rank"]:
        sets = {f: o[f] for f in LIT_FIELDS if o[f] is not None}
        sets["best_rank"] = o["best_rank"]
    else:
        sets = {f: o[f] for f in LIT_FIELDS if t[f] is None and o[f] is not None}
    if o["has_fulltext"] and not t["has_fulltext"]:
        sets.update(body_sections=o["body_sections"], has_fulltext=True, license=o["license"])
    for col, val in sets.items():
        conn.execute(f"UPDATE documents SET {col}=%s WHERE doc_id=%s",
                     (Jsonb(val) if isinstance(val, list | dict) else val, target))
    conn.execute("UPDATE document_identifiers SET doc_id=%s WHERE doc_id=%s", (target, other))
    conn.execute("UPDATE document_sources SET doc_id=%s WHERE doc_id=%s", (target, other))
    conn.execute("DELETE FROM documents WHERE doc_id=%s", (other,))
    metrics["documents_merged"] += 1


def upsert_literature(conn: psycopg.Connection, rec: LitRecord, path: str, sha: str,
                      metrics: Counter) -> str:
    ids = rec.identifiers()
    rows = conn.execute(
        "SELECT DISTINCT doc_id FROM document_identifiers WHERE (id_type, id_value) IN ("
        + ",".join(["(%s,%s)"] * len(ids)) + ") ORDER BY doc_id",
        [v for pair in ids for v in pair]).fetchall()
    existing = [r["doc_id"] for r in rows]
    rank = RANK[rec.source_id]
    if not existing:
        doc_id = f"{ids[0][0]}:{ids[0][1]}"
        conn.execute(
            """INSERT INTO documents(doc_id, title, abstract, body_sections, journal, pub_year,
                   pub_date, language, pub_types, license, has_fulltext, best_rank, content_hash)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'')""",
            (doc_id, rec.title, rec.abstract, Jsonb(rec.body_sections) if rec.body_sections else None,
             rec.journal, rec.pub_year, rec.pub_date, rec.language, Jsonb(rec.pub_types),
             rec.license, bool(rec.body_sections), rank))
        metrics["documents_created"] += 1
    else:
        doc_id = existing[0]
        for other in existing[1:]:
            _merge_docs(conn, doc_id, other, metrics)
        cur = _doc_row(conn, doc_id)
        sets: dict[str, Any] = {}
        for f in LIT_FIELDS:
            val = getattr(rec, f)
            if val in (None, []):
                continue
            if rank >= cur["best_rank"] or cur[f] in (None, []):
                sets[f] = val
        if rec.body_sections and (not cur["has_fulltext"] or rank >= cur["best_rank"]):
            sets.update(body_sections=rec.body_sections, has_fulltext=True, license=rec.license)
        elif rec.license and not cur["has_fulltext"] and cur["license"] is None:
            sets["license"] = rec.license
        if rank > cur["best_rank"]:
            sets["best_rank"] = rank
        for col, val in sets.items():
            conn.execute(f"UPDATE documents SET {col}=%s WHERE doc_id=%s",
                         (Jsonb(val) if isinstance(val, list | dict) else val, doc_id))
        metrics["documents_matched"] += 1
    for t, v in ids:
        conn.execute("INSERT INTO document_identifiers(id_type, id_value, doc_id) VALUES (%s,%s,%s)"
                     " ON CONFLICT (id_type, id_value) DO NOTHING", (t, v, doc_id))
    conn.execute(
        """INSERT INTO document_sources(source_id, record_id, doc_id, bronze_path, bronze_sha256,
                                        license)
           VALUES (%s,%s,%s,%s,%s,%s)
           ON CONFLICT (source_id, record_id) DO UPDATE SET doc_id=EXCLUDED.doc_id,
             bronze_path=EXCLUDED.bronze_path, bronze_sha256=EXCLUDED.bronze_sha256""",
        (rec.source_id, rec.record_id, doc_id, path, sha, rec.license))
    _refresh_hash(conn, doc_id)
    return doc_id


# --- traitement par fichier -------------------------------------------------------------
def _parse_file(source_id: str, data: bytes, path: str, manifest_meta: dict[str, dict]) -> list:
    if source_id == "pubmed":
        return parse_pubmed(data)
    if source_id == "europepmc":
        return parse_europepmc(data)
    if source_id == "pmc_oa":
        pmcid = path.split(".")[0]
        lic = (manifest_meta.get(pmcid) or {}).get("license")
        rec = parse_jats(data, lic)
        rec.record_id = pmcid  # identifiant du manifeste (nom de fichier) faisant foi
        rec.pmcid = rec.pmcid or pmcid
        return [rec]
    if source_id == "ctgov":
        return parse_ctgov(data)
    if source_id == "synthea":
        return [summarize_bundle(data)]
    raise ValueError(source_id)


def process_source(conn: psycopg.Connection, store: LocalBronzeStore, source_id: str,
                   run_id: str, allowed_licenses: set[str], max_files: int | None = None
                   ) -> Counter:
    metrics: Counter = Counter()
    files = conn.execute(
        """SELECT f.path, f.sha256 FROM bronze_files f
           WHERE f.source_id=%s AND NOT EXISTS (
             SELECT 1 FROM processed_files p WHERE p.layer='silver' AND p.source_id=f.source_id
               AND p.path=f.path AND p.sha256=f.sha256)
           ORDER BY f.fetched_at, f.path""", (source_id,)).fetchall()
    conn.commit()
    pattern = FILE_PATTERNS[source_id]
    manifest_meta = {r["record_id"]: r["meta"] for r in conn.execute(
        "SELECT record_id, meta FROM bronze_records WHERE source_id=%s", (source_id,))}
    conn.commit()
    done_files = 0
    for f in files:
        path, sha = f["path"], f["sha256"]
        if not pattern.match(path):
            with conn.transaction():
                conn.execute("""INSERT INTO processed_files(layer, source_id, path, sha256, run_id)
                                VALUES ('silver',%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
                             (source_id, path, sha, run_id))
            metrics["files_auxiliary"] += 1
            continue
        if max_files is not None and done_files >= max_files:
            metrics["files_deferred"] += 1
            continue
        key = f"{source_id}/{path}"
        with conn.transaction():
            if not store.exists(key):
                quarantine(conn, source_id, path, None, "fichier bronze absent", run_id)
                metrics["quarantined_files"] += 1
                continue  # non marque traite : sera retente
            data = store.get(key)
            if hashlib.sha256(data).hexdigest() != sha:
                quarantine(conn, source_id, path, None, "sha256 different du manifeste", run_id)
                metrics["quarantined_files"] += 1
                continue
            try:
                items = _parse_file(source_id, data, path, manifest_meta)
            except ParseError as exc:
                quarantine(conn, source_id, path, None, f"parse: {exc}", run_id)
                metrics["quarantined_files"] += 1
                items = []
            for item in items:
                _ingest_item(conn, source_id, item, path, sha, manifest_meta, allowed_licenses,
                             run_id, metrics)
            conn.execute("""INSERT INTO processed_files(layer, source_id, path, sha256, run_id)
                            VALUES ('silver',%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
                         (source_id, path, sha, run_id))
        metrics["files_processed"] += 1
        done_files += 1
    return metrics


def _ingest_item(conn: psycopg.Connection, source_id: str, item: Any, path: str, sha: str,
                 manifest_meta: dict[str, dict], allowed: set[str], run_id: str,
                 metrics: Counter) -> None:
    if isinstance(item, LitRecord):
        if item.record_id not in manifest_meta:
            metrics["skipped_not_in_manifest"] += 1
            return
        err = item.validate()
        if not err and source_id == "pmc_oa" and item.license not in allowed:
            err = f"licence {item.license} non autorisee pour le texte integral"
        if err:
            quarantine(conn, source_id, path, item.record_id, err, run_id)
            metrics["quarantined_records"] += 1
            return
        upsert_literature(conn, item, path, sha, metrics)
        metrics["records_ingested"] += 1
    elif source_id == "ctgov":
        if item.get("nct_id") not in manifest_meta:
            metrics["skipped_not_in_manifest"] += 1
            return
        err = validate_trial(item)
        if err:
            quarantine(conn, source_id, path, item.get("nct_id"), err, run_id)
            metrics["quarantined_records"] += 1
            return
        ts = (manifest_meta[item["nct_id"]] or {}).get("data_timestamp")
        h = content_hash(item)
        conn.execute(
            """INSERT INTO trials(nct_id, title, official_title, overall_status, phases, conditions,
                 interventions, brief_summary, eligibility_text, min_age, max_age, sex,
                 locations_count, countries, last_update, data_timestamp, bronze_path,
                 bronze_sha256, content_hash)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
               ON CONFLICT (nct_id) DO UPDATE SET title=EXCLUDED.title,
                 official_title=EXCLUDED.official_title, overall_status=EXCLUDED.overall_status,
                 phases=EXCLUDED.phases, conditions=EXCLUDED.conditions,
                 interventions=EXCLUDED.interventions, brief_summary=EXCLUDED.brief_summary,
                 eligibility_text=EXCLUDED.eligibility_text, min_age=EXCLUDED.min_age,
                 max_age=EXCLUDED.max_age, sex=EXCLUDED.sex,
                 locations_count=EXCLUDED.locations_count, countries=EXCLUDED.countries,
                 last_update=EXCLUDED.last_update, data_timestamp=EXCLUDED.data_timestamp,
                 bronze_path=EXCLUDED.bronze_path, bronze_sha256=EXCLUDED.bronze_sha256,
                 content_hash=EXCLUDED.content_hash, updated_at=now()
               WHERE trials.data_timestamp IS NULL OR EXCLUDED.data_timestamp >= trials.data_timestamp""",
            (item["nct_id"], item["title"], item["official_title"], item["overall_status"],
             Jsonb(item["phases"]), Jsonb(item["conditions"]), Jsonb(item["interventions"]),
             item["brief_summary"], item["eligibility_text"], item["min_age"], item["max_age"],
             item["sex"], item["locations_count"], Jsonb(item["countries"]), item["last_update"],
             ts, path, sha, h))
        metrics["records_ingested"] += 1
    elif source_id == "synthea":
        if item["patient_id"] not in manifest_meta:
            metrics["skipped_not_in_manifest"] += 1
            return
        conn.execute(
            """INSERT INTO synthetic_patients(patient_id, gender, birth_date, deceased,
                 resource_counts, observations_quantity, observations_non_ucum, bronze_path,
                 bronze_sha256, generator)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
               ON CONFLICT (patient_id) DO UPDATE SET resource_counts=EXCLUDED.resource_counts,
                 observations_quantity=EXCLUDED.observations_quantity,
                 observations_non_ucum=EXCLUDED.observations_non_ucum""",
            (item["patient_id"], item["gender"], item["birth_date"], item["deceased"],
             Jsonb(item["resource_counts"]), item["observations_quantity"],
             item["observations_non_ucum"], path, sha, "synthea"))
        metrics["records_ingested"] += 1
        metrics["observations_non_ucum"] += item["observations_non_ucum"]
