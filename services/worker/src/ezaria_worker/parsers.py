"""Parseurs bronze -> enregistrements normalises (fonctions pures, sans I/O reseau).

Le contenu des documents est une DONNEE non fiable : il est stocke tel quel, jamais interprete.
"""

from __future__ import annotations

import html
import json
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Any

_TAG = re.compile(r"<[^>]+>")
_WS = re.compile(r"[ \t\r\f\v]+")


class ParseError(ValueError):
    pass


def clean(text: str | None) -> str | None:
    """Retire les balises HTML/XML residuelles, decode les entites, normalise les espaces."""
    if text is None:
        return None
    t = html.unescape(_TAG.sub(" ", text))
    t = "\n".join(_WS.sub(" ", line).strip() for line in t.splitlines())
    t = re.sub(r"\n{3,}", "\n\n", t).strip()
    return t or None


def itertext(el: ET.Element | None) -> str | None:
    if el is None:
        return None
    return clean("".join(el.itertext()))


def norm_doi(doi: str | None) -> str | None:
    if not doi:
        return None
    d = doi.strip().lower()
    d = re.sub(r"^(https?://(dx\.)?doi\.org/|doi:)", "", d)
    return d or None


def norm_pmcid(pmcid: str | None) -> str | None:
    if not pmcid:
        return None
    p = pmcid.strip().upper()
    if p.isdigit():
        p = "PMC" + p
    return p if re.fullmatch(r"PMC\d+", p) else None


def norm_pmid(pmid: str | int | None) -> str | None:
    if pmid is None:
        return None
    p = str(pmid).strip()
    return p if p.isdigit() else None


def year_of(value: str | None) -> int | None:
    if not value:
        return None
    m = re.search(r"(18|19|20|21)\d{2}", value)
    return int(m.group(0)) if m else None


@dataclass
class LitRecord:
    source_id: str
    record_id: str
    title: str | None
    abstract: str | None = None
    body_sections: list[dict[str, str]] | None = None
    journal: str | None = None
    pub_year: int | None = None
    pub_date: str | None = None
    language: str | None = None
    pub_types: list[str] = field(default_factory=list)
    license: str | None = None
    doi: str | None = None
    pmid: str | None = None
    pmcid: str | None = None

    def identifiers(self) -> list[tuple[str, str]]:
        out = []
        for t in ("pmid", "pmcid", "doi"):
            v = getattr(self, t)
            if v:
                out.append((t, v))
        return out

    def validate(self) -> str | None:
        if not self.title:
            return "titre manquant"
        if not self.identifiers():
            return "aucun identifiant (PMID/PMCID/DOI)"
        if self.pub_year is not None and not 1800 <= self.pub_year <= 2100:
            return f"annee hors bornes : {self.pub_year}"
        return None


# --- PubMed -----------------------------------------------------------------------------
def parse_pubmed(xml_bytes: bytes) -> list[LitRecord]:
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError as exc:
        raise ParseError(f"XML PubMed invalide : {exc}") from exc
    out = []
    for art in root.iter("PubmedArticle"):
        mc = art.find("MedlineCitation")
        a = mc.find("Article") if mc is not None else None
        pmid = norm_pmid(mc.findtext("PMID") if mc is not None else None)
        ids = {i.get("IdType"): (i.text or "").strip() for i in art.iter("ArticleId")}
        parts = []
        if a is not None:
            for ab in a.findall("Abstract/AbstractText"):
                txt = itertext(ab)
                if txt:
                    label = ab.get("Label")
                    parts.append(f"{label}: {txt}" if label else txt)
        year = None
        pub_date = None
        if a is not None:
            pd = a.find("Journal/JournalIssue/PubDate")
            if pd is not None:
                pub_date = " ".join(x for x in (pd.findtext("Year"), pd.findtext("Month"),
                                                pd.findtext("Day"), pd.findtext("MedlineDate")) if x)
                year = year_of(pub_date)
        out.append(LitRecord(
            source_id="pubmed",
            record_id=pmid or "",
            title=itertext(a.find("ArticleTitle")) if a is not None else None,
            abstract="\n\n".join(parts) or None,
            journal=a.findtext("Journal/Title") if a is not None else None,
            pub_year=year,
            pub_date=pub_date,
            language=a.findtext("Language") if a is not None else None,
            pub_types=[p.text for p in a.findall("PublicationTypeList/PublicationType") if p.text]
            if a is not None else [],
            doi=norm_doi(ids.get("doi")),
            pmid=pmid,
            pmcid=norm_pmcid(ids.get("pmc")),
        ))
    return out


