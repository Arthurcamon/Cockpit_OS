# Plan : widgets de la Samsung, phase 1

> **Pour l'exécutant :** superpowers:executing-plans (tâche par tâche, test d'abord). **Aucun commit ni envoi sans demande de l'utilisateur** : les étapes « commit » habituelles sont remplacées par la suite de tests.

**But :** une seule page Samsung à deux emplacements ; widgets Classement, Chrono, Énergie ; sélection dans les Réglages ; bouton « Widgets » sur l'iPad ; case batterie seule en Hypercar.
**Spec :** [SPEC-widgets-samsung.md](SPEC-widgets-samsung.md) · maquettes `maquette/widgets-2026-12/`.
**Architecture :** le PC tient la sélection et le widget affiché de chaque côté (`core/widgets.py`, qui remplace `core/dash_page.py`) et diffuse `widgets.state`. La Samsung déplace des panneaux tout faits d'un emplacement à l'autre ; elle ne reconstruit pas de HTML à chaque trame.

## Contraintes
- Interface et documentation en français ; tablette Galaxy Tab A8 1920×1200, ni flou ni ombre animée ; iPad en ES5 (Safari 15).
- Les tests ne commandent jamais le PC et n'écrivent jamais dans `data/` (`COCKPIT_WIDGETS` → `tests/.output/widgets.json`, posé par `tests/_common.start_server`).
- Ne pas toucher Forza / Automobile. Sauvegarde dans `archive/avant_widgets_phase1_<date>/` avant la première tâche.
- Phases suivantes (plans à part) : Carte ; Devant / derrière, Météo, Voiture ; volant.

## À vérifier à la relecture (cas que les tests risquent d'oublier)
1. Un seul widget actif d'un côté : toucher ne fait rien, pas de points.
2. Les deux côtés n'ont qu'un même widget actif : le côté droit garde un autre widget disponible, jamais un emplacement vide.
3. Fichier `widgets.json` abîmé ou citant un widget inconnu : valeurs par défaut, pas d'erreur au démarrage.
4. Une situation (Rentrez) arrive pendant un coup d'œil à gauche : la situation s'affiche dès qu'on lâche, jamais masquée durablement.
5. Tablette rechargée en pleine course : elle reprend les mêmes widgets (état envoyé à la connexion).

## Tâche 1 : état des widgets sur le PC
**Fichiers :** créer `core/widgets.py`, `tests/test_widgets.py` ; modifier `core/websocket.py` (l. 745 et 871-906), `core/telemetry.py` (l. 495), `tests/_common.py`, `tests/run_all.py` ; supprimer `core/dash_page.py`, `tests/test_dash_page.py`.

