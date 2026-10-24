[CmdletBinding()]
param(
    [string]$Python = "python",
    [switch]$SkipDeps,
    [switch]$Clean
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

$Venv = Join-Path $Root ".venv-build"
$VenvPython = Join-Path $Venv "Scripts\python.exe"

if (-not (Test-Path $VenvPython)) {
    Write-Host "Creating build environment..."
    & $Python -m venv $Venv
}

if (-not $SkipDeps) {
    Write-Host "Installing build dependencies..."
    & $VenvPython -m pip install --upgrade pip
    & $VenvPython -m pip install -r (Join-Path $Root "requirements-build.txt")
}

Write-Host "Fetching pinned llama.cpp binaries..."
& (Join-Path $Root "scripts\fetch_llama.ps1")

Write-Host "Generating icon..."
& $VenvPython (Join-Path $Root "scripts\make_icon.py")

if ($Clean) {
    Remove-Item -Recurse -Force (Join-Path $Root "build") -ErrorAction SilentlyContinue
    Remove-Item -Recurse -Force (Join-Path $Root "dist") -ErrorAction SilentlyContinue
}

Write-Host "Building NSrenFW.exe..."
& $VenvPython -m PyInstaller --noconfirm --clean (Join-Path $Root "NSrenFW.spec")

$Exe = Join-Path $Root "dist\NSrenFW.exe"
if (-not (Test-Path $Exe)) {
    throw "Build failed: $Exe was not created."
}

$Hash = (Get-FileHash $Exe -Algorithm SHA256).Hash.ToLowerInvariant()
"$Hash  NSrenFW.exe" | Out-File -Encoding ascii (Join-Path $Root "dist\NSrenFW.exe.sha256")
$Size = [math]::Round((Get-Item $Exe).Length / 1MB, 1)

Write-Host ""
Write-Host "Built:  $Exe"
Write-Host "Size:   $Size MB"
Write-Host "SHA256: $Hash"
