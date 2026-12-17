# Project-local activation script for Mini-Datadog (PowerShell)
# Sets session-only Go caches and activates the local Python .venv without modifying global environment variables.

$ProjectRoot = Split-Path -Parent $PSScriptRoot

$env:GOCACHE = Join-Path $ProjectRoot ".cache\go-build"
$env:GOMODCACHE = Join-Path $ProjectRoot ".deps\go-mod"

if (-not (Get-Command go -ErrorAction SilentlyContinue)) {
    $DefaultGoBin = "C:\Program Files\Go\bin"
    if (Test-Path (Join-Path $DefaultGoBin "go.exe")) {
        $env:PATH = "$DefaultGoBin;$env:PATH"
    }
}

$VenvActivate = Join-Path $ProjectRoot ".venv\Scripts\Activate.ps1"
if (Test-Path $VenvActivate) {
    . $VenvActivate
}

Write-Host "[mini-datadog] Session environment configured:"
Write-Host "  ProjectRoot = $ProjectRoot"
Write-Host "  GOCACHE     = $env:GOCACHE"
Write-Host "  GOMODCACHE  = $env:GOMODCACHE"
if (Get-Command go -ErrorAction SilentlyContinue) {
    Write-Host "  Go          = $(go version)"
} else {
    Write-Warning "Go binary not found on PATH."
}
