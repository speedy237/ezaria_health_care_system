# Fonctions communes a backup.ps1 et restore.ps1 (Windows PowerShell 5.1). Aucun secret affiche.

$HelperImage = 'postgres:16-alpine@sha256:32d89e53fae4fdd5b1dfc4d5b3bab30ddc63bc11828467ac89f80e4fcb9ae585'

function Invoke-Native {
    # Lance une commande externe et echoue explicitement sur code de sortie non nul.
    $exe, $rest = $args
    & $exe @rest
    if ($LASTEXITCODE -ne 0) { throw "echec ($LASTEXITCODE) : $exe $($rest -join ' ')" }
}

function Read-DotEnv([string]$path) {
    $vars = @{}
    foreach ($line in Get-Content $path) {
        if ($line -match '^\s*([A-Za-z_][A-Za-z0-9_]*)=(.*)$') { $vars[$Matches[1]] = $Matches[2].Trim() }
    }
    return $vars
}

function Get-QdrantContext($envVars) {
    $port = if ($envVars['EZARIA_QDRANT_PORT']) { $envVars['EZARIA_QDRANT_PORT'] } else { '6333' }
    return @{ Url = "http://127.0.0.1:$port"; Headers = @{ 'api-key' = $envVars['QDRANT_API_KEY'] } }
}

# Nombre exact de lignes de toutes les tables utilisateur d'une base (requete unique).
$RowCountSql = "select coalesce(sum((xpath('/row/c/text()', query_to_xml(format('select count(*) as c from %I.%I', table_schema, table_name), false, true, '')))[1]::text::bigint), 0) from information_schema.tables where table_type = 'BASE TABLE' and table_schema not in ('pg_catalog', 'information_schema')"

function Get-PgRowCount([string]$db) {
    # SQL passe par l'entree standard : evite les guillemets imbriques de PowerShell 5.1.
    $n = $RowCountSql | docker compose exec -T postgres sh -c "psql -U `$POSTGRES_USER -d $db -tA -v ON_ERROR_STOP=1"
    if ($LASTEXITCODE -ne 0) { throw "comptage impossible sur $db" }
    return [long]($n | Select-Object -Last 1)
}
