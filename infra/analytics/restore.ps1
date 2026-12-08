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
if ($Project -notmatch '^analytics-restore-[a-z0-9][a-z0-9_-]*$') {
    throw 'An explicitly named isolated restore project (analytics-restore-*) is required'
}
$path = (Resolve-Path -LiteralPath (Get-AnalyticsArchivePath $Archive)).ProviderPath
$container = Get-AnalyticsDatabaseContainer $Project -Isolated
Write-Host "Restore project=$Project container=$container new_database=$Database archive=$path"
$inputFile = [IO.File]::OpenRead($path)
try {
    $header = [byte[]]::new(5)
    if ($inputFile.Read($header, 0, 5) -ne 5 -or [Text.Encoding]::ASCII.GetString($header) -cne 'PGDMP') {
        throw 'Expected a PostgreSQL custom-format archive'
    }
    $inputFile.Position = 0
    docker exec $container createdb -U $DatabaseUser --template=template0 $Database
    if ($LASTEXITCODE) { throw 'Database creation refused (already exists or unavailable)' }
    $start = [Diagnostics.ProcessStartInfo]::new('docker')
    $start.UseShellExecute = $false
    $start.RedirectStandardInput = $true
    foreach ($arg in @('exec','-i',$container,'pg_restore','--exit-on-error','--single-transaction','--no-owner','--no-acl','-U',$DatabaseUser,'-d',$Database)) {
        $start.ArgumentList.Add($arg)
    }
    $proc = [Diagnostics.Process]::Start($start)
    try {
        try { $inputFile.CopyTo($proc.StandardInput.BaseStream) } finally { $proc.StandardInput.Close() }
        $proc.WaitForExit()
        if ($proc.ExitCode) { throw 'Restore failed; the newly created database remains isolated' }
    } finally { $proc.Dispose() }
    Write-Host 'Restored. Reconcile Kafka generation, topic IDs and partition watermarks before starting ingestion.'
} finally { $inputFile.Dispose() }
