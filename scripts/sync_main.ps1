<#
.SYNOPSIS
    Sync the complete project from `full-project` onto `main` so you can work directly on `main`.
#>

$ErrorActionPreference = "Stop"

$gitCmd = (Get-Command git -ErrorAction SilentlyContinue).Source
if (-not $gitCmd) {
    $fallback = "C:\Program Files\Git\cmd\git.exe"
    if (Test-Path $fallback) {
        $gitCmd = $fallback
    } else {
        throw "Git executable not found. Please install Git or add it to PATH."
    }
}

$repoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $repoRoot

Write-Host "Switching to main branch..." -ForegroundColor Cyan
& $gitCmd checkout main

$hasOrigin = (& $gitCmd remote) -contains "origin"
if ($hasOrigin) {
    Write-Host "Pulling latest origin/main..." -ForegroundColor Cyan
    & $gitCmd pull origin main
}

Write-Host "Syncing all project files from full-project..." -ForegroundColor Cyan
& $gitCmd checkout full-project -- .

# Keep automation stopped so scheduled workflows will not overwrite future edits
$progressFile = Join-Path $repoRoot ".github\progress.json"
if (Test-Path $progressFile) {
    $state = Get-Content $progressFile -Raw | ConvertFrom-Json
    $state.next_day = [int]$state.max_days + 1
    $state.completed = $true
    $state | ConvertTo-Json -Depth 10 | Set-Content -Path $progressFile -Encoding UTF8
}

& $gitCmd add -A
& $gitCmd diff --cached --quiet
if ($LASTEXITCODE -eq 0) {
    Write-Host "main is already completely up to date with full-project." -ForegroundColor Green
    exit 0
}

& $gitCmd commit -m "chore: sync full project onto main"
Write-Host "Synced full-project into main cleanly." -ForegroundColor Green
if ($hasOrigin) {
    Write-Host "Run 'git push origin main' to publish updates to GitHub." -ForegroundColor Yellow
}
