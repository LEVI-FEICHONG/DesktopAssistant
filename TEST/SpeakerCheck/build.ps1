# ESP-IDF 5.5.7. Build and verify only.
$ErrorActionPreference = "Stop"
if (-not $env:IDF_PATH) { throw "Open ESP-IDF 5.5.7 PowerShell first." }
Push-Location $PSScriptRoot
$previous = $env:IDF_COMPONENT_MANAGER
try {
    $env:IDF_COMPONENT_MANAGER = "0"
    & python "$env:IDF_PATH/tools/idf.py" build
    if ($LASTEXITCODE -ne 0) { throw "DeskSpk build failed." }
    & python .\speaker.py --verify
    if ($LASTEXITCODE -ne 0) { throw "DeskSpk verification failed." }
} finally {
    $env:IDF_COMPONENT_MANAGER = $previous
    Pop-Location
}
