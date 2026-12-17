"""Parcours patient synthetique reel : Keycloak -> API -> HAPI FHIR (stack compose).

Lancer avec EZARIA_API_URL=http://127.0.0.1:8000 apres fhir-load et seed-assignments."""

from __future__ import annotations

import os

import httpx
import pytest
from live_auth import headers

URL = os.environ.get("EZARIA_API_URL")
pytestmark = [pytest.mark.live, pytest.mark.skipif(not URL, reason="EZARIA_API_URL absent")]


def get(path: str, user: str, **kw) -> httpx.Response:
    return httpx.get(f"{URL}{path}", headers=headers(user), timeout=180, **kw)


@pytest.fixture(scope="module")
def martin_patients() -> list[dict]:
    r = get("/api/v1/patients", "dr.martin")
    assert r.status_code == 200
    pts = r.json()["patients"]
    assert len(pts) == 5 and all(p["synthetic"] for p in pts)
    return pts


@pytest.fixture(scope="module")
def nguyen_patient() -> str:
    return get("/api/v1/patients", "dr.nguyen").json()["patients"][0]["id"]


def test_status_reports_fhir_and_auth() -> None:
    caps = httpx.get(f"{URL}/api/v1/status", timeout=10).json()["capabilities"]
    assert caps["fhir_records"].startswith("operational-research")
    assert caps["authentication"].startswith("operational-research")


def test_me_roles() -> None:
    me = get("/api/v1/me", "dr.martin").json()
    assert me["username"] == "dr.martin" and me["roles"] == ["clinician"]
    # Lot 06 : etablissement de rattachement (vide tant que seed-establishments n'a pas tourne).
    assert [e["org_id"] for e in me["establishments"]] in ([], ["ezaria-nord"])


def test_timeline_sorted_with_provenance(martin_patients) -> None:
    pid = martin_patients[0]["id"]
    body = get(f"/api/v1/patients/{pid}/timeline", "dr.martin", params={"limit": 300}).json()
    ev = body["events"]
    assert body["total"] > 50 and len(ev) == 300
    dates = [e["date"] for e in ev if e["date"]]
    assert dates == sorted(dates, reverse=True)
    assert all(e["provenance"]["synthetic"] and e["provenance"]["version"] for e in ev)
    assert {e["type"] for e in ev} >= {"Encounter", "Condition"}


def test_labs_units_and_missing_reference_ranges(martin_patients) -> None:
    pid = martin_patients[0]["id"]
    body = get(f"/api/v1/patients/{pid}/labs", "dr.martin", params={"limit": 50}).json()
    q = body["quality"]
    assert q["observations"] > 0 and q["ucum_ok"] == q["with_quantity"]
    obs = body["observations"]
    assert all(o["value"] is None or o["value"]["ucum_check"] == "ok" for o in obs)
    # Synthea ne fournit pas de valeurs de reference : signale, jamais invente
    assert all(o["reference_range"]["status"] == "absente de la source" for o in obs)


def test_summary_has_provenance_and_no_advice(martin_patients) -> None:
    pid = martin_patients[0]["id"]
    s = get(f"/api/v1/patients/{pid}/summary", "dr.martin").json()
    assert s["generated_by"].startswith("regles-deterministes")
    for item in s["active_conditions"] + s["active_medications"] + s["latest_labs"]:
        assert item["provenance"]["resource"] and item["provenance"]["synthetic"]
    assert "recommandation" in s["safety"]
    assert "valeurs de reference biologiques absentes de la source" in s["missing_or_unknown"]


def test_cross_patient_isolation(martin_patients, nguyen_patient) -> None:
    # dr.martin ne voit pas le patient de dr.nguyen, et inversement
    for path in ("", "/timeline", "/labs", "/summary", "/trials"):
        assert get(f"/api/v1/patients/{nguyen_patient}{path}", "dr.martin").status_code == 404
        assert get(f"/api/v1/patients/{martin_patients[0]['id']}{path}",
                   "dr.nguyen").status_code == 404


@pytest.mark.parametrize("user", ["chercheur.demo", "admin.demo"])
def test_non_clinicians_have_no_patient_access(martin_patients, user) -> None:
    pid = martin_patients[0]["id"]
    assert get("/api/v1/patients", user).status_code == 403
    assert get(f"/api/v1/patients/{pid}", user).status_code == 403


def test_unknown_patient_same_answer_as_forbidden() -> None:
    assert get("/api/v1/patients/does-not-exist", "dr.martin").status_code == 404


def test_tampered_token_rejected(martin_patients) -> None:
    t = headers("dr.martin")["Authorization"][:-4] + "AAAA"
    r = httpx.get(f"{URL}/api/v1/patients", headers={"Authorization": t}, timeout=20)
    assert r.status_code == 401


def test_fhir_server_not_exposed_on_host() -> None:
    with pytest.raises(httpx.HTTPError):
        httpx.get("http://127.0.0.1:8090/fhir/metadata", timeout=3)


def test_trials_never_decide_and_review_recorded(martin_patients) -> None:
    for p in martin_patients:
        body = get(f"/api/v1/patients/{p['id']}/trials", "dr.martin").json()
        assert "ne determine pas" in body["safety"]
        for t in body["candidates"]:
            assert t["eligibility"].startswith("inconnu")
            assert all(c["status"].startswith("inconnu") for c in t["criteria"])
        if body["candidates"]:
            nct = body["candidates"][0]["nct_id"]
            r = httpx.post(f"{URL}/api/v1/patients/{p['id']}/trials/{nct}/reviews",
                           headers=headers("dr.martin"), timeout=30,
                           json={"decision": "needs_information", "note": "test live"})
            assert r.status_code == 201
            again = get(f"/api/v1/patients/{p['id']}/trials", "dr.martin").json()
            assert any(rv["nct_id"] == nct for rv in again["reviews"])
            return
    pytest.skip("aucun essai du corpus ne recoupe les problemes actifs de ces patients")
