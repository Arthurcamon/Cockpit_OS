# Dash simplifié, phase 6 : autour — plan

> Exécution : une tâche après l'autre, tests d'abord. Sauvegarde dans `archive/avant_simplifie_phase6_2026-12-11/` et des règles SimHub avant de commencer.

**But :** couvrir les améliorations du § 9, phase 6 :
- procédure de départ (n° 15) ;
- bilan de séance sur l'écran d'attente (n° 16) ;
- Repère (n° 17) ;
- annonces vocales désactivables (n° 10) ;
- conseil batterie (n° 19, après validation).

**Spec :** [SPEC-dash-simplifie-LMU.md](SPEC-dash-simplifie-LMU.md), § 6 et § 9.

## Ce que montre l'existant
- **Repère (n° 17) :** déjà fait en phase 1. Le bouton de l'iPad envoie `diag.marker`, et le serveur écrit l'événement `repere` dans la boîte noire. Il manque seulement de voir les repères dans `tools/diagnostic.py`.
- **État du départ (n° 15) :** le jeu donne :
  - `mGamePhase` : 3 = tour de formation, 4 = compte à rebours des feux, 5 = drapeau vert, 6 = voiture de sécurité ;
  - `mStartLight` et `mNumRedLights`.

  Ces données ne sont pas encore transmises : il faut 3 règles SimHub.
- **Batterie (n° 19) :** `mBatteryChargeFraction` et `mMotorMap` existent dans SimHub mais ne sont pas transmis. Les relevés n'ont ni regen ni deploy. Le conseil n'est donc pas encore validable.
- **Voix de Windows :** disponible par `pywin32` (déjà installé), sans nouvelle dépendance.

## Choix par défaut (réversibles, notés au journal)
- **Procédure de départ :** elle s'affiche dans le bloc gauche de la page Course (situation `start`, prioritaire), comme les autres situations, plutôt qu'en plein écran.
- **Bilan de séance :** il est gardé en mémoire par le serveur et écrit dans `data/engineer/derniere-seance.json` (hors Git), pour qu'il survive à un redémarrage.
- **Annonces vocales :** activées par défaut, avec un interrupteur « Annonces vocales » dans les Réglages de la Samsung. On n'annonce que les alertes importantes, chaque alerte une seule fois, jamais deux annonces à moins de 5 s d'intervalle.
- **Conseil batterie :** pas de conseil dans cette phase. On ajoute seulement les règles pour enregistrer la batterie et la carte moteur. Le conseil viendra en phase 7, après validation sur vos relevés (spec § 6, n° 19).

## Contraintes générales
- Mêmes règles qu'aux phases précédentes.
- Les tests ne font **jamais** parler le PC : `COCKPIT_VOICE_DRY_RUN` est posé par `tests/_common.start_server`, et les annonces sont alors seulement notées.

---

### Tâche 1 : règles SimHub (départ, batterie)
**Fichiers :**
- `../DLL_Simhub/livraison/cockpitos_bridge_rules.json` (avec sauvegarde) ;
- `core/telemetry.py` ;
- `tests/test_new_data.py`.

**Règles :**
- `session.gamePhase` (`Scoring.mScoringInfo.mGamePhase`, sinon `LMUNativeTelemetry…mGamePhase`) ;
- `session.startLight` (`mStartLight`) ;
- `session.redLights` (`mNumRedLights`) ;
- `fuel.batteryPercent` (`PlayerNativeTelemetry.mBatteryChargeFraction`, × 100) ;
- `electronics.motorMap` (`mMotorMap`).

**Test :** les règles existent et les valeurs sont rediffusées.

### Tâche 2 : procédure de départ (n° 15)
**Fichiers :**
- `core/engineer.py` ;
- `web/tabs/endurance.html`, `web/css/endurance.css` et `web/js/endurance.js` ;
- un nouveau `tests/test_engineer_start.py` ;
- `tests/test_lmu_dash.py`.

**Situation `start`** (course, `gamePhase` 3 ou 4 ; avant « Rentrez » dans `SITUATION_ORDER`) :
- **Phase 3 :** titre « TOUR DE FORMATION ». Cases :
  - place sur la grille (« P5 / 18 ») ;
  - pneus (température moyenne, en orange sous 70 °C) ;
  - freins (maximum avant, en orange sous le seuil « froid » de la phase 5) ;
  - limiteur (« limiteur : à mettre dans la voie des stands » si la voiture y est).
