[CmdletBinding()]
param(
    [string]$Version = "b11852",
    [string]$Dest = ""
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
if (-not $Dest) {
    $Dest = Join-Path $Root "vendor"
}
New-Item -ItemType Directory -Force -Path $Dest | Out-Null

$Targets = @(
    @{
        Name   = "llama-vulkan"
        Asset  = "llama-$Version-bin-win-vulkan-x64.zip"
        Sha256 = "f42038520333e60abe42fdefb8cb5c0f0161f51b0962a05bc101a4200fcc5d7a"
    },
    @{
        Name   = "llama-cpu"
        Asset  = "llama-$Version-bin-win-cpu-x64.zip"
        Sha256 = "89d28c3d7d810a57524f4c9b13397b2485cbe32937fb302c09c1b04d2a6b3e06"
    }
)

$BaseUrl = "https://github.com/ggml-org/llama.cpp/releases/download/$Version"

foreach ($target in $Targets) {
    $Dir = Join-Path $Dest $target.Name
    $Stamp = Join-Path $Dir ".version"
    $StampValue = "$Version $($target.Sha256)"

    if ((Test-Path $Stamp) -and ((Get-Content $Stamp -Raw).Trim() -eq $StampValue)) {
        Write-Host "Using cached $($target.Name) ($Version)"
        continue
    }

    $Zip = Join-Path $env:TEMP $target.Asset
    Write-Host "Downloading $($target.Asset)..."
    Invoke-WebRequest -Uri "$BaseUrl/$($target.Asset)" -OutFile $Zip -UseBasicParsing

    $Actual = (Get-FileHash $Zip -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($Actual -ne $target.Sha256) {
        throw "Checksum mismatch for $($target.Asset): $Actual"
    }

    if (Test-Path $Dir) {
        Remove-Item -Recurse -Force $Dir
    }
    New-Item -ItemType Directory -Force -Path $Dir | Out-Null
    Expand-Archive -Path $Zip -DestinationPath $Dir -Force
    Remove-Item $Zip -Force

    $Server = Get-ChildItem -Path $Dir -Recurse -Filter "llama-server.exe" |
        Select-Object -First 1
    if (-not $Server) {
        throw "llama-server.exe was not found in $($target.Asset)"
    }
    if ($Server.DirectoryName -ne $Dir) {
        Get-ChildItem -Path $Server.DirectoryName -Force |
            Move-Item -Destination $Dir -Force
    }

    $StampValue | Out-File -Encoding ascii $Stamp
    Write-Host "Installed $($target.Name) ($Version)"
}
