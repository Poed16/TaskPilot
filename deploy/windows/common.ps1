# Funcții comune pentru install.ps1 / update.ps1 / rollback.ps1 / services.ps1.
# Compatibil Windows PowerShell 5.1. Se încarcă cu: . "$PSScriptRoot\common.ps1"

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$Script:ServiceWeb = 'TaskPilot-Web'
$Script:ServiceWorker = 'TaskPilot-Notificari'
$Script:PythonVersionCeruta = '3.14'

function Write-Pas([string]$Mesaj) {
    Write-Host ''
    Write-Host "==> $Mesaj" -ForegroundColor Cyan
}

function Write-Ok([string]$Mesaj) { Write-Host "    $Mesaj" -ForegroundColor Green }
function Write-Atentie([string]$Mesaj) { Write-Host "    $Mesaj" -ForegroundColor Yellow }

function Assert-Admin {
    $id = [Security.Principal.WindowsIdentity]::GetCurrent()
    $p = New-Object Security.Principal.WindowsPrincipal($id)
    if (-not $p.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        throw 'Rulați PowerShell ca Administrator (serviciile Windows necesită drepturi de administrator).'
    }
}

# Rulează un program extern și oprește scriptul dacă iese cu eroare.
# -Liniste: ascunde ieșirea (ex. NSSM, care scrie UTF-16) și o afișează doar la eroare.
function Invoke-Extern {
    param([Parameter(Mandatory)][string]$Program, [string[]]$Argumente = @(), [switch]$Liniste)
    if ($Liniste) {
        $iesire = (& $Program @Argumente 2>&1 | Out-String) -replace "`0", ''
    } else {
        & $Program @Argumente
    }
    if ($LASTEXITCODE -ne 0) {
        if ($Liniste -and $iesire.Trim()) { Write-Host $iesire.Trim() -ForegroundColor Red }
        throw "Comanda a eșuat (cod $LASTEXITCODE): $Program $($Argumente -join ' ')"
    }
}

function Get-Cai([string]$InstallDir) {
    [pscustomobject]@{
        Root     = $InstallDir
        App      = Join-Path $InstallDir 'app'
        AppNou   = Join-Path $InstallDir 'app.new'
        AppVechi = Join-Path $InstallDir 'app.previous'
        Venv     = Join-Path $InstallDir 'venv'
        Python   = Join-Path $InstallDir 'venv\Scripts\python.exe'
        Wheels   = Join-Path $InstallDir 'wheels'
        Tools    = Join-Path $InstallDir 'tools'
        Nssm     = Join-Path $InstallDir 'tools\nssm.exe'
        Shared   = Join-Path $InstallDir 'shared'
        EnvFile  = Join-Path $InstallDir 'shared\.env'
        Logs     = Join-Path $InstallDir 'shared\logs'
        Config   = Join-Path $InstallDir 'shared\deploy.json'
    }
}

function Read-DeployConfig($Cai) {
    if (-not (Test-Path $Cai.Config)) {
        throw "Lipsește $($Cai.Config). Instalați întâi cu install.ps1."
    }
    Get-Content $Cai.Config -Raw | ConvertFrom-Json
}

function Save-DeployConfig($Cai, $Config) {
    $json = $Config | ConvertTo-Json
    [IO.File]::WriteAllText($Cai.Config, $json, (New-Object Text.UTF8Encoding($false)))
}

# Variabilele de mediu cu care rulează manage.py (aceleași ca la servicii).
function Set-MediuDjango($Cai) {
    $env:DJANGO_SETTINGS_MODULE = 'config.settings.prod'
    $env:TASKPILOT_ENV_FILE = $Cai.EnvFile
    $env:PYTHONUTF8 = '1'
    $env:PYTHONUNBUFFERED = '1'
}

function Invoke-Manage($Cai, [string]$AppDir, [string[]]$Argumente) {
    Set-MediuDjango $Cai
    Push-Location $AppDir
    try { Invoke-Extern $Cai.Python (@('manage.py') + $Argumente) }
    finally { Pop-Location }
}

function Install-Pachete($Cai, [string]$AppDir) {
    Invoke-Extern $Cai.Python @('-m', 'pip', 'install', '--no-index', '--find-links', $Cai.Wheels,
        '--disable-pip-version-check', '-q', '-r', (Join-Path $AppDir 'requirements.lock'))
}

# Verifică sumele SHA256 ale pachetului offline (fișierul SHA256SUMS.txt din pachet).
function Test-Pachet([string]$BundleDir) {
    $lista = Join-Path $BundleDir 'SHA256SUMS.txt'
    if (-not (Test-Path $lista)) { throw 'Pachetul nu conține SHA256SUMS.txt.' }
    $gresite = 0
    foreach ($linie in Get-Content $lista) {
        if (-not $linie.Trim()) { continue }
        $hash, $rel = $linie -split '\s+\*?', 2
        $cale = Join-Path $BundleDir $rel
        if (-not (Test-Path $cale)) { Write-Atentie "Lipsește: $rel"; $gresite++; continue }
        if ((Get-FileHash -Algorithm SHA256 $cale).Hash.ToLower() -ne $hash.ToLower()) {
            Write-Atentie "Sumă greșită: $rel"; $gresite++
        }
    }
    if ($gresite) { throw "Pachetul este incomplet sau modificat ($gresite fișiere). Copiați-l din nou." }
    Write-Ok 'Pachet verificat (SHA256).'
}

