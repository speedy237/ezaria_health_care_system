<#
.SYNOPSIS
  EZARIA - audit non destructif de l'environnement Windows (lot 00).

.DESCRIPTION
  Lecture seule : n'installe rien, ne modifie aucune configuration, ne telecharge rien,
  ne demarre ni n'arrete aucun conteneur. Compatible Windows PowerShell 5.1.
  Le rapport JSON est ecrit dans artifacts/audit/ (ignore par Git) et ne contient
  ni nom d'hote, ni nom d'utilisateur, ni numero de serie.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts/audit.ps1
  powershell -ExecutionPolicy Bypass -File scripts/audit.ps1 -OutDir artifacts/audit -Quiet
#>
[CmdletBinding()]
param(
    [string]$OutDir = '',
    [int[]]$Ports = @(3000, 5432, 6333, 6379, 7474, 7687, 8000, 8042, 8080, 8180, 9000, 9001, 11434),
    [switch]$Quiet
)

$ErrorActionPreference = 'Continue'
# En Windows PowerShell 5.1, $PSScriptRoot n'est pas disponible dans les valeurs par defaut des parametres.
$scriptDir = if ($PSScriptRoot) { $PSScriptRoot } else { Split-Path -Parent $MyInvocation.MyCommand.Path }
if (-not $OutDir) { $OutDir = Join-Path (Split-Path -Parent $scriptDir) 'artifacts\audit' }

function Get-ToolInfo {
    param([string]$Name, [string[]]$VersionArgs = @('--version'))
    $cmd = Get-Command $Name -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $cmd) { return [ordered]@{ name = $Name; present = $false; version = $null } }
    $ver = $null
    try {
        $out = & $cmd.Source @VersionArgs 2>&1 | Select-Object -First 1
        $ver = "$out".Trim()
    } catch { $ver = "ERROR: $($_.Exception.Message)" }
    return [ordered]@{ name = $Name; present = $true; version = $ver }
}

function Invoke-Safe {
    param([scriptblock]$Block)
    try { return (& $Block 2>&1 | Out-String).Trim() } catch { return "ERROR: $($_.Exception.Message)" }
}

$os  = Get-CimInstance Win32_OperatingSystem
$cs  = Get-CimInstance Win32_ComputerSystem
$cpu = Get-CimInstance Win32_Processor | Select-Object -First 1

$gpus = @(Get-CimInstance Win32_VideoController | ForEach-Object {
    [ordered]@{ name = $_.Name; driver = $_.DriverVersion }
})

$nvidia = $null
if (Get-Command nvidia-smi -ErrorAction SilentlyContinue) {
    $q = (nvidia-smi --query-gpu=name,memory.total,memory.used,driver_version --format=csv,noheader 2>&1 | Out-String).Trim()
    $cudaLine = (nvidia-smi 2>&1 | Select-String 'CUDA Version' | Select-Object -First 1)
    $cuda = $null
    if ($cudaLine -and ("$cudaLine" -match 'CUDA Version:\s*([0-9.]+)')) { $cuda = $Matches[1] }
    $nvidia = [ordered]@{ query = $q; cuda_driver_api = $cuda }
}

$drives = @(Get-PSDrive -PSProvider FileSystem | Where-Object { $_.Used -ne $null } | ForEach-Object {
    [ordered]@{ drive = $_.Name; used_gb = [math]::Round($_.Used / 1GB, 1); free_gb = [math]::Round($_.Free / 1GB, 1) }
})

$disks = @(Get-PhysicalDisk -ErrorAction SilentlyContinue | ForEach-Object {
    [ordered]@{ media = "$($_.MediaType)"; size_gb = [math]::Round($_.Size / 1GB, 0); bus = "$($_.BusType)" }
})

# WSL : la sortie de wsl.exe est en UTF-16 ; on retire les octets nuls.
$wslStatus = (Invoke-Safe { wsl --status }) -replace "`0", ''
$wslList   = (Invoke-Safe { wsl -l -v }) -replace "`0", ''
$wslConfig = $null
$wslCfgPath = Join-Path $env:USERPROFILE '.wslconfig'
if (Test-Path $wslCfgPath) { $wslConfig = (Get-Content $wslCfgPath | Out-String).Trim() }

