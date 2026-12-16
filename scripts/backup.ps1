<#
.SYNOPSIS
  EZARIA - sauvegarde locale de l'etat de la pile (lot 08).

.DESCRIPTION
  Cree backups\<horodatage>\ (ignore par Git) avec :
   - pg_<base>.dump   : pg_dump format custom des bases ezaria, hapi et keycloak ;
   - qdrant_<col>.snapshot : instantane de chaque collection Qdrant ;
   - orthanc.tgz      : archive du volume Orthanc (profil imaging, si present) ;
   - manifest.json    : sha256 de chaque fichier et comptes de reference (lignes, points, fichiers).
  Les modeles Ollama ne sont pas sauvegardes (retelechargeables, voir scripts/llm-pull.ps1).
  Ne lit aucun secret a l'ecran ; la sauvegarde contient des donnees synthetiques et des
  radiographies Montgomery : elle reste sur ce poste, hors Git, sans copie externe.
  Compatible Windows PowerShell 5.1. Pile demarree requise (profil core).
#>
[CmdletBinding()]
param(
    [string]$OutRoot = '',
    [string[]]$Databases = @('ezaria', 'hapi', 'keycloak')
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot 'lib-backup.ps1')
Set-Location $root
if (-not $OutRoot) { $OutRoot = Join-Path $root 'backups' }
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$out = Join-Path $OutRoot $stamp
New-Item -ItemType Directory -Force -Path $out | Out-Null
$envVars = Read-DotEnv (Join-Path $root '.env')
$manifest = [ordered]@{ created = (Get-Date).ToString('o'); tool = 'scripts/backup.ps1'; postgres = @{}; qdrant = @{}; orthanc = $null; files = @{} }

# PostgreSQL : dump dans le conteneur puis copie (pas de flux binaire par le pipeline PowerShell).
foreach ($db in $Databases) {
    Write-Host "PostgreSQL : $db"
    $manifest.postgres[$db] = Get-PgRowCount $db   # a sauvegarder pile au repos (pas d'ecriture pendant le dump)
    Invoke-Native docker compose exec -T postgres sh -c "pg_dump -U `$POSTGRES_USER -Fc -d $db -f /tmp/ezaria_$db.dump"
    Invoke-Native docker compose cp "postgres:/tmp/ezaria_$db.dump" (Join-Path $out "pg_$db.dump")
    Invoke-Native docker compose exec -T postgres rm -f "/tmp/ezaria_$db.dump"
}

# Qdrant : instantane par collection via l'API locale (cle lue dans .env, jamais affichee).
$q = Get-QdrantContext $envVars
foreach ($col in (Invoke-RestMethod -Uri "$($q.Url)/collections" -Headers $q.Headers).result.collections.name) {
    Write-Host "Qdrant : $col"
    $snap = (Invoke-RestMethod -Method Post -Uri "$($q.Url)/collections/$col/snapshots?wait=true" -Headers $q.Headers).result.name
    $file = Join-Path $out "qdrant_$col.snapshot"
    Invoke-WebRequest -UseBasicParsing -Uri "$($q.Url)/collections/$col/snapshots/$snap" -Headers $q.Headers -OutFile $file
    Invoke-RestMethod -Method Delete -Uri "$($q.Url)/collections/$col/snapshots/$snap" -Headers $q.Headers | Out-Null
    $manifest.qdrant[$col] = (Invoke-RestMethod -Uri "$($q.Url)/collections/$col" -Headers $q.Headers).result.points_count
}

# Orthanc : archive du volume en lecture seule (image postgres:16-alpine deja presente, contient tar).
$vol = 'ezaria_orthancdata'
if ((docker volume ls --format '{{.Name}}') -contains $vol) {
    Write-Host 'Orthanc : volume'
    $mount = (Resolve-Path $out).Path
    Invoke-Native docker run --rm -v "${vol}:/data:ro" -v "${mount}:/backup" $HelperImage sh -c 'tar czf /backup/orthanc.tgz -C /data . && find /data -type f | wc -l > /backup/orthanc.count'
    $manifest.orthanc = [int](Get-Content (Join-Path $out 'orthanc.count'))
    Remove-Item (Join-Path $out 'orthanc.count')
}

Get-ChildItem $out -File | ForEach-Object {
    $manifest.files[$_.Name] = @{ sha256 = (Get-FileHash $_.FullName -Algorithm SHA256).Hash.ToLower(); bytes = $_.Length }
}
$manifest | ConvertTo-Json -Depth 5 | Set-Content -Encoding utf8 (Join-Path $out 'manifest.json')
$size = [math]::Round(((Get-ChildItem $out -File | Measure-Object Length -Sum).Sum / 1MB), 1)
Write-Host "Sauvegarde terminee : $out ($size Mo)"