function Wait-Health([string]$Listen, [string]$VersiuneAsteptata, [int]$Secunde = 90) {
    $url = "http://$Listen/health/"
    $limita = (Get-Date).AddSeconds($Secunde)
    while ((Get-Date) -lt $limita) {
        try {
            $r = Invoke-RestMethod -Uri $url -TimeoutSec 5 -UseBasicParsing
            if ($r.status -eq 'ok' -and (-not $VersiuneAsteptata -or $r.version -eq $VersiuneAsteptata)) {
                Write-Ok "Aplicația răspunde: $url (versiunea $($r.version), baza de date OK)"
                return $true
            }
        } catch { }
        Start-Sleep -Seconds 3
    }
    Write-Atentie "Aplicația nu a răspuns corect la $url în $Secunde secunde. Vedeți jurnalele din shared\logs."
    return $false
}

function Get-VersiunePachet([string]$BundleDir) {
    (Get-Content (Join-Path $BundleDir 'VERSION') -Raw).Trim()
}

# Scrie / actualizează o cheie din .env (UTF-8 fără BOM, altfel python-dotenv citește greșit prima cheie).
function Set-CheieEnv([string]$EnvFile, [string]$Cheie, [string]$Valoare) {
    $linii = @()
    if (Test-Path $EnvFile) { $linii = @(Get-Content $EnvFile) }
    $gasit = $false
    $linii = @($linii | ForEach-Object {
        if ($_ -match "^\s*$([regex]::Escape($Cheie))\s*=") { $gasit = $true; "$Cheie=$Valoare" } else { $_ }
    })
    if (-not $gasit) { $linii += "$Cheie=$Valoare" }
    [IO.File]::WriteAllLines($EnvFile, [string[]]$linii, (New-Object Text.UTF8Encoding($false)))
}

function Get-CheieEnv([string]$EnvFile, [string]$Cheie) {
    if (-not (Test-Path $EnvFile)) { return $null }
    foreach ($l in Get-Content $EnvFile) {
        if ($l -match "^\s*$([regex]::Escape($Cheie))\s*=\s*(.*)$") { return $Matches[1].Trim().Trim('"') }
    }
    return $null
}

# Driverele „ODBC Driver NN for SQL Server” instalate (64-bit), cel mai nou primul.
function Get-DrivereOdbcSql {
    $cheie = 'HKLM:\SOFTWARE\ODBC\ODBCINST.INI\ODBC Drivers'
    if (-not (Test-Path $cheie)) { return @() }
    $props = (Get-ItemProperty $cheie).PSObject.Properties |
        Where-Object { $_.Name -match '^ODBC Driver (\d+) for SQL Server$' -and $_.Value -eq 'Installed' }
    @($props | Sort-Object { [int]($_.Name -replace '\D', '') } -Descending | ForEach-Object Name)
}

# Verifică DB_DRIVER din .env față de driverele instalate pe server:
# păstrează valoarea dacă driverul există, altfel alege cel mai nou driver instalat.
function Assert-DriverOdbc($Cai) {
    # @(...) obligatoriu: cu un singur driver, PowerShell ar întoarce un șir, nu o listă.
    $instalate = @(Get-DrivereOdbcSql)
    if (-not $instalate) {
        throw ('Pe server nu este instalat niciun "ODBC Driver for SQL Server" (17 sau 18, x64). ' +
            'Instalați msodbcsql.msi (Microsoft ODBC Driver 18 for SQL Server, x64) și rulați din nou.')
    }
    $configurat = Get-CheieEnv $Cai.EnvFile 'DB_DRIVER'
    if ($configurat -and ($instalate -contains $configurat)) {
        Write-Ok "Driver ODBC: $configurat (instalate: $($instalate -join ', '))"
        return
    }
    Set-CheieEnv $Cai.EnvFile 'DB_DRIVER' $instalate[0]
    if ($configurat) {
        Write-Atentie "DB_DRIVER='$configurat' nu este instalat; folosesc '$($instalate[0])'."
    } else {
        Write-Ok "Driver ODBC: $($instalate[0]) (setat în .env)"
    }
}

function New-SecretKey {
    $bytes = New-Object byte[] 48
    [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    ([Convert]::ToBase64String($bytes) -replace '[+/=]', 'x')
}

# nssm.exe e procesul gazdă al serviciilor: se înlocuiește doar dacă diferă și cu serviciile oprite.
function Update-Nssm([string]$BundleDir, $Cai) {
    $nou = Join-Path $BundleDir 'tools\nssm.exe'
    if ((Test-Path $Cai.Nssm) -and
        (Get-FileHash $nou -Algorithm SHA256).Hash -eq (Get-FileHash $Cai.Nssm -Algorithm SHA256).Hash) {
        return
    }
    Copy-Item $nou $Cai.Tools -Force
    Write-Ok 'nssm.exe actualizat.'
}

function Stop-ServiciiTaskPilot {
    foreach ($s in @($Script:ServiceWorker, $Script:ServiceWeb)) {
        $svc = Get-Service -Name $s -ErrorAction SilentlyContinue
        if ($svc -and $svc.Status -ne 'Stopped') {
            Stop-Service -Name $s -Force -WarningAction SilentlyContinue
            $svc.WaitForStatus('Stopped', [TimeSpan]::FromSeconds(60))
            Write-Ok "Oprit: $s"
        }
    }
}

# Pornește ambele servicii chiar dacă unul eșuează; întoarce $false dacă vreunul nu a pornit.
# Cauza se vede în jurnalul serviciului (shared\logs\<serviciu>.log).
function Start-ServiciiTaskPilot {
    $toate = $true
    foreach ($s in @($Script:ServiceWeb, $Script:ServiceWorker)) {
        if (-not (Get-Service -Name $s -ErrorAction SilentlyContinue)) { continue }
        try {
            Start-Service -Name $s -WarningAction SilentlyContinue -ErrorAction Stop
            Write-Ok "Pornit: $s"
        } catch {
            Write-Atentie "NU a pornit: $s - vedeți shared\logs\$s.log"
            $toate = $false
        }
    }
    return $toate
}