**Produit :**
- `AVAILABLE = ("classement", "chrono", "energie")` (les phases suivantes l'allongent), `SIDES = ("left", "right")`.
- `Widgets(path)` : `state()`, `next(side)`, `choose(side, widget, field, value)` avec `field` dans `active | start | quick` ; les trois renvoient l'état.
- État : `{"type": "widgets.state", "available": [...], "sides": {"left": {"active": [...], "start": "chrono", "quick": null, "shown": "chrono"}, "right": {... "classement"}}}`.
- Messages reçus : `{"type": "widgets.next", "side": "left"}`, `{"type": "widgets.set", "side", "widget", "field", "value"}` ; réponse diffusée à tous.
- Fichier : `{"left": {"off": [], "start": "chrono", "quick": null}, "right": {...}}` (on note les widgets **décochés**, pour qu'un widget ajouté plus tard soit actif). `shown` n'est pas écrit : au démarrage, `shown = start`.

**Tests (écrits et vus en échec d'abord) :**
- départ : tout actif, `chrono` / `classement`, aucun coup d'œil ;
- `next("left")` : `chrono → energie → chrono` quand la droite montre `classement` (widget de l'autre côté sauté) ;
- décocher un widget affiché passe au suivant actif ; le dernier actif d'un côté ne se décoche pas ;
- `start` : l'active ; refusé si c'est le départ de l'autre côté ; décocher le départ le reporte sur l'actif suivant ;
- `quick` : un par côté, `value: false` le retire, n'exige pas `active` ;
- côté, widget ou champ inconnu : rien ne change ; fichier abîmé : valeurs par défaut ;
- relecture du fichier : même sélection, `shown == start` ;
- serveur : état envoyé à la connexion, `widgets.next` de l'iPad reçu par la Samsung.

## Tâche 2 : page unique et panneaux de la Samsung
**Fichiers :** `web/tabs/endurance.html`, `web/js/endurance.js`, `web/css/endurance.css`, `tests/test_lmu_dash.py`.

**Consomme :** `widgets.state`, `widgets.next`.
**Produit :** `section.en-slot[data-slot="left|right"]` ; panneaux `div.en-w[data-w="classement|chrono|energie"]` rangés dans `#en-pool` quand ils ne sont pas affichés ; `Endurance.onServerMessage` traite `widgets.state`.

- L'en-tête garde le nom de la séance (celle du jeu : `engineer.session`, sinon `session.type`), qui n'est plus un bouton. Les colonnes du classement en dépendent comme avant.
- Les situations restent dans l'emplacement gauche et masquent son panneau.
- La frise du relais et le bloc « Course » disparaissent ; la quantité à remettre passe dans Énergie.
- Points en haut d'un emplacement : un par widget actif, celui affiché plein ; aucun s'il n'y en a qu'un.
- Toucher (relâché avant 500 ms) : `widgets.next`. Maintenir 500 ms : le widget `quick` remplace le panneau tant que le doigt reste ; rien si `quick` est absent ou déjà affiché de l'autre côté.

**Tests :** une seule page quelle que soit la séance ; le panneau suit `widgets.state` ; toucher envoie `widgets.next` avec le bon côté ; maintien puis relâchement ; situations à gauche ; aucun débordement pour les neuf couples gauche / droite possibles.

## Tâche 3 : widget Chrono
**Fichiers :** mêmes fichiers que la tâche 2.
Contenu et ordre de la maquette `1-chrono-classement` : meilleur tour (violet) ; « Dernier tour » (`session.lastLapTimeSeconds`) et « Tour idéal » (`values.idealLap`) ; delta en direct ; trois secteurs ; courbe « Vos tours » (`engineer.stintLaps`, sans ligne de moyenne). Retirés : écart à la pole, jauge carburant.
**Tests :** dernier tour affiché (`1:52.104`), « -- » sans tour ; plus aucun texte « pole » ; secteurs et delta comme avant.

## Tâche 4 : widget Énergie
**Fichiers :** mêmes fichiers que la tâche 2.
Contenu de la maquette `2-energie-carte`, à gauche :

| Ligne | Valeur | Sans la donnée |
|---|---|---|
| Grand chiffre | `values.autonomyLaps` « tours », puis `autonomyLaps × paceSeconds` en minutes | « -- », minutes masquées |
| Jauge | `fuel.ersPercent`, sinon `fuel.liters / fuel.maxCapacity` (libellé « Carburant ») | vide |
| À bord | VE % et litres | case VE masquée sans VE |
| Conso par tour | `values.vePerLap` (% VE), `values.fuelPerLap` (L) | « -- » |
| Pour finir la séance | `remplir à {refuelVeTarget} %` (VE) ou `remettre +{refuelLiters} L` ; « arrêt à la fin du tour {pitLap} » ; « sans arrêt » si `stops == 0` | « -- » |
| Pour éviter un arrêt | `saveTarget`, `saveUnit` | bloc masqué |

Couleur : ambre sur « Pour finir la séance » quand un arrêt est prévu.
**Tests :** les six lignes avec VE ; voiture sans VE (litres) ; `stops = 0` ; pas d'économie = bloc masqué ; pas de courbe.

## Tâche 5 : sélection dans les Réglages
**Fichiers :** `web/tabs/settings.html` (ligne « Widgets du dash » dans le groupe Interface, page `data-page="widgets"`), créer `web/js/settings-widgets.js`, `web/js/app-ws.js` (cas `widgets.state` → `State.widgets`, puis la page Réglages et `Endurance`), la feuille des Réglages, `web/index.html` (le script), créer `tests/test_widgets_settings.py`.
- Maquette `5-selection` : une ligne par widget de `available`, et par côté Actif (case), Au départ (rond), Coup d'œil (rond). Chaque toucher envoie `widgets.set` ; l'affichage ne change qu'à la réponse.
- Vignettes : une image fixe par widget (`assets/widgets/<nom>.png`, tirées des maquettes, noms inventés).

**Tests :** la table suit `widgets.state` ; chaque case envoie le bon message ; le rond « Au départ » pris par l'autre côté est grisé et sans effet.

## Tâche 6 : iPad
**Fichiers :** `web/combine.html`, `web/js/combine-tab-course.js`, `tests/test_combine_bbx.py`, `tests/test_combine_state.py`.
- « Séance » devient « Widgets » (`data-act="widgets"`, sous-titre vide) : relâché avant 500 ms → `widgets.next` à gauche ; maintenu 500 ms → à droite, une seule fois.
- Hypercar : la ligne « … % VE » sous la batterie est masquée ; GT3 et LMP2 inchangés.

**Tests :** les deux messages ; `mid-2` masqué en Hypercar, visible en GT3 et LMP2 ; ES5 (test existant).

## Tâche 7 : clôture
- [ ] `PYTHONUTF8=1 python tests/run_all.py`, jeu fermé : toutes les suites passent (38 : une de plus).
- [ ] Captures de la Samsung (les neuf couples) et des Réglages, comparées aux maquettes.
- [ ] Journal (état, décisions, fichiers, annulation), `ESSAIS-A-FAIRE.md`, `CLAUDE.md`.
- [ ] Rapport, puis attendre l'accord avant la phase 2.