# --- Europe PMC -------------------------------------------------------------------------
def parse_europepmc(json_bytes: bytes) -> list[LitRecord]:
    try:
        data = json.loads(json_bytes)
    except json.JSONDecodeError as exc:
        raise ParseError(f"JSON Europe PMC invalide : {exc}") from exc
    out = []
    for r in data.get("resultList", {}).get("result", []):
        journal = ((r.get("journalInfo") or {}).get("journal") or {}).get("title")
        lic = r.get("license")
        out.append(LitRecord(
            source_id="europepmc",
            record_id=f"{r.get('source')}:{r.get('id')}",
            title=clean(r.get("title")),
            abstract=clean(r.get("abstractText")),
            journal=journal,
            pub_year=year_of(str(r.get("pubYear") or "")),
            pub_date=r.get("firstPublicationDate"),
            language=r.get("language"),
            pub_types=list((r.get("pubTypeList") or {}).get("pubType") or []),
            license=lic.strip().upper() if lic else None,
            doi=norm_doi(r.get("doi")),
            pmid=norm_pmid(r.get("pmid")),
            pmcid=norm_pmcid(r.get("pmcid")),
        ))
    return out


# --- PMC OA (JATS) ----------------------------------------------------------------------
def _jats_sections(body: ET.Element | None) -> list[dict[str, str]]:
    if body is None:
        return []
    sections = []

    def walk(el: ET.Element, prefix: str) -> None:
        paras = [itertext(p) for p in el.findall("p")]
        paras = [p for p in paras if p]
        title = itertext(el.find("title")) or prefix or "Body"
        if paras:
            sections.append({"title": title, "text": "\n\n".join(paras)})
        for sub in el.findall("sec"):
            walk(sub, title)

    walk(body, "")
    return sections


def parse_jats(xml_bytes: bytes, license_code: str | None) -> LitRecord:
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError as exc:
        raise ParseError(f"JATS invalide : {exc}") from exc
    meta = root.find("front/article-meta")
    if meta is None:
        raise ParseError("JATS sans article-meta")
    ids = {i.get("pub-id-type"): (i.text or "").strip() for i in meta.findall("article-id")}
    pmcid = norm_pmcid(ids.get("pmcid") or ids.get("pmc") or ids.get("pmcaid"))
    abstract = None
    ab = meta.find("abstract")
    if ab is not None:
        secs = ab.findall("sec")
        if secs:
            parts = []
            for s in secs:
                body = " ".join(t for t in (itertext(p) for p in s.findall("p")) if t)
                label = itertext(s.find("title"))
                parts.append(f"{label}: {body}" if label else body)
            abstract = "\n\n".join(p for p in parts if p.strip())
        else:
            abstract = itertext(ab)
    date = meta.find("pub-date[@pub-type='epub']")
    if date is None:
        date = meta.find("pub-date")
    pub_date = None
    if date is not None:
        pub_date = "-".join(x for x in (date.findtext("year"), date.findtext("month"),
                                        date.findtext("day")) if x)
    return LitRecord(
        source_id="pmc_oa",
        record_id=pmcid or "",
        title=itertext(meta.find("title-group/article-title")),
        abstract=clean(abstract),
        body_sections=_jats_sections(root.find("body")),
        journal=itertext(root.find("front/journal-meta/journal-title-group/journal-title")),
        pub_year=year_of(pub_date),
        pub_date=pub_date,
        language=root.get("{http://www.w3.org/XML/1998/namespace}lang"),
        pub_types=[root.get("article-type")] if root.get("article-type") else [],
        license=license_code,
        doi=norm_doi(ids.get("doi")),
        pmid=norm_pmid(ids.get("pmid")),
        pmcid=pmcid,
    )


