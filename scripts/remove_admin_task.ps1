# Cockpit OS - suppression de la tache planifiee elevee et de son dossier (annule setup_admin_task.ps1)
$ErrorActionPreference = "Stop"

$currentPrincipal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $currentPrincipal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Start-Process powershell.exe -Verb RunAs -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`""
    exit
}

Unregister-ScheduledTask -TaskName "CockpitOS_BluetoothHelper" -Confirm:$false -ErrorAction SilentlyContinue
$dest = Join-Path $env:ProgramData "CockpitOS"
if (Test-Path -LiteralPath $dest) { Remove-Item -LiteralPath $dest -Recurse -Force }
Write-Host "Tache 'CockpitOS_BluetoothHelper' et dossier $dest supprimes. Le Bluetooth/Wi-Fi eleve de Cockpit OS est desactive."
Read-Host "Appuyez sur Entree pour fermer cette fenetre"
