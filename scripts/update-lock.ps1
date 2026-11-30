<#
.SYNOPSIS
    Regenerează requirements.lock din dependențele declarate în pyproject.toml.

.DESCRIPTION
    Creează un mediu Python temporar, instalează exact dependențele de producție
    din pyproject.toml și scrie lista completă (inclusiv tranzitive) în
    requirements.lock. Rulați după ce modificați [project].dependencies.
#>
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$root = Split-Path $PSScriptRoot -Parent
$python = Join-Path $root '.venv\Scripts\python.exe'
$tmp = Join-Path ([IO.Path]::GetTempPath()) ("taskpilot-lock-" + [guid]::NewGuid().ToString('N'))

try {
    & $python -m venv $tmp
    $deps = & $python -c "import tomllib;print('\n'.join(tomllib.load(open(r'$root\pyproject.toml','rb'))['project']['dependencies']))"
    $req = Join-Path $tmp 'req.txt'
    [IO.File]::WriteAllLines($req, [string[]]$deps)
    & "$tmp\Scripts\python.exe" -m pip install --disable-pip-version-check -q -r $req
    if ($LASTEXITCODE -ne 0) { throw 'pip install a eșuat.' }
    $freeze = & "$tmp\Scripts\python.exe" -m pip freeze --exclude pip | Sort-Object
    $antet = @(
        '# Generat automat - NU editați manual. Regenerare: scripts/update-lock.ps1',
        '# Lista exactă a pachetelor de producție (directe + tranzitive), folosită la pachetul offline.'
    )
    [IO.File]::WriteAllLines((Join-Path $root 'requirements.lock'), [string[]]($antet + $freeze),
        (New-Object Text.UTF8Encoding($false)))
    Write-Host 'requirements.lock actualizat:' -ForegroundColor Green
    $freeze
}
finally {
    if (Test-Path $tmp) { Remove-Item $tmp -Recurse -Force }
}
