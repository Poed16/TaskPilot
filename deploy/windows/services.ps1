<#
.SYNOPSIS
    Administrează serviciile Windows TaskPilot (prin NSSM).

.DESCRIPTION
    TaskPilot-Web         - serverul web (waitress), pornit automat la boot
    TaskPilot-Notificari  - worker-ul de notificări (mementouri + clasificări)

    Ambele repornesc singure dacă se opresc neașteptat și scriu jurnale
    rotative în <InstallDir>\shared\logs.

.EXAMPLE
    .\services.ps1 status
    .\services.ps1 restart
    .\services.ps1 install -InstallDir D:\TaskPilot
#>
param(
    [Parameter(Position = 0)]
    [ValidateSet('install', 'uninstall', 'start', 'stop', 'restart', 'status')]
    [string]$Actiune = 'status',
    [string]$InstallDir = 'D:\TaskPilot'
)

. "$PSScriptRoot\common.ps1"

function Install-Servicii($Cai, $Config) {
    $nssm = $Cai.Nssm
    if (-not (Test-Path $nssm)) { throw "Lipsește $nssm." }
    New-Item -ItemType Directory -Force $Cai.Logs | Out-Null

    $mediu = @(
        'DJANGO_SETTINGS_MODULE=config.settings.prod',
        "TASKPILOT_ENV_FILE=$($Cai.EnvFile)",
        'PYTHONUTF8=1',
        'PYTHONUNBUFFERED=1'
    )
    $servicii = @(
        @{ Nume = $Script:ServiceWeb; Afisat = 'TaskPilot - server web'
           Argumente = "-m waitress --listen=$($Config.Listen) --threads=$($Config.Threads) config.wsgi:application" },
        @{ Nume = $Script:ServiceWorker; Afisat = 'TaskPilot - notificari email'
           Argumente = 'manage.py run_workers' }
    )

    foreach ($s in $servicii) {
        if (Get-Service -Name $s.Nume -ErrorAction SilentlyContinue) {
            Write-Ok "$($s.Nume) există deja; se actualizează configurația."
        } else {
            Invoke-Extern $nssm @('install', $s.Nume, $Cai.Python) -Liniste
        }
        $log = Join-Path $Cai.Logs "$($s.Nume).log"
        $setari = @(
            @('Application', $Cai.Python),
            @('AppParameters', $s.Argumente),
            @('AppDirectory', $Cai.App),
            @('DisplayName', $s.Afisat),
            # fără diacritice: NSSM primește textul prin pagina de cod ANSI
            @('Description', "TaskPilot $($Config.Version). Instalat in $($Cai.Root)."),
            @('Start', 'SERVICE_DELAYED_AUTO_START'),
            @('AppStdout', $log),
            @('AppStderr', $log),
            @('AppRotateFiles', '1'),
            @('AppRotateOnline', '1'),
            @('AppRotateBytes', '10485760'),
            @('AppExit', 'Default', 'Restart'),
            @('AppRestartDelay', '5000'),
            @('AppThrottle', '10000'),
            @('AppStopMethodConsole', '10000')
        )
        foreach ($set in $setari) { Invoke-Extern $nssm (@('set', $s.Nume) + $set) -Liniste }
        Invoke-Extern $nssm (@('set', $s.Nume, 'AppEnvironmentExtra') + $mediu) -Liniste
        if ($Config.SqlService) {
            Invoke-Extern $nssm @('set', $s.Nume, 'DependOnService', $Config.SqlService) -Liniste
        }
        Write-Ok "Configurat: $($s.Nume)"
    }
}

function Uninstall-Servicii($Cai) {
    Stop-ServiciiTaskPilot
    foreach ($s in @($Script:ServiceWeb, $Script:ServiceWorker)) {
        if (Get-Service -Name $s -ErrorAction SilentlyContinue) {
            Invoke-Extern $Cai.Nssm @('remove', $s, 'confirm') -Liniste
            Write-Ok "Șters: $s"
        }
    }
}

$cai = Get-Cai $InstallDir
switch ($Actiune) {
    'status' {
        Get-Service -Name $Script:ServiceWeb, $Script:ServiceWorker -ErrorAction SilentlyContinue |
            Format-Table Name, Status, StartType, DisplayName -AutoSize
        $config = Read-DeployConfig $cai
        Wait-Health $config.Listen $null 5 | Out-Null
    }
    'install' { Assert-Admin; Install-Servicii $cai (Read-DeployConfig $cai) }
    'uninstall' { Assert-Admin; Uninstall-Servicii $cai }
    'start' { Assert-Admin; $null = Start-ServiciiTaskPilot }
    'stop' { Assert-Admin; Stop-ServiciiTaskPilot }
    'restart' { Assert-Admin; Stop-ServiciiTaskPilot; $null = Start-ServiciiTaskPilot }
}
