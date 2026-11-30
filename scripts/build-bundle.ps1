<#
.SYNOPSIS
    Construiește pachetul offline TaskPilot-<versiune>.zip (pe laptopul de dezvoltare, cu internet).

.DESCRIPTION
    Conținut:
        app\          codul aplicației (fișierele urmărite de git + cele noi neignorate)
        wheels\       toate pachetele Python din requirements.lock, pentru Windows x64 / Python 3.14
        tools\        nssm.exe (servicii Windows; domeniu public, SHA256 verificat)
        python\       (opțional, -IncludePython) installerul Python oficial
        install.ps1, update.ps1, rollback.ps1, services.ps1, common.ps1
        VERSION, SHA256SUMS.txt

    Rezultatul: dist\TaskPilot-<versiune>.zip - se copiază pe serverul offline.

.EXAMPLE
    .\scripts\build-bundle.ps1
    .\scripts\build-bundle.ps1 -IncludePython
#>
param(
    [switch]$IncludePython,
    [switch]$AllowDirty
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$root = Split-Path $PSScriptRoot -Parent
$python = Join-Path $root '.venv\Scripts\python.exe'
$cache = Join-Path $root '.cache'
$nssmZip = Join-Path $cache 'nssm-2.24.zip'
$nssmUrl = 'https://nssm.cc/release/nssm-2.24.zip'
$nssmSha256 = '727d1e42275c605e0f04aba98095c38a8e1e46def453cdffce42869428aa6743'

function Step([string]$m) { Write-Host "==> $m" -ForegroundColor Cyan }
function Run([string]$exe, [string[]]$a) {
    & $exe @a
    if ($LASTEXITCODE -ne 0) { throw "Eșuat ($LASTEXITCODE): $exe $($a -join ' ')" }
}

Push-Location $root
try {
    $versiune = (& $python -c "import tomllib;print(tomllib.load(open('pyproject.toml','rb'))['project']['version'])").Trim()
    $pyVer = (& $python -c "import sys;print(f'{sys.version_info[0]}.{sys.version_info[1]}')").Trim()
    $pyFull = (& $python -c "import platform;print(platform.python_version())").Trim()
    $nume = "TaskPilot-$versiune"
    $out = Join-Path $root "dist\$nume"
    Write-Host "Pachet $nume (Python $pyFull)" -ForegroundColor White

    Step 'Verificări'
    # Fișierele neurmărite de git nu contează: ele nu intră în pachet (vezi mai jos).
    $murdar = git status --porcelain --untracked-files=no
    if ($murdar -and -not $AllowDirty) {
        throw 'Există modificări necomise. Faceți commit (pachetul trebuie să corespundă unui commit) sau folosiți -AllowDirty.'
    }
    Run $python @('-m', 'ruff', 'check', '.')
    Run $python @('-m', 'pytest', '-q')
    Run $python @('manage.py', 'makemigrations', '--check', '--dry-run')

    Step 'Curățare dist'
    if (Test-Path $out) { Remove-Item $out -Recurse -Force }
    New-Item -ItemType Directory -Force "$out\app", "$out\wheels", "$out\tools", $cache | Out-Null

    Step 'Cod aplicație'
    $exclus = '^(scripts/|deploy/|\.github/|\.pre-commit-config\.yaml$|\.editorconfig$|\.python-version$|\.gitignore$)'
    # Pachet normal = exact fișierele din commit. Cu -AllowDirty (teste) intră și fișierele noi necomise.
    $lista = if ($AllowDirty) { git ls-files --cached --others --exclude-standard } else { git ls-files --cached }
    $fisiere = $lista | Where-Object { $_ -notmatch $exclus }
    foreach ($f in $fisiere) {
        if (-not (Test-Path $f -PathType Leaf)) { continue }   # șters local, încă în index
        $dest = Join-Path "$out\app" $f
        New-Item -ItemType Directory -Force (Split-Path $dest -Parent) | Out-Null
        Copy-Item $f $dest
    }
    Write-Host "    $(@($fisiere).Count) fișiere"

    Step "Pachete Python (wheels pentru Windows x64, Python $pyVer)"
    Run $python @('-m', 'pip', 'download', '--disable-pip-version-check', '-q',
        '-r', 'requirements.lock', '-d', "$out\wheels",
        '--only-binary=:all:', '--platform', 'win_amd64',
        '--python-version', $pyVer, '--implementation', 'cp')
    Write-Host "    $((Get-ChildItem "$out\wheels").Count) pachete"

    Step 'NSSM'
    if (-not (Test-Path $nssmZip)) { Invoke-WebRequest $nssmUrl -OutFile $nssmZip -UseBasicParsing }
    if ((Get-FileHash $nssmZip -Algorithm SHA256).Hash.ToLower() -ne $nssmSha256) {
        Remove-Item $nssmZip
        throw 'SHA256 greșit pentru nssm-2.24.zip (descărcare coruptă sau modificată).'
    }
    $tmp = Join-Path $cache 'nssm'
    if (Test-Path $tmp) { Remove-Item $tmp -Recurse -Force }
    Expand-Archive $nssmZip $tmp
    Copy-Item "$tmp\nssm-2.24\win64\nssm.exe" "$out\tools\nssm.exe"

    if ($IncludePython) {
        Step "Installer Python $pyFull"
        $exe = "python-$pyFull-amd64.exe"
        $local = Join-Path $cache $exe
        if (-not (Test-Path $local)) {
            Invoke-WebRequest "https://www.python.org/ftp/python/$pyFull/$exe" -OutFile $local -UseBasicParsing
        }
        New-Item -ItemType Directory -Force "$out\python" | Out-Null
        Copy-Item $local "$out\python\"
    }

    Step 'Scripturi de instalare'
    Copy-Item "deploy\windows\*.ps1" $out
    [IO.File]::WriteAllText("$out\VERSION", $versiune)

    Step 'Sume de control'
    $linii = Get-ChildItem $out -Recurse -File | Where-Object { $_.Name -ne 'SHA256SUMS.txt' } | ForEach-Object {
        $rel = $_.FullName.Substring($out.Length + 1)
        "$((Get-FileHash $_.FullName -Algorithm SHA256).Hash.ToLower()) *$rel"
    }
    [IO.File]::WriteAllLines("$out\SHA256SUMS.txt", [string[]]$linii, (New-Object Text.UTF8Encoding($false)))

    Step 'Arhivă'
    $zip = "$out.zip"
    if (Test-Path $zip) { Remove-Item $zip }
    Compress-Archive -Path $out -DestinationPath $zip -CompressionLevel Optimal
    $mb = [math]::Round((Get-Item $zip).Length / 1MB, 1)
    Write-Host ''
    Write-Host "Gata: $zip ($mb MB)" -ForegroundColor Green
    Write-Host 'Pe server: dezarhivați, apoi rulați install.ps1 (prima dată) sau update.ps1.' -ForegroundColor Green
}
finally {
    Pop-Location
}
