<#
.SYNOPSIS
  EZARIA - arrete la pile locale sans rien supprimer (lot 09).
.DESCRIPTION
  « docker compose stop » : conteneurs arretes, volumes et donnees conserves.
  Ce script n'execute jamais « down -v » ni « system prune ».
#>
[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot 'lib-ezaria.ps1')
Set-Location $root
Invoke-Native docker compose --profile core --profile imaging stop
Write-Host 'Pile EZARIA arretee (volumes conserves). Redemarrer avec scripts/start.ps1.'
