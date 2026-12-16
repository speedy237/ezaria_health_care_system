"""Synthea : generation locale de patients synthetiques FHIR R4, seed et date de reference fixes."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from ..config import EST_BYTES_PER_RECORD, tools_dir
from ..http import FetchError, PoliteClient
from ..storage import sha256_file
from .base import Connector, FetchContext

INFO_PREFIXES = ("hospitalInformation", "practitionerInformation")


def parse_query(query: str) -> dict[str, str]:
    """'seed=1;reference_date=20261201;state=Massachusetts' -> dict."""
    out = {}
    for part in query.split(";"):
        if "=" in part:
            k, v = part.split("=", 1)
            out[k.strip()] = v.strip()
    for key in ("seed", "reference_date", "state"):
        if key not in out:
            raise FetchError(f"synthea : parametre {key} manquant dans {query!r}")
    if not (out["seed"].isdigit() and out["reference_date"].isdigit()
            and len(out["reference_date"]) == 8):
        raise FetchError("synthea : seed numerique et reference_date AAAAMMJJ requis")
    return out


def jar_path(version: str) -> Path:
    return tools_dir() / "synthea" / version / "synthea-with-dependencies.jar"


def ensure_jar(artifact: dict[str, Any], version: str, client: PoliteClient | None,
               install: bool) -> Path:
    """Verifie (et, si --install-tool, telecharge avec reprise) le jar ; sha256 obligatoire."""
    path = jar_path(version)
    if path.exists():
        if sha256_file(path) != artifact["sha256"]:
            raise FetchError(f"{path}: sha256 inattendu, fichier refuse")
        return path
    if not install:
        raise FetchError(f"jar Synthea absent ({path}). Relancer avec --install-tool "
                         f"(telechargement de {artifact['bytes']} octets depuis {artifact['url']}).")
    if client is None:
        raise FetchError("client HTTP requis pour telecharger le jar")
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".jar.part")
    offset = part.stat().st_size if part.exists() else 0
    headers = {"Range": f"bytes={offset}-"} if offset else {}
    with client.client.stream("GET", artifact["url"], headers=headers, timeout=None) as resp:
        if resp.status_code not in (200, 206):
            raise FetchError(f"telechargement jar : HTTP {resp.status_code}")
        mode = "ab" if resp.status_code == 206 else "wb"
        with part.open(mode) as fh:
            for chunk in resp.iter_bytes():
                fh.write(chunk)
    if sha256_file(part) != artifact["sha256"]:
        raise FetchError("sha256 du jar telecharge different de la valeur du registre ; conserve en .part")
    part.replace(path)
    return path


def bundle_patient_id(bundle: dict[str, Any]) -> str | None:
    for entry in bundle.get("entry", []):
        res = entry.get("resource", {})
        if res.get("resourceType") == "Patient":
            return res.get("id")
    return None


def keep_module(snomed_code: str) -> dict[str, Any]:
    """Module Synthea "keep" : ne conserve que les patients ayant cette condition active
    (historique complet genere normalement, filtre a la fin)."""
    if not snomed_code.isdigit():
        raise FetchError("synthea : keep_condition doit etre un code SNOMED CT numerique")
    return {"name": f"EZARIA keep {snomed_code}", "gmf_version": 2, "states": {
        "Initial": {"type": "Initial", "conditional_transition": [
            {"transition": "Keep", "condition": {
                "condition_type": "Active Condition",
                "codes": [{"system": "SNOMED-CT", "code": snomed_code, "display": snomed_code}]}},
            {"transition": "Terminal"}]},
        "Terminal": {"type": "Terminal"},
        "Keep": {"type": "Terminal"}}}


def build_command(jar: Path, params: dict[str, str], population: int, out_dir: Path) -> list[str]:
    """Options facultatives de la requete : gender=F|M, age=50-80, keep_condition=<SNOMED>."""
    java = shutil.which("java") or "java"
    extra: list[str] = []
    if params.get("gender"):
        if params["gender"] not in ("F", "M"):
            raise FetchError("synthea : gender doit valoir F ou M")
        extra += ["-g", params["gender"]]
    if params.get("age"):
        if not re.fullmatch(r"\d{1,3}-\d{1,3}", params["age"]):
            raise FetchError("synthea : age au format MIN-MAX")
        extra += ["-a", params["age"]]
    if params.get("keep_condition"):
        extra += ["-k", (out_dir.parent / f"keep_{params['keep_condition']}.json").as_posix()]
    return [
        java, "-jar", str(jar),
        "-s", params["seed"], "-cs", params["seed"], "-r", params["reference_date"],
        "-p", str(population), *extra,
        f"--exporter.baseDirectory={out_dir.as_posix()}",
        "--exporter.fhir.export=true",
        "--exporter.csv.export=false",
        "--exporter.ccda.export=false",
        "--exporter.hospital.fhir.export=true",
        "--exporter.practitioner.fhir.export=true",
        params["state"],
    ]


class SyntheaConnector(Connector):
    source_id = "synthea"

    def count(self, client: PoliteClient, query: str) -> int | None:
        return None

    def fetch(self, ctx: FetchContext) -> None:
        params = parse_query(ctx.query)
        population = ctx.budget.max_records
        run_key = hashlib.sha1(f"{ctx.query};p={population}".encode()).hexdigest()[:12]
        state = ctx.store.load_state(ctx.query)
        if run_key in state.get("completed", {}):
            ctx.stats.stopped_reason = (f"deja genere (run {state['completed'][run_key]}) : "
                                        "execution idempotente, rien a faire")
            return
        est = population * EST_BYTES_PER_RECORD["synthea"]
        if est > ctx.budget.max_bytes:
            ctx.stats.stopped_reason = f"estimation {est} octets > max-bytes {ctx.budget.max_bytes}"
            return

        version = ctx.source.get("version", "").split()[0]
        artifact = ctx.source.get("tool_artifact")
        out_dir = ctx.store.root / ctx.run_id
        if ctx.dry_run:
            ctx.stats.notes.append("commande prevue : " + " ".join(
                build_command(jar_path(version), params, population, out_dir)))
            return
        jar = ensure_jar(artifact, version, ctx.client, ctx.options.get("install_tool", False))
        if params.get("keep_condition"):
            ctx.store.root.mkdir(parents=True, exist_ok=True)
            (ctx.store.root / f"keep_{params['keep_condition']}.json").write_text(
                json.dumps(keep_module(params["keep_condition"]), indent=1), encoding="utf-8")
        cmd = build_command(jar, params, population, out_dir)
        log = subprocess.run(cmd, capture_output=True, text=True, timeout=3600, check=False)
        ctx.store.root.mkdir(parents=True, exist_ok=True)
        (ctx.store.root / f"{ctx.run_id}.log").write_text(log.stdout[-20000:] + log.stderr[-20000:],
                                                          encoding="utf-8")
        if log.returncode != 0:
            raise FetchError(f"Synthea a echoue (code {log.returncode}), voir {ctx.run_id}.log")

        fhir_dir = out_dir / "fhir"
        files = sorted(fhir_dir.glob("*.json")) if fhir_dir.exists() else []
        if not files:
            raise FetchError("Synthea n'a produit aucun bundle FHIR")
        known = ctx.store.known_ids()
        meta = {"run_id": ctx.run_id, "query": ctx.query, "generator": f"synthea {version}",
                "synthetic": True, "license": ctx.source.get("license")}
        for f in files:
            entry = ctx.store.register_file(f, meta)
            ctx.budget.bytes += entry["bytes"]
            ctx.stats.files_written += 1
            ctx.stats.bytes_written += entry["bytes"]
            if f.name.startswith(INFO_PREFIXES):
                continue
            pid = bundle_patient_id(json.loads(f.read_text(encoding="utf-8")))
            if not pid:
                ctx.stats.notes.append(f"{f.name}: aucune ressource Patient")
                continue
            if pid in known:
                ctx.stats.skipped_duplicates += 1
                continue
            ctx.add_record(pid, entry["path"], synthetic=True)
            known.add(pid)
        state.setdefault("completed", {})[run_key] = ctx.run_id
        ctx.store.save_state(ctx.query, state)
        ctx.stats.stopped_reason = "generation terminee"
        ctx.stats.notes.append(f"{ctx.stats.new_records} patients (Synthea exporte aussi les "
                               "patients decedes : le total peut depasser -p)")
