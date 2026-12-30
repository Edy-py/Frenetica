# Define as senhas novas do portal. Uso, na raiz do projeto:
#   powershell -ExecutionPolicy Bypass -File .\trocar-senhas.ps1
$ErrorActionPreference = 'Stop'
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'

if (-not (Test-Path $python)) {
    Write-Host 'Preparando o ambiente (só na primeira vez)...'
    python -m venv (Join-Path $PSScriptRoot '.venv')
    if ($LASTEXITCODE -ne 0) { throw 'Não foi possível criar o ambiente. O Python está instalado?' }
}
& $python -m pip install --quiet --disable-pip-version-check 'bcrypt>=4.0'
if ($LASTEXITCODE -ne 0) { throw 'Não foi possível instalar o bcrypt. Verifique a internet.' }

& $python (Join-Path $PSScriptRoot 'site_vendas\configurar_senhas.py')
exit $LASTEXITCODE
