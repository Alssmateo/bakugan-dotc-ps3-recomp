#requires -Version 5.1
<#
.SYNOPSIS
    Prepares the Windows 10/11 development environment for Bakugan: Defenders of the Core (PS3 Recomp).
.DESCRIPTION
    1. Creates a local Python virtual environment (.venv) if missing.
    2. Clones and detaches the pinned sp00nznet/ps3recomp SDK into third_party/ps3recomp.
    3. Installs Python dependencies required by the ps3recomp analysis and lifting tools.
    4. Runs tools/doctor.py to report toolchain and game-dump readiness.
#>
[CmdletBinding()]
param(
    [switch]$SkipVenv,
    [string]$SdkUrl = ""
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Push-Location $RepoRoot

try {
    $pythonCmd = Get-Command python -ErrorAction SilentlyContinue
    if (-not $pythonCmd) {
        $pythonCmd = Get-Command py -ErrorAction SilentlyContinue
    }
    if (-not $pythonCmd) {
        throw "Python 3.10+ not found. Install Python 3 from https://www.python.org/downloads/ and re-run."
    }

    $pyExe = $pythonCmd.Source
    if (-not $SkipVenv) {
        $venvPy = Join-Path $RepoRoot ".venv\Scripts\python.exe"
        if (-not (Test-Path $venvPy)) {
            Write-Host "[setup] Creating virtual environment in .venv ..." -ForegroundColor Cyan
            & $pyExe -m venv (Join-Path $RepoRoot ".venv")
        }
        $pyExe = $venvPy
    }

    $setupArgs = @("tools/setup_sdk.py", "--install-deps")
    if ($SdkUrl) {
        $setupArgs += @("--url", $SdkUrl)
    }

    Write-Host "[setup] Syncing pinned ps3recomp SDK and installing Python dependencies ..." -ForegroundColor Cyan
    & $pyExe @setupArgs
    if ($LASTEXITCODE -ne 0) {
        throw "setup_sdk.py failed with exit code $LASTEXITCODE"
    }

    Write-Host "`n[setup] Running environment doctor ..." -ForegroundColor Cyan
    & $pyExe "tools/doctor.py"
}
finally {
    Pop-Location
}