# --- ClinicalTrials.gov -----------------------------------------------------------------
def parse_ctgov(json_bytes: bytes) -> list[dict[str, Any]]:
    try:
        data = json.loads(json_bytes)
    except json.JSONDecodeError as exc:
        raise ParseError(f"JSON ClinicalTrials.gov invalide : {exc}") from exc
    out = []
    for s in data.get("studies", []):
        p = s.get("protocolSection", {})
        ident = p.get("identificationModule", {})
        status = p.get("statusModule", {})
        design = p.get("designModule", {})
        elig = p.get("eligibilityModule", {})
        locs = (p.get("contactsLocationsModule") or {}).get("locations") or []
        out.append({
            "nct_id": ident.get("nctId"),
            "title": clean(ident.get("briefTitle")),
            "official_title": clean(ident.get("officialTitle")),
            "overall_status": status.get("overallStatus"),
            "phases": design.get("phases") or [],
            "conditions": (p.get("conditionsModule") or {}).get("conditions") or [],
            "interventions": [i.get("name") for i in
                              (p.get("armsInterventionsModule") or {}).get("interventions") or []
                              if i.get("name")],
            "brief_summary": clean((p.get("descriptionModule") or {}).get("briefSummary")),
            "eligibility_text": clean(elig.get("eligibilityCriteria")),
            "min_age": elig.get("minimumAge"),
            "max_age": elig.get("maximumAge"),
            "sex": elig.get("sex"),
            "locations_count": len(locs),
            "countries": sorted({loc.get("country") for loc in locs if loc.get("country")}),
            "last_update": (status.get("lastUpdatePostDateStruct") or {}).get("date"),
        })
    return out


def validate_trial(t: dict[str, Any]) -> str | None:
    if not t.get("nct_id") or not re.fullmatch(r"NCT\d{8}", t["nct_id"]):
        return f"identifiant NCT invalide : {t.get('nct_id')}"
    if not t.get("title"):
        return "titre manquant"
    return None


# --- Synthea (FHIR R4 bundle) -----------------------------------------------------------
UCUM = "http://unitsofmeasure.org"


def summarize_bundle(json_bytes: bytes) -> dict[str, Any]:
    try:
        bundle = json.loads(json_bytes)
    except json.JSONDecodeError as exc:
        raise ParseError(f"bundle FHIR invalide : {exc}") from exc
    if bundle.get("resourceType") != "Bundle":
        raise ParseError("ressource racine differente de Bundle")
    counts: dict[str, int] = {}
    patient = None
    q_total = q_non_ucum = 0
    for e in bundle.get("entry", []):
        res = e.get("resource", {})
        rt = res.get("resourceType", "?")
        counts[rt] = counts.get(rt, 0) + 1
        if rt == "Patient":
            patient = res
        if rt == "Observation":
            vq = res.get("valueQuantity")
            comps = [c.get("valueQuantity") for c in res.get("component", []) if c.get("valueQuantity")]
            for q in ([vq] if vq else []) + comps:
                q_total += 1
                if q.get("system") != UCUM or not q.get("code"):
                    q_non_ucum += 1
    if patient is None:
        raise ParseError("aucune ressource Patient")
    return {
        "patient_id": patient.get("id"),
        "gender": patient.get("gender"),
        "birth_date": patient.get("birthDate"),
        "deceased": bool(patient.get("deceasedDateTime") or patient.get("deceasedBoolean")),
        "resource_counts": dict(sorted(counts.items())),
        "observations_quantity": q_total,
        "observations_non_ucum": q_non_ucum,
    }
