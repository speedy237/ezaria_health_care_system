"""Verification des manifestes bronze : presence, checksums, doublons, coherence record -> fichier."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any

from .storage import SourceStore, sha256_file, utcnow


def verify_source(store: SourceStore) -> dict[str, Any]:
    entries = store.entries()
    files = [e for e in entries if e.get("kind") == "file"]
    records = [e for e in entries if e.get("kind") == "record"]
    rejected = [e for e in entries if e.get("kind") == "rejected"]
    runs = [e for e in entries if e.get("kind") == "run"]

    missing, mismatch = [], []
    file_paths = set()
    total_bytes = 0
    for f in files:
        file_paths.add(f["path"])
        p = store.root / f["path"]
        if not p.exists():
            missing.append(f["path"])
            continue
        total_bytes += p.stat().st_size
        if sha256_file(p) != f["sha256"]:
            mismatch.append(f["path"])
    dup_counter = Counter(r["record_id"] for r in records)
    duplicates = sorted(k for k, v in dup_counter.items() if v > 1)
    orphan = sorted({r["file"] for r in records if r["file"] not in file_paths})
    errors = len(missing) + len(mismatch) + len(duplicates) + len(orphan)
    licenses = Counter(str(r.get("license")) for r in records if "license" in r)
    return {
        "source_id": store.source_id,
        "status": "PASS" if errors == 0 else "FAIL",
        "files": len(files),
        "bytes_on_disk": total_bytes,
        "records": len(records),
        "unique_records": len(dup_counter),
        "rejected": len(rejected),
        "runs": len(runs),
        "missing_files": missing,
        "checksum_mismatch": mismatch,
        "duplicate_records": duplicates,
        "records_without_file": orphan,
        "record_licenses": dict(licenses),
    }


def verify_all(data_dir: Path, source_ids: list[str]) -> dict[str, Any]:
    results = [verify_source(SourceStore(data_dir, s)) for s in source_ids
               if (Path(data_dir) / "bronze" / s / "manifest.jsonl").exists()]
    return {
        "schema": "ezaria.bronze-verify/v1",
        "generated_at": utcnow(),
        "status": "PASS" if all(r["status"] == "PASS" for r in results) else "FAIL",
        "sources": results,
    }
