# Cockpit OS - configuration de la tache planifiee elevee (durcie, audit EXE-05)
#
# A executer par l'utilisateur (double-clic sur setup_admin_task.bat) : un prompt UAC s'affiche. Apres cela, Cockpit OS
# peut connecter/deconnecter un appareil Bluetooth et basculer l'adaptateur Wi-Fi sans tourner en administrateur.
#
# Ce que fait ce script (et rien d'autre) :
#   1. copie scripts\bt_elevated_action.ps1 dans %ProgramData%\CockpitOS, dossier modifiable par les seuls administrateurs ;
#   2. cree %ProgramData%\CockpitOS\exchange (administrateurs et SYSTEM : controle total ; vous : modification) ;
#   3. enregistre la tache "CockpitOS_BluetoothHelper" (niveau eleve, a la demande) vers la COPIE protegee.
# Relancer ce script remplace l'ancienne tache (qui pointait vers le dossier du projet) : c'est la migration.

$ErrorActionPreference = "Stop"

# Se relance eleve si besoin
$currentPrincipal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $currentPrincipal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Start-Process powershell.exe -Verb RunAs -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`""
    exit
}

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$source = Join-Path $scriptDir "bt_elevated_action.ps1"
$dest = Join-Path $env:ProgramData "CockpitOS"
$exchange = Join-Path $dest "exchange"
$installed = Join-Path $dest "bt_elevated_action.ps1"
$userSid = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value

# L'empreinte est affichee AVANT la copie : comparez-la a celle donnee dans le rapport du lot C2 (le script source est dans
# un dossier modifiable par n'importe quel programme de votre compte ; c'est la seule fois qu'il est lu avec des droits eleves).
$hash = (Get-FileHash -Algorithm SHA256 -LiteralPath $source).Hash
Write-Host ""
Write-Host "Script a installer : $source"
Write-Host "SHA-256            : $hash"
Write-Host ""
$answer = Read-Host "Cette empreinte correspond-elle a celle du rapport ? (o/N)"
if ($answer -ne "o") { Write-Host "Annule : rien n'a ete modifie."; Read-Host "Entree pour fermer"; exit 1 }

New-Item -ItemType Directory -Force -Path $dest | Out-Null
New-Item -ItemType Directory -Force -Path $exchange | Out-Null

# Dossier du script : SYSTEM et Administrateurs en controle total, Utilisateurs en lecture/execution seulement.
& icacls.exe $dest /inheritance:r /grant:r "*S-1-5-18:(OI)(CI)F" "*S-1-5-32-544:(OI)(CI)F" "*S-1-5-32-545:(OI)(CI)RX" | Out-Null
Copy-Item -LiteralPath $source -Destination $installed -Force
if ((Get-FileHash -Algorithm SHA256 -LiteralPath $installed).Hash -ne $hash) { throw "La copie ne correspond pas a la source (empreinte differente)." }

# Dossier d'echange : vous pouvez y deposer une demande et lire le resultat, rien de plus.
& icacls.exe $exchange /inheritance:r /grant:r "*S-1-5-18:(OI)(CI)F" "*S-1-5-32-544:(OI)(CI)F" "*${userSid}:(OI)(CI)M" | Out-Null

$taskAction = New-ScheduledTaskAction -Execute "powershell.exe" `
    -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$installed`""
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -RunLevel Highest -LogonType Interactive
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 1) -MultipleInstances Parallel
Register-ScheduledTask -TaskName "CockpitOS_BluetoothHelper" -Action $taskAction -Principal $principal -Settings $settings -Force | Out-Null

Write-Host ""
Write-Host "Tache planifiee 'CockpitOS_BluetoothHelper' enregistree vers : $installed"
Write-Host "Dossier d'echange : $exchange"
Write-Host "Redemarrez le serveur Cockpit OS pour qu'il utilise le nouveau dossier d'echange."
Write-Host ""
Read-Host "Appuyez sur Entree pour fermer cette fenetre"
