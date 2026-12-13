"""
Cockpit OS — Service & Router de Télémétrie SimHub
Gère l'ingestion HTTP POST, le stockage du dernier état en mémoire et la diffusion
WebSocket en direct via /ws/telemetry.
"""

from typing import Optional, Any, Dict, Set, List
from pydantic import BaseModel, Field
from fastapi import APIRouter, Depends, Request, WebSocket, WebSocketDisconnect
from core.logger import get_logger

logger = get_logger(__name__)

router = APIRouter(tags=["telemetry"])


# ── Modèles Pydantic pour la Télémétrie SimHub ──────────────────────────────

class ElectronicsData(BaseModel):
    tc: Optional[int] = None
    tcActive: Optional[bool] = None
    abs: Optional[int] = None
    absActive: Optional[bool] = None
    brakeBias: Optional[float] = None
    engineMap: Optional[int] = None
    motorMap: Optional[float] = None                  # phase 6 : carte du moteur électrique (Hypercar)
    tcSlip: Optional[float] = None
    tcCut: Optional[float] = None
    frontAntiSway: Optional[float] = None
    rearAntiSway: Optional[float] = None
    brakeMigration: Optional[float] = None
    regenSetting: Optional[float] = None
    regenNative: Optional[float] = None               # essais du 2026-12-11 : sources de regen à comparer (VM_REGEN_LEVEL reste figé)
    regenLovely: Optional[float] = None
    electricBoostPowerKw: Optional[float] = None
    electricBoostState: Optional[int] = None
    deploySetting: Optional[float] = None
    # Maximums des réglages (cadran du combiné iPad) : à ajouter au plugin SimHub (étape séparée, docs/ipad/DONNEES-simhub.md)
    tcMax: Optional[float] = None
    tcSlipMax: Optional[float] = None
    tcCutMax: Optional[float] = None
    absMax: Optional[float] = None
    brakeMigrationMax: Optional[float] = None
    frontAntiSwayMax: Optional[float] = None
    rearAntiSwayMax: Optional[float] = None
    # Libellés du jeu pour les barres antiroulis (« P4 », « Detached ») — plugin SimHub, ajout du 2026-11-21
    frontAntiSwayLabel: Optional[str] = None
    rearAntiSwayLabel: Optional[str] = None


class FuelData(BaseModel):
    liters: Optional[float] = None
    maxCapacity: Optional[float] = None
    percent: Optional[float] = None
    estimatedLaps: Optional[float] = None
    ersPercent: Optional[float] = None
    batteryPercent: Optional[float] = None          # phase 6 : charge de la batterie (Hypercar), pour le conseil n° 19
    avgConsumptionPerLap: Optional[float] = None
    lastLapConsumption: Optional[float] = None
    refuelLiters: Optional[float] = None
    # Phase 3 du dash simplifié (2026-12-11) : valeurs des plugins utilisées par l'ingénieur tant qu'il n'a pas ses mesures
    lapsByFuel: Optional[float] = None
    lapsByEnergy: Optional[float] = None
    vePerLapPlugin: Optional[float] = None
    veRefillPercent: Optional[float] = None


class TireDetail(BaseModel):
    temp: Optional[float] = None
    carcassTemp: Optional[float] = None
    innerTemp: Optional[float] = None
    psi: Optional[float] = None
    wear: Optional[float] = None
    compound: Optional[str] = None


class TiresData(BaseModel):
    fl: Optional[TireDetail] = None
    fr: Optional[TireDetail] = None
    rl: Optional[TireDetail] = None
    rr: Optional[TireDetail] = None


class BrakesData(BaseModel):
    fl: Optional[float] = None
    fr: Optional[float] = None
    rl: Optional[float] = None
    rr: Optional[float] = None


