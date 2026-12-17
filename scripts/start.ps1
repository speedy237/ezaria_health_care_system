<#
.SYNOPSIS
  EZARIA - demarre la pile locale et attend qu'elle soit prete (lot 09).
.DESCRIPTION
  Profils : core (base, recherche, FHIR, identite, LLM, API, interface) et, sauf -NoImaging,
  imaging (Orthanc + OHIF). Tous les ports sont lies a 127.0.0.1.
#>
[CmdletBinding()]
param([switch]$NoImaging, [int]$TimeoutSec = 420)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot 'lib-ezaria.ps1')
Set-Location $root
$t0 = Get-Date
$envVars = Read-DotEnv (Join-Path $root '.env')

$profiles = @('--profile', 'core')
if (-not $NoImaging) { $profiles += @('--profile', 'imaging') }
Invoke-Native docker compose @profiles up -d postgres qdrant llm hapi keycloak api web
# Dictee (lot 06) : seulement si le modele Whisper verrouille est present (setup.ps1 -Download).
$asr = 'artifacts/models/Systran__faster-whisper-small/536b0662742c02347bc0e980a01041f333bce120/model.bin'
if (Test-Path $asr) { Invoke-Native docker compose @profiles up -d voice }
else { Write-Warning 'Dictee indisponible : modele Whisper absent (setup.ps1 -Download). L''API l''indique dans /api/v1/status.' }
if (-not $NoImaging) { Invoke-Native docker compose @profiles up -d orthanc }

$services = @('postgres', 'keycloak', 'api', 'web')
Wait-Healthy $services $TimeoutSec
# HAPI et Orthanc n'ont pas de sonde de sante : on attend qu'ils repondent reellement via l'API.
$deadline = (Get-Date).AddSeconds($TimeoutSec)
$checks = @{ hapi = "import httpx;httpx.get('http://hapi:8080/fhir/metadata',timeout=10).raise_for_status()" }
if (-not $NoImaging) { $checks.orthanc = "import httpx,os;httpx.get('http://orthanc:8042/system',auth=('ezaria',os.environ['ORTHANC_PASSWORD']),timeout=10).raise_for_status()" }
foreach ($name in $checks.Keys) {
    while ($true) {
        # PowerShell 5.1 : la sortie d'erreur d'une commande native serait fatale sous « Stop ».
        $ErrorActionPreference = 'Continue'
        docker compose exec -T api python -c $checks[$name] 2>&1 | Out-Null
        $code = $LASTEXITCODE
        $ErrorActionPreference = 'Stop'
        if ($code -eq 0) { Write-Host "$name pret"; break }
        if ((Get-Date) -gt $deadline) { throw "$name ne repond pas apres $TimeoutSec s" }
        Start-Sleep -Seconds 5
    }
}
$secs = [math]::Round(((Get-Date) - $t0).TotalSeconds)
$web = Get-Port $envVars 'EZARIA_WEB_PORT' '3000'
$api = Get-Port $envVars 'EZARIA_API_PORT' '8000'
$kc = Get-Port $envVars 'EZARIA_KEYCLOAK_PORT' '8180'
$orthanc = Get-Port $envVars 'EZARIA_ORTHANC_PORT' '8042'
Write-Host ""
Write-Host "Pile EZARIA prete en $secs s (pilote de recherche, donnees synthetiques ; pas un dispositif medical)"
Write-Host "  Application web : http://localhost:$web"
Write-Host "  API (etat)      : http://127.0.0.1:$api/api/v1/status"
Write-Host "  Keycloak        : http://localhost:$kc"
if (-not $NoImaging) { Write-Host "  Orthanc / OHIF  : http://127.0.0.1:$orthanc/ohif/viewer" }
Write-Host "Comptes fictifs : dr.martin, dr.nguyen, chercheur.demo, admin.demo (mot de passe EZARIA_DEMO_PASSWORD dans .env)"
