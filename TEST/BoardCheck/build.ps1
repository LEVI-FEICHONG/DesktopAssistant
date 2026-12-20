# ESP-IDF 5.5.7. This script never opens a serial port.
$ErrorActionPreference = "Stop"
if (-not $env:IDF_PATH) { throw "Open ESP-IDF 5.5.7 PowerShell first." }
Push-Location $PSScriptRoot
$previous = $env:IDF_COMPONENT_MANAGER
try {
    $env:IDF_COMPONENT_MANAGER = "0"
    & python "$env:IDF_PATH/tools/idf.py" build
    if ($LASTEXITCODE -ne 0) { throw "DeskHW build failed." }
    & python .\check.py --verify
    if ($LASTEXITCODE -ne 0) { throw "DeskHW validation failed." }
} finally {
    $env:IDF_COMPONENT_MANAGER = $previous
    Pop-Location
}
