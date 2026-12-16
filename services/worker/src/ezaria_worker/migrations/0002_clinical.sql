-- Lot 04 : assignations patient/clinicien (RBAC), suivi des chargements FHIR,
-- revues humaines des essais. Patients exclusivement synthetiques.

CREATE TABLE IF NOT EXISTS care_assignments (
    username    text NOT NULL,
    patient_id  text NOT NULL REFERENCES synthetic_patients(patient_id),
    assigned_by text NOT NULL,
    assigned_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (username, patient_id)
);

CREATE TABLE IF NOT EXISTS fhir_loads (
    patient_id     text PRIMARY KEY REFERENCES synthetic_patients(patient_id),
    bundle_sha256  text NOT NULL,
    resources_sent int NOT NULL,
    resources_kept jsonb NOT NULL,
    dropped_types  jsonb NOT NULL,
    loaded_at      timestamptz NOT NULL DEFAULT now()
);

-- Revue humaine d'un essai pour un patient : aucune eligibilite calculee par le systeme.
CREATE TABLE IF NOT EXISTS trial_reviews (
    id          bigserial PRIMARY KEY,
    patient_id  text NOT NULL REFERENCES synthetic_patients(patient_id),
    nct_id      text NOT NULL REFERENCES trials(nct_id),
    reviewer    text NOT NULL,
    decision    text NOT NULL CHECK (decision IN ('to_discuss', 'not_relevant', 'needs_information')),
    note        text CHECK (char_length(note) <= 2000),
    created_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS trial_reviews_patient ON trial_reviews(patient_id, nct_id);
