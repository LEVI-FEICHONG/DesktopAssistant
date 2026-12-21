param([switch]$MenuConfig)
$ErrorActionPreference = "Stop"
Push-Location $PSScriptRoot
try {
    if (-not (Get-Command idf.py -ErrorAction SilentlyContinue)) {
        throw "Open ESP-IDF 5.5.7 PowerShell first."
    }
    $version = & idf.py --version
    if ($LASTEXITCODE -ne 0 -or "$version" -notmatch "v5\.5\.7") {
        throw "The supported baseline for this project is ESP-IDF v5.5.7."
    }
    if (-not (Test-Path sdkconfig)) {
        & idf.py set-target esp32p4
        if ($LASTEXITCODE -ne 0) { throw "Set target failed." }
    }
    if ($MenuConfig) {
        & idf.py menuconfig
        if ($LASTEXITCODE -ne 0) { throw "Menuconfig failed." }
    }
    & idf.py build
    if ($LASTEXITCODE -ne 0) { throw "Build failed." }
    Write-Host "Build completed. No device was flashed."
} finally {
    Pop-Location
}
