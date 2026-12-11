# Dash simplifié, phase 1 (iPad) — plan de mise en œuvre

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** l'onglet Course de l'iPad passe à la version simplifiée validée : pneus en 2 × 2 avec case centrale selon la catégorie, électronique selon la catégorie, fenêtre de réglage refaite, button box 3 × 4 (Séance, Siège, Repère, mode siège), onglets plus grands et réactifs, plus d'alerte sur l'iPad.

**Architecture:** le PC déduit la catégorie de la voiture et la page de séance (essais / qualif / course, automatique ou choisie au bouton) et les envoie aux tablettes ; l'iPad n'affiche que. Les six réglages du siège sont des touches de la button box comme les autres (choisies dans les Réglages) ; « Repère » écrit un événement dans la boîte noire.

**Tech Stack:** Python 3 (FastAPI, Pydantic), WebSocket, HTML / CSS / JavaScript ES5 (Safari 15). Tests : scripts `tests/` (`check` / `finish`), Playwright (Edge).

**Spec:** [SPEC-dash-simplifie-LMU.md](SPEC-dash-simplifie-LMU.md) § 5 (iPad), § 2 (contraintes), § 9 phase 1. Maquette de référence : `maquette/simplifie-2026-12/ipad-*.png` et `maquette-complete.html`.

## Global Constraints

- Avant le premier changement de code : l'utilisateur confirme que la copie est à jour. Sauvegarde des fichiers touchés dans `archive/avant_simplifie_phase1_<date>/`.
- **Pas de commit ni d'envoi sur GitHub sans demande de l'utilisateur** (remplace les étapes « Commit »).
- iPad : JavaScript ES5 (pas de `let`, `const`, flèches, `class`) ; Safari 15 (ni `color-mix`, ni `cqw`, ni `round()` CSS).
- Libellés : 17 px minimum sur l'iPad, pas de petites capitales espacées ; une donnée absente s'affiche « — ».
- Cibles : à 768 × 1024, boutons de la button box ≥ 230 × 110, onglets ≥ 230 × 84 ; rien de coupé à 768 × 954 et 768 × 921.
- Aucune alerte sur l'iPad (bandeau, cadre, schéma des dégâts) : elles sont sur la Samsung (phase 2).
- Les tests ne commandent jamais le PC (variables de `tests/_common.start_server`) ; suite complète **jeu fermé**.
- Places de la button box (spec § 5.3) : ligne 1 Limiteur, Phares, Séance ; ligne 2 Arrêt stand, Reset FFB, Siège ; ligne 3 Contact, Démarreur, Échap ; ligne 4 Essuie-glace, Nuit, Repère.

## Review Focus

1. Catégorie inconnue, ou qui change en cours de séance (autre voiture) : l'iPad suit à la trame suivante ; inconnue = ce que la voiture transmet (tâche 4).
2. Réglage du siège sans touche choisie : l'appui ne fait rien d'autre qu'un court message sur le bouton « à choisir dans les Réglages » (tâches 3 et 5).
3. Hypercar avec un ancien plugin (batterie, deploy ou regen absents) : « — » dans la case centrale, aucune erreur (tâche 4).
4. Kiosk sans plein écran (954 et 921 de haut) : zone d'état réduite, rien de coupé, boutons ≥ 80 de haut (tâche 5).
5. « Séance » appuyé pendant l'attente (pas de course) : la page change quand même et est conservée jusqu'au prochain changement de séance du jeu (tâche 2).

---

### Task 1: Catégorie de la voiture

**Files:**
- Create: `core/car_category.py`, `tests/test_car_category.py`
- Modify: `core/telemetry.py` (modèle `CarData`, champ `car`, flux allégé), `core/standings.py` (`apply`), `tests/run_all.py`

**Interfaces:**
- Produces: `car_category(raw: str | None) -> str | None` → `"HY" | "LMP2" | "LMP3" | "GT3" | "GTE" | None` ; la trame reçoit `playerClass` (même valeurs) ; `combine_view` transmet `playerClass`.

