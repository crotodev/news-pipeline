#requires -Version 7.4
[CmdletBinding()]
param(
    [Parameter(Mandatory)][ValidatePattern('^[a-z0-9][a-z0-9_-]*$')][string]$Project,
    [Parameter(Mandatory)][ValidatePattern('^[a-z][a-z0-9_]{0,62}$')][string]$Database,
    [Parameter(Mandatory)][ValidatePattern('^[a-z][a-z0-9_]{0,62}$')][string]$DatabaseUser,
    [Parameter(Mandatory)][string]$Archive
)
$ErrorActionPreference = 'Stop'
. "$PSScriptRoot/postgres-archive.ps1"
$path = Get-AnalyticsArchivePath $Archive
if (Test-Path -LiteralPath $path) { throw "Archive already exists: $path" }
$container = Get-AnalyticsDatabaseContainer $Project
Write-Host "Backup project=$Project container=$container database=$Database archive=$path"
# The unique sibling prevents a partial dump from appearing at the requested path.
$temp = "$path.$([guid]::NewGuid().ToString('N')).partial"
try {
    docker exec $container pg_dump --format=custom --no-owner --no-acl -U $DatabaseUser -d $Database > $temp
    if ($LASTEXITCODE) { throw 'pg_dump failed' }
    [IO.File]::Move($temp, $path)
    Get-FileHash -LiteralPath $path -Algorithm SHA256
} finally {
    if (Test-Path -LiteralPath $temp) { Remove-Item -LiteralPath $temp }
}
