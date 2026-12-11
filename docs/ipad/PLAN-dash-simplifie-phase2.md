# Dash simplifié, phase 2 (Samsung) — plan de mise en œuvre

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** le dash « Le Mans Ultimate » de la Samsung passe aux trois pages simplifiées validées (course, qualification, essais), avec les situations du bloc gauche (Rentrez ce tour, Dégâts critiques, Pluie) et les bandeaux (drapeaux jaune et bleu, limiteur oublié, pénalité).

**Architecture:** le PC calcule tout : l'ingénieur ajoute à son état la situation du bloc gauche et le bandeau en cours ; le menu des stands du jeu arrive par de nouvelles règles SimHub. La page suit `dash.page` (phase 1). `endurance.js` n'affiche que.

**Tech Stack:** Python 3 (FastAPI, Pydantic), règles JSON du plugin SimHub (`../DLL_Simhub/livraison/`), HTML / CSS / JavaScript ES5. Tests : scripts `tests/`, Playwright (Edge).

**Spec:** [SPEC-dash-simplifie-LMU.md](SPEC-dash-simplifie-LMU.md) § 4 (Samsung), § 7 (carburant), § 8 (données), § 9 phase 2. Maquettes : `maquette/simplifie-2026-12/samsung-*.png` et `maquette-complete.html`.

## Global Constraints

- Copie à jour : confirmée par l'utilisateur pour la phase 1 dans cette séance ; rien n'a changé depuis. Sauvegarde dans `archive/avant_simplifie_phase2_<date>/` ; les règles SimHub (hors Git) sont sauvegardées dans `../DLL_Simhub/archive/`.
- **Pas de commit ni d'envoi sur GitHub sans demande.** Ne jamais compiler le projet du plugin ; seul le fichier de règles change, et c'est l'utilisateur qui le recopie dans `%LOCALAPPDATA%\CockpitOsBridge\`.
- Fichiers autorisés : `endurance*.css`, `endurance.js`, `tabs/endurance.html` (règle levée pour ce chantier) ; `automobile.css` et le dash Forza intouchés.
- Samsung 1920 × 1200 ; libellés ≥ 20 px, pas de petites capitales espacées ; « -- » quand une donnée manque ; pas de flou ni d'ombre animée (seules l'opacité et la rotation bougent).
- **Pas de redite** sur une page (ex. l'écart à la pole n'est que dans le classement ; la position n'est qu'en tête du bloc droit).
- Une valeur de plugin incohérente (négative, ou au-delà du réservoir / de 100 %) est ignorée (spec § 7).
- Tests jamais branchés sur le vrai PC ; suite complète **jeu fermé**.

## Review Focus

1. Situation qui change pendant qu'elle est affichée (dégâts pendant « Rentrez ») : la plus prioritaire gagne à la trame suivante, sans clignotement entre les deux (tâche 2).
2. Menu des stands absent (ancienne version des règles) ou texte inattendu (« 85% » sans tours) : « -- » ou le texte du jeu tel quel, jamais d'erreur (tâches 1 et 2).
3. Classement court (moins de 5 voitures) ou joueur en tête : pas de « ··· », pas de ligne en double (tâche 3).
4. Page choisie à la main (bouton Séance) différente de la séance du jeu : les colonnes et le bloc gauche suivent la page, pas la séance (tâche 3).
5. Drapeau bleu et pénalité en même temps : un seul bandeau (priorité : limiteur oublié > pénalité > jaune > bleu) (tâche 2).

---

### Task 1: Menu des stands (nouvelles règles SimHub)

**Files:**
- Modify: `../DLL_Simhub/livraison/cockpitos_bridge_rules.json` (après sauvegarde), `core/telemetry.py` (modèle `PitMenuData`, champ `pitMenu`), `tests/test_new_data.py`

**Interfaces:**
- Produces: trame `pitMenu = {virtualEnergyText: str, virtualEnergy: float, fuel: float, fuelRatio: float, repairDamage: str, tyreFL/FR/RL/RR: str}`, sources `LMU_NeoRedPlugin.PitMenu.Virtual_Energy_Text`, `.Virtual_Energy`, `.Fuel`, `.FuelRatio`, `.RepairDamage`, `.Tyre.{FL,FR,RL,RR}_TyreChange_Name` (valeurs du catalogue : « 100% 31 laps », 100.0, « 0 », 0.91, « N/A », « No Change »). Rythme `slow`, comme `pit.*`.

