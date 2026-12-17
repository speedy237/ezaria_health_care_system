<#
.SYNOPSIS
  EZARIA - cree .env a partir de .env.example et genere localement les secrets vides.

.DESCRIPTION
  Idempotent : un .env existant n'est jamais ecrase ; seules les cles secretes encore vides
  (voir `$secretKeys) sont remplies. Les cles absentes du .env existant sont ajoutees depuis .env.example.
  Les valeurs ne sont jamais affichees. .env est ignore par Git.
  Compatible Windows PowerShell 5.1.
#>
[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$scriptDir = if ($PSScriptRoot) { $PSScriptRoot } else { Split-Path -Parent $MyInvocation.MyCommand.Path }
$root = Split-Path -Parent $scriptDir
$example = Join-Path $root '.env.example'
$envFile = Join-Path $root '.env'
$secretKeys = @('POSTGRES_PASSWORD', 'QDRANT_API_KEY', 'KEYCLOAK_ADMIN_PASSWORD', 'OIDC_CLIENT_SECRET',
                'KEYCLOAK_DB_PASSWORD', 'HAPI_DB_PASSWORD', 'EZARIA_DEMO_PASSWORD', 'ORTHANC_PASSWORD', 'WEB_SESSION_SECRET', 'LAB_GATEWAY_CLIENT_SECRET')

function New-Secret([int]$bytes = 48) {
    $buf = New-Object byte[] $bytes
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    $rng.GetBytes($buf)
    $rng.Dispose()
    # Alphabet sur pour URL et .env (pas de caracteres speciaux). 48 octets : 64 caracteres base64,
    # en pratique toujours plus de 40 apres retrait de + / = (avec 32 octets la troncature echouait parfois).
    return (([Convert]::ToBase64String($buf)) -replace '[+/=]', '').Substring(0, 40)
}

if (-not (Test-Path $envFile)) {
    Copy-Item $example $envFile
    Write-Host ".env cree depuis .env.example"
}

# Cle de chiffrement des sessions web (lot 09) : 48 octets aleatoires en base64url.
function New-SessionKey {
    $buf = New-Object byte[] 48
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    $rng.GetBytes($buf)
    $rng.Dispose()
    return ([Convert]::ToBase64String($buf)).TrimEnd('=').Replace('+', '-').Replace('/', '_')
}

$lines = @(Get-Content $envFile)
# Ajoute au .env existant les cles introduites depuis (lots suivants), sans toucher aux autres.
$present = @{}
foreach ($l in $lines) { if ($l -match '^\s*([A-Z0-9_]+)=') { $present[$Matches[1]] = $true } }
foreach ($l in (Get-Content $example)) {
    if ($l -match '^\s*([A-Z0-9_]+)=' -and -not $present.ContainsKey($Matches[1])) { $lines += $l }
}
$filled = @()
$out = foreach ($line in $lines) {
    if ($line -match '^\s*([A-Z0-9_]+)=(.*)$' -and $secretKeys -contains $Matches[1] -and $Matches[2].Trim() -eq '') {
        $key = $Matches[1]
        $filled += $key
        $value = if ($key -eq 'WEB_SESSION_SECRET') { New-SessionKey } else { New-Secret }
        "$key=$value"
    } else { $line }
}
[System.IO.File]::WriteAllLines($envFile, [string[]]$out, (New-Object System.Text.UTF8Encoding($false)))
if ($filled.Count) { Write-Host "Secrets generes localement : $($filled -join ', ') (valeurs non affichees)" }
else { Write-Host "Aucun secret a generer (deja presents)." }
