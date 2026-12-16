<#
.SYNOPSIS
  EZARIA - verification ou restauration d'une sauvegarde de backup.ps1 (lot 08).

.DESCRIPTION
  Par defaut (-Mode Verify), rien n'est ecrase : la sauvegarde est restauree dans des COPIES
  puis comparee au manifeste :
   - sha256 de chaque fichier ;
   - chaque dump PostgreSQL restaure dans une base restore_check_<base>, comptage exact des lignes ;
   - chaque instantane Qdrant restaure dans une collection restore_check_<col>, comptage des points ;
   - archive Orthanc extraite dans un volume temporaire, comptage des fichiers.
  Les copies sont supprimees a la fin. Code de sortie 0 seulement si tout concorde.

  -Mode Apply restaure sur la pile en place (bases, collections, volume Orthanc) : operation
  destructive, refusee sans -ConfirmOverwrite. Les services api et worker sont arretes pendant
  l'operation puis relances.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$BackupDir,
    [ValidateSet('Verify', 'Apply')][string]$Mode = 'Verify',
    [switch]$ConfirmOverwrite
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot 'lib-backup.ps1')
Set-Location $root
$BackupDir = (Resolve-Path $BackupDir).Path
$manifest = Get-Content (Join-Path $BackupDir 'manifest.json') -Raw | ConvertFrom-Json
$envVars = Read-DotEnv (Join-Path $root '.env')
$q = Get-QdrantContext $envVars
$failures = New-Object System.Collections.Generic.List[string]
function Test-Equal($what, $expected, $actual) {
    $ok = "$expected" -eq "$actual"
    Write-Host ("{0,-6} {1} : attendu {2}, obtenu {3}" -f ($(if ($ok) { 'OK' } else { 'ECART' })), $what, $expected, $actual)
    if (-not $ok) { $failures.Add($what) }
}

if ($Mode -eq 'Apply' -and -not $ConfirmOverwrite) {
    throw 'Mode Apply : ajouter -ConfirmOverwrite (ecrase les bases, collections et le volume Orthanc).'
}

# 1. Integrite des fichiers.
foreach ($p in $manifest.files.PSObject.Properties) {
    $hash = (Get-FileHash (Join-Path $BackupDir $p.Name) -Algorithm SHA256).Hash.ToLower()
    Test-Equal "sha256 $($p.Name)" $p.Value.sha256 $hash
}
if ($failures.Count) { throw 'Fichiers alteres : arret.' }

if ($Mode -eq 'Apply') { Invoke-Native docker compose stop api worker }

# 2. PostgreSQL.
foreach ($p in $manifest.postgres.PSObject.Properties) {
    $db = $p.Name
    $target = if ($Mode -eq 'Verify') { "restore_check_$db" } else { $db }
    Invoke-Native docker compose cp (Join-Path $BackupDir "pg_$db.dump") "postgres:/tmp/restore_$db.dump"
    if ($Mode -eq 'Verify') {
        Invoke-Native docker compose exec -T postgres sh -c "dropdb -U `$POSTGRES_USER --if-exists $target && createdb -U `$POSTGRES_USER $target"
        Invoke-Native docker compose exec -T postgres sh -c "pg_restore -U `$POSTGRES_USER -d $target --no-owner --exit-on-error /tmp/restore_$db.dump"
    } else {
        Invoke-Native docker compose exec -T postgres sh -c "pg_restore -U `$POSTGRES_USER -d $target --clean --if-exists --exit-on-error /tmp/restore_$db.dump"
    }
    Invoke-Native docker compose exec -T postgres rm -f "/tmp/restore_$db.dump"
    Test-Equal "lignes PostgreSQL $db" $p.Value (Get-PgRowCount $target)
    if ($Mode -eq 'Verify') { Invoke-Native docker compose exec -T postgres sh -c "dropdb -U `$POSTGRES_USER $target" }
}

# 3. Qdrant : envoi de l'instantane (curl.exe gere le multipart ; la cle passe par un fichier temporaire).
$hdr = New-TemporaryFile
try {
    Set-Content -Encoding ascii $hdr "api-key: $($q.Headers['api-key'])"
    foreach ($p in $manifest.qdrant.PSObject.Properties) {
        $col = $p.Name
        $target = if ($Mode -eq 'Verify') { "restore_check_$col" } else { $col }
        $snap = Join-Path $BackupDir "qdrant_$col.snapshot"
        Invoke-Native curl.exe -sS -f -o NUL -H "@$hdr" -X POST -F "snapshot=@$snap" "$($q.Url)/collections/$target/snapshots/upload?wait=true&priority=snapshot"
        $n = (Invoke-RestMethod -Uri "$($q.Url)/collections/$target" -Headers $q.Headers).result.points_count
        Test-Equal "points Qdrant $col" $p.Value $n
        if ($Mode -eq 'Verify') { Invoke-RestMethod -Method Delete -Uri "$($q.Url)/collections/$target" -Headers $q.Headers | Out-Null }
    }
} finally { Remove-Item $hdr -Force }

# 4. Orthanc.
if ($null -ne $manifest.orthanc) {
    $vol = if ($Mode -eq 'Verify') { 'ezaria_restore_check_orthanc' } else { 'ezaria_orthancdata' }
    if ($Mode -eq 'Apply') { Invoke-Native docker compose stop orthanc }
    Invoke-Native docker volume create $vol | Out-Null
    $clean = if ($Mode -eq 'Apply') { 'find /data -mindepth 1 -delete && ' } else { '' }
    Invoke-Native docker run --rm -v "${vol}:/data" -v "${BackupDir}:/backup:ro" $HelperImage sh -c "${clean}tar xzf /backup/orthanc.tgz -C /data"
    $count = docker run --rm -v "${vol}:/data:ro" $HelperImage sh -c 'find /data -type f | wc -l'
    Test-Equal 'fichiers Orthanc' $manifest.orthanc ([int]$count)
    if ($Mode -eq 'Verify') { Invoke-Native docker volume rm $vol | Out-Null } else { Invoke-Native docker compose --profile imaging up -d orthanc }
}

if ($Mode -eq 'Apply') { Invoke-Native docker compose --profile core up -d api }
if ($failures.Count) { Write-Host "ECHEC : $($failures.Count) ecart(s)"; exit 1 }
Write-Host "Restauration $Mode : tout concorde."