# ── Phase 3 (2026-12-04) : données de l'ingénieur de course, transmises telles quelles (unités à vérifier sur un relevé) ──
class DamageData(BaseModel):
    aero: Optional[float] = None
    suspFL: Optional[float] = None
    suspFR: Optional[float] = None
    suspRL: Optional[float] = None
    suspRR: Optional[float] = None
    flatFL: Optional[bool] = None
    wheelOffFL: Optional[bool] = None
    flatFR: Optional[bool] = None
    wheelOffFR: Optional[bool] = None
    flatRL: Optional[bool] = None
    wheelOffRL: Optional[bool] = None
    flatRR: Optional[bool] = None
    wheelOffRR: Optional[bool] = None
    dent1: Optional[float] = None
    dent2: Optional[float] = None
    dent3: Optional[float] = None
    dent4: Optional[float] = None
    dent5: Optional[float] = None
    dent6: Optional[float] = None
    dent7: Optional[float] = None
    dent8: Optional[float] = None
    partDetached: Optional[bool] = None
    overheating: Optional[bool] = None
    carMax: Optional[float] = None


class WeatherData(BaseModel):
    rainIntensity: Optional[float] = None
    raining: Optional[float] = None
    cloud: Optional[float] = None
    humidity: Optional[float] = None
    rainChance: Optional[float] = None
    trackWetness: Optional[float] = None
    wetnessText: Optional[str] = None
    sessionMinutes: Optional[float] = None
    n0Rain: Optional[float] = None
    n0Temp: Optional[float] = None
    n0Sky: Optional[str] = None
    n1Rain: Optional[float] = None
    n1Temp: Optional[float] = None
    n1Sky: Optional[str] = None
    n2Rain: Optional[float] = None
    n2Temp: Optional[float] = None
    n2Sky: Optional[str] = None
    n3Rain: Optional[float] = None
    n3Temp: Optional[float] = None
    n3Sky: Optional[str] = None
    n4Rain: Optional[float] = None
    n4Temp: Optional[float] = None
    n4Sky: Optional[str] = None


class PenaltiesData(BaseModel):
    countLapFlag: Optional[float] = None
    stepsPerPenalty: Optional[float] = None
    lapInvalidNative: Optional[bool] = None
    lapInvalidLovely: Optional[bool] = None
    count: Optional[float] = None
    driveThrough: Optional[float] = None
    stopGo: Optional[float] = None
    time: Optional[float] = None
    trackLimitSteps: Optional[float] = None
    pointsAllowed: Optional[float] = None
    stepsPerPoint: Optional[float] = None


class PitEstimateData(BaseModel):
    totalSeconds: Optional[float] = None
    damageSeconds: Optional[float] = None
    tyresSeconds: Optional[float] = None
    fuelSeconds: Optional[float] = None
    veSeconds: Optional[float] = None
    penaltySeconds: Optional[float] = None
    lastStopSeconds: Optional[float] = None


class PitMenuData(BaseModel):
    """Menu des stands du jeu (LMU_NeoRedPlugin.PitMenu.*, dash simplifié 2026-12-11) : ce que le jeu fera au prochain arrêt."""
    virtualEnergyText: Optional[str] = None      # « 100% 31 laps »
    virtualEnergy: Optional[float] = None
    fuel: Optional[float] = None
    fuelRatio: Optional[float] = None
    repairDamage: Optional[str] = None
    tyreFL: Optional[str] = None                 # « No Change » ou nom de la gomme
    tyreFR: Optional[str] = None
    tyreRL: Optional[str] = None
    tyreRR: Optional[str] = None


class WheelData(BaseModel):
    """Couche du multilink du volant (SimEnginePlugin.PE_F499.MultiLink1.*, 2026-12-13), affichée sur la Samsung."""
    layer: Optional[int] = None
    layerName: Optional[str] = None              # « LAYER 2 »
    layerColor: Optional[str] = None             # « #FF7800 »


class TyreOptimalData(BaseModel):
    soft: Optional[float] = None
    medium: Optional[float] = None
    hard: Optional[float] = None
    wet: Optional[float] = None