$docker = [ordered]@{ client = $null; server = $null; compose = $null; info = $null; runtimes = $null; df = $null; running = $null }
if (Get-Command docker -ErrorAction SilentlyContinue) {
    $docker.client   = Invoke-Safe { docker version --format '{{.Client.Version}}' }
    $docker.server   = Invoke-Safe { docker version --format '{{.Server.Version}} ({{.Server.Platform.Name}})' }
    $docker.compose  = Invoke-Safe { docker compose version --short }
    $docker.info     = Invoke-Safe { docker info --format 'cpus={{.NCPU}} mem_bytes={{.MemTotal}} os={{.OperatingSystem}} storage={{.Driver}}' }
    $rt = Invoke-Safe { docker info --format '{{json .Runtimes}}' }
    $docker.runtimes = @()
    try { $docker.runtimes = @(($rt | ConvertFrom-Json).PSObject.Properties.Name) } catch { $docker.runtimes = @("unparsed") }
    $docker.df       = Invoke-Safe { docker system df }
    $docker.running  = [int](@(docker ps -q 2>$null).Count)
}

$listening = @()
try {
    $lines = netstat -ano -p tcp | Select-String 'LISTENING'
    foreach ($l in $lines) {
        $parts = ("$l".Trim()) -split '\s+'
        $port = [int](($parts[1] -split ':')[-1])
        if ($Ports -contains $port) { $listening += $port }
    }
} catch { }
$portReport = @($Ports | ForEach-Object { [ordered]@{ port = $_; in_use = ($listening -contains $_) } })

$tools = @(
    (Get-ToolInfo git), (Get-ToolInfo gh), (Get-ToolInfo python), (Get-ToolInfo uv),
    (Get-ToolInfo conda), (Get-ToolInfo node), (Get-ToolInfo npm), (Get-ToolInfo pnpm),
    (Get-ToolInfo java @('-version')), (Get-ToolInfo make), (Get-ToolInfo curl.exe),
    (Get-ToolInfo ssh @('-V')), (Get-ToolInfo pwsh), (Get-ToolInfo winget), (Get-ToolInfo choco),
    (Get-ToolInfo trivy), (Get-ToolInfo syft), (Get-ToolInfo ollama), (Get-ToolInfo nvidia-smi @('--version'))
)

$uvPythons = Invoke-Safe { uv python list --only-installed }

$report = [ordered]@{
    schema           = 'ezaria.audit.windows/v1'
    generated_at_utc = (Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ')
    note             = 'Audit en lecture seule. Aucune installation ni modification effectuee.'
    os               = [ordered]@{ caption = $os.Caption; version = $os.Version; build = $os.BuildNumber; arch = $os.OSArchitecture }
    memory           = [ordered]@{ total_gb = [math]::Round($cs.TotalPhysicalMemory / 1GB, 1); free_gb_at_audit = [math]::Round($os.FreePhysicalMemory / 1MB, 1) }
    cpu              = [ordered]@{ name = "$($cpu.Name)".Trim(); cores = $cpu.NumberOfCores; threads = $cpu.NumberOfLogicalProcessors; hypervisor_present = $cs.HypervisorPresent }
    gpus             = $gpus
    nvidia           = $nvidia
    drives           = $drives
    physical_disks   = $disks
    wsl              = [ordered]@{ status = $wslStatus; distributions = $wslList; wslconfig = $wslConfig }
    docker           = $docker
    ports            = $portReport
    tools            = $tools
    uv_pythons       = ($uvPythons -replace [regex]::Escape($env:USERPROFILE), '%USERPROFILE%')
    powershell       = "$($PSVersionTable.PSVersion)"
    execution_policy = "$(Get-ExecutionPolicy)"
}

New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
$stamp = (Get-Date).ToUniversalTime().ToString('yyyyMMddTHHmmssZ')
$outFile = Join-Path $OutDir "env-windows-$stamp.json"
$json = $report | ConvertTo-Json -Depth 6
# Anonymisation defensive : chemins utilisateur et nom d'hote.
$json = $json.Replace(($env:USERPROFILE -replace '\\', '\\'), '%USERPROFILE%')
if ($env:COMPUTERNAME) { $json = $json -replace [regex]::Escape($env:COMPUTERNAME), '<HOST>' }
if ($env:USERNAME)     { $json = $json -replace ('\b' + [regex]::Escape($env:USERNAME) + '\b'), '<USER>' }
[System.IO.File]::WriteAllText($outFile, $json, (New-Object System.Text.UTF8Encoding($false)))

if (-not $Quiet) { $json }
Write-Host "Rapport ecrit : $outFile"
