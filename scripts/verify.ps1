# Environment verification script for Mini-Datadog (PowerShell)

$ProjectRoot = Split-Path -Parent $PSScriptRoot
Write-Host "=== Mini-Datadog Environment Verification (Windows) ==="
Write-Host "Project Root : $ProjectRoot"

foreach ($tool in @("go", "python", "git", "curl.exe", "docker", "kubectl", "wsl")) {
    $cmd = Get-Command $tool -ErrorAction SilentlyContinue
    if ($cmd) {
        $ver = switch ($tool) {
            "go"       { & $cmd.Source version }
            "python"   { & $cmd.Source --version }
            "git"      { & $cmd.Source --version }
            "curl.exe" { (& $cmd.Source --version | Select-Object -First 1) }
            "docker"   { & $cmd.Source --version }
            "kubectl"  { & $cmd.Source version --client 2>$null | Select-Object -First 1 }
            "wsl"      { "Available (run 'wsl -l -v' for distros)" }
        }
        Write-Host ("[OK]      {0,-10} -> {1}" -f $tool, $ver)
    } else {
        Write-Host ("[MISSING] {0,-10}" -f $tool)
    }
}

Write-Host ""
Write-Host "=== Project Isolation Checks ==="
Write-Host ("go.mod exists      : {0}" -f (Test-Path (Join-Path $ProjectRoot "go.mod")))
Write-Host (".venv exists       : {0}" -f (Test-Path (Join-Path $ProjectRoot ".venv\Scripts\python.exe")))
Write-Host (".cache/go-build    : {0}" -f (Test-Path (Join-Path $ProjectRoot ".cache\go-build")))
Write-Host (".deps/go-mod       : {0}" -f (Test-Path (Join-Path $ProjectRoot ".deps\go-mod")))
Write-Host ("Session GOCACHE    : {0}" -f $env:GOCACHE)
Write-Host ("Session GOMODCACHE : {0}" -f $env:GOMODCACHE)
