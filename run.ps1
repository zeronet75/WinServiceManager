$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot

# Preferir pythonw para no dejar una consola abierta. Si no existe, usar python.
$pythonw = Get-Command pythonw.exe -ErrorAction SilentlyContinue
if ($pythonw) {
    & $pythonw.Source (Join-Path $PSScriptRoot "app.py")
} else {
    & python (Join-Path $PSScriptRoot "app.py")
}
