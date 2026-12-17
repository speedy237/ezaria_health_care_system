"""Tests unitaires lot 04 (hors ligne) : jetons, RBAC, biologie, resume, essais."""

from __future__ import annotations

import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import HTTPException
from fastapi.testclient import TestClient

from ezaria_api.clinical import auth, record, trials

ISS, AUD = "http://localhost:8080/realms/ezaria", "ezaria-api"
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


class _Key:
    key = KEY.public_key()


class _Jwks:
    def get_signing_key_from_jwt(self, token: str) -> _Key:
        return _Key()


@pytest.fixture(autouse=True)
def _env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OIDC_ISSUER", ISS)
    monkeypatch.setenv("OIDC_AUDIENCE", AUD)
    monkeypatch.setattr(auth, "_jwks", lambda: _Jwks())


def token(user: str = "dr.martin", roles: tuple[str, ...] = ("clinician",), **over) -> str:
    now = int(time.time())
    claims = {"iss": ISS, "aud": AUD, "iat": now, "exp": now + 300,
              "preferred_username": user, "realm_access": {"roles": list(roles) + ["offline"]}}
    claims.update(over)
    return jwt.encode(claims, KEY, algorithm="RS256")


def test_valid_token_keeps_only_known_roles() -> None:
    p = auth.verify_token(token(roles=("clinician", "uma_authorization")))
    assert p.username == "dr.martin" and p.roles == {"clinician"}


@pytest.mark.parametrize("over", [{"aud": "other"}, {"iss": "http://evil/realms/ezaria"},
                                  {"exp": int(time.time()) - 3600}])
def test_bad_tokens_rejected(over: dict) -> None:
    with pytest.raises(HTTPException) as e:
        auth.verify_token(token(**over))
    assert e.value.status_code == 401


def test_token_signed_by_other_key_rejected() -> None:
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    now = int(time.time())
    forged = jwt.encode({"iss": ISS, "aud": AUD, "iat": now, "exp": now + 60,
                         "preferred_username": "x", "realm_access": {"roles": ["clinician"]}},
                        other, algorithm="RS256")
    with pytest.raises(HTTPException):
        auth.verify_token(forged)


def test_hs256_none_algorithms_rejected() -> None:
    now = int(time.time())
    t = jwt.encode({"iss": ISS, "aud": AUD, "iat": now, "exp": now + 60,
                    "preferred_username": "x"}, "secret", algorithm="HS256")
    with pytest.raises(HTTPException):
        auth.verify_token(t)


# --- RBAC sur les routes, sans base ni FHIR (dependances remplacees) ---------------------

class FakeConn:
    """Assignations + (lot 06) etablissement du patient et rattachements des comptes."""

    def __init__(self, assignments: set[tuple[str, str]],
                 patient_org: dict[str, str] | None = None,
                 members: set[tuple[str, str]] | None = None) -> None:
        self.assignments, self.audit = assignments, []
        self.patient_org, self.members = patient_org or {}, members or set()

    def _allowed(self, user: str) -> list[str]:
        return [p for u, p in sorted(self.assignments) if u == user and (
            p not in self.patient_org or (u, self.patient_org[p]) in self.members)]

    def execute(self, sql: str, params=()):
        s = " ".join(sql.split())
        if s.startswith("INSERT INTO audit_log"):
            self.audit.append(params)
            return self
        if "FROM care_assignments ca" in s and "ca.patient_id = %(p)s" in s:
            self._one = (1,) if params["p"] in self._allowed(params["u"]) else None
            return self
        if "FROM care_assignments ca" in s:
            self._all = [{"patient_id": p} for p in self._allowed(params["u"])]
            return self
        raise AssertionError(s)

    def fetchone(self):
        return self._one

    def __iter__(self):
        return iter(self._all)

    def commit(self) -> None:
        pass


@pytest.fixture()
def client(monkeypatch: pytest.MonkeyPatch):
    from ezaria_api.clinical import routes
    from ezaria_api.main import app

    conn = FakeConn({("dr.martin", "p1")})
    app.dependency_overrides[routes.db] = lambda: conn
    monkeypatch.setattr(record, "patient", lambda pid: {
        "resourceType": "Patient", "id": pid, "gender": "female", "birthDate": "1960-05-01",
        "meta": {"tag": [{"system": "https://ezaria.tevunor.ai/fhir/tags", "code": "synthetic"}]}})
    yield TestClient(app), conn
    app.dependency_overrides.clear()


def auth_h(**kw) -> dict:
    return {"Authorization": f"Bearer {token(**kw)}"}


def test_no_token_401(client) -> None:
    c, _ = client
    assert c.get("/api/v1/patients/p1").status_code == 401
    assert c.post("/api/v1/search", json={"query": "x y"}).status_code == 401


def test_assigned_clinician_reads(client) -> None:
    c, conn = client
    r = c.get("/api/v1/patients/p1", headers=auth_h())
    assert r.status_code == 200 and r.json()["patient"]["synthetic"] is True
    assert conn.audit[-1][:3] == ("dr.martin", "patient.read", "p1")


@pytest.mark.parametrize("kw", [
    {"user": "dr.nguyen"},                                   # autre clinicien, non assigne
    {"user": "dr.martin", "roles": ("researcher",)},         # chercheur : jamais de dossier
])
def test_unassigned_patient_hidden_404_and_audited(client, kw) -> None:
    c, conn = client
    r = c.get("/api/v1/patients/p1/labs", headers=auth_h(**kw))
    assert r.status_code in (403, 404)
    if r.status_code == 404:
        assert conn.audit[-1][3].obj == {"allowed": False}


