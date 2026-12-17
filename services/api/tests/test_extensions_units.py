"""Lot 06 : controles unitaires des extensions (sans base, sans FHIR, sans modele)."""

from __future__ import annotations

import copy

import pytest
from fastapi.testclient import TestClient

from ezaria_api.ext import features, monitoring
from ezaria_api.ext.gateway import Rejected, validate_lab_bundle

LAB = "Organization/ezaria-org-biosim-lab"
TAG = {"system": "urn:ezaria:tags", "code": "synthetic"}


def _obs(i: int, value: float = 4.2, interp: str = "N") -> dict:
    return {"fullUrl": f"urn:uuid:0000000{i}-0000-0000-0000-000000000000",
            "request": {"method": "POST", "url": "Observation",
                        "ifNoneExist": f"identifier=urn:x|{i}"},
            "resource": {"resourceType": "Observation", "status": "final", "meta": {"tag": [TAG]},
                         "subject": {"reference": "Patient/p1"}, "performer": [{"reference": LAB}],
                         "valueQuantity": {"value": value, "unit": "mmol/L", "code": "mmol/L",
                                           "system": "http://unitsofmeasure.org"},
                         "interpretation": [{"coding": [{"code": interp}]}]}}


def bundle() -> dict:
    report = {"fullUrl": "urn:uuid:99999999-0000-0000-0000-000000000000",
              "request": {"method": "POST", "url": "DiagnosticReport",
                          "ifNoneExist": "identifier=urn:x|r"},
              "resource": {"resourceType": "DiagnosticReport", "status": "final",
                           "meta": {"tag": [TAG]}, "subject": {"reference": "Patient/p1"},
                           "performer": [{"reference": LAB}],
                           "result": [{"reference": "urn:uuid:00000001-0000-0000-0000-000000000000"},
                                      {"reference": "urn:uuid:00000002-0000-0000-0000-000000000000"}]}}
    return {"resourceType": "Bundle", "type": "transaction",
            "identifier": {"system": "urn:x", "value": "BIOSIM-1"},
            "entry": [_obs(1), _obs(2, 6.1, "H"), report]}


def test_valid_bundle_is_accepted_and_counted() -> None:
    c = validate_lab_bundle(bundle(), LAB)
    assert c.patient_id == "p1" and c.identifier == "BIOSIM-1"
    assert c.counts == {"Observation": 2, "DiagnosticReport": 1} and c.abnormal == 1


def _mutate(path_fn) -> dict:
    b = copy.deepcopy(bundle())
    path_fn(b)
    return b


@pytest.mark.parametrize("mutation,reason", [
    (lambda b: b.update(type="batch"), "transaction"),
    (lambda b: b.pop("identifier"), "identifier"),
    (lambda b: b["entry"][0]["resource"].update(resourceType="Patient"), "seuls"),
    (lambda b: b["entry"][0]["request"].pop("ifNoneExist"), "conditionnelle"),
    (lambda b: b["entry"][0]["request"].update(method="PUT"), "conditionnelle"),
    (lambda b: b["entry"][0]["resource"]["meta"].update(tag=[]), "synthetic"),
    (lambda b: b["entry"][0]["resource"].update(
        performer=[{"reference": "Organization/autre"}]), "emetteur"),
    (lambda b: b["entry"][1]["resource"].update(subject={"reference": "Patient/p2"}),
     "un seul patient"),
    (lambda b: b["entry"][0]["resource"]["valueQuantity"].update(system="local"), "UCUM"),
    (lambda b: b["entry"][2]["resource"]["result"].append({"reference": "Observation/x"}),
     "externe"),
    (lambda b: b.update(entry=[]), "entrees"),
])
def test_invalid_bundles_are_rejected(mutation, reason) -> None:
    with pytest.raises(Rejected) as exc:
        validate_lab_bundle(_mutate(mutation), LAB)
    assert reason in str(exc.value)


def test_monitoring_scenario_is_deterministic_and_bounded() -> None:
    a = list(monitoring.scenario("p-123"))
    assert a == list(monitoring.scenario("p-123"))
    assert len(a) == monitoring.SAMPLES and a[-1]["t"] == (monitoring.SAMPLES - 1) * 10
    assert all(70 <= s["spo2"] <= 100 for s in a)


def test_detector_needs_persistence_and_emits_start_and_end() -> None:
    d = monitoring.Detector()
    base = {"heart_rate": 80.0, "resp_rate": 16.0, "systolic_bp": 120.0}
    seq = [91, 89, 88, 87, 86, 92, 89, 93]
    events = [e for i, v in enumerate(seq) for e in d.feed({**base, "t": i * 10, "spo2": v})]
    assert [(e["rule"], e["state"], e["t"]) for e in events] == [
        ("spo2_low", "start", 30), ("spo2_low", "end", 50)]
    assert all(e["simulated"] for e in events)


def test_some_patients_have_an_episode_others_none() -> None:
    with_events = [pid for pid in (f"patient-{i}" for i in range(20))
                   if monitoring.replay_events(pid)]
    assert 0 < len(with_events) < 20


def test_features_parse_only_known_names(monkeypatch) -> None:
    monkeypatch.setenv("EZARIA_FEATURES", "graph, voice ,bogus,,")
    assert features.enabled() == frozenset({"graph", "voice"})
    monkeypatch.delenv("EZARIA_FEATURES")
    assert features.enabled() == frozenset()


def test_disabled_extension_answers_404_explicitly(monkeypatch) -> None:
    from ezaria_api.main import app

    monkeypatch.setenv("EZARIA_FEATURES", "")
    client = TestClient(app)
    for method, url in [("get", "/api/v1/graph/concepts?q=breast"),
                        ("post", "/api/v1/voice/transcribe"),
                        ("post", "/api/v1/gateway/lab-results"),
                        ("get", "/api/v1/patients/p1/monitoring/stream")]:
        r = getattr(client, method)(url)
        assert r.status_code == 404, url
        assert r.json()["detail"]["status"] == "disabled"
