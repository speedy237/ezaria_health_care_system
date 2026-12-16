"""Fusion structuree par patient et par date.

Regles (MULTIMODAL_SPEC) : jointure uniquement par identifiant autorise du meme espace
(issuer) et par date ; preuves explicites ; modalites manquantes signalees ; discordances
listees sans etre resolues ; abstention si rien d'exploitable. Aucune conclusion clinique.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

EXPECTED = ("imagerie", "lecture_clinique", "biologie")


@dataclass(frozen=True)
class Evidence:
    patient_id: str
    issuer: str                # espace d'identifiants (ex. NLM-MONTGOMERY-CXR, synthea)
    modality: str              # imagerie | lecture_clinique | biologie | ...
    date: str | None           # AAAA-MM-JJ ou None si absente de la source
    source: str                # provenance lisible (fichier, ressource FHIR, modele)
    status: str                # disponible | indisponible | abstention
    summary: str
    data: dict = field(default_factory=dict)


@dataclass
class FusionReport:
    patient_id: str
    issuer: str
    by_date: dict[str, list[dict]]
    missing_modalities: list[str]
    discordances: list[str]
    rejected: list[str]
    abstain: bool
    notice: str = ("Synthese de recherche, non validee cliniquement. Elle juxtapose des preuves "
                   "sourcees et ne formule aucun diagnostic ni recommandation.")

    def to_dict(self) -> dict:
        return asdict(self)


def fuse(patient_id: str, issuer: str, evidence: list[Evidence],
         expected: tuple[str, ...] = EXPECTED) -> FusionReport:
    kept, rejected = [], []
    for ev in evidence:
        if ev.patient_id != patient_id or ev.issuer != issuer:
            rejected.append(f"{ev.modality} de {ev.issuer}/{ev.patient_id} : identifiant ou "
                            f"espace different, jointure refusee")
            continue
        kept.append(ev)
    by_date: dict[str, list[dict]] = {}
    for ev in sorted(kept, key=lambda e: (e.date or "9999", e.modality)):
        by_date.setdefault(ev.date or "date absente de la source", []).append(
            {"modality": ev.modality, "status": ev.status, "source": ev.source,
             "summary": ev.summary, "data": ev.data})
    present = {ev.modality for ev in kept if ev.status == "disponible"}
    missing = [m for m in expected if m not in present]
    discord = discordances(kept)
    usable = [ev for ev in kept if ev.status == "disponible"]
    return FusionReport(patient_id=patient_id, issuer=issuer, by_date=by_date,
                        missing_modalities=missing, discordances=discord,
                        rejected=rejected, abstain=not usable)


def discordances(ev: list[Evidence]) -> list[str]:
    """Controles explicites uniquement ; aucun raisonnement clinique."""
    out = []
    sexes = {e.data.get("sex") for e in ev if e.data.get("sex")}
    if len(sexes) > 1:
        out.append(f"sexe different selon les sources : {sorted(sexes)}")
    labels = {e.data["label_abnormal"] for e in ev if "label_abnormal" in e.data}
    reading = " ".join(e.summary.lower() for e in ev if e.modality == "lecture_clinique")
    if True in labels and reading and "normal" in reading.split() and "abnormal" not in reading:
        out.append("etiquette du jeu 'anormal' mais lecture clinique 'normal'")
    if False in labels and any(k in reading for k in ("tb", "tuberculosis", "cavit", "infiltrat")):
        out.append("etiquette du jeu 'normal' mais lecture clinique evoquant une anomalie")
    for e in ev:
        if e.status == "abstention":
            out.append(f"{e.modality} : resultat retenu en abstention ({e.summary})")
    return out