def test_admin_has_no_clinical_access(client) -> None:
    c, _ = client
    assert c.get("/api/v1/patients", headers=auth_h(user="admin.demo",
                                                     roles=("admin",))).status_code == 403
    assert c.post("/api/v1/ask", json={"question": "x y"},
                  headers=auth_h(user="admin.demo", roles=("admin",))).status_code == 403


def test_list_only_assigned(client) -> None:
    c, _ = client
    r = c.get("/api/v1/patients", headers=auth_h())
    assert [p["id"] for p in r.json()["patients"]] == ["p1"]
    assert c.get("/api/v1/patients", headers=auth_h(user="dr.nguyen")).json()["patients"] == []


# --- Biologie, resume, essais ------------------------------------------------------------

def test_lab_without_reference_range_flagged_not_invented() -> None:
    o = record.lab_observation({
        "resourceType": "Observation", "id": "o", "status": "final",
        "code": {"coding": [{"system": "http://loinc.org", "code": "2339-0", "display": "Glucose"}]},
        "effectiveDateTime": "2020-01-01", "meta": {"versionId": "1"},
        "valueQuantity": {"value": 81.2, "unit": "mg/dL", "system": record.UCUM, "code": "mg/dL"}})
    assert o["value"]["ucum_check"] == "ok"
    assert o["reference_range"] == {"status": "absente de la source", "ranges": []}
    assert o["interpretation"] is None and o["provenance"]["resource"] == "Observation/o"


def test_lab_non_ucum_and_reference_range_kept() -> None:
    o = record.lab_observation({
        "resourceType": "Observation", "id": "o", "code": {"text": "X"},
        "valueQuantity": {"value": 1, "unit": "units"},
        "referenceRange": [{"low": {"value": 0.5, "system": record.UCUM, "code": "1"},
                            "text": "0.5-1.5"}]})
    assert o["value"]["ucum_check"].startswith("non conforme")
    assert o["reference_range"]["status"] == "fournie par la source"
    assert o["reference_range"]["ranges"][0]["text"] == "0.5-1.5"


def test_demographics_age_and_flag() -> None:
    d = record.demographics({"id": "p", "birthDate": "1960-05-01",
                             "deceasedDateTime": "2020-04-30T00:00:00Z", "meta": {}})
    assert d["age_years"] == 59 and d["deceased"] and d["synthetic"] is False


def test_criteria_split_keeps_text_and_unknown_status() -> None:
    text = "Inclusion Criteria:\n\n* Age >= 18\n* ER-positive\n\nExclusion Criteria:\n\n* Pregnancy"
    c = trials.split_criteria(text)
    assert [(x["section"], x["text"]) for x in c] == [
        ("inclusion", "Age >= 18"), ("inclusion", "ER-positive"), ("exclusion", "Pregnancy")]
    assert all(x["status"].startswith("inconnu") for x in c)


def test_candidates_match_and_never_decide() -> None:
    class C:
        def execute(self, sql):
            return self

        def fetchall(self):
            return [{"nct_id": "NCT1", "title": "T", "overall_status": "RECRUITING",
                     "phases": [], "conditions": ["Breast Cancer"], "min_age": "18 Years",
                     "max_age": None, "sex": "FEMALE", "last_update": "2026-01-01",
                     "eligibility_text": "Inclusion Criteria:\n* x"},
                    {"nct_id": "NCT2", "title": "U", "overall_status": "RECRUITING",
                     "phases": [], "conditions": ["Hypertension"], "min_age": None,
                     "max_age": None, "sex": "ALL", "last_update": None,
                     "eligibility_text": ""}]

    conds = [{"concept": {"text": "Malignant neoplasm of breast (disorder)"}}]
    out = trials.candidates(C(), conds)
    assert [t["nct_id"] for t in out] == ["NCT1"]
    assert out[0]["eligibility"].startswith("inconnu")
    assert out[0]["why_listed"][0]["shared_terms"] == ["breast", "cancer"]
    assert trials.candidates(C(), [{"concept": {"text": "Viral sinusitis (disorder)"}}]) == []


def test_search_pages_with_offset_and_stable_sort(monkeypatch) -> None:
    """Lot 08 : pagination par _offset (les liens _getpages de HAPI 9 echouent apres 2000)."""
    from ezaria_api.clinical import fhir

    data = [{"resourceType": "Observation", "id": str(i)} for i in range(1203)]
    calls = []

    def fake_get(url, params=None):
        calls.append(params)
        off, n = int(params["_offset"]), int(params["_count"])
        assert params["_sort"] in ("_id", "-date")
        return {"entry": [{"resource": r} for r in data[off:off + n]],
                "link": [{"relation": "next", "url": "http://hapi/fhir?_getpages=x"}]}

    monkeypatch.setattr(fhir, "_get", fake_get)
    out = fhir.search("Observation", {"patient": "p"})
    assert [r["id"] for r in out] == [r["id"] for r in data]
    assert [c["_offset"] for c in calls] == ["0", "500", "1000"]
    assert fhir.search("Observation", {"patient": "p", "_sort": "-date"}, limit=1) == data[:1]


def test_assignment_to_other_establishment_is_not_enough() -> None:
    """Lot 06 : assigne mais rattache a un autre etablissement fictif -> 404, audite."""
    from ezaria_api.clinical.access import assigned_patients, require_patient

    conn = FakeConn({("dr.a", "p1"), ("dr.a", "p2")}, patient_org={"p1": "nord", "p2": "sud"},
                    members={("dr.a", "nord")})
    p = auth.Principal("dr.a", frozenset({"clinician"}))
    assert assigned_patients(conn, p) == ["p1"]
    require_patient(conn, p, "p1", "t")
    with pytest.raises(HTTPException) as exc:
        require_patient(conn, p, "p2", "t")
    assert exc.value.status_code == 404
    assert conn.audit[-1][1] == "t"
