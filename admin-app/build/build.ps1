param(
    [switch]$SkipTests
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Push-Location $root
try {
    if (-not $SkipTests) {
        python tests\smoke_ui.py
        if ($LASTEXITCODE -ne 0) { throw "UI smoke test failed" }
    }
    python -m PyInstaller --noconfirm --clean build\combustor-admin.spec
    $exe = Join-Path $root "dist\CombustorAdmin\CombustorAdmin.exe"
    if (-not (Test-Path $exe)) { throw "pyinstaller did not produce $exe" }
    Write-Host "Built $exe"
}
finally {
    Pop-Location
}
