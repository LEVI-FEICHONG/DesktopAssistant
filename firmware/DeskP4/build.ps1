param(
    [Parameter(Mandatory=$true)][ValidateSet("pre3","r30","r31")][string]$Revision,
    [string]$Port, [switch]$Flash
)
$ErrorActionPreference = 'Stop'
if (-not $env:IDF_PATH) { throw "Open an ESP-IDF v5.5.4 PowerShell first." }
if ($Flash -and -not $Port) { throw "Specify the P4 UART COM port, for example -Port COM6" }
Push-Location $PSScriptRoot
try {
    $opts = @('-B',"build-$Revision",'-D',"SDKCONFIG=$PSScriptRoot/sdkconfig.$Revision",'-D',"SDKCONFIG_DEFAULTS=sdkconfig.defaults;$Revision.defaults")
    & idf.py @opts build
    if ($LASTEXITCODE -ne 0) { throw "ESP-IDF build failed." }
    if ($Flash) {
        & idf.py @opts -p $Port flash
        if ($LASTEXITCODE -ne 0) { throw "Flash failed. Check COM port, board and chip revision." }
    }
} finally { Pop-Location }
