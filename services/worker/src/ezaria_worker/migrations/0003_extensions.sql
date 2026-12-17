-- Lot 06 : extensions P1 (etablissements fictifs, gateway laboratoire, evenements, graphe source).
-- Tout est synthetique ou issu des sources publiques deja autorisees. Aucun contenu clinique
-- n'est copie dans les journaux : la gateway garde empreintes et comptes, pas les valeurs.

-- Etablissements et laboratoire FICTIFS (miroir des ressources FHIR Organization).
CREATE TABLE IF NOT EXISTS establishments (
    org_id      text PRIMARY KEY CHECK (org_id ~ '^[a-z0-9-]{3,40}$'),
    name        text NOT NULL,
    kind        text NOT NULL CHECK (kind IN ('hospital', 'laboratory')),
    fhir_id     text NOT NULL UNIQUE,
    synthetic   boolean NOT NULL DEFAULT true CHECK (synthetic)
);

-- Rattachement d'un compte a un etablissement (cloisonnement cote serveur).
CREATE TABLE IF NOT EXISTS establishment_members (
    username    text NOT NULL,
    org_id      text NOT NULL REFERENCES establishments(org_id),
    PRIMARY KEY (username, org_id)
);

-- Etablissement de prise en charge de chaque patient synthetique.
CREATE TABLE IF NOT EXISTS patient_establishment (
    patient_id  text PRIMARY KEY REFERENCES synthetic_patients(patient_id),
    org_id      text NOT NULL REFERENCES establishments(org_id)
);

-- Messages recus par la gateway (laboratoire fictif -> FHIR). Pas de contenu clinique.
CREATE TABLE IF NOT EXISTS gateway_messages (
    message_id     text PRIMARY KEY,
    sender         text NOT NULL,
    sender_org     text REFERENCES establishments(org_id),
    patient_id     text,
    bundle_sha256  text NOT NULL,
    status         text NOT NULL CHECK (status IN ('accepted', 'rejected', 'duplicate')),
    reason         text,
    resources      jsonb NOT NULL DEFAULT '{}'::jsonb,
    received_at    timestamptz NOT NULL DEFAULT now(),
    forwarded_ms   integer
);
CREATE INDEX IF NOT EXISTS gateway_messages_sha ON gateway_messages(bundle_sha256);

-- Evenements de demonstration par patient (arrivee de resultats, constantes simulees).
CREATE TABLE IF NOT EXISTS clinical_events (
    id           bigserial PRIMARY KEY,
    patient_id   text NOT NULL REFERENCES synthetic_patients(patient_id),
    kind         text NOT NULL CHECK (kind IN ('lab_result_received')),
    source       text NOT NULL,
    ref          text,
    summary      jsonb NOT NULL DEFAULT '{}'::jsonb,
    created_at   timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS clinical_events_patient ON clinical_events(patient_id, id);

-- Graphe biomedical source : chaque arete renvoie a au moins une preuve (publication, essai).
CREATE TABLE IF NOT EXISTS kg_nodes (
    node_id   text PRIMARY KEY,
    kind      text NOT NULL CHECK (kind IN ('concept', 'document', 'trial')),
    label     text NOT NULL,
    scheme    text,
    code      text
);
CREATE INDEX IF NOT EXISTS kg_nodes_label ON kg_nodes(lower(label));

CREATE TABLE IF NOT EXISTS kg_edges (
    edge_id    text PRIMARY KEY,
    src        text NOT NULL REFERENCES kg_nodes(node_id) ON DELETE CASCADE,
    dst        text NOT NULL REFERENCES kg_nodes(node_id) ON DELETE CASCADE,
    relation   text NOT NULL,
    method     text NOT NULL,
    weight     integer NOT NULL DEFAULT 1
);
CREATE INDEX IF NOT EXISTS kg_edges_src ON kg_edges(src);
CREATE INDEX IF NOT EXISTS kg_edges_dst ON kg_edges(dst);

CREATE TABLE IF NOT EXISTS kg_evidence (
    edge_id      text NOT NULL REFERENCES kg_edges(edge_id) ON DELETE CASCADE,
    source_id    text NOT NULL,
    record_id    text NOT NULL,
    bronze_path  text NOT NULL,
    bronze_sha256 text NOT NULL,
    PRIMARY KEY (edge_id, source_id, record_id)
);
