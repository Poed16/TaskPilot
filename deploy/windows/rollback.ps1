<#
.SYNOPSIS
    Revine la versiunea anterioară a codului (app.previous), după o actualizare nereușită.

.DESCRIPTION
    Codul și pachetele Python revin la versiunea anterioară. Baza de date NU se
    modifică automat: dacă actualizarea a aplicat migrări noi care nu sunt
    compatibile cu versiunea veche, restaurați backup-ul făcut de update.ps1
    (fișierul ..._pre-update-<versiune>.bak) - vezi docs\deploy-offline.md.

.EXAMPLE
    .\rollback.ps1 -InstallDir D:\TaskPilot
#>
param([string]$InstallDir = 'D:\TaskPilot')

. "$PSScriptRoot\common.ps1"
Assert-Admin
$cai = Get-Cai $InstallDir
$config = Read-DeployConfig $cai

if (-not (Test-Path $cai.AppVechi)) { throw "Nu există o versiune anterioară ($($cai.AppVechi))." }

Write-Pas 'Oprire servicii'
Stop-ServiciiTaskPilot

Write-Pas 'Revenire cod'
$esuat = Join-Path $cai.Root 'app.failed'
if (Test-Path $esuat) { Remove-Item $esuat -Recurse -Force }
Rename-Item $cai.App (Split-Path $esuat -Leaf)
Rename-Item $cai.AppVechi (Split-Path $cai.App -Leaf)
Write-Ok "Versiunea nereușită mutată în $esuat"

Write-Pas 'Pachete Python + statice'
Install-Pachete $cai $cai.App
Invoke-Manage $cai $cai.App @('collectstatic', '--noinput', '--clear', '-v', '0')

$versiune = (& $cai.Python -c "import tomllib;print(tomllib.load(open(r'$($cai.App)\pyproject.toml','rb'))['project']['version'])")
$config.Version = $versiune
Save-DeployConfig $cai $config

Write-Pas 'Pornire servicii'
$null = Start-ServiciiTaskPilot
if (Wait-Health $config.Listen $versiune) {
    Write-Pas "Revenire reușită: TaskPilot $versiune"
    Write-Atentie 'Dacă versiunea nereușită a aplicat migrări noi, verificați docs\deploy-offline.md (restaurare backup).'
} else {
    exit 1
}
