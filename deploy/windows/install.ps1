<#
.SYNOPSIS
    Prima instalare TaskPilot pe serverul offline (din pachetul TaskPilot-<versiune>.zip).

.DESCRIPTION
    Creează structura:
        <InstallDir>\app            codul aplicației (înlocuit la fiecare actualizare)
        <InstallDir>\venv           mediul Python
        <InstallDir>\wheels         pachetele Python offline (se acumulează, pentru rollback)
        <InstallDir>\tools\nssm.exe administrarea serviciilor
        <InstallDir>\shared\.env    configurația (NU se atinge la actualizări)
        <InstallDir>\shared\logs    jurnale

    Baza de date existentă se păstrează: se face backup, apoi `migrate` aplică
    doar migrările noi. Datele (sarcini, mementouri, evidență) rămân neatinse.

.PARAMETER LegacyDir
    Instalarea veche, pornită manual (ex. D:\taskpilot_local). Se preia .env-ul ei.
    Opriți înainte ferestrele PowerShell cu waitress / run_reminders.

.EXAMPLE
    .\install.ps1 -InstallDir D:\TaskPilot -LegacyDir D:\taskpilot_local
#>
param(
    [string]$InstallDir = 'D:\TaskPilot',
    [string]$LegacyDir = '',
    [string]$Python = '',
    [string]$Listen = '127.0.0.1:8000',
    [int]$Threads = 8,
    [string]$SqlService = 'auto',
    [switch]$SkipBackup,
    [switch]$NoServices
)

. "$PSScriptRoot\common.ps1"
$bundle = $PSScriptRoot
$cai = Get-Cai $InstallDir
$versiune = Get-VersiunePachet $bundle

if (-not $NoServices) { Assert-Admin }
Write-Host "TaskPilot $versiune - instalare în $InstallDir" -ForegroundColor White

Write-Pas 'Verificare pachet'
Test-Pachet $bundle
if (Test-Path $cai.App) {
    throw "$($cai.App) există deja. Pentru o instalare existentă folosiți update.ps1."
}

Write-Pas "Căutare Python $Script:PythonVersionCeruta"
if (-not $Python) {
    $py = Get-Command py -ErrorAction SilentlyContinue
    if ($py) {
        $Python = (& py "-$Script:PythonVersionCeruta" -c 'import sys; print(sys.executable)' 2>$null)
    }
    if (-not $Python) {
        throw "Python $Script:PythonVersionCeruta nu a fost găsit. Instalați-l (installerul e în pachet, folderul python\, dacă a fost inclus) sau dați calea cu -Python."
    }
}
# Fără ghilimele duble în -c: PowerShell 5.1 le elimină la apelarea programelor externe.
$verPy = (& $Python -c 'import sys; print(''%d.%d'' % sys.version_info[:2])' 2>$null)
if (-not $verPy) { throw "$Python nu este un interpretor Python valid." }
if ($verPy -ne $Script:PythonVersionCeruta) { throw "Python $verPy găsit, este necesar $Script:PythonVersionCeruta ($Python)." }
Write-Ok "$Python ($verPy)"

Write-Pas 'Configurație (shared\.env)'
New-Item -ItemType Directory -Force $cai.Root, $cai.Shared, $cai.Logs | Out-Null
if (-not (Test-Path $cai.EnvFile)) {
    $legacyEnv = if ($LegacyDir) { Join-Path $LegacyDir '.env' } else { '' }
    if ($legacyEnv -and (Test-Path $legacyEnv)) {
        Copy-Item $legacyEnv $cai.EnvFile
        Write-Ok "Preluat din instalarea veche: $legacyEnv"
    } else {
        Copy-Item (Join-Path $bundle 'app\.env.example') $cai.EnvFile
        Write-Atentie "Am creat $($cai.EnvFile) din exemplu."
        Write-Atentie 'Completați DB_*, EMAIL_*, ALLOWED_HOSTS, apoi rulați din nou install.ps1.'
        exit 2
    }
}
$cheie = Get-CheieEnv $cai.EnvFile 'SECRET_KEY'
# Cheie lipsă, implicită sau slabă (sub 50 de caractere / generată automat de Django) -> una nouă.
if (-not $cheie -or $cheie -in @('dev-secret-key', 'schimba-cu-o-cheie-locala') -or
    $cheie.Length -lt 50 -or $cheie.StartsWith('django-insecure-')) {
    Set-CheieEnv $cai.EnvFile 'SECRET_KEY' (New-SecretKey)
    Write-Ok 'SECRET_KEY nouă generată (utilizatorii se vor autentifica din nou o dată).'
}
Set-CheieEnv $cai.EnvFile 'LOG_DIR' $cai.Logs
Assert-DriverOdbc $cai
if (-not $NoServices) {
    [Environment]::SetEnvironmentVariable('TASKPILOT_ENV_FILE', $cai.EnvFile, 'Machine')
    Write-Ok "TASKPILOT_ENV_FILE=$($cai.EnvFile) (variabilă de sistem, pentru comenzi manuale manage.py)"
}

Write-Pas 'Copiere fișiere'
New-Item -ItemType Directory -Force $cai.Wheels, $cai.Tools | Out-Null
Copy-Item (Join-Path $bundle 'app') $cai.App -Recurse
Copy-Item (Join-Path $bundle 'wheels\*') $cai.Wheels -Force
Copy-Item (Join-Path $bundle 'tools\nssm.exe') $cai.Tools -Force
foreach ($f in 'common.ps1', 'services.ps1', 'update.ps1', 'rollback.ps1') {
    Copy-Item (Join-Path $bundle $f) $cai.Root -Force
}
Write-Ok 'Gata.'

Write-Pas 'Mediu Python (venv) + pachete offline'
Invoke-Extern $Python @('-m', 'venv', $cai.Venv)
Install-Pachete $cai $cai.App
Write-Ok 'Pachete instalate.'

Write-Pas 'Verificare configurație Django'
Invoke-Manage $cai $cai.App @('check', '--deploy')

if (-not $SkipBackup) {
    Write-Pas 'Backup bază de date (înainte de migrare)'
    Invoke-Manage $cai $cai.App @('backup_db', '--eticheta', "pre-install-$versiune")
}

Write-Pas 'Migrări bază de date (doar cele noi; datele existente rămân)'
Invoke-Manage $cai $cai.App @('migrate', '--noinput')
Invoke-Manage $cai $cai.App @('reprogrameaza_notificari_evidenta')

Write-Pas 'Fișiere statice'
Invoke-Manage $cai $cai.App @('collectstatic', '--noinput', '--clear', '-v', '0')

if ($SqlService -eq 'auto') {
    $SqlService = ''
    foreach ($n in 'MSSQLSERVER', 'MSSQL$SQLEXPRESS') {
        if (Get-Service -Name $n -ErrorAction SilentlyContinue) { $SqlService = $n; break }
    }
}
Save-DeployConfig $cai ([pscustomobject]@{
    Version = $versiune; Listen = $Listen; Threads = $Threads; SqlService = $SqlService
    InstalledAt = (Get-Date).ToString('s')
})

if ($NoServices) {
    Write-Pas 'Gata (fără servicii, la cerere).'
    exit 0
}

Write-Pas 'Servicii Windows'
& (Join-Path $cai.Root 'services.ps1') install -InstallDir $InstallDir
$null = Start-ServiciiTaskPilot
if (Wait-Health $Listen $versiune) {
    Write-Pas "TaskPilot $versiune rulează. Starea serviciilor: .\services.ps1 status"
} else {
    exit 1
}
