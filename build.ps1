$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot

Write-Host "Instalando/actualizando PyInstaller..."
python -m pip install --upgrade pyinstaller

Write-Host "Compilando WinServiceManager.exe..."
python -m PyInstaller `
    --noconfirm `
    --clean `
    --onefile `
    --windowed `
    --uac-admin `
    --name WinServiceManager `
    app.py

Write-Host ""
Write-Host "Listo: $(Join-Path $PSScriptRoot 'dist\WinServiceManager.exe')"
