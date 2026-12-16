"""Tests unitaires hors ligne (parseurs, chunking, objectstore). Contenus SYNTHETIQUES."""

import itertools
import json
from pathlib import Path

import pytest

from ezaria_worker.chunking import chunk_text
from ezaria_worker.objectstore import LocalBronzeStore, open_store
from ezaria_worker.parsers import (
    ParseError,
    clean,
    norm_doi,
    norm_pmcid,
    parse_ctgov,
    parse_europepmc,
    parse_jats,
    parse_pubmed,
    summarize_bundle,
    validate_trial,
)

PUBMED = b"""<?xml version="1.0"?><PubmedArticleSet><PubmedArticle><MedlineCitation>
<PMID>111</PMID><Article><Journal><Title>Synthetic Journal</Title><JournalIssue><PubDate>
<Year>2024</Year><Month>Mar</Month></PubDate></JournalIssue></Journal>
<ArticleTitle>A <i>synthetic</i> title.</ArticleTitle><Abstract>
<AbstractText Label="BACKGROUND">Bg text.</AbstractText><AbstractText Label="RESULTS">Res &amp; more.
</AbstractText></Abstract><Language>eng</Language><PublicationTypeList>
<PublicationType>Journal Article</PublicationType></PublicationTypeList></Article></MedlineCitation>
<PubmedData><ArticleIdList><ArticleId IdType="doi">10.1/ABC</ArticleId><ArticleId IdType="pmc">PMC9</ArticleId>
</ArticleIdList></PubmedData></PubmedArticle></PubmedArticleSet>"""

JATS = b"""<?xml version="1.0"?><article article-type="research-article" xml:lang="en"><front>
<journal-meta><journal-title-group><journal-title>J Synth</journal-title></journal-title-group></journal-meta>
<article-meta><article-id pub-id-type="pmcid">PMC9</article-id><article-id pub-id-type="doi">10.1/abc</article-id>
<title-group><article-title>Synthetic full text</article-title></title-group>
<pub-date pub-type="epub"><day>2</day><month>1</month><year>2025</year></pub-date>
<abstract><sec><title>Aim</title><p>Aim text.</p></sec></abstract></article-meta></front>
<body><sec><title>Intro</title><p>Para one.</p><p>Para two.</p><sec><title>Sub</title><p>Deep.</p></sec></sec></body>
</article>"""


def test_clean_and_normalisers() -> None:
    assert clean("<b>a</b> &amp;  b") == "a & b"
    assert norm_doi("https://doi.org/10.1/ABC") == "10.1/abc"
    assert norm_pmcid("123") == "PMC123" and norm_pmcid("bad") is None


def test_parse_pubmed() -> None:
    [r] = parse_pubmed(PUBMED)
    assert (r.pmid, r.doi, r.pmcid, r.pub_year) == ("111", "10.1/abc", "PMC9", 2024)
    assert r.title == "A synthetic title."
    assert r.abstract == "BACKGROUND: Bg text.\n\nRESULTS: Res & more."
    assert r.validate() is None


def test_parse_pubmed_invalid_xml() -> None:
    with pytest.raises(ParseError):
        parse_pubmed(b"<not-closed>")


def test_parse_europepmc() -> None:
    data = {"resultList": {"result": [{"id": "PMC9", "source": "PMC", "pmcid": "PMC9",
            "doi": "10.1/ABC", "title": "T", "abstractText": "<h4>A</h4> b", "pubYear": "2025",
            "license": "cc by", "journalInfo": {"journal": {"title": "J"}}}]}}
    [r] = parse_europepmc(json.dumps(data).encode())
    assert r.record_id == "PMC:PMC9" and r.license == "CC BY" and r.abstract == "A b"


def test_parse_jats_sections() -> None:
    r = parse_jats(JATS, "CC BY")
    assert r.pmcid == "PMC9" and r.doi == "10.1/abc" and r.pub_year == 2025
    assert r.abstract == "Aim: Aim text."
    assert [s["title"] for s in r.body_sections] == ["Intro", "Sub"]
    assert r.body_sections[0]["text"] == "Para one.\n\nPara two."


def test_record_validation() -> None:
    [r] = parse_pubmed(PUBMED.replace(b"<ArticleTitle>A <i>synthetic</i> title.</ArticleTitle>", b""))
    assert r.validate() == "titre manquant"


def test_ctgov_and_validation() -> None:
    data = {"studies": [{"protocolSection": {
        "identificationModule": {"nctId": "NCT01234567", "briefTitle": "Trial"},
        "statusModule": {"overallStatus": "RECRUITING"},
        "eligibilityModule": {"eligibilityCriteria": "Inclusion: x", "sex": "ALL"},
        "contactsLocationsModule": {"locations": [{"country": "France"}, {"country": "France"}]}}},
        {"protocolSection": {"identificationModule": {"nctId": "BAD"}}}]}
    good, bad = parse_ctgov(json.dumps(data).encode())
    assert validate_trial(good) is None and good["countries"] == ["France"]
    assert validate_trial(bad).startswith("identifiant NCT invalide")


