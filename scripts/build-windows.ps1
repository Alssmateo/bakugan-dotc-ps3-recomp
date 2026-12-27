#requires -Version 5.1
<#
.SYNOPSIS
    Configures and compiles Bakugan: Defenders of the Core (PS3 Recomp) on Windows x64
    using Visual Studio 2022's clang-cl.exe + Ninja.
#>
[CmdletBinding()]
param(
    [ValidateSet("AUTO", "US", "EU", "SMOKE")]
    [string]$Region = "AUTO",
    [ValidateSet("Release", "RelWithDebInfo", "Debug")]
    [string]$BuildType = "Release",
    [string]$RecompDir = "",
    [string]$SpuDir = "",
    [switch]$Clean
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path

function Import-VsDevEnvironment {
    $vswhere = Join-Path ${env:ProgramFiles(x86)} "Microsoft Visual Studio\Installer\vswhere.exe"
    if (-not (Test-Path $vswhere)) {
        throw "Visual Studio Installer (vswhere.exe) not found. Install Visual Studio 2022 Build Tools with 'Desktop development with C++' and 'C++ Clang Compiler for Windows'."
    }
    $installPath = & $vswhere -latest -products * `
        -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 `
        -property installationPath
    if (-not $installPath) {
        throw "No Visual Studio 2022 installation with C++ x64 build tools found."
    }

    $vcvars = Join-Path $installPath "VC\Auxiliary\Build\vcvars64.bat"
    if (-not (Test-Path $vcvars)) {
        throw "vcvars64.bat not found at $vcvars"
    }

    Write-Host "[build] Loading VS x64 environment from $installPath ..." -ForegroundColor Cyan
    $envDump = & cmd.exe /c "`"$vcvars`" >nul && set"
    foreach ($line in $envDump) {
        if ($line -match "^([^=]+)=(.*)$") {
            [System.Environment]::SetEnvironmentVariable($Matches[1], $Matches[2], "Process")
        }
    }

    $clangCl = Join-Path $installPath "VC\Tools\Llvm\x64\bin\clang-cl.exe"
    if (-not (Test-Path $clangCl)) {
        $fromPath = Get-Command clang-cl.exe -ErrorAction SilentlyContinue
        if ($fromPath) {
            $clangCl = $fromPath.Source
        } else {
            throw "clang-cl.exe not found! Install 'C++ Clang Compiler for Windows' in Visual Studio Installer."
        }
    }
    return $clangCl
}

Push-Location $RepoRoot
try {
    $clangCl = Import-VsDevEnvironment
    $cmakeExe = (Get-Command cmake -ErrorAction Stop).Source
    $ninjaExe = (Get-Command ninja -ErrorAction Stop).Source

    $regionLower = $Region.ToLowerInvariant()
    $buildDir = Join-Path $RepoRoot ("recomp\build-" + $regionLower)
    if ($Clean -and (Test-Path $buildDir)) {
        Write-Host "[build] Removing existing $buildDir ..." -ForegroundColor Yellow
        Remove-Item -Recurse -Force $buildDir
    }

    $cmakeArgs = @(
        "-S", (Join-Path $RepoRoot "recomp"),
        "-B", $buildDir,
        "-G", "Ninja",
        "-DCMAKE_MAKE_PROGRAM=$ninjaExe",
        "-DCMAKE_BUILD_TYPE=$BuildType",
        "-DCMAKE_C_COMPILER=$clangCl",
        "-DCMAKE_CXX_COMPILER=$clangCl",
        "-DDOTC_REGION=$Region",
        "-DPS3RECOMP_DIR=$(Join-Path $RepoRoot 'third_party\ps3recomp')"
    )
    if ($RecompDir) { $cmakeArgs += "-DRECOMP_DIR=$RecompDir" }
    if ($SpuDir)    { $cmakeArgs += "-DSPU_DIR=$SpuDir" }

    Write-Host "[build] Configuring CMake ($Region / $BuildType) ..." -ForegroundColor Cyan
    & $cmakeExe @cmakeArgs
    if ($LASTEXITCODE -ne 0) {
        throw "CMake configure failed with exit code $LASTEXITCODE"
    }

    Write-Host "[build] Compiling with Ninja ..." -ForegroundColor Cyan
    & $ninjaExe -C $buildDir
    if ($LASTEXITCODE -ne 0) {
        throw "Ninja build failed with exit code $LASTEXITCODE"
    }

    Write-Host "`n[build] Build succeeded! Output directory: $buildDir" -ForegroundColor Green
}
finally {
    Pop-Location
}