- [ ] **Step 1:** tests : le fichier de règles se lit, chaque clé `pitMenu.*` a sa source ; une trame avec `pitMenu` est acceptée et rediffusée telle quelle ; `pitMenu` absent → pas d'erreur.
- [ ] **Step 2:** tests → échec. **Step 3:** ajouter les règles (types `str` et `num` comme `pitState` et `pit.totalSeconds`) et le modèle. **Step 4:** `new_data`, `standings` → OK.

### Task 2: Ingénieur : situation du bloc gauche et bandeau

**Files:**
- Modify: `core/engineer.py`, `tests/test_engineer.py`

**Interfaces:**
- Consumes: `pitMenu` (tâche 1), `damage`, `weather`, `pit`, `penalties`, `isInPit`, `pitLimiterOn`, `speedKmh`, drapeau de session (le champ déjà lu par `setFlag` dans `endurance.js`).
- Produces: `engineer.state()["situation"]` et `["banner"]` :
  - `{"kind": "pit", "autonomyLaps": float, "menu": "100 % · 31 tours" | "30 L" | None, "need": "+42 %" | "+30 L" | None, "needOver": bool, "tyres": "aucun changement" | "4 pneus" | "2 pneus" | None, "pitSeconds": float | None}` ;
  - `{"kind": "damage", "parts": {"aero"|"FL"|"FR"|"RL"|"RR": "hit"|"bad"}, "items": [[libellé, valeur]], "repairSeconds": float | None, "repair": "oui"|"non"|None}` ;
  - `{"kind": "rain", "minutes": int | None, "nodes": [5 × % ou None], "title": str}` ; ou `None`.
  - `banner` : `{"kind": "limiter"|"penalty"|"yellow"|"blue", "text": str}` ou `None`.

Règles (spec § 4.3, 4.4) :
- **pit** (course) : arrêt prévu (`stops` ≥ 1) et `autonomyLaps` < 1 + réserve. `menu` : texte du jeu reformaté (`(\d+)% (\d+) laps` → « 100 % · 31 tours », sinon tel quel) ; voiture sans VE : `pitMenu.fuel` en litres. `need` : `refuelVePercent` / `refuelLiters` ; `needOver` si le besoin dépasse ce que le menu remet. `tyres` : nombre de coins différents de « No Change ». `pitSeconds` : `pit.totalSeconds`.
- **damage** : crevaison, roue perdue, suspension ≥ 0,30 ou aéro ≥ 0,30 **[seuil aéro : choix par défaut]** ; orange = touché, rouge = crevaison / roue perdue ; `repair` d'après `pitMenu.repairDamage` (« N/A » → None).
- **rain** : risque ≥ 30 % dans les 10 minutes (points `n0Rain`…`n4Rain`, calcul actuel de `_rule_weather`) ou piste ≥ 15 % en slicks, ou sèche en pneus pluie ; `title` = celui de la règle météo.
- Priorité rentrez > dégâts > pluie. Une situation reste affichée au moins 3 s (pas d'aller-retour).
- **banner** : limiteur oublié (`isInPit` et limiteur coupé, vitesse > 5 km/h) > pénalité à purger > drapeau jaune > drapeau bleu.
- **Dernier tour** : nouvelle règle de message (course, `lapsRemaining` ≤ 1) « Dernier tour », sans bandeau.

- [ ] **Step 1:** tests unitaires pour chaque situation (déclenchée, pas déclenchée juste sous le seuil), priorité, maintien 3 s, menu absent (`menu` None), texte inattendu (gardé tel quel), valeur incohérente ignorée, chaque bandeau et leur priorité, « Dernier tour ».
- [ ] **Step 2:** tests → échec. **Step 3:** implémenter. **Step 4:** `engineer`, `recorder`, `race_state` → OK ; `tools/ingenieur.py` sur un relevé existant ne plante pas.

### Task 3: Trois pages de la Samsung

**Files:**
- Modify: `web/tabs/endurance.html`, `web/css/endurance.css`, `web/js/endurance.js`, `tests/test_lmu_dash.py` (réécrit), `tests/test_endurance_s2.py`, `tests/test_endurance_r3b.py`, `tests/test_diag_probe.py`

**Interfaces:**
- Consumes: `dash.page` (phase 1, message du WebSocket principal) ; `engineer` (tâche 2) ; classement (`standings`, `session.positionInClass` / `totalInClass`).
- Produces: `window.Endurance.paint(frame)` et `window.Endurance.setPage(page)` pour les tests ; identifiants gardés : `en-stype`, `en-s-posn`, `en-wait*`, `en-back`.

Contenu (maquettes `samsung-course.png`, `samsung-qualif.png`, `samsung-essais.png`) :
- **En-tête :** nom de la page (Course / Qualif / Essais), temps restant « restant », « 12/33 tour » ou « 4 tours », ✕. Toucher le nom de la page = `dash.page.next` **[choix par défaut]**. Le bouton « Touches » quitte l'en-tête (l'appui long sur l'onglet Course de l'iPad reste).
- **Message de l'ingénieur :** titre seul, une ligne, liseré de la couleur du niveau.
- **Course, gauche :** autonomie en grand « tours d'autonomie · 41 % » (VE ; litres sinon) ; frise du relais (blanc jusqu'à « arrêt T18 », orange « remettre +42 % » ; sans arrêt : toute blanche « sans arrêt ») ; courbe du relais (`stintLaps`, meilleur en violet, moyenne en pointillé, « régularité ±0,34 s »).
- **Qualif / Essais, gauche :** meilleur tour en violet « meilleur » ; « Dernier tour contre votre meilleur » : S1 S2 S3 colorés (jaune plus lent, vert mieux) ; courbe « Vos tours » ; jauge « carburant : 3 tours ».
- **Droite :** « P9 /24 · +33,6 s du leader » (course) ou « P4 /24 » ; classement de la catégorie du joueur : le 1er, « ··· », vous ±2 (lignes contiguës sans « ··· » quand elles se touchent) ; colonnes course « Écart » / « Dernier tour » + légende rouge / vert ; qualif et essais « Meilleur tour » (le meilleur en violet) / « Face à vous ».
- Retirés : carte et trafic, filtres de catégories, tuiles, statistiques de l'en-tête.

