"""Lot 06 : extensions sur la pile reelle (Keycloak -> API -> HAPI / service vocal / PostgreSQL).

Evenements (gateway -> evenement patient, surveillance -> evenements simules), controle d'acces
(roles, etablissements, compte de service du laboratoire) et latence. Lancer avec
EZARIA_API_URL=http://127.0.0.1:8000 apres `ezaria-worker seed-establishments` et `graph-build`.
"""

from __future__ import annotations

import copy
import json
import os
import time
from pathlib import Path

import httpx
import pytest
from live_auth import headers, lab_token

from ezaria_api.ext.monitoring import replay_events

URL = os.environ.get("EZARIA_API_URL")
pytestmark = [pytest.mark.live, pytest.mark.skipif(not URL, reason="EZARIA_API_URL absent")]

NORD_EPISODE = "885c5de4-0b53-ffb7-cec5-a613e5021027"     # dr.martin, Hopital fictif Nord
NORD_CALM = "49ea0c44-4dca-ee1b-92e7-69eda4ff44da"
SUD = "96026874-5d40-9ddc-35cb-531a3f2ba91e"              # dr.nguyen, Clinique fictive Sud
LAB = "Organization/ezaria-org-biosim-lab"
TAG = {"system": "urn:ezaria:tags", "code": "synthetic"}
FIXTURES = Path(__file__).resolve().parents[3] / "artifacts" / "voice-fixtures"


def api(method: str, path: str, hdrs: dict | None = None, **kw) -> httpx.Response:
    return httpx.request(method, f"{URL}{path}", headers=hdrs or {}, timeout=120, **kw)


def lab() -> dict[str, str]:
    return {"Authorization": f"Bearer {lab_token()}", "Content-Type": "application/fhir+json"}


def lab_bundle(patient: str, ident: str, performer: str = LAB) -> dict:
    obs = {"resourceType": "Observation", "status": "final", "meta": {"tag": [TAG]},
           "identifier": [{"system": "urn:ezaria:test", "value": f"{ident}-k"}],
           "code": {"coding": [{"system": "http://loinc.org", "code": "2823-3"}]},
           "subject": {"reference": f"Patient/{patient}"}, "performer": [{"reference": performer}],
           "valueQuantity": {"value": 5.6, "unit": "mmol/L", "code": "mmol/L",
                             "system": "http://unitsofmeasure.org"},
           "interpretation": [{"coding": [{"code": "H"}]}]}
    return {"resourceType": "Bundle", "type": "transaction",
            "identifier": {"system": "urn:ezaria:test", "value": ident},
            "entry": [{"fullUrl": "urn:uuid:5e1f0c2a-0000-4000-8000-000000000001", "resource": obs,
                       "request": {"method": "POST", "url": "Observation",
                                   "ifNoneExist": f"identifier=urn:ezaria:test|{ident}-k"}}]}


# --- Gateway laboratoire --------------------------------------------------------------------

def test_gateway_accepts_once_then_deduplicates_and_creates_event() -> None:
    b = json.dumps(lab_bundle(NORD_CALM, "TEST-LIVE-0001"))
    first = api("POST", "/api/v1/gateway/lab-results", lab(), content=b)
    assert first.status_code == 200 and first.json()["status"] in ("accepted", "duplicate")
    again = api("POST", "/api/v1/gateway/lab-results", lab(), content=b)
    assert again.json() == {"message_id": "biosim-lab:TEST-LIVE-0001", "status": "duplicate",
                            "forwarded": False}
    ev = api("GET", f"/api/v1/patients/{NORD_CALM}/events", headers("dr.martin")).json()
    hits = [e for e in ev["events"] if e["ref"] == "TEST-LIVE-0001"]
    assert len(hits) == 1 and hits[0]["kind"] == "lab_result_received"
    assert hits[0]["summary"]["outside_reference_range"] == 1


def test_gateway_latency_new_message() -> None:
    ident = f"TEST-LAT-{int(time.time())}"
    t0 = time.perf_counter()
    r = api("POST", "/api/v1/gateway/lab-results", lab(),
            content=json.dumps(lab_bundle(NORD_CALM, ident)))
    wall_ms = (time.perf_counter() - t0) * 1000
    assert r.status_code == 200 and r.json()["status"] == "accepted"
    print(f"\n[latence gateway] aller-retour {wall_ms:.0f} ms, versement FHIR "
          f"{r.json()['forwarded_ms']} ms")
    assert wall_ms < 5000


