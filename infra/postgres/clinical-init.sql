-- EZARIA lot 04 : bases dediees a HAPI FHIR et Keycloak dans le PostgreSQL existant.
-- Idempotent ; mots de passe passes en variables psql depuis .env (jamais dans Git).
\set ON_ERROR_STOP on
SELECT format('CREATE ROLE hapi LOGIN PASSWORD %L', :'hapi_pw')
  WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'hapi') \gexec
SELECT format('ALTER ROLE hapi PASSWORD %L', :'hapi_pw') \gexec
SELECT format('CREATE ROLE keycloak LOGIN PASSWORD %L', :'kc_pw')
  WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'keycloak') \gexec
SELECT format('ALTER ROLE keycloak PASSWORD %L', :'kc_pw') \gexec
SELECT 'CREATE DATABASE hapi OWNER hapi'
  WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = 'hapi') \gexec
SELECT 'CREATE DATABASE keycloak OWNER keycloak'
  WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = 'keycloak') \gexec
REVOKE ALL ON DATABASE hapi FROM PUBLIC;
REVOKE ALL ON DATABASE keycloak FROM PUBLIC;
