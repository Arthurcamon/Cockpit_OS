# Données SimHub pour le dash Endurance (Samsung + iPad)

> Source : catalogue fourni par l'utilisateur le 2026-11-20 (SimHub 9.13.6, jeu actif LMU, session d'essai seul à Bahreïn) —
> copie : [simhub/SimHub-property-catalog_2026-11-20.json](simhub/SimHub-property-catalog_2026-11-20.json).
> 3 607 propriétés et 221 actions. Plugins utiles : `DataCorePlugin` (997), `LMU_NeoLiveTracker` (1 116), `LovelyPlugin` (533),
> `LMU_NeoRedPlugin` (279), `LMU_SessionDataPlugin` (142), `lmuDataPlugin` (82), `PersistantTrackerPlugin` (73).
> Règle du chantier : **tout ce qui est affiché vient de ces données (télémétrie du jeu), jamais d'un compteur local.**
> Les propriétés sont lues par le plugin `CockpitOsBridge` (`../DLL_Simhub`, moteur « fusion » à règles) puis envoyées au serveur.

## Conclusion
- **Tout ce que montre la maquette v8 est disponible**, y compris ce qu'on croyait manquant : drapeaux, position de chaque voiture sur la piste, historique des tours, heure de piste, états des boutons.
- **La button box doit rester au clavier** : aucune action SimHub ne commande la voiture dans LMU (limiteur, phares, contact…). Les actions disponibles concernent SimHub lui-même (volume, FFB SimHub, dashs, Lovely…). L'essai « touches simulées dans LMU » de la phase 2 reste donc nécessaire.
- **Bonus** : les boutons peuvent afficher l'**état réel** venant du jeu (phares allumés, limiteur actif, contact mis, essuie-glace) au lieu d'un état supposé.