class SessionData(BaseModel):
    type: Optional[str] = None
    lapInvalidated: Optional[bool] = None
    timeLeftSeconds: Optional[float] = None
    lap: Optional[int] = None
    totalLaps: Optional[int] = None
    position: Optional[int] = None
    totalOpponents: Optional[int] = None
    deltaToSessionBest: Optional[float] = None
    gamePhase: Optional[float] = None                 # phase 6 (2026-12-11) : 3 formation, 4 feux, 5 vert, 6 voiture de sécurité
    startLight: Optional[float] = None
    redLights: Optional[float] = None
    currentLapTimeSeconds: Optional[float] = None   # phase 4 du dash simplifié (2026-12-11) : chrono du tour en cours (delta calculé sur le PC)
    lastLapTimeSeconds: Optional[float] = None
    bestLapTimeSeconds: Optional[float] = None
    currentSectorIndex: Optional[int] = None
    sector1Seconds: Optional[float] = None
    sector2Seconds: Optional[float] = None
    sector3Seconds: Optional[float] = None
    sector1BestSeconds: Optional[float] = None
    sector2BestSeconds: Optional[float] = None
    sector3BestSeconds: Optional[float] = None
    sector1SessionBestSeconds: Optional[float] = None
    sector2SessionBestSeconds: Optional[float] = None
    sector3SessionBestSeconds: Optional[float] = None
    airTemp: Optional[float] = None
    trackTemp: Optional[float] = None
    timeOfDay: Optional[str] = None
    # Déjà envoyés par le plugin SimHub (règles « fusion »), acceptés depuis la refonte Endurance R2 (2026-11-21)
    flag: Optional[str] = None                 # drapeau agité : Yellow, Blue, White, Black, Orange, Green, Checkered ; vide = aucun
    trackName: Optional[str] = None
    totalCars: Optional[int] = None
    totalInClass: Optional[int] = None
    positionInClass: Optional[int] = None
    pitStops: Optional[int] = None
    positionsGained: Optional[int] = None
    averageLapSeconds: Optional[float] = None
    predictedLapSeconds: Optional[float] = None
    # R3a (2026-11-25) : 10 derniers tours (0 = le plus récent) et « tour de la session en cours ? » (PersistantTrackerPlugin.PreviousLap_0x)
    lapHist0: Optional[float] = None
    lapHist1: Optional[float] = None
    lapHist2: Optional[float] = None
    lapHist3: Optional[float] = None
    lapHist4: Optional[float] = None
    lapHist5: Optional[float] = None
    lapHist6: Optional[float] = None
    lapHist7: Optional[float] = None
    lapHist8: Optional[float] = None
    lapHist9: Optional[float] = None
    lapHistCur0: Optional[bool] = None
    lapHistCur1: Optional[bool] = None
    lapHistCur2: Optional[bool] = None
    lapHistCur3: Optional[bool] = None
    lapHistCur4: Optional[bool] = None
    lapHistCur5: Optional[bool] = None
    lapHistCur6: Optional[bool] = None
    lapHistCur7: Optional[bool] = None
    lapHistCur8: Optional[bool] = None
    lapHistCur9: Optional[bool] = None


class CarData(BaseModel):
    """Voiture du joueur, envoyée par le plugin (dash simplifié, 2026-12-11 : la catégorie sert à l'affichage de l'iPad)."""
    model_config = {"populate_by_name": True}
    name: Optional[str] = None
    id: Optional[str] = None
    model: Optional[str] = None
    class_: Optional[str] = Field(default=None, alias="class")


class TrackMapData(BaseModel):
    """R3b : position du joueur (0-1 sur la piste, X et Z dans le monde) et des autres voitures (tableaux JSON du plugin LovelyPlugin,
    sous forme de texte : « [0.86, 0.12, …] »)."""
    playerPct: Optional[float] = None
    playerX: Optional[float] = None
    playerZ: Optional[float] = None
    oppPct: Optional[str] = None
    oppClass: Optional[str] = None
    oppName: Optional[str] = None