@pytest.mark.parametrize("bundle,reason", [
    (lab_bundle(NORD_CALM, "TEST-BAD-1", performer="Organization/ezaria-org-nord"), "emetteur"),
    (lab_bundle("patient-inconnu", "TEST-BAD-2"), "patient inconnu"),
    ({"resourceType": "Patient"}, "transaction"),
])
def test_gateway_rejects_and_journals(bundle, reason) -> None:
    r = api("POST", "/api/v1/gateway/lab-results", lab(), content=json.dumps(bundle))
    assert r.status_code == 422 and reason in r.json()["detail"]["reason"]


def test_gateway_input_limits() -> None:
    assert api("POST", "/api/v1/gateway/lab-results", lab(), content="{not json").status_code == 422
    big = {"resourceType": "Bundle", "pad": "x" * 300_000}
    assert api("POST", "/api/v1/gateway/lab-results", lab(),
               content=json.dumps(big)).status_code == 413
    h = {**lab(), "Content-Type": "text/plain"}
    assert api("POST", "/api/v1/gateway/lab-results", h, content="x").status_code == 415


@pytest.mark.parametrize("user,code", [("dr.martin", 403), ("chercheur.demo", 403),
                                       ("admin.demo", 403), (None, 401)])
def test_gateway_only_for_lab_service_account(user, code) -> None:
    h = {**(headers(user) if user else {}), "Content-Type": "application/fhir+json"}
    r = api("POST", "/api/v1/gateway/lab-results", h,
            content=json.dumps(lab_bundle(NORD_CALM, "TEST-ROLE")))
    assert r.status_code == code


def test_lab_service_account_reads_nothing_else() -> None:
    h = {"Authorization": f"Bearer {lab_token()}"}
    for path in ("/api/v1/patients", f"/api/v1/patients/{NORD_CALM}", "/api/v1/inventory",
                 "/api/v1/graph/concepts?q=breast", f"/api/v1/patients/{NORD_CALM}/events"):
        assert api("GET", path, h).status_code == 403, path


# --- Etablissements -------------------------------------------------------------------------

def test_me_lists_establishment() -> None:
    assert api("GET", "/api/v1/me", headers("dr.martin")).json()["establishments"] == [
        {"org_id": "ezaria-nord", "name": "Hopital fictif Ezaria Nord", "kind": "hospital"}]
    assert api("GET", "/api/v1/me", headers("dr.nguyen")).json()["establishments"][0][
        "org_id"] == "ezaria-sud"


def test_establishments_do_not_see_each_other() -> None:
    nord = {p["id"] for p in api("GET", "/api/v1/patients", headers("dr.martin")).json()[
        "patients"]}
    sud = {p["id"] for p in api("GET", "/api/v1/patients", headers("dr.nguyen")).json()[
        "patients"]}
    assert nord and sud and not nord & sud
    for path in ("events", "monitoring/stream?limit=1&interval_ms=0"):
        assert api("GET", f"/api/v1/patients/{SUD}/{path}", headers("dr.martin")).status_code == 404
        assert api("GET", f"/api/v1/patients/{NORD_EPISODE}/{path}",
                   headers("dr.nguyen")).status_code == 404
        assert api("GET", f"/api/v1/patients/{NORD_EPISODE}/{path}",
                   headers("chercheur.demo")).status_code == 403


# --- Surveillance simulee -------------------------------------------------------------------

def _read_stream(patient: str, interval_ms: int, limit: int = 180) -> list[tuple[float, str, dict]]:
    out = []
    with httpx.stream("GET", f"{URL}/api/v1/patients/{patient}/monitoring/stream",
                      params={"interval_ms": interval_ms, "limit": limit},
                      headers=headers("dr.martin"), timeout=120) as r:
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("text/event-stream")
        event = None
        for line in r.iter_lines():
            if line.startswith("event: "):
                event = line[7:]
            elif line.startswith("data: "):
                out.append((time.perf_counter(), event, json.loads(line[6:])))
    return out


def test_stream_replays_scenario_and_events_match_rules() -> None:
    msgs = _read_stream(NORD_EPISODE, interval_ms=0)
    kinds = [k for _, k, _ in msgs]
    assert kinds[0] == "meta" and kinds[-1] == "end" and kinds.count("sample") == 180
    assert msgs[0][2]["simulated"] is True and "pas des alarmes" in msgs[0][2]["notice"]
    got = [(d["rule"], d["state"], d["t"]) for _, k, d in msgs if k == "event"]
    expected = [(e["rule"], e["state"], e["t"]) for e in replay_events(NORD_EPISODE)]
    assert got == expected and got


def test_calm_patient_has_no_event() -> None:
    assert not [m for m in _read_stream(NORD_CALM, interval_ms=0) if m[1] == "event"]


