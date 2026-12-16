# Telecharge le LLM verrouille (services/api/models/models.lock.json, role generator) dans le
# service compose "llm" puis verifie son digest. Compatible Windows PowerShell 5.1.
# Usage : powershell -ExecutionPolicy Bypass -File scripts/llm-pull.ps1
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path | Split-Path -Parent
$lock = Get-Content (Join-Path $root 'services/api/models/models.lock.json') -Raw | ConvertFrom-Json
$gen = $lock.models | Where-Object { $_.role -eq 'generator' }
Push-Location $root
try {
    docker compose --profile core up -d llm | Out-Null
    docker compose exec -T llm ollama pull $gen.ollama_tag
    if ($LASTEXITCODE -ne 0) { throw "echec du telechargement de $($gen.ollama_tag)" }
    $port = if ($env:EZARIA_LLM_PORT) { $env:EZARIA_LLM_PORT } else { '11434' }
    $tags = Invoke-RestMethod "http://127.0.0.1:$port/api/tags"
    $m = $tags.models | Where-Object { $_.name -eq $gen.ollama_tag }
    if ($null -eq $m) { throw "modele $($gen.ollama_tag) absent apres telechargement" }
    if ($m.digest -ne $gen.ollama_digest) { throw "digest $($m.digest) different du verrou $($gen.ollama_digest)" }
    Write-Output "OK $($gen.ollama_tag) digest verifie ($($gen.license))"
} finally { Pop-Location }
