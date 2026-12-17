<#
.SYNOPSIS
  EZARIA - ajoute a un realm Keycloak deja importe les roles, clients et comptes du fichier
  infra/keycloak/ezaria-realm.json qui lui manquent (lot 06). N'ecrase rien (SKIP).
.DESCRIPTION
  « --import-realm » n'importe qu'a la premiere creation du realm : ce script applique les
  ajouts ulterieurs via l'API d'administration (partialImport, ifResourceExists=SKIP).
  Les variables ${...} du fichier sont remplacees par les valeurs du .env, jamais affichees.
#>
[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot 'lib-ezaria.ps1')
$envVars = Read-DotEnv (Join-Path $root '.env')
$kc = "http://127.0.0.1:$(Get-Port $envVars 'EZARIA_KEYCLOAK_PORT' '8180')"
$adminUser = if ($envVars['KEYCLOAK_ADMIN']) { $envVars['KEYCLOAK_ADMIN'] } else { 'admin' }
$tok = (Invoke-RestMethod -Method Post "$kc/realms/master/protocol/openid-connect/token" -Body @{
    grant_type = 'password'; client_id = 'admin-cli'; username = $adminUser
    password = $envVars['KEYCLOAK_ADMIN_PASSWORD'] }).access_token
$raw = [IO.File]::ReadAllText((Join-Path $root 'infra/keycloak/ezaria-realm.json'), [Text.Encoding]::UTF8)
$raw = [regex]::Replace($raw, '\$\{([A-Z0-9_]+)\}', {
    param($m)
    $v = $envVars[$m.Groups[1].Value]
    if (-not $v) { throw "variable $($m.Groups[1].Value) absente du .env (scripts/init-env.ps1)" }
    return $v
})
$realm = $raw | ConvertFrom-Json
$body = [ordered]@{ ifResourceExists = 'SKIP'; roles = $realm.roles; clients = $realm.clients; users = $realm.users } |
    ConvertTo-Json -Depth 20
$res = Invoke-RestMethod -Method Post "$kc/admin/realms/ezaria/partialImport" -Headers @{ Authorization = "Bearer $tok" } `
    -ContentType 'application/json; charset=utf-8' -Body ([Text.Encoding]::UTF8.GetBytes($body))
Write-Host "Keycloak : $($res.added) ajoute(s), $($res.skipped) deja present(s)"
$res.results | Where-Object { $_.action -eq 'ADDED' } | ForEach-Object { Write-Host "  + $($_.resourceType) $($_.resourceName)" }
