#requires -Version 5.1
<#
.SYNOPSIS
    Launches the compiled Bakugan: Defenders of the Core native Windows executable
    and captures stdout/stderr to diagnostics/run.log.
#>
[CmdletBinding()]
param(
    [ValidateSet("AUTO", "US", "EU", "SMOKE")]
    [string]$Region = "AUTO",
    [string]$ElfPath = "",
    [switch]$TraceModules,
    [switch]$VerboseHle
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Push-Location $RepoRoot

try {
    $regionLower = $Region.ToLowerInvariant()
    $exeName = switch ($Region) {
        "US"    { "BakuganDotCRecomp-US.exe" }
        "EU"    { "BakuganDotCRecomp-EU.exe" }
        "SMOKE" { "BakuganDotCRecomp-Smoke.exe" }
        default { "BakuganDotCRecomp.exe" }
    }

    $exePath = Join-Path $RepoRoot ("recomp\build-$regionLower\$exeName")
    if (-not (Test-Path $exePath)) {
        throw "Executable not found at $exePath. Build first with: scripts\build-windows.ps1 -Region $Region"
    }

    if (-not $ElfPath) {
        $candidates = @(
            (Join-Path $RepoRoot "game\PS3_GAME\USRDIR\EBOOT.elf"),
            (Join-Path $RepoRoot "game\PS3_GAME\USRDIR\EBOOT.ELF")
        )
        $ElfPath = $candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
    }
    if (-not $ElfPath -or -not (Test-Path $ElfPath)) {
        throw "Decrypted EBOOT.elf not found. Place your disc dump at game\PS3_GAME\USRDIR\EBOOT.elf or pass -ElfPath."
    }

    $diagDir = Join-Path $RepoRoot "diagnostics"
    New-Item -ItemType Directory -Force -Path $diagDir | Out-Null
    $logFile = Join-Path $diagDir "run.log"

    if ($TraceModules) { $env:DOTC_TRACE_MODULES = "1" }
    if ($VerboseHle)   { $env:PS3_VERBOSE = "1" } else { $env:PS3_VERBOSE = "0" }

    Write-Host "[run] Launching $exePath" -ForegroundColor Cyan
    Write-Host "[run] ELF: $ElfPath" -ForegroundColor Cyan
    Write-Host "[run] Log: $logFile" -ForegroundColor Cyan

    & $exePath $ElfPath 2>&1 | Tee-Object -FilePath $logFile
    exit $LASTEXITCODE
}
finally {
    Pop-Location
}