def test_event_latency_after_triggering_sample() -> None:
    """Delai entre l'echantillon declencheur et son evenement, mesure cote client, en temps
    reel accelere (100 ms par echantillon)."""
    msgs = _read_stream(NORD_EPISODE, interval_ms=100, limit=110)
    last_sample: dict[int, float] = {}
    delays, detect_us = [], []
    for ts, kind, data in msgs:
        if kind == "sample":
            last_sample[data["t"]] = ts
        elif kind == "event":
            delays.append((ts - last_sample[data["t"]]) * 1000)
            detect_us.append(data["detect_us"])
    assert delays
    print(f"\n[latence evenement] client max {max(delays):.1f} ms, detection serveur max "
          f"{max(detect_us)} us, {len(delays)} evenements")
    assert max(delays) < 50 and max(detect_us) < 5000


# --- Graphe source --------------------------------------------------------------------------

def test_graph_search_and_every_edge_has_evidence() -> None:
    h = headers("chercheur.demo")
    c = api("GET", "/api/v1/graph/concepts", h, params={"q": "breast"}).json()["concepts"]
    assert c and all("breast" in x["label"].lower() for x in c)
    n = api("GET", "/api/v1/graph/neighbors", h, params={"node": c[0]["node_id"]}).json()
    assert n["edges"] and n["center"]["node_id"] == c[0]["node_id"]
    for e in n["edges"]:
        assert e["evidence"] and e["evidence_total"] >= len(e["evidence"])
        for ev in e["evidence"]:
            assert ev["source"] in ("pubmed", "europepmc", "ctgov") and ev["url"]
            assert len(ev["bronze_sha256"]) == 64


def test_graph_trial_edges_point_to_clinicaltrials_gov() -> None:
    h = headers("dr.martin")
    n = api("GET", "/api/v1/graph/neighbors", h, params={"node": "trial:NCT05536128"}).json()
    labels = {e["neighbor"]["label"] for e in n["edges"]}
    assert {"Olaparib", "Fulvestrant", "Advanced Breast Cancer"} <= labels
    assert all(ev["url"] == "https://clinicaltrials.gov/study/NCT05536128"
               for e in n["edges"] if e["relation"] != "same_label" for ev in e["evidence"])


def test_graph_access_and_inputs() -> None:
    assert api("GET", "/api/v1/graph/concepts?q=breast", headers("admin.demo")).status_code == 403
    assert api("GET", "/api/v1/graph/concepts?q=breast").status_code == 401
    h = headers("chercheur.demo")
    assert api("GET", "/api/v1/graph/neighbors", h,
               params={"node": "mesh:inexistant"}).status_code == 404
    assert api("GET", "/api/v1/graph/neighbors", h,
               params={"node": "x;DROP TABLE kg_nodes"}).status_code == 422


# --- Voix ------------------------------------------------------------------------------------

@pytest.mark.skipif(not FIXTURES.exists(), reason="audio de recette absent (voice-fixtures.ps1)")
def test_voice_transcribes_draft_then_confirm() -> None:
    h = {**headers("chercheur.demo"), "Content-Type": "audio/wav"}
    t0 = time.perf_counter()
    r = api("POST", "/api/v1/voice/transcribe", h, content=(FIXTURES / "fr-01.wav").read_bytes())
    wall = time.perf_counter() - t0
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "draft_requires_confirmation" and body["language"] == "fr"
    assert "aromatase" in body["text"].lower() and "relisez" in body["notice"]
    print(f"\n[latence voix] {body['duration_s']} s d'audio transcrites en {wall:.1f} s "
          f"(service {body['processing_s']} s)")
    c = api("POST", "/api/v1/voice/confirm", headers("chercheur.demo"),
            json={"transcript_id": body["transcript_id"], "edited": False})
    assert c.json() == {"status": "confirmed", "transcript_id": body["transcript_id"]}


def test_voice_access_and_inputs() -> None:
    wav = {"Content-Type": "audio/wav"}
    assert api("POST", "/api/v1/voice/transcribe", {**headers("admin.demo"), **wav},
               content=b"x").status_code == 403
    assert api("POST", "/api/v1/voice/transcribe", wav, content=b"x").status_code == 401
    h = headers("dr.martin")
    assert api("POST", "/api/v1/voice/transcribe", {**h, "Content-Type": "text/plain"},
               content=b"x").status_code == 415
    assert api("POST", "/api/v1/voice/transcribe", {**h, **wav},
               content=b"RIFF0000garbage").status_code == 422
    bad = copy.deepcopy({"transcript_id": "../../etc", "edited": True})
    assert api("POST", "/api/v1/voice/confirm", h, json=bad).status_code == 422