class OpponentData(BaseModel):
    name: Optional[str] = None
    gap: Optional[float] = None


class OpponentsData(BaseModel):
    """Phase 2 (2026-12-04) : une liste par information (tableaux JSON de LovelyPlugin sous forme de texte, même ordre). Le serveur
    en reconstruit le classement (core/standings.py) puis les retire de la diffusion."""
    driverName: Optional[str] = None
    isPlayer: Optional[str] = None
    position: Optional[str] = None
    carClass: Optional[str] = None
    number: Optional[str] = None
    teamName: Optional[str] = None
    bestLapTime: Optional[str] = None
    lastLapTime: Optional[str] = None
    currentLap: Optional[str] = None
    currentLapPrecise: Optional[str] = None
    gapToLeader: Optional[str] = None
    isInPit: Optional[str] = None
    isInPitLane: Optional[str] = None
    isInGarage: Optional[str] = None
    isConnected: Optional[str] = None
    pitCount: Optional[str] = None
    tyreCompound: Optional[str] = None
    ve: Optional[str] = None
    sectorsBestSplits: Optional[str] = None
    sectorsBestLap: Optional[str] = None


class StandingEntry(BaseModel):
    position: Optional[int] = None
    name: Optional[str] = None
    gap: Optional[float] = None
    isPlayer: Optional[bool] = None
    lastLapTime: Optional[float] = None
    bestLapTime: Optional[float] = None
    vehicleClass: Optional[str] = None
    vehicleNumber: Optional[str] = None
    teamName: Optional[str] = None
    tireCompound: Optional[str] = None
    lapsCompleted: Optional[int] = None
    inPits: Optional[bool] = None
    # Champs « normalize » du plugin (lmuDataPlugin StandingsDataJson), acceptés depuis la refonte Endurance R2
    gapLeader: Optional[float] = None          # écart au leader (s) ; voir lapsBehindLeader pour les tours
    gapNext: Optional[float] = None            # écart à la voiture devant (s)
    lapsBehindLeader: Optional[int] = None
    lapsBehindNext: Optional[int] = None
    lapsDriven: Optional[float] = None         # tours parcourus (précis) : écart en tours entre deux voitures
    pitstops: Optional[int] = None
    pitState: Optional[str] = None
    qualification: Optional[int] = None
    virtualEnergy: Optional[float] = None
    vehicle: Optional[str] = None


class TelemetryIngestModel(BaseModel):
    timestamp: Any  # Champ obligatoire
    game: Optional[str] = None
    standings: Optional[List[StandingEntry]] = None
    speedKmh: Optional[float] = None
    gear: Optional[str] = None
    rpm: Optional[float] = None
    maxRpm: Optional[float] = None
    rpmShiftLight1: Optional[float] = None
    rpmShiftLight2: Optional[float] = None
    throttle: Optional[float] = None
    brake: Optional[float] = None
    clutch: Optional[float] = None
    electronics: Optional[ElectronicsData] = None
    pitLimiterOn: Optional[bool] = None
    isInPit: Optional[bool] = None
    drsAvailable: Optional[bool] = None
    drsEnabled: Optional[bool] = None
    headlightsOn: Optional[bool] = None
    wipersMode: Optional[int] = None
    engineRunning: Optional[bool] = None
    # États des boutons du combiné iPad — plugin SimHub, ajout du 2026-11-21
    ignitionOn: Optional[bool] = None
    starterActive: Optional[bool] = None
    pitState: Optional[str] = None          # état des stands du joueur (« REQUEST », « EXITING »…)
    hypercarBatteryPercent: Optional[float] = None
    # S7 : état du jeu vu par SimHub (DataCorePlugin.GameRunning / GamePaused), champs optionnels
    gameRunning: Optional[bool] = None
    gamePaused: Optional[bool] = None
    fuel: Optional[FuelData] = None
    tires: Optional[TiresData] = None
    brakes: Optional[BrakesData] = None
    session: Optional[SessionData] = None
    opponentAhead: Optional[OpponentData] = None
    opponentBehind: Optional[OpponentData] = None
    trackMap: Optional[TrackMapData] = None          # R3b : carte du circuit
    car: Optional[CarData] = None
    playerClass: Optional[str] = None                # posée par le serveur (core/standings.apply)
    opponents: Optional[OpponentsData] = None        # phase 2 : listes des concurrents (classement)
    damage: Optional[DamageData] = None
    weather: Optional[WeatherData] = None
    penalties: Optional[PenaltiesData] = None
    pit: Optional[PitEstimateData] = None
    pitMenu: Optional[PitMenuData] = None
    tyreOptimal: Optional[TyreOptimalData] = None
    wheel: Optional[WheelData] = None


