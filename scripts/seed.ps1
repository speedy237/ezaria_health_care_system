<#
.SYNOPSIS
  EZARIA - chargement idempotent des donnees de demonstration (lot 09).

.DESCRIPTION
  Rejouable sans doublon :
   1. avec -Fetch seulement : acquisition depuis les sources publiques autorisees (quota smoke)
      et generation des patients Synthea du lot 04 (appels reseau vers les API publiques) ;
   2. worker run-all : bronze -> silver -> gold (reprise automatique, empreintes sha256) ;
   3. index RAG incremental dans Qdrant ;
   4. chargement FHIR (identifiants Synthea stables) et assignations des comptes fictifs ;
   5. imagerie, si le jeu Montgomery est present et Orthanc demarre : publication de
      12 radiographies + contours (UID DICOM deterministes) ;
   6. extensions (lot 06) : compte de service du laboratoire fictif dans Keycloak, deux
      etablissements et un laboratoire fictifs (FHIR + PostgreSQL), graphe source reconstruit,
      puis avec -LabSim un message de laboratoire fictif envoye a la gateway (dedoublonne).
  Affiche les comptes avant et apres pour prouver l'idempotence.
#>
[CmdletBinding()]
param([switch]$Fetch, [switch]$NoImaging, [switch]$LabSim)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot 'lib-ezaria.ps1')
Set-Location $root
$envVars = Read-DotEnv (Join-Path $root '.env')
$t0 = Get-Date

function Get-Counts {
    $q = Get-QdrantContext $envVars
    $cols = (Invoke-RestMethod -Uri "$($q.Url)/collections" -Headers $q.Headers).result.collections.name
    $points = 0
    foreach ($c in $cols) { $points += (Invoke-RestMethod -Uri "$($q.Url)/collections/$c" -Headers $q.Headers).result.points_count }
    $sql = "select (select count(*) from documents)::text || ' ' || (select count(*) from chunks)::text || ' ' || (select count(*) from care_assignments)::text"
    $db = ($sql | docker compose exec -T postgres sh -c 'psql -U $POSTGRES_USER -d $POSTGRES_DB -tA') -split ' '
    $fhir = docker compose exec -T api python -c "import httpx;print(httpx.get('http://hapi:8080/fhir/Patient',params={'_summary':'count'},timeout=60).json().get('total'))"
    $studies = 'n/a'
    if ((docker compose ps -q orthanc) -and $envVars['ORTHANC_PASSWORD']) {
        $orthanc = Get-Port $envVars 'EZARIA_ORTHANC_PORT' '8042'
        $cred = [Convert]::ToBase64String([Text.Encoding]::ASCII.GetBytes("ezaria:$($envVars['ORTHANC_PASSWORD'])"))
        $studies = (Invoke-RestMethod -Uri "http://127.0.0.1:$orthanc/studies" -Headers @{ Authorization = "Basic $cred" }).Count
    }
    return [ordered]@{ documents = [int]$db[0]; chunks = [int]$db[1]; assignments = [int]$db[2]
                       qdrant_points = $points; fhir_patients = [int]($fhir | Select-Object -Last 1); orthanc_studies = $studies }
}

$before = Get-Counts
Write-Host "Avant : $(($before.GetEnumerator() | ForEach-Object { "$($_.Key)=$($_.Value)" }) -join ' ')"

if ($Fetch) {
    Push-Location pipelines/acquisition
    try {
        Invoke-Native uv sync
        foreach ($src in 'pubmed', 'europepmc', 'ctgov', 'pmc_oa', 'synthea') { Invoke-Native uv run ezaria-acq fetch --source $src --quota smoke }
        Invoke-Native uv run ezaria-acq fetch --source synthea --query 'seed=404;reference_date=20261201;state=Massachusetts;gender=F;age=50-80;keep_condition=254837009' --limit 2
        Invoke-Native uv run ezaria-acq verify
    } finally { Pop-Location }
}

Invoke-Native docker compose --profile core run --rm -T worker run-all
Invoke-Native docker compose --profile core run --rm -T api python -m ezaria_api.rag.index
Invoke-Native docker compose --profile core run --rm -T worker fhir-load
Invoke-Native docker compose --profile core run --rm -T worker seed-assignments

# Lot 06 : extensions (idempotent : PUT FHIR, upsert SQL, graphe reconstruit en transaction).
& powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'keycloak-sync.ps1')
if ($LASTEXITCODE -ne 0) { throw 'keycloak-sync.ps1 en echec' }
Invoke-Native docker compose --profile core run --rm -T worker seed-establishments
Invoke-Native docker compose --profile core run --rm -T worker graph-build
if ($LabSim) {
    # Patient fictif de l'Hopital Nord ; seq fixe : rejouer renvoie « duplicate » sans nouvel envoi.
    Invoke-Native docker compose --profile core run --rm -T worker lab-sim --patient 7f8e9cef-f2fa-7470-35e8-dd4a95069f44 --seq 1
}

$montgomery = Test-Path 'data/bronze/imaging/montgomery'
if (-not $NoImaging -and $montgomery -and (docker compose ps -q orthanc)) {
    Push-Location pipelines/imaging
    try { Invoke-Native uv run ezaria-img publish --per-class 6 --out ../../artifacts/eval/lot09 } finally { Pop-Location }
} elseif (-not $NoImaging) {
    Write-Warning 'Imagerie ignoree : jeu Montgomery absent (setup.ps1 -Download -WithImaging) ou Orthanc arrete.'
}

$after = Get-Counts
Write-Host "Apres : $(($after.GetEnumerator() | ForEach-Object { "$($_.Key)=$($_.Value)" }) -join ' ')"
Write-Host ("Seed termine en {0:n0} s." -f ((Get-Date) - $t0).TotalSeconds)
