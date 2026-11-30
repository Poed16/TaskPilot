<#
.SYNOPSIS
    Actualizează o instalare TaskPilot existentă dintr-un pachet nou.

.DESCRIPTION
    Pași: verificare pachet -> pachete Python -> oprire servicii -> BACKUP bază de date
    -> înlocuire cod (vechiul rămâne în app.previous) -> migrări -> statice
    -> pornire servicii -> verificare /health/.

    Datele nu se pierd: migrările doar adaugă/modifică schema, iar înainte de
    ele se face un backup complet (COPY_ONLY) al bazei de date.
    Dacă ceva nu merge: .\rollback.ps1

    Rulați scriptul DIN folderul pachetului nou dezarhivat.

.EXAMPLE
    .\update.ps1 -InstallDir D:\TaskPilot
#>
param(
    [string]$InstallDir = 'D:\TaskPilot',
    [switch]$SkipBackup
)

. "$PSScriptRoot\common.ps1"
Assert-Admin
$bundle = $PSScriptRoot
$cai = Get-Cai $InstallDir
$config = Read-DeployConfig $cai
$versiune = Get-VersiunePachet $bundle
Write-Host "TaskPilot $($config.Version) -> $versiune" -ForegroundColor White

Write-Pas 'Verificare pachet'
Test-Pachet $bundle

Write-Pas 'Pregătire cod nou (app.new)'
if (Test-Path $cai.AppNou) { Remove-Item $cai.AppNou -Recurse -Force }
Copy-Item (Join-Path $bundle 'app') $cai.AppNou -Recurse
Copy-Item (Join-Path $bundle 'wheels\*') $cai.Wheels -Force   # se păstrează și cele vechi (rollback)
foreach ($f in 'common.ps1', 'services.ps1', 'update.ps1', 'rollback.ps1') {
    Copy-Item (Join-Path $bundle $f) $cai.Root -Force
}

Write-Pas 'Driver ODBC SQL Server'
Assert-DriverOdbc $cai

Write-Pas 'Pachete Python'
Install-Pachete $cai $cai.AppNou
Write-Ok 'Gata.'

# Verificăm versiunea nouă cât timp cea curentă încă rulează: o versiune care nu
# pornește (import greșit, setări lipsă) este refuzată fără nicio întrerupere.
Write-Pas 'Verificare versiune nouă (serviciile rulează în continuare)'
try {
    Invoke-Manage $cai $cai.AppNou @('check', '--deploy')
} catch {
    Write-Atentie "Versiunea $versiune nu trece verificarea Django: $_"
    Write-Atentie 'Actualizarea se oprește. Versiunea curentă rulează neîntrerupt.'
    Install-Pachete $cai $cai.App
    Remove-Item $cai.AppNou -Recurse -Force
    exit 1
}

Write-Pas 'Oprire servicii'
Stop-ServiciiTaskPilot
# nssm.exe este procesul gazdă al serviciilor: se poate înlocui doar cu serviciile oprite.
Update-Nssm $bundle $cai

try {
    if (-not $SkipBackup) {
        Write-Pas 'Backup bază de date'
        Invoke-Manage $cai $cai.AppNou @('backup_db', '--eticheta', "pre-update-$versiune")
    }
} catch {
    Write-Atentie "Backup eșuat: $_"
    Write-Atentie 'Actualizarea se oprește; se repornește versiunea curentă.'
    Install-Pachete $cai $cai.App
    $null = Start-ServiciiTaskPilot
    exit 1
}

Write-Pas 'Înlocuire cod'
if (Test-Path $cai.AppVechi) { Remove-Item $cai.AppVechi -Recurse -Force }
Rename-Item $cai.App (Split-Path $cai.AppVechi -Leaf)
Rename-Item $cai.AppNou (Split-Path $cai.App -Leaf)
Write-Ok "Versiunea anterioară păstrată în $($cai.AppVechi)"

Write-Pas 'Verificare + migrări + statice'
Invoke-Manage $cai $cai.App @('check', '--deploy')
Invoke-Manage $cai $cai.App @('migrate', '--noinput')
Invoke-Manage $cai $cai.App @('reprogrameaza_notificari_evidenta')
Invoke-Manage $cai $cai.App @('collectstatic', '--noinput', '--clear', '-v', '0')

$config.Version = $versiune
Save-DeployConfig $cai $config

Write-Pas 'Pornire servicii'
& (Join-Path $cai.Root 'services.ps1') install -InstallDir $InstallDir   # actualizează descrierea/parametrii
$pornite = Start-ServiciiTaskPilot
if ($pornite -and (Wait-Health $config.Listen $versiune)) {
    Write-Pas "Actualizare reușită: TaskPilot $versiune"
} else {
    Write-Atentie "Versiunea $versiune nu funcționează. Revenire la versiunea anterioară:"
    Write-Atentie "    $(Join-Path $cai.Root 'rollback.ps1') -InstallDir $InstallDir"
    exit 1
}
