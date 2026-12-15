"""CLI ezaria-acq : catalog, plan, fetch, verify, import-manual, synth-dicom."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path
from typing import Any

from .config import DEFAULT_MAX_BYTES, DEFAULT_QUERIES, EST_BYTES_PER_RECORD, QUOTAS, data_dir
from .connectors import CONNECTORS, FetchContext
from .http import FetchError, PoliteClient
from .registry import AccessDenied, Registry, RegistryError
from .storage import Budget, RunStats, SourceStore, new_run_id, sha256_file
from .verify import verify_all

DISCLAIMER = ("EZARIA - pilote de recherche, pas un dispositif medical. "
              "Donnees publiques autorisees et synthetiques uniquement.")


def _print(obj: Any, as_json: bool) -> None:
    if as_json or not isinstance(obj, str):
        print(json.dumps(obj, ensure_ascii=False, indent=2))
    else:
        print(obj)


def cmd_catalog(args: argparse.Namespace, reg: Registry) -> int:
    rows = [{"source_id": s.id, "status": s.status, "category": s.get("category"),
             "connector": s.connector, "purposes": [k for k, v in s.get("purposes").items() if v],
             "license_checked": s.get("license_checked")}
            for s in reg.sources.values()]
    if args.status:
        rows = [r for r in rows if r["status"] == args.status]
    if args.json:
        _print(rows, True)
        return 0
    print(DISCLAIMER)
    print(f"{'source':<12} {'statut':<9} {'categorie':<11} {'connecteur':<11} finalites")
    for r in rows:
        print(f"{r['source_id']:<12} {r['status']:<9} {r['category']:<11} "
              f"{str(r['connector']):<11} {','.join(r['purposes']) or '-'}")
    return 0


def cmd_plan(args: argparse.Namespace, reg: Registry) -> int:
    ddir = data_dir()
    ids = args.source or [s.id for s in reg.sources.values()
                          if s.status == "APPROVED" and s.connector in CONNECTORS]
    plan = []
    with PoliteClient(rate_per_s=2) as client:
        for sid in ids:
            src = reg.get(sid)
            item: dict[str, Any] = {"source_id": sid, "status": src.status,
                                    "quota": QUOTAS[args.quota].get(sid)}
            if src.status != "APPROVED" or src.connector not in CONNECTORS:
                item["action"] = f"aucune ({src.status}, connecteur {src.connector})"
                plan.append(item)
                continue
            query = DEFAULT_QUERIES[sid]
            existing = len(SourceStore(ddir, sid).known_ids())
            todo = max((item["quota"] or 0) - existing, 0)
            item.update({"query": query, "already_acquired": existing, "to_fetch": todo,
                         "est_bytes": todo * EST_BYTES_PER_RECORD[sid],
                         "est_bytes_note": "estimation, non mesuree"})
            if not args.offline:
                try:
                    item["available"] = CONNECTORS[sid]().count(client, query)
                except FetchError as exc:
                    item["available"] = f"erreur: {exc}"
            plan.append(item)
    free = shutil.disk_usage(ddir if ddir.exists() else ddir.parent).free
    out = {"quota": args.quota, "data_dir": str(ddir), "disk_free_bytes": free,
           "est_total_bytes": sum(i.get("est_bytes", 0) for i in plan), "sources": plan}
    _print(out, True)
    return 0


def run_fetch(reg: Registry, source_id: str, *, quota: str = "smoke", limit: int | None = None,
              max_bytes: int = DEFAULT_MAX_BYTES, dry_run: bool = False, query: str | None = None,
              options: dict[str, Any] | None = None, client: PoliteClient | None = None,
              ddir: Path | None = None) -> RunStats:
    src = reg.require_fetchable(source_id)
    ddir = ddir or data_dir()
    q = query or DEFAULT_QUERIES[source_id]
    n = limit if limit is not None else QUOTAS[quota][source_id]
    if n <= 0:
        raise ValueError("--limit doit etre > 0")
    store = SourceStore(ddir, source_id)
    stats = RunStats(source_id=source_id, run_id=new_run_id(), query=q, dry_run=dry_run)
    budget = Budget(max_records=n, max_bytes=max_bytes)
    own_client = client is None
    client = client or PoliteClient(rate_per_s=src.get("rate_per_s") or src.get("rate_limit_per_s"))
    try:
        ctx = FetchContext(source=src, store=store, client=client, query=q, budget=budget,
                           stats=stats, dry_run=dry_run, options=options or {})
        CONNECTORS[source_id]().fetch(ctx)
    finally:
        stats.requests = client.requests_made
        if own_client:
            client.close()
    stats.stopped_reason = stats.stopped_reason or budget.stopped_reason
    if not dry_run:
        store.log_run(stats)
        reports = ddir / "bronze" / "_reports"
        reports.mkdir(parents=True, exist_ok=True)
        (reports / f"fetch-{source_id}-{stats.run_id}.json").write_text(
            json.dumps(stats.as_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    return stats


def cmd_fetch(args: argparse.Namespace, reg: Registry) -> int:
    opts = {"install_tool": args.install_tool, "ids": args.ids}
    stats = run_fetch(reg, args.source, quota=args.quota, limit=args.limit,
                      max_bytes=args.max_bytes, dry_run=args.dry_run, query=args.query,
                      options=opts)
    _print(stats.as_dict(), True)
    return 0


def cmd_verify(args: argparse.Namespace, reg: Registry) -> int:
    ddir = data_dir()
    ids = args.source or list(reg.sources)
    report = verify_all(ddir, ids)
    reports = ddir / "bronze" / "_reports"
    reports.mkdir(parents=True, exist_ok=True)
    (reports / "verify-latest.json").write_text(json.dumps(report, ensure_ascii=False, indent=2),
                                                encoding="utf-8")
    _print(report, True)
    return 0 if report["status"] == "PASS" else 1


def cmd_import_manual(args: argparse.Namespace, reg: Registry) -> int:
    src = reg.require_importable(args.source)
    path = Path(args.file)
    if not path.is_file():
        raise FetchError(f"fichier introuvable : {path}")
    store = SourceStore(data_dir(), src.id)
    digest = sha256_file(path)
    if digest in store.known_ids():
        _print({"status": "deja importe", "sha256": digest}, True)
        return 0
    run_id = new_run_id()
    rel = f"manual/{digest[:16]}{path.suffix.lower()}"
    store.import_file(path, rel, {"run_id": run_id, "url": args.url, "title": args.title,
                                  "license": args.license_note, "license_review": "pending",
                                  "imported_from": path.name})
    store.record(digest, rel, run_id, title=args.title, url=args.url,
                 license_review="pending", source_status=src.status)
    _print({"status": "importe", "sha256": digest, "path": rel,
            "note": "statut de revue des droits : pending ; non ingerable tant que la source "
                    "n'est pas APPROVED"}, True)
    return 0


def cmd_synth_dicom(args: argparse.Namespace, reg: Registry) -> int:
    from .dicom_fixture import build_phantom

    out = build_phantom(Path(args.out))
    _print({"written": str(out), "sha256": sha256_file(out), "synthetic": True}, True)
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="ezaria-acq", description=DISCLAIMER)
    p.add_argument("--registry", type=Path, default=None, help="chemin du registre des sources")
    sub = p.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("catalog", help="lister les sources et leur statut")
    c.add_argument("--status", choices=["APPROVED", "REVIEW", "BLOCKED"])
    c.add_argument("--json", action="store_true")

    pl = sub.add_parser("plan", help="estimer ce qu'un quota impliquerait")
    pl.add_argument("--source", action="append")
    pl.add_argument("--quota", choices=sorted(QUOTAS), default="smoke")
    pl.add_argument("--offline", action="store_true", help="sans requete de comptage")

    f = sub.add_parser("fetch", help="acquerir une source APPROVED vers bronze")
    f.add_argument("--source", required=True, choices=sorted(CONNECTORS))
    f.add_argument("--quota", choices=sorted(QUOTAS), default="smoke")
    f.add_argument("--limit", type=int, help="nombre max de nouveaux enregistrements")
    f.add_argument("--max-bytes", type=int, default=DEFAULT_MAX_BYTES)
    f.add_argument("--dry-run", action="store_true", help="aucune ecriture ni telechargement")
    f.add_argument("--query", help="remplace la requete par defaut (versionnee dans config.py)")
    f.add_argument("--ids", nargs="*", help="pmc_oa : PMCID explicites")
    f.add_argument("--install-tool", action="store_true",
                   help="synthea : autoriser le telechargement du jar (checksum verifie)")

    v = sub.add_parser("verify", help="verifier manifestes et checksums")
    v.add_argument("--source", action="append")

    m = sub.add_parser("import-manual", help="importer un document HAS/INCa telecharge a la main")
    m.add_argument("--source", required=True)
    m.add_argument("--file", required=True)
    m.add_argument("--title", required=True)
    m.add_argument("--url", required=True)
    m.add_argument("--license-note", required=True)

    d = sub.add_parser("synth-dicom", help="generer la fixture DICOM synthetique")
    d.add_argument("--out", required=True)
    return p


HANDLERS = {"catalog": cmd_catalog, "plan": cmd_plan, "fetch": cmd_fetch, "verify": cmd_verify,
            "import-manual": cmd_import_manual, "synth-dicom": cmd_synth_dicom}


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        reg = Registry(args.registry)
        return HANDLERS[args.cmd](args, reg)
    except (AccessDenied, RegistryError) as exc:
        print(f"REFUSE : {exc}", file=sys.stderr)
        return 3
    except (FetchError, ValueError) as exc:
        print(f"ERREUR : {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
