# Shared by the explicit backup and isolated restore entry points.
function Get-AnalyticsDatabaseContainer([string]$Project, [switch]$Isolated) {
    $services = @(docker ps --filter "label=com.docker.compose.project=$Project" --format '{{.ID}} {{.Label "com.docker.compose.service"}}')
    if ($LASTEXITCODE) { throw 'Cannot inspect Docker project' }
    $databases = @($services | Where-Object { $_ -match '^[a-f0-9]+ (postgres|analytics-db)$' })
    if ($databases.Count -ne 1) { throw "Expected exactly one running PostgreSQL container in $Project" }
    if ($Isolated -and @($services | Where-Object { $_ -notmatch '^[a-f0-9]+ (postgres|analytics-db|kafka)$' }).Count) {
        throw 'Stop application services before restoring into the isolated project'
    }
    return $databases[0].Split(' ')[0]
}

function Get-AnalyticsArchivePath([string]$Archive) {
    if (-not [IO.Path]::IsPathFullyQualified($Archive)) { throw 'Archive must have an absolute path' }
    $full = [IO.Path]::GetFullPath($Archive)
    $parent = (Resolve-Path -LiteralPath ([IO.Path]::GetDirectoryName($full)) -ErrorAction Stop).ProviderPath
    return [IO.Path]::Combine($parent, [IO.Path]::GetFileName($full))
}