def test_bundle_summary_counts_ucum() -> None:
    bundle = {"resourceType": "Bundle", "entry": [
        {"resource": {"resourceType": "Patient", "id": "p1", "gender": "female",
                      "birthDate": "1970-01-01"}},
        {"resource": {"resourceType": "Observation", "valueQuantity": {
            "value": 5, "unit": "mmol/L", "system": "http://unitsofmeasure.org", "code": "mmol/L"}}},
        {"resource": {"resourceType": "Observation", "valueQuantity": {"value": 1, "unit": "x"}}}]}
    s = summarize_bundle(json.dumps(bundle).encode())
    assert s["patient_id"] == "p1" and s["observations_quantity"] == 2
    assert s["observations_non_ucum"] == 1
    with pytest.raises(ParseError):
        summarize_bundle(b'{"resourceType": "Bundle", "entry": []}')


@pytest.mark.parametrize("size", [0, 10, 500, 1199, 1200, 1201, 5000, 20000])
def test_chunk_offsets_exact_and_cover(size: int) -> None:
    sentence = "Synthetic sentence number {} about oncology. "
    text = "".join(sentence.format(i) for i in range(size // 40 + 1))[:size]
    chunks = chunk_text(text, max_chars=1200, overlap=200)
    for c in chunks:
        assert text[c.start:c.end] == c.text
        assert 0 < len(c.text) <= 1200
    if text.strip():
        assert chunks[0].start == 0 or text[:chunks[0].start].isspace()
        assert text[chunks[-1].end:].strip() == ""
        for a, b in itertools.pairwise(chunks):
            assert b.start <= a.end  # recouvrement : aucun trou
    else:
        assert chunks == []


def test_chunk_text_without_punctuation() -> None:
    text = "x" * 3000
    chunks = chunk_text(text, max_chars=1000, overlap=100)
    assert all(text[c.start:c.end] == c.text for c in chunks)
    assert chunks[-1].end == 3000


def test_objectstore_blocks_path_escape(tmp_path: Path) -> None:
    store = LocalBronzeStore(tmp_path)
    with pytest.raises(ValueError):
        store.get("../secret.txt")
    with pytest.raises(NotImplementedError):
        open_store("s3://bucket/x")


def test_fhir_prepare_rewrites_refs_drops_financial_and_tags() -> None:
    from ezaria_worker.fhir_load import TAG, prepare, transaction

    bundle = {"resourceType": "Bundle", "type": "transaction", "entry": [
        {"fullUrl": "urn:uuid:p1", "resource": {"resourceType": "Patient", "id": "p1"}},
        {"fullUrl": "urn:uuid:o1", "resource": {
            "resourceType": "Observation", "id": "o1", "subject": {"reference": "urn:uuid:p1"},
            "performer": [{"reference": "Practitioner?identifier=x|1"}]}},
        {"fullUrl": "urn:uuid:c1", "resource": {
            "resourceType": "Claim", "id": "c1", "patient": {"reference": "urn:uuid:p1"}}}]}
    res, kept, dropped = prepare(bundle, "synthea-4.0.0#abc")
    assert [r["resourceType"] for r in res] == ["Patient", "Observation"]
    assert dropped == {"Claim": 1} and kept == {"Patient": 1, "Observation": 1}
    obs = res[1]
    assert obs["subject"]["reference"] == "Patient/p1"
    assert obs["performer"][0]["reference"] == "Practitioner?identifier=x|1"  # conditionnelle
    assert TAG in obs["meta"]["tag"] and obs["meta"]["source"] == "synthea-4.0.0#abc"
    tx = transaction(res)
    assert tx["entry"][1]["request"] == {"method": "PUT", "url": "Observation/o1"}


def test_fhir_shared_resources_conditional_put() -> None:
    from ezaria_worker.fhir_load import prepare_shared, transaction

    b = {"type": "batch", "entry": [
        {"resource": {"resourceType": "Practitioner", "id": "run2-id"},
         "request": {"method": "POST", "url": "Practitioner", "ifNoneExist": "identifier=npi|9"}},
        {"resource": {"resourceType": "PractitionerRole", "id": "r1"},
         "request": {"method": "POST", "url": "PractitionerRole"}}]}
    tx = transaction(prepare_shared(b, "s"))
    assert tx["entry"][0]["request"]["url"] == "Practitioner?identifier=npi|9"
    assert "id" not in tx["entry"][0]["resource"]
    assert tx["entry"][1]["request"]["url"] == "PractitionerRole/r1"


def test_fhir_prepare_rejects_unknown_types() -> None:
    import pytest

    from ezaria_worker.fhir_load import prepare

    with pytest.raises(ValueError):
        prepare({"entry": [{"resource": {"resourceType": "Questionnaire", "id": "q"}}]}, "s")
