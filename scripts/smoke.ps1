<#
.SYNOPSIS
  EZARIA - recette rapide de la pile demarree (lot 09).
.DESCRIPTION
  Controles reels (aucun resultat simule), statut PASS/FAIL par ligne, code de sortie 1 en cas
  d'echec. -WithLlm ajoute une question au LLM local (30 a 90 s).
#>
[CmdletBinding()]
param([switch]$WithLlm)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot 'lib-ezaria.ps1')
Set-Location $root
$envVars = Read-DotEnv (Join-Path $root '.env')
$api = "http://127.0.0.1:$(Get-Port $envVars 'EZARIA_API_PORT' '8000')"
$web = "http://localhost:$(Get-Port $envVars 'EZARIA_WEB_PORT' '3000')"
$results = New-Object System.Collections.Generic.List[object]

function Check([string]$name, [scriptblock]$test) {
    $t = Get-Date
    try { $detail = & $test; $ok = $true } catch { $detail = $_.Exception.Message; $ok = $false }
    $ms = [math]::Round(((Get-Date) - $t).TotalMilliseconds)
    $results.Add([pscustomobject]@{ Statut = $(if ($ok) { 'PASS' } else { 'FAIL' }); Controle = $name; Ms = $ms; Detail = "$detail" })
}
function Bearer([string]$user) { @{ Authorization = "Bearer $(Get-DemoToken $envVars $user)" } }
function Expect-Status([string]$uri, $headers, [int]$code) {
    try { Invoke-WebRequest -UseBasicParsing -Uri $uri -Headers $headers -TimeoutSec 60 | Out-Null; $got = 200 }
    catch { if ($_.Exception.Response) { $got = [int]$_.Exception.Response.StatusCode } else { throw } }
    if ($got -ne $code) { throw "HTTP $got, attendu $code" }
    "HTTP $got"
}

Check 'API prete (/health/ready)' { (Invoke-RestMethod "$api/health/ready" -TimeoutSec 20).status }
Check 'Statut du pilote affiche' {
    $s = Invoke-RestMethod "$api/api/v1/status" -TimeoutSec 20
    if ($s.pilot_status -ne 'research-pilot-not-a-medical-device') { throw "statut inattendu : $($s.pilot_status)" }
    "version $($s.version)"
}
Check 'Connexion clinicien et patients attribues' {
    $p = Invoke-RestMethod "$api/api/v1/patients" -Headers (Bearer 'dr.martin') -TimeoutSec 60
    if ($p.patients.Count -lt 1) { throw 'aucun patient attribue (lancer scripts/seed.ps1)' }
    if (@($p.patients | Where-Object { -not $_.synthetic }).Count) { throw 'patient non synthetique' }
    "$($p.patients.Count) patients synthetiques"
}
Check 'Chronologie FHIR d''un patient' {
    $pid0 = (Invoke-RestMethod "$api/api/v1/patients" -Headers (Bearer 'dr.martin')).patients[0].id
    $t = Invoke-RestMethod "$api/api/v1/patients/$pid0/timeline?limit=5" -Headers (Bearer 'dr.martin') -TimeoutSec 120
    "$($t.total) evenements"
}
Check 'RBAC : chercheur refuse sur les dossiers' { Expect-Status "$api/api/v1/patients" (Bearer 'chercheur.demo') 403 }
Check 'Sans jeton : 401' { Expect-Status "$api/api/v1/patients" @{} 401 }
Check 'Recherche documentaire citee' {
    $body = @{ query = 'aromatase inhibitor' } | ConvertTo-Json
    $r = Invoke-RestMethod -Method Post "$api/api/v1/search" -Headers (Bearer 'chercheur.demo') -ContentType 'application/json' -Body $body -TimeoutSec 180
    if ($r.results.Count -lt 1) { throw 'aucun resultat' }
    "$($r.results.Count) resultats, 1er : $($r.results[0].citation.chunk_id)"
}
Check 'Imagerie (etudes Orthanc)' {
    $i = Invoke-RestMethod "$api/api/v1/imaging/studies" -Headers (Bearer 'chercheur.demo') -TimeoutSec 60
    "$(@($i.studies).Count) etudes"
}
Check 'Interface web : redirection vers la connexion' {
    $r = Invoke-WebRequest -UseBasicParsing "$web/fr" -MaximumRedirection 0 -ErrorAction SilentlyContinue
    if ($r.StatusCode -ne 307 -or $r.Headers.Location -notmatch '/fr/login') { throw "HTTP $($r.StatusCode) vers $($r.Headers.Location)" }
    "HTTP 307 -> $($r.Headers.Location)"
}
Check 'Interface web : manifeste PWA' { (Invoke-RestMethod "$web/manifest.webmanifest" -TimeoutSec 20).name }
if ($WithLlm) {
    Check 'Assistant : reponse citee ou abstention (LLM local)' {
        $body = @{ question = 'What are the bone effects of aromatase inhibitors?' } | ConvertTo-Json
        $r = Invoke-RestMethod -Method Post "$api/api/v1/ask" -Headers (Bearer 'chercheur.demo') -ContentType 'application/json' -Body $body -TimeoutSec 240
        "$($r.answer_type), generation $($r.generation.status)"
    }
}

$results | Format-Table -AutoSize -Wrap
$fail = @($results | Where-Object Statut -eq 'FAIL').Count
Write-Host "$($results.Count - $fail) PASS, $fail FAIL"
if ($fail) { exit 1 }