# ── Flux allégé du combiné iPad (chantier docs/ipad/, phase 4) ────────────────
# /ws/telemetry?profile=combine : l'iPad ne reçoit que ce qu'il affiche (pneus, électronique, états des boutons,
# type de session, heure de piste). Le flux complet (sans paramètre) ne change pas.
_COMBINE_TOP = ("timestamp", "game", "playerClass", "pitLimiterOn", "isInPit", "headlightsOn", "wipersMode", "engineRunning",
                "ignitionOn", "starterActive", "pitState", "electronics",
                # phase 6 : zone d'état de l'iPad
                "fuel", "damage", "pit", "engineer", "hypercarBatteryPercent",
                # couche multilink du volant, affichée dans la case centrale (2026-12-13)
                "wheel")
_COMBINE_TIRE = ("carcassTemp", "wear", "compound")
_COMBINE_SESSION = ("type", "timeOfDay", "trackName")     # trackName : « dernier circuit » de l'écran d'attente (S3)


def combine_view(data: Dict[str, Any]) -> Dict[str, Any]:
    """Sous-ensemble de la télémétrie envoyé au combiné iPad."""
    out = {k: data.get(k) for k in _COMBINE_TOP}
    tires = data.get("tires") or {}
    out["tires"] = {
        corner: ({k: (tires.get(corner) or {}).get(k) for k in _COMBINE_TIRE} if tires.get(corner) else None)
        for corner in ("fl", "fr", "rl", "rr")
    }
    session = data.get("session") or {}
    out["session"] = {k: session.get(k) for k in _COMBINE_SESSION}
    return out


# ── Gestionnaire de Télémetrie en Mémoire & Broadcast WebSocket ──────────────

class TelemetryManager:
    def __init__(self):
        self.latest_telemetry: Optional[Dict[str, Any]] = None
        self.active_connections: Set[WebSocket] = set()
        self.combine_connections: Set[WebSocket] = set()     # clients du flux allégé (profile=combine)

    def _view(self, websocket: WebSocket, data: Dict[str, Any]) -> Dict[str, Any]:
        return combine_view(data) if websocket in self.combine_connections else data

    async def connect(self, websocket: WebSocket, profile: Optional[str] = None):
        await websocket.accept()
        self.active_connections.add(websocket)
        if profile == "combine":
            self.combine_connections.add(websocket)
        logger.info(f"Client WebSocket Télémétrie connecté. Clients actifs : {len(self.active_connections)}")
        
        # Envoyer immédiatement le dernier état s'il existe
        if self.latest_telemetry is not None:
            try:
                await websocket.send_json(self._view(websocket, self.latest_telemetry))
            except Exception as e:
                logger.warning(f"Erreur envoi état initial télémétrie : {e}")

    def disconnect(self, websocket: WebSocket):
        self.active_connections.discard(websocket)
        self.combine_connections.discard(websocket)
        logger.info(f"Client WebSocket Télémétrie déconnecté. Clients actifs : {len(self.active_connections)}")

    async def update_and_broadcast(self, data: Dict[str, Any]):
        self.latest_telemetry = data
        if not self.active_connections:
            return

        dead_connections = set()
        light = combine_view(data) if self.combine_connections else None   # calculé une fois pour tous les iPad
        for websocket in list(self.active_connections):
            try:
                await websocket.send_json(light if websocket in self.combine_connections else data)
            except Exception:
                dead_connections.add(websocket)

        for ws in dead_connections:
            self.disconnect(ws)