- [ ] **Step 1:** réécrire `test_lmu_dash.py` : pour chaque page (course, qualif, essais) et une trame de chaque catégorie : textes attendus (valeurs de la maquette), aucune donnée inventée (trame vide → « -- »), aucun texte coupé, libellés ≥ 20 px, pas de redite (le temps du meilleur tour n'apparaît qu'une fois par bloc), classement court et joueur en tête ; page forcée « qualif » pendant une course → colonnes de la qualif ; toucher le titre → `dash.page.next` envoyé ; captures `lmu-simplifie-<page>.png`. Adapter `endurance_s2` (plus de « Touches »), `endurance_r3b` (la carte n'est plus affichée : garder la partie serveur), `diag_probe`.
- [ ] **Step 2:** tests → échec. **Step 3:** implémenter selon les maquettes. **Step 4:** `lmu_dash`, `endurance_s2`, `endurance_r3b`, `diag_probe`, `dash_names` → OK.

### Task 4: Situations et bandeaux à l'écran

**Files:**
- Modify: `web/tabs/endurance.html`, `web/css/endurance.css`, `web/js/endurance.js`, `tests/test_lmu_dash.py`

**Interfaces:**
- Consumes: `engineer.situation`, `engineer.banner` (tâche 2).

Contenu (maquettes `samsung-course-{rentrez,degats,pluie,jaune}.png`) :
- Le bloc gauche est remplacé tant que la situation dure, contour de couleur sur le bloc seulement : **Rentrez ce tour** (rouge, titre qui clignote par l'opacité) : autonomie, « Le jeu va remettre », « Il faut au moins » (orange si `needOver`), « Pneus », « Arrêt estimé » ; **Dégâts critiques** (rouge) : plan de la voiture, liste, réparation, « réparer : oui / non » ; **Pluie** (bleu) : « PLUIE DANS 3 MIN », barres des 5 points de prévision, conseil.
- Bandeau à la place du message de l'ingénieur, cadre de couleur autour de l'écran : jaune « ne doublez pas », bleu « laissez passer », limiteur oublié (rouge clignotant), pénalité (orange).

- [ ] **Step 1:** tests : chaque situation et chaque bandeau à partir d'un état d'ingénieur fourni ; valeurs absentes → « -- » ; rien de coupé ; la situation disparaît quand l'état revient à `None` ; animation limitée à l'opacité ; captures.
- [ ] **Step 2:** tests → échec. **Step 3:** implémenter. **Step 4:** `lmu_dash` → OK.

### Task 5: Fin de phase

- [ ] **Step 1:** suite complète **jeu fermé** → toutes les suites OK (compter au résumé).
- [ ] **Step 2:** journal (choix, fichiers, annulation), `ESSAIS-A-FAIRE.md` (recopier les règles SimHub, redémarrer ; course avec arrêt, choc, pluie, drapeaux, limiteur, pénalité ; vérifier le menu des stands sur un relevé), `TRANSITIONS.md`, `CLAUDE.md`.
- [ ] **Step 3:** rapport ; **attendre l'accord** avant la phase 3.