- [ ] **Step 1:** écrire `tests/test_car_category.py` :

```python
for raw, cat in (("Hyper", "HY"), ("Hypercar", "HY"), ("LMH", "HY"), ("LMDh", "HY"), ("LMP2", "LMP2"), ("LMP2_ELMS", "LMP2"), ("LMP3", "LMP3"),
                 ("GT3", "GT3"), ("LMGT3", "GT3"), ("GTE", "GTE"), ("LMGTE", "GTE"), ("", None), (None, None), ("Formule", None)):
    check(car_category(raw) == cat, f"{raw!r} → {cat}")
f = {"car": {"class": "Hyper"}, "standings": [{"isPlayer": True, "vehicleClass": "GT3"}]}
apply(f); check(f["playerClass"] == "GT3", "le classement l'emporte sur car.class")
f = {"car": {"class": "Hyper"}}; apply(f); check(f["playerClass"] == "HY", "repli sur car.class")
check(combine_view({"playerClass": "HY"})["playerClass"] == "HY", "transmis à l'iPad")
```

  Plus une trame envoyée au serveur de test avec `car` : acceptée (200) et `car.class` rediffusé.
- [ ] **Step 2:** lancer `PYTHONUTF8=1 python tests/run_all.py car_category` → échec.
- [ ] **Step 3:** écrire `car_category` (comparaison en minuscules, « gte » avant « gt3 » n'est pas ambigu ; « p2 » / « p3 » ; « hyper », « lmh », « lmdh ») ; `CarData(name, id, model, class_)` avec alias `class` ; `apply` pose `frame["playerClass"]` (ligne `isPlayer` du classement reconstruit, sinon `car.class`), y compris quand les listes des concurrents manquent ; `_COMBINE_TOP` + `"playerClass"`.
- [ ] **Step 4:** test → OK ; `standings`, `new_data` → OK.

### Task 2: Page de séance (automatique ou choisie)

**Files:**
- Create: `core/dash_page.py`, `tests/test_dash_page.py`
- Modify: `core/telemetry.py` (`_feed_engineer` appelle `dash_page.on_session`), `core/websocket.py` (message `dash.page.next`, état envoyé à la connexion), `tests/run_all.py`

**Interfaces:**
- Produces: `DashPage.next() -> dict`, `DashPage.on_session(kind: str | None) -> dict | None` (dict seulement si la page change), `DashPage.state() -> dict` = `{"type": "dash.page", "page": "practice"|"qualifying"|"race", "manual": bool}` ; instance `dash_page`. Message client → serveur `{"type": "dash.page.next"}` (Samsung ou iPad) ; serveur → tous : `dash.page`.

- [ ] **Step 1:** tests unitaires : départ `race`, `manual` faux ; `on_session("practice")` → page `practice` ; `next()` → `qualifying`, `manual` vrai ; `on_session("practice")` répété → rien ne change (la page choisie tient) ; `on_session("race")` (nouvelle séance) → `race`, `manual` faux ; `next()` depuis `race` → `practice` (cycle) ; `on_session(None)` (menus) → rien. Test serveur : deux WebSocket, l'un envoie `dash.page.next`, les deux reçoivent `dash.page` ; à la connexion (`device.hello`), l'état est envoyé.
- [ ] **Step 2:** test → échec.
- [ ] **Step 3:** implémenter ; diffusion par `ws_manager.broadcast` ; le type de séance vient de `engineer.state()["session"]`.
- [ ] **Step 4:** test → OK ; `race_state`, `combine_roles` → OK.

### Task 3: Nouveaux boutons : siège et Repère

**Files:**
- Modify: `services/scancode_input.py` (`DEFAULT_BUTTONS`), `core/websocket.py` (message `diag.marker`), `web/js/settings-buttonbox.js` (`NAMES`), `tests/test_combine_buttons.py`, `tests/test_buttonbox_settings.py`

**Interfaces:**
- Produces: boutons `seat_fov_down`, `seat_fov_up`, `seat_back`, `seat_forward`, `seat_down`, `seat_up` (touche vide par défaut) ; message `{"type": "diag.marker"}` → `recorder.event("repere", appareil=<rôle>)` et réponse `{"type": "diag.marker.ack", "recording": bool}`.

- [ ] **Step 1:** tests : la liste des Réglages contient les 6 boutons, noms « Siège : vision − », « Siège : vision + », « Siège : reculer », « Siège : avancer », « Siège : descendre », « Siège : monter », touche vide ; leur choisir une touche (`buttonbox.set`) puis `buttonbox.press` → appui simulé (essai à blanc) ; sans touche → `buttonbox.ack` avec `ok` faux et la raison « aucune touche » ; `diag.marker` pendant un relevé → événement `repere` dans `evenements.jsonl`, ack `recording` vrai ; hors relevé → ack `recording` faux.
- [ ] **Step 2:** tests → échec.
- [ ] **Step 3:** implémenter (une touche vide = refus sans appui).
- [ ] **Step 4:** tests → OK.

### Task 4: Zone d'état et électronique selon la catégorie, fenêtre de réglage

**Files:**
- Modify: `web/combine.html` (zone `#zone`, `#elec`, `#dial`), `web/css/combine.css`, `web/js/combine-tab-course.js` (`paintTyres`, `paintMid`, `paintElec`, `showDial` ; retrait de `paintDamage` et du schéma), `tests/test_combine_state.py`, `tests/test_combine_page.py`

**Interfaces:**
- Consumes: `playerClass` (tâche 1) ; `dash.page` (tâche 2) pour le contenu de la case centrale ; `engineer.values.autonomyLaps`.
- Produces: `window.CombineCourse.paint(frame)` inchangé (les tests s'en servent).

Contenu (spec § 5.1, 5.2, 5.4) :
- Pneus 2 × 2 : coin AVG / AVD / ARG / ARD (17 px), température (bleu < 76, rouge > 95), barre et % de gomme (orange < 75).
- Case centrale : HY = « Batterie » % (`hypercarBatteryPercent`) + barre, « Deploy » (`electronics.engineMap`), « Regen » (`electronics.regenSetting`), VE % (`fuel.ersPercent`) ; GT3 = VE % + barre + tours (`autonomyLaps`) ; autres et inconnue = litres + barre (`liters / maxCapacity`) + tours ; inconnue avec `ersPercent` et batterie présents = comme HY.
- Électronique : cases `abs, bb, bbm, tc, tcs, tcc, arbf, arbr` ; visibles selon le tableau (ABS : GT3 ; MIG : HY, LMP2, LMP3 ; barres : HY) ; catégorie inconnue = toutes les cases dont la valeur est transmise ; groupe vide masqué ; codes TC, SLIP, CUT, ABS, BB, MIG, AV, AR.
- Fenêtre de réglage : nom du réglage en grand dans la couleur du groupe, « ancienne → nouvelle », nouvelle valeur en très grand, échelle des crans quand le maximum est connu ; 2 s comme aujourd'hui.

- [ ] **Step 1:** adapter `tests/test_combine_state.py` : pour chaque catégorie (HY, LMP2, LMP3, GT3, GTE, inconnue), cases d'électronique visibles exactement celles du tableau ; case centrale (HY : `#mid-batt` « 62 », `#mid-deploy` « 7 », `#mid-regen` « 5 », `#mid-ve` « 41 » ; GT3 : VE et tours ; LMP2 : litres et tours) ; HY sans batterie → « — » ; plus d'élément `#damage` ni d'étiquette « Dégâts » même avec des dégâts dans la trame ; pneus dans l'ordre visuel AVG, AVD, ARG, ARD sur deux lignes ; fenêtre de réglage : TC 4 → 5 sur 11 → `#dial-v` « 5 », `#dial-from` « 4 → », 11 crans dont 5 allumés ; aucun texte hors de sa case ; capture `combine-simplifie-<cat>.png`.
- [ ] **Step 2:** tests → échec.
- [ ] **Step 3:** implémenter selon la maquette `ipad-HY-normal.png` (zone 262 px, grille `1fr 210px 1fr`, électronique 118 px).
- [ ] **Step 4:** `combine_state`, `combine_page` → OK ; captures contrôlées à l'œil contre la maquette.

### Task 5: Button box 3 × 4, mode siège, onglets

**Files:**
- Modify: `web/combine.html` (`#bbx`, barre d'onglets), `web/css/combine.css`, `web/js/combine-tab-course.js` (boutons, mode siège, Séance, Repère, Nuit au premier contact), `web/js/combine-core.js` (onglets au premier contact), `tests/test_combine_page.py`, `tests/test_combine_buttons.py`

**Interfaces:**
- Consumes: `dash.page` / `dash.page.next` (tâche 2) ; boutons et `diag.marker` (tâche 3).

Comportement :
- Places fixes (contraintes globales). « Séance » : sous-libellé = page en cours (Essais / Qualif / Course), appui → `dash.page.next`. « Repère » : appui → `diag.marker`, le bouton s'allume 1 s.
- « Siège » : la button box passe en mode siège : Vision − (1,1), Vision + (1,2), Séance (1,3) ; Reculer (2,1), Avancer (2,2), **Retour** (2,3, même case que Siège) ; Descendre (3,1), Monter (3,2), Échap (3,3) ; ligne 4 = bandeau « Siège ». Les six réglages envoient `buttonbox.press` comme les autres boutons ; sans touche, le bouton affiche 1,5 s « à choisir dans les Réglages ».
- Sous-libellés seulement pour un état (essuie-glace, Séance, limiteur « activé ») ; « maintenir » et « menu du jeu » retirés ; libellés courts : Limiteur, Arrêt stand, Nuit.
- Onglets : icône + nom (Média, Course, Fanatec), 100 px de barre ; changement d'onglet au premier contact (`pointerdown`), l'appui long sur Course (lettres des touches) conservé. « Nuit » au premier contact.

- [ ] **Step 1:** tests : places des 12 boutons (lignes / colonnes mesurées) ; Siège → mode siège (Retour à la même position que Siège, Séance et Échap immobiles), Retour → normal ; un réglage du siège envoie `buttonbox.press` (essai à blanc) ; Séance → `dash.page` reçu et sous-libellé changé ; Repère → `diag.marker.ack` ; tailles à 1024 de haut (boutons ≥ 230 × 110, onglets ≥ 230 × 84) ; à 954 et 921 : rien de coupé, boutons ≥ 80 de haut ; onglet sélectionné dès `pointerdown` (sans `click`) ; aucune erreur JS.
- [ ] **Step 2:** tests → échec.
- [ ] **Step 3:** implémenter (deux jeux de boutons dans le DOM, positions par `grid-row` / `grid-column`, classe `seat-mode` sur `#bbx`).
- [ ] **Step 4:** `combine_page`, `combine_buttons`, `buttonbox_settings`, `combine_fanatec`, `combine_media` → OK.

### Task 6: Fin de phase

- [ ] **Step 1:** suite complète **jeu fermé** `PYTHONUTF8=1 python tests/run_all.py` → toutes les suites OK (compter les suites au résumé).
- [ ] **Step 2:** journal (fichiers touchés, choix, annulation), `ESSAIS-A-FAIRE.md` (sur le vrai iPad : lisibilité, cibles, mode siège après avoir choisi les touches dans LMU et dans les Réglages, Séance, Repère), `TRANSITIONS.md` (messages `dash.page`, `diag.marker`).
- [ ] **Step 3:** rapport à l'utilisateur ; **attendre son accord** avant la phase 2.
