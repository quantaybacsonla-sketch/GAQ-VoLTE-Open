param([string]$Python = 'python')
$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    & $Python -m unittest discover -s tests -v
    if ($LASTEXITCODE -ne 0) { throw 'Tests failed.' }
    & $Python -m PyInstaller --noconfirm --clean --onefile --windowed --name 'GAQ VoLTE Open' launcher.py
    if ($LASTEXITCODE -ne 0) { throw 'Build failed; install PyInstaller in the selected Python environment.' }
    Get-Item -LiteralPath (Join-Path $PSScriptRoot 'dist\GAQ VoLTE Open.exe') | Select-Object FullName,Length
} finally { Pop-Location }