## Correspondance maquette → propriétés
| Élément de la maquette | Propriété(s) SimHub | Remarque |
|---|---|---|
| **Pneus — carcasse** (×4) | `DataCorePlugin.GameRawData.CurrentPlayerTelemetry.mWheels01…04.mTireCarcassTemperature` | **En kelvins** (345 K = 72 °C) → retrancher 273,15. Ordre des roues à vérifier (01 = AVG ?). |
| **Pneus — usure** (×4) | `DataCorePlugin.GameData.TyreWearFrontLeft / FrontRight / RearLeft / RearRight` | % restant (100 = neuf). Aussi `mWheels0x.mWear` (0–1). |
| TC / TC-SLIP / TC-CUT | `…PlayerNativeTelemetry.mTC`, `mTCSlip`, `mTCCut` (+ `mTCMax`, `mTCSlipMax`, `mTCCutMax` pour le cadran) | Max = 11 sur la voiture du relevé. |
| ABS | `…PlayerNativeTelemetry.mABS` (+ `mABSMax`) ; `DataCorePlugin.GameData.ABSLevel` | 0 / max 0 sur la voiture du relevé (pas d'ABS) → afficher « — ». |
| BB | `DataCorePlugin.GameData.BrakeBias` (56,0) ou `100 − mRearBrakeBias × 100` (55,95) | Prendre la valeur à 1 décimale. |
| BB-MIG | `…PlayerNativeTelemetry.mMigration` (+ `mMigrationMax`) ; libellé `LMU_NeoRedPlugin.Extended.VM_BRAKE_MIGRATION` (« 1.0% F ») | |
| ARB AV / AR | `…PlayerNativeTelemetry.mFrontAntiSway`, `mRearAntiSway` (+ `…Max` 16 / 12) ; libellés `LMU_NeoRedPlugin.Extended.VM_FRONT_ANTISWAY` / `VM_REAR_ANTISWAY` (« P4 », « Detached ») | Afficher le libellé du jeu, l'entier sert au cadran. |
| **Cadran de réglage 2 s** | variation d'une des 8 valeurs ci-dessus | Détecté côté app (valeur reçue ≠ précédente). |
| Position / total | `DataCorePlugin.GameData.Position`, `OpponentsCount` (relevés) ; `LovelyPlugin.TeamLINQ.Opponents.Position[]`, `ClassPosition[]` | |
| **Classement (1er + vous ±4)** | `LMU_NeoLiveTracker.Drivers.Positions.01…62`, `Name`, `Teams`, `VehicleNames`, `Flag`, `Pit.Pitting`, `Time.TimeBehindNexts` ; `lmuDataPlugin.Redadeg.lmu.Standings.*` | 62 emplacements. Catégorie de chaque voiture à trouver (relevé seul en piste : à revérifier en course). |
| **Carte : voitures** | `LovelyPlugin.TeamLINQ.Opponents.TrackPosition[]` (0–1) et `Opponents.Coordinates[]` (x, y, z) ; joueur : `DataCorePlugin.GameData.TrackPositionPercent`, `CarCoordinates01…03` | |
| **Carte : tracé** | non fourni tel quel | À **enregistrer** une fois par circuit en relevant `CarCoordinates` sur un tour (puis fichier par circuit). `PersistantTrackerPlugin` garde une carte côté SimHub (action `DiscardCurrentMap`) mais pas exposée en propriétés. |
| Temps restant, tour | `DataCorePlugin.GameData.SessionTimeLeft` (« 05:58:21 »), `CurrentLap`, `RemainingLaps`, `TotalLaps` (relevés) ; `…Scoring.mScoringInfo.mCurrentET` | |
| **Drapeaux** | `DataCorePlugin.GameData.Flag_Yellow / Blue / White / Black / Checkered / Green / FullCourseCaution / Red / Orange / Debris`, `Flag_Name` ; secteurs : `…GameRawData.Data.mSectorFlag01…03`, `mYellowFlagState` | Bande de couleur + « Jaune S2 ». |
| Dernier / meilleur tour, secteurs | `DataCorePlugin.GameData.LastLapTime`, `BestLapTime` (relevés) ; `…CurrentPlayer.mCurSector1/2`, `mBestSector1/2` | |
| **Couleurs violet / vert / jaune** | perso : comparaison au meilleur perso ; session : `LovelyPlugin.TeamLINQ.LapHistory.0x_DeltaToSessionBest`, `PersistantTrackerPlugin.PreviousLap_0x_DeltaVersusSessionBest` | Le meilleur **de la session toutes voitures** (violet) : à confirmer (meilleur tour du classement). |
| **Mini-courbe 10 tours** | `LovelyPlugin.TeamLINQ.LapHistory.00…09` (+ `_DeltaToSessionBest`, `_IsCurrentSession`) ou `PersistantTrackerPlugin.PreviousLap_00…` | Historique fourni : rien à stocker côté serveur. |
| **Relais / énergie** | `LMU_NeoRedPlugin.Energy.VE.Computed_RemainLaps`, `Energy.Fuel.LiterPerLap_Average`, `Fuel.FractionPerLap_%`, `Fuel.toRefill_L` / `toRefill_safe_L`, `Fuel.NeededUntilEnd_L`, `ComputedFuelRatio_LastLap` / `PerLast5Lap` ; `…PlayerNativeTelemetry.mVirtualEnergy` ; `lmuDataPlugin.Redadeg.lmu.energyPerLastLap`, `energyPerLast5Lap` | Ressource limitante = la plus petite des deux autonomies. |
| **Batterie** | `LMU_NeoRedPlugin.Energy.Batt.Current_%` ; `…mBatteryChargeFraction` | |
| Piste / air | `DataCorePlugin.GameData.AirTemperature`, `…mTrackTemp` | |
| Pluie | `…mRaining`, `mDarkCloud`, `LMU_NeoRedPlugin.Weather.CURRENTNODE_WNV_RAIN_CHANCE` | Non affiché pour l'instant. |
| **Mode nuit auto** | `LMU_NeoRedPlugin.GameInfos.TimeOfDay` (« 22:09 ») ; `…mTimeOfDay` (secondes) | |
| Type de session (course / qualif) | `DataCorePlugin.GameData.SessionTypeName` (« Practice », relevé) | Bascule de mise en page. |
| **État des boutons** | Phares `GameData.HeadlightsActive` ; appel de phares `HeadlightFlashActive` ; essuie-glace `WiperLevel` ; contact `EngineIgnitionOn` ; démarreur `StarterActive` ; limiteur `PitLimiterOn` ; demande d'arrêt `…PlayerNativeScoring.mPitState` / `lmuDataPlugin.Redadeg.lmu.Standings.pitState` (« EXITING » ; valeur « demandé » à confirmer) | Le bouton reflète l'état réel du jeu. |
| Attente du jeu | `activeGame.isRunning` + absence de données | |
| Média (onglet Média) | `MediaInfo.*` (2 propriétés) | L'app a déjà sa propre source (Windows / Deezer) : garder celle-ci. |

« à confirmer » = nom non relevé dans ce catalogue (session d'essai seul) ou à vérifier en course avec d'autres voitures.

## À faire avant / pendant le développement
1. **Relever un catalogue en course** (plusieurs voitures, plusieurs catégories) pour confirmer les noms du classement, des catégories et du meilleur tour de la session.
2. ~~Plugin `CockpitOsBridge`~~ : **fait le 2026-11-21** pour le combiné iPad. Le plugin envoyait déjà carcasse (°C), usure, électronique et la plupart des maximums ; ajoutés : `electronics.tcMax`, `absMax`, `frontAntiSwayLabel`, `rearAntiSwayLabel`, `ignitionOn`, `starterActive`, `pitState`. DLL dans `../DLL_Simhub/livraison/` (voir son README). Reste pour la Samsung (refonte Endurance) : drapeaux, carte, historique des tours, relais.
3. **Flux allégé pour l'iPad** (validé) : le serveur ne renvoie à l'iPad que les champs de la button box (pneus, électronique, états des boutons).
