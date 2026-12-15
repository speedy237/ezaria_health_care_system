-- EZARIA - schema initial de la data platform (lot 02).
-- Silver : enregistrements normalises et dedupliques. Gold : chunks indexes (lexical).
-- Aucune donnee clinique reelle : sources publiques autorisees et patients synthetiques.

CREATE TABLE IF NOT EXISTS sources (
    source_id      text PRIMARY KEY,
    name           text NOT NULL,
    status         text NOT NULL CHECK (status IN ('APPROVED', 'REVIEW', 'BLOCKED')),
    category       text NOT NULL CHECK (category IN ('public', 'synthetic', 'controlled')),
    license        text,
    purposes       jsonb NOT NULL,
    registry_entry jsonb NOT NULL,
    synced_at      timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS ingest_runs (
    run_id      text PRIMARY KEY,
    layer       text NOT NULL CHECK (layer IN ('bronze_index', 'silver', 'gold')),
    source_id   text,
    started_at  timestamptz NOT NULL DEFAULT now(),
    finished_at timestamptz,
    status      text NOT NULL DEFAULT 'running' CHECK (status IN ('running', 'success', 'failed')),
    metrics     jsonb NOT NULL DEFAULT '{}'::jsonb,
    error       text
);

-- Inventaire bronze (reflet des manifestes, les fichiers restent sur le stockage objet).
CREATE TABLE IF NOT EXISTS bronze_files (
    source_id  text NOT NULL,
    path       text NOT NULL,
    sha256     text NOT NULL,
    bytes      bigint NOT NULL,
    fetched_at timestamptz,
    run_id     text,
    PRIMARY KEY (source_id, path)
);

CREATE TABLE IF NOT EXISTS bronze_records (
    source_id text NOT NULL,
    record_id text NOT NULL,
    path      text NOT NULL,
    meta      jsonb NOT NULL DEFAULT '{}'::jsonb,
    PRIMARY KEY (source_id, record_id)
);

-- Reprise : un fichier bronze n'est traite qu'une fois par couche et par contenu.
CREATE TABLE IF NOT EXISTS processed_files (
    layer        text NOT NULL,
    source_id    text NOT NULL,
    path         text NOT NULL,
    sha256       text NOT NULL,
    run_id       text NOT NULL,
    processed_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (layer, source_id, path, sha256)
);

CREATE TABLE IF NOT EXISTS quarantine (
    id          bigserial PRIMARY KEY,
    source_id   text NOT NULL,
    record_id   text,
    path        text NOT NULL,
    reason      text NOT NULL,
    run_id      text NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now(),
    UNIQUE (source_id, path, record_id, reason)
);

-- Litterature (PubMed, Europe PMC, PMC OA) dedupliquee par DOI / PMID / PMCID.
CREATE TABLE IF NOT EXISTS documents (
    doc_id         text PRIMARY KEY,
    title          text NOT NULL,
    abstract       text,
    body_sections  jsonb,
    journal        text,
    pub_year       int CHECK (pub_year BETWEEN 1800 AND 2100),
    pub_date       text,
    language       text,
    pub_types      jsonb NOT NULL DEFAULT '[]'::jsonb,
    license        text,
    has_fulltext   boolean NOT NULL DEFAULT false,
    best_rank      int NOT NULL DEFAULT 0,
    content_hash   text NOT NULL,
    created_at     timestamptz NOT NULL DEFAULT now(),
    updated_at     timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS document_identifiers (
    id_type  text NOT NULL CHECK (id_type IN ('doi', 'pmid', 'pmcid')),
    id_value text NOT NULL,
    doc_id   text NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE,
    PRIMARY KEY (id_type, id_value)
);
CREATE INDEX IF NOT EXISTS document_identifiers_doc ON document_identifiers(doc_id);

CREATE TABLE IF NOT EXISTS document_sources (
    source_id   text NOT NULL,
    record_id   text NOT NULL,
    doc_id      text NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE,
    bronze_path text NOT NULL,
    bronze_sha256 text NOT NULL,
    license     text,
    PRIMARY KEY (source_id, record_id)
);
CREATE INDEX IF NOT EXISTS document_sources_doc ON document_sources(doc_id);

CREATE TABLE IF NOT EXISTS trials (
    nct_id            text PRIMARY KEY,
    title             text NOT NULL,
    official_title    text,
    overall_status    text,
    phases            jsonb NOT NULL DEFAULT '[]'::jsonb,
    conditions        jsonb NOT NULL DEFAULT '[]'::jsonb,
    interventions     jsonb NOT NULL DEFAULT '[]'::jsonb,
    brief_summary     text,
    eligibility_text  text,
    min_age           text,
    max_age           text,
    sex               text,
    locations_count   int,
    countries         jsonb NOT NULL DEFAULT '[]'::jsonb,
    last_update       text,
    data_timestamp    text,
    bronze_path       text NOT NULL,
    bronze_sha256     text NOT NULL,
    content_hash      text NOT NULL,
    updated_at        timestamptz NOT NULL DEFAULT now()
);

-- Patients synthetiques : resume des bundles FHIR (chargement HAPI FHIR au lot 04).
CREATE TABLE IF NOT EXISTS synthetic_patients (
    patient_id      text PRIMARY KEY,
    synthetic       boolean NOT NULL DEFAULT true CHECK (synthetic),
    gender          text,
    birth_date      date,
    deceased        boolean NOT NULL DEFAULT false,
    resource_counts jsonb NOT NULL,
    observations_quantity int NOT NULL DEFAULT 0,
    observations_non_ucum int NOT NULL DEFAULT 0,
    bronze_path     text NOT NULL,
    bronze_sha256   text NOT NULL,
    generator       text
);

-- Gold : chunks avec offsets dans le champ d'origine, index plein texte.
CREATE TABLE IF NOT EXISTS chunks (
    chunk_id     text PRIMARY KEY,
    parent_type  text NOT NULL CHECK (parent_type IN ('document', 'trial')),
    parent_id    text NOT NULL,
    field        text NOT NULL,
    seq          int NOT NULL,
    start_offset int NOT NULL CHECK (start_offset >= 0),
    end_offset   int NOT NULL,
    text         text NOT NULL,
    ts_config    regconfig NOT NULL DEFAULT 'english',
    tsv          tsvector GENERATED ALWAYS AS (to_tsvector(ts_config, text)) STORED,
    parent_hash  text NOT NULL,
    CHECK (end_offset > start_offset)
);
CREATE INDEX IF NOT EXISTS chunks_tsv ON chunks USING gin (tsv);
CREATE INDEX IF NOT EXISTS chunks_parent ON chunks(parent_type, parent_id);

-- Journal d'audit applicatif (sans contenu sensible).
CREATE TABLE IF NOT EXISTS audit_log (
    id         bigserial PRIMARY KEY,
    at         timestamptz NOT NULL DEFAULT now(),
    actor      text NOT NULL,
    action     text NOT NULL,
    target     text,
    details    jsonb NOT NULL DEFAULT '{}'::jsonb
);
