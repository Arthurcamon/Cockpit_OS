# Cockpit OS - actions elevees (Bluetooth PnP + adaptateur Wi-Fi)
#
# Execute par la tache planifiee "CockpitOS_BluetoothHelper" (voir setup_admin_task.ps1). Lit une demande d'action
# dans le dossier d'echange, l'execute avec les droits administrateur de la tache, puis ecrit le resultat dans le fichier
# *_result.json correspondant pour que le service Python (non eleve) puisse le relire.
#
# Durcissement (audit EXE-05) :
#   - ce script est copie par setup_admin_task.ps1 dans %ProgramData%\CockpitOS (modifiable par les seuls administrateurs) ;
#   - le dossier d'echange est le dossier "exchange" a cote de ce script (sinon %TEMP%, installation a l'ancienne) ;
#   - Bluetooth : seul un appareil de classe Bluetooth dont l'identifiant est BTHENUM\DEV_<12 hexa> ou BTHLE\DEV_<12 hexa>
#     est active/desactive ; toute autre cible est refusee ;
#   - Wi-Fi : "enable" doit etre un booleen JSON ; seul l'adaptateur 802.11 est concerne ;
#   - une demande vieille de plus de 60 secondes est supprimee sans etre executee.

$exchange = Join-Path $PSScriptRoot "exchange"
if (-not (Test-Path -LiteralPath $exchange -PathType Container)) { $exchange = $env:TEMP }

$pnpActionFile = Join-Path $exchange "cockpit_os_pnp_action.json"
$pnpResultFile = Join-Path $exchange "cockpit_os_pnp_result.json"
$wifiActionFile = Join-Path $exchange "cockpit_os_wifi_action.json"
$wifiResultFile = Join-Path $exchange "cockpit_os_wifi_result.json"

$MaxAgeSeconds = 60
$MaxBytes = 4096
$BtInstanceRe = '^(BTHENUM|BTHLE)\\DEV_[0-9A-Fa-f]{12}(\\|$)'

function Test-RequestUsable([string]$path) {
    # Taille raisonnable et demande recente ; sinon le fichier est supprime et rien n'est execute.
    $item = Get-Item -LiteralPath $path -ErrorAction SilentlyContinue
    if (-not $item) { return $false }
    $age = ((Get-Date).ToUniversalTime() - $item.LastWriteTimeUtc).TotalSeconds
    if ($item.Length -gt $MaxBytes -or $age -gt $MaxAgeSeconds) {
        Remove-Item -LiteralPath $path -ErrorAction SilentlyContinue
        return $false
    }
    return $true
}

if ((Test-Path -LiteralPath $pnpActionFile) -and (Test-RequestUsable $pnpActionFile)) {
    try {
        $req = Get-Content -LiteralPath $pnpActionFile -Raw | ConvertFrom-Json
        $instanceId = [string]$req.instance_id
        $action = [string]$req.action

        if ($action -ne "enable" -and $action -ne "disable") {
            throw "Refus : action inconnue"
        }
        if ($instanceId -notmatch $BtInstanceRe) {
            throw "Refus : identifiant hors liste autorisee (BTHENUM\DEV_ ou BTHLE\DEV_ attendu)"
        }

        $dev = Get-PnpDevice -InstanceId $instanceId -ErrorAction Stop
        if ($dev.Class -ne "Bluetooth") {
            throw "Refus : l'appareil n'est pas de classe Bluetooth"
        }
        if ($action -eq "enable") {
            $dev | Enable-PnpDevice -Confirm:$false -ErrorAction Stop
        } else {
            $dev | Disable-PnpDevice -Confirm:$false -ErrorAction Stop
        }

        Start-Sleep -Milliseconds 300
        $status = (Get-PnpDevice -InstanceId $instanceId -ErrorAction SilentlyContinue).Status
        @{ ok = $true; status = $status } | ConvertTo-Json | Set-Content -Path $pnpResultFile -Encoding UTF8
    }
    catch {
        @{ ok = $false; error = $_.Exception.Message } | ConvertTo-Json | Set-Content -Path $pnpResultFile -Encoding UTF8
    }
    finally {
        Remove-Item -LiteralPath $pnpActionFile -ErrorAction SilentlyContinue
    }
    exit 0
}

if ((Test-Path -LiteralPath $wifiActionFile) -and (Test-RequestUsable $wifiActionFile)) {
    try {
        $req = Get-Content -LiteralPath $wifiActionFile -Raw | ConvertFrom-Json
        if ($req.enable -isnot [bool]) {
            throw "Refus : 'enable' doit etre un booleen"
        }
        $enable = [bool]$req.enable

        $adapter = Get-NetAdapter -Physical | Where-Object { $_.MediaType -like '*802.11*' } | Select-Object -First 1
        if (-not $adapter) {
            throw "Aucun adaptateur Wi-Fi detecte"
        }
        if ($enable) {
            $adapter | Enable-NetAdapter -Confirm:$false -ErrorAction Stop
        } else {
            $adapter | Disable-NetAdapter -Confirm:$false -ErrorAction Stop
        }

        Start-Sleep -Milliseconds 500
        $status = (Get-NetAdapter -Name $adapter.Name -ErrorAction SilentlyContinue).Status
        @{ ok = $true; status = $status } | ConvertTo-Json | Set-Content -Path $wifiResultFile -Encoding UTF8
    }
    catch {
        @{ ok = $false; error = $_.Exception.Message } | ConvertTo-Json | Set-Content -Path $wifiResultFile -Encoding UTF8
    }
    finally {
        Remove-Item -LiteralPath $wifiActionFile -ErrorAction SilentlyContinue
    }
    exit 0
}

# Ni demande Bluetooth ni demande Wi-Fi exploitable (ex. appel schtasks /run orphelin) : rien a faire.