- **Phase 4 :** titre « DÉPART », avec 5 feux qui s'allument selon `startLight` / `redLights`.
- **Fin :** au drapeau vert (phase 5), la situation disparaît.

**Messages de l'ingénieur :**
- pendant la formation : « Tour de formation : chauffez pneus et freins, gardez votre place » (priorité 20) ;
- pendant le compte à rebours : « Feux : préparez le départ » (priorité 20).

**Tests :**
- formation, puis feux, puis vert, puis disparition ;
- essais : rien ;
- pneus froids en orange ;
- feux allumés selon le compte ;
- rendu sans texte coupé ;
- capture.

### Tâche 3 : bilan de séance sur l'écran d'attente (n° 16)
**Fichiers :**
- `core/engineer.py` ;
- nouveau `core/session_summary.py` (écriture et lecture du fichier) ;
- `core/race_state.py` (le message `race.state` contient `summary`) ;
- `web/tabs/endurance.html` et `web/js/endurance.js` ;
- les tests : `tests/test_engineer_race.py`, `tests/test_race_state.py` (ou la suite existante de l'état de course) et `tests/test_lmu_dash.py`.

**Contenu du bilan**, tenu à jour pendant la séance et figé au changement de séance :
- séance, circuit et voiture ;
- tours ;
- meilleur tour et tour moyen (tours propres) ;
- position finale (catégorie) ;
- arrêts ;
- consommation par tour ;
- points de limites de piste ;
- date.

**Écran d'attente :** sous « Dernier circuit », un bloc « Dernière séance ». Exemple :

> « Course · Silverstone — 23 tours · meilleur 1:51.700 · moyenne 1:52.430 · P5 en Hypercar · 2 arrêts »

Sans bilan, le bloc est caché.

**Fichier :** `data/engineer/derniere-seance.json` (`COCKPIT_SESSION_SUMMARY` pour les tests).

**Tests :**
- bilan juste après une séance simulée ;
- envoyé dans `race.state` ;
- affiché en attente et caché sans bilan ;
- relu après un redémarrage (nouvel objet) ;
- fichier abîmé sans plantage.

### Tâche 4 : Repère dans le rapport de diagnostic (n° 17)
**Fichiers :** `tools/diagnostic.py` et son test (s'il existe ; sinon un test dans `tests/test_recorder.py`).

Le rapport liste les repères avec l'heure, le tour et l'appareil, pour retrouver l'instant signalé.

### Tâche 5 : annonces vocales (n° 10)
**Fichiers :**
- nouveau `services/voice.py` (voix de Windows par SAPI dans un fil à part ; `COCKPIT_VOICE_DRY_RUN` = noter sans parler) ;
- `core/engineer.py` ou `core/websocket.py` (déclenchement) ;
- `core/websocket.py` (message `voice.enabled`) ;
- `web/js/settings.js` (interrupteur) ;
- `tests/_common.py` ;
- nouveau `tests/test_voice.py`.

**Ce qui est annoncé :**
- un nouveau message de l'ingénieur de niveau rouge ou orange : carburant critique, dégâts, pénalité, freins chauds, « Rentrez ce tour » ;
- les bandeaux limiteur oublié et pénalité.

Le texte annoncé est le titre du message, au plus une fois par alerte (clé + titre), et au plus une annonce toutes les 5 s.

**Réglage :** il est enregistré sur le PC (`data/voice_settings.json`, `COCKPIT_VOICE_SETTINGS` pour les tests) et renvoyé aux tablettes.

**Tests :**
- une alerte orange donne une annonce (notée, sans son) ;
- la même alerte ne donne pas de deuxième annonce ;
- un message blanc n'est pas annoncé ;
- réglage désactivé : rien ;
- l'interrupteur envoie `voice.enabled` ;
- aucune voix réelle pendant les tests.

### Tâche 6 : fin de phase
- Lancer la suite complète, jeu fermé.
- Mettre à jour le journal, `ESSAIS-A-FAIRE.md` (recopier les règles ; tour de formation ; feux ; bilan sur l'écran d'attente ; voix entendue et coupée par le réglage ; Repère dans le rapport ; relevé de la batterie pour le n° 19) et `CLAUDE.md`.
- Faire le rapport, puis attendre l'accord avant la phase 7 (séances réelles, réglage des seuils, conseil batterie).

## Ce qui n'est pas dans cette phase
- le conseil deploy / regen (n° 19), en attente de validation sur les relevés ;
- les voix autres que celle de Windows ;
- l'iPad.