telemetry_manager = TelemetryManager()


# ── Endpoints HTTP & WebSocket ─────────────────────────────────────────────────

async def _record_raw(request: Request) -> None:
    """Boîte noire : garde le corps BRUT. Une dépendance s'exécute aussi quand le corps est ensuite refusé (422)."""
    from core.recorder import recorder
    recorder.ingest_raw(await request.body())


_engineer_last = None


def _feed_engineer(frame: Dict[str, Any]) -> None:
    """L'ingénieur ne doit jamais gêner la télémétrie ; chaque changement de message est noté dans la boîte noire."""
    global _engineer_last
    try:
        from core.engineer import engineer
        from core.recorder import recorder
        engineer.ingest(frame)
        frame["engineer"] = engineer.state()          # diffusé au flux complet (la Samsung) ; absent du flux allégé de l'iPad
        try:                                          # phase 6 : annonces vocales des alertes importantes (services/voice.py)
            from services.voice import announcer
            announcer.on_state(frame["engineer"])
        except Exception:
            pass
        m = frame["engineer"]["message"]
        key = None if m is None else (m["key"], m["level"], m["title"])
        if key != _engineer_last:
            _engineer_last = key
            if m is not None:
                recorder.event("ingenieur", message=f"[{m['level']}] {m['title']} — {m['reason']}")
    except Exception as e:
        logger.warning(f"Ingénieur : trame ignorée ({e})")


@router.post("/telemetry/ingest", dependencies=[Depends(_record_raw)])
async def ingest_telemetry(payload: TelemetryIngestModel):
    """
    1. Reçoit le JSON de télémétrie (~12Hz / 80ms)
    2. Stocke le dernier état en mémoire
    3. Broadcast à tous les clients WebSocket connectés
    """
    data_dict = payload.model_dump(by_alias=True) if hasattr(payload, "model_dump") else payload.dict()
    from core import standings                       # classement reconstruit à partir des listes des concurrents
    standings.apply(data_dict)
    from core.race_state import race_state          # état LIVE / ATTENTE (docs/ipad/TRANSITIONS.md)
    await race_state.on_frame(data_dict)
    from core.track_map import track_map            # enregistrement du tracé du circuit (R3b)
    track_map.ingest(data_dict)
    _feed_engineer(data_dict)                         # phase 4 : l'ingénieur de course ; son état part avec la trame (phase 5)
    await telemetry_manager.update_and_broadcast(data_dict)
    return {"status": "ok"}


@router.get("/telemetry/latest")
async def get_latest_telemetry():
    """Retourne le dernier état de télémétrie stocké en mémoire."""
    return telemetry_manager.latest_telemetry or {}


@router.websocket("/ws/telemetry")
async def websocket_telemetry_endpoint(websocket: WebSocket):
    """
    Point d'entrée WebSocket pour la diffusion en temps réel de la télémétrie.
    """
    await telemetry_manager.connect(websocket, websocket.query_params.get("profile"))
    try:
        while True:
            # Maintient la connexion ouverte et gère la fermeture propre
            await websocket.receive_text()
    except WebSocketDisconnect:
        telemetry_manager.disconnect(websocket)
    except Exception as e:
        logger.warning(f"Fermeture WebSocket télémétrie : {e}")
        telemetry_manager.disconnect(websocket)
