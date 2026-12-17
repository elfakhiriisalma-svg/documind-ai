param(
    [string]$NodeExe,
    [string]$PostgresCtl,
    [switch]$WithoutAutomation,
    [switch]$LegacyN8n,
    [switch]$CheckOnly,
    [switch]$SmokeTest
)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $projectRoot
$python = Join-Path $projectRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) {
    throw 'Existing .venv is unavailable. Follow the README dependency setup first.'
}
$launchArguments = @('-m', 'scripts.local_stack')
if ($NodeExe) { $launchArguments += @('--node-exe', $NodeExe) }
if ($PostgresCtl) { $launchArguments += @('--postgres-ctl', $PostgresCtl) }
if ($WithoutAutomation) { $launchArguments += '--without-automation' }
if ($LegacyN8n) { $launchArguments += '--legacy-n8n' }
if ($CheckOnly) { $launchArguments += '--check-only' }
if ($SmokeTest) { $launchArguments += '--smoke-test' }
& $python @launchArguments
exit $LASTEXITCODE
