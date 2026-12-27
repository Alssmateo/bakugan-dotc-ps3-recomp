#requires -Version 5.1
<#
.SYNOPSIS
    Analyzes and lifts your decrypted PS3 EBOOT.elf for Bakugan: Defenders of the Core.
#>
[CmdletBinding()]
param(
    [string]$ElfPath = "",
    [ValidateSet("auto", "us", "eu")]
    [string]$Region = "auto",
    [int]$Chunks = 16,
    [string]$CodeEnd = "",
    [switch]$AnalyzeOnly
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Push-Location $RepoRoot

try {
    $venvPy = Join-Path $RepoRoot ".venv\Scripts\python.exe"
    $pyExe = if (Test-Path $venvPy) { $venvPy } else { (Get-Command python -ErrorAction Stop).Source }

    $cmdArgs = @("tools/analyze_and_lift.py", "--region", $Region, "--chunks", "$Chunks")
    if ($ElfPath)   { $cmdArgs += @("--elf", $ElfPath) }
    if ($CodeEnd)   { $cmdArgs += @("--code-end", $CodeEnd) }
    if ($AnalyzeOnly) { $cmdArgs += "--analyze-only" }

    & $pyExe @cmdArgs
    if ($LASTEXITCODE -ne 0) {
        throw "analyze_and_lift.py failed with exit code $LASTEXITCODE"
    }
}
finally {
    Pop-Location
}
