<#
.SYNOPSIS
  EZARIA - installation locale sur PC Windows (lot 09).

.DESCRIPTION
  Etapes, toutes idempotentes :
   1. verifie les prerequis (Docker Desktop et Compose v2, Git, uv ; memoire WSL et disque) ;
   2. cree .env et genere les secrets locaux (scripts/init-env.ps1, valeurs jamais affichees) ;
   3. valide la configuration compose ;
   4. avec -Download seulement : telecharge les modeles verrouilles (embedding, reranker,
      LLM Ministral 3 3B) et, avec -WithImaging, les poids PSPNet et le jeu Montgomery.
      Ces telechargements sont gratuits mais volumineux (environ 5 Go) ; ils ne sont jamais
      lances sans -Download ;
   5. construit les images locales (api, worker, web).
  Ne supprime aucun volume. N'envoie aucune donnee hors du poste.
#>
[CmdletBinding()]
param(
    [switch]$Download,
    [switch]$WithImaging,
    [switch]$SkipBuild
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot 'lib-ezaria.ps1')
Set-Location $root
$t0 = Get-Date

function Step([string]$msg) { Write-Host ""; Write-Host "== $msg" }

Step 'Prerequis'
foreach ($cmd in 'docker', 'git', 'uv') {
    if (-not (Get-Command $cmd -ErrorAction SilentlyContinue)) { throw "$cmd introuvable : installer puis relancer (voir docs/RUNBOOK_LOCAL.md)" }
}
$composeVersion = docker compose version --short
if ($LASTEXITCODE -ne 0) { throw 'Docker Compose v2 indisponible (Docker Desktop demarre ?)' }
$memGb = [math]::Round(([long](docker info --format '{{.MemTotal}}')) / 1GB, 1)
$drive = (Get-Item $root).PSDrive
$freeGb = [math]::Round($drive.Free / 1GB, 1)
Write-Host "Docker Compose $composeVersion ; memoire Docker $memGb Gio ; disque $($drive.Name): libre $freeGb Gio"
if ($memGb -lt 7) { Write-Warning 'Moins de 8 Gio pour Docker : la pile complete (LLM + imagerie) ne tiendra pas (12 Gio conseilles).' }
if ($freeGb -lt 20) { Write-Warning 'Moins de 20 Gio libres : images, modeles et donnees en demandent environ 15.' }

Step 'Secrets locaux (.env)'
& powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'init-env.ps1')
if ($LASTEXITCODE -ne 0) { throw 'init-env.ps1 en echec' }

Step 'Configuration compose'
Invoke-Native docker compose --profile core --profile imaging config --quiet
Write-Host 'compose.yaml valide'

if ($Download) {
    Step 'Modeles verrouilles (embedding, reranker, transcription vocale)'
    Push-Location services/api
    try { Invoke-Native uv run python scripts/fetch_models.py --dest ../../artifacts/models } finally { Pop-Location }
    Step 'LLM local verrouille'
    & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'llm-pull.ps1')
    if ($LASTEXITCODE -ne 0) { throw 'llm-pull.ps1 en echec' }
    if ($WithImaging) {
        Step 'Imagerie : poids PSPNet et jeu Montgomery (usage recherche, non redistribuable)'
        Push-Location pipelines/imaging
        try {
            Invoke-Native uv sync
            Invoke-Native uv run python src/ezaria_img/fetch.py weights ../../artifacts/models/torchxrayvision
            Invoke-Native uv run python src/ezaria_img/fetch.py montgomery ../../data/bronze/imaging/montgomery
        } finally { Pop-Location }
    }
} else {
    $missing = @()
    if (-not (Test-Path 'artifacts/models')) { $missing += 'modeles RAG (artifacts/models)' }
    if ($missing) { Write-Warning "Absent : $($missing -join ', '). Relancer avec -Download (accord sur environ 5 Go de telechargement)." }
}

if (-not $SkipBuild) {
    Step 'Construction des images locales'
    Invoke-Native docker compose --profile core build api worker web voice
}
# Audio de recette (voix Windows SAPI, synthetiques) pour les tests de la dictee : local, gratuit.
& powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'voice-fixtures.ps1')
if ($LASTEXITCODE -ne 0) { Write-Warning 'voice-fixtures.ps1 en echec : tests vocaux ignores.' }

Write-Host ""
Write-Host ("Installation terminee en {0:n0} s. Etape suivante : scripts/start.ps1 puis scripts/seed.ps1" -f ((Get-Date) - $t0).TotalSeconds)
