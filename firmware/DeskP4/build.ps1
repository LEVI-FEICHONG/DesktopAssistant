param(
    [Parameter(Mandatory=$true)][ValidateSet("pre3","r30","r31")][string]$Revision,
    [string]$Port, [switch]$Flash,
    [ValidateSet(4,16)][int]$FlashSizeMB = 4,
    [ValidateSet('epd','h02')][string]$Display = 'h02'
)
$ErrorActionPreference = 'Stop'
if ($Flash -and -not $PSBoundParameters.ContainsKey('Display')) {
    throw "For flashing, specify the connected panel with -Display h02 or -Display epd."
}
if (-not $env:IDF_PATH) { throw "Open an ESP-IDF v5.5.7 PowerShell first." }
if ($Flash -and -not $Port) { throw "Specify the P4 UART COM port, for example -Port COM6" }
Push-Location $PSScriptRoot
try {
    $revisionName = $Revision.ToLowerInvariant()
    $buildName = $revisionName
    $defaults = "sdkconfig.defaults;$revisionName.defaults"
    if ($FlashSizeMB -eq 16) {
        $buildName += '-16mb'
        $defaults += ';flash16.defaults'
    }
    if ($Display -eq 'h02') {
        $buildName += '-h02'
        $defaults += ';h02.defaults'
    }
    $build = "build-$buildName"
    $idf = Join-Path $env:IDF_PATH 'tools/idf.py'
    $opts = @('-B',$build,'-D',"SDKCONFIG=$PSScriptRoot/sdkconfig.$buildName",'-D',"SDKCONFIG_DEFAULTS=$defaults")
    & python $idf @opts build
    if ($LASTEXITCODE -ne 0) { throw "ESP-IDF build failed." }
    & python tools/verify_build.py $build $revisionName $FlashSizeMB --display $Display.ToLowerInvariant()
    if ($LASTEXITCODE -ne 0) { throw "Build validation failed. No flash writes performed." }
    if ($Flash) {
        & python $idf @opts -p $Port flash
        if ($LASTEXITCODE -ne 0) { throw "Flash failed. Check COM port, board and chip revision." }
    }
} finally { Pop-Location }
