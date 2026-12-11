# Dash simplifié, phase 3 : ingénieur (carburant) — plan

> Exécution : une tâche après l'autre, tests d'abord ; sauvegarde dans `archive/avant_simplifie_phase3_2026-12-11/` avant de commencer.

**But :** un plan d'arrêt juste dès le premier tour, une vérification du menu des stands avant l'arrêt et un objectif d'économie quand on peut finir sans s'arrêter (améliorations n° 1, 3 et 11).

**Spec :** [SPEC-dash-simplifie-LMU.md](SPEC-dash-simplifie-LMU.md) § 6 (n° 1, 3, 11), § 7 et § 9 (phase 3).

**Architecture :** tout se calcule sur le PC (`core/engineer.py`) ; les tablettes affichent. La consommation mémorisée vit dans un nouveau module `core/fuel_memory.py`, avec un fichier sur le PC hors Git.

## Contraintes générales
- Mêmes règles que les phases 1 et 2 : français, « -- » quand une donnée manque, tests sans commander le PC, règles SimHub recopiées par l'utilisateur, relevés hors Git.
- Toute valeur de plugin incohérente est ignorée : négative ou nulle, plus que le réservoir, ou plus de 100 % de VE (spec § 7).
- Plus de message « Je mesure votre consommation » (spec § 7).

## Points de vigilance (à couvrir par les tests)
1. Le plugin donne une valeur folle au premier tour (0, négative, plus que le réservoir) : elle est ignorée.
2. On change de voiture ou de circuit : la mémoire d'une autre voiture ou d'un autre circuit n'est jamais utilisée.
3. Le fichier de mémoire est absent, vide ou abîmé : l'ingénieur continue sans lui, sans planter.
4. Le menu des stands n'est pas transmis : pas d'alerte inventée.
5. L'économie demandée est irréaliste (plus de 10 % de la consommation) : pas d'objectif, le plan d'arrêt reste.

---

### Tâche 1 : valeurs des plugins tant qu'il n'y a pas de mesures
**Fichiers :**
- `../DLL_Simhub/livraison/cockpitos_bridge_rules.json`, avec sauvegarde dans `../DLL_Simhub/archive/` ;
- `core/telemetry.py` ;
- `core/engineer.py` ;
- `tests/test_new_data.py` et un nouveau `tests/test_engineer_fuel.py`.

**Nouvelles règles :**
- `fuel.vePerLapPlugin` : `Energy.VE.PerLast5ClearLap_%`, sinon `PerLast5Lap_%` ;
- `fuel.veRefillPercent` : `Energy.VE.toRefill_safe_%`.

**Modèle :** `FuelData` déclare `lapsByFuel` et `lapsByEnergy`. Ces deux règles existent déjà, mais leurs valeurs étaient jetées faute de champ.

**Ingénieur :**
- Tant qu'il n'a pas 2 tours mesurés, `fuelPerLap` et `vePerLap` viennent du plugin (`fuel.avgConsumptionPerLap`, `fuel.vePerLapPlugin`).
- Nouveau champ `values.fuelSource` : `mesure`, `memoire`, `plugin` ou `None`.

**Tests :** valeur du plugin utilisée au tour 1 ; valeurs incohérentes ignorées ; la mesure prend le relais au 2ᵉ tour ; plus de message « Je mesure… ».

### Tâche 2 : consommation mémorisée par voiture et circuit
**Fichiers :**
- nouveau `core/fuel_memory.py` ;
- `core/engineer.py` ;
- `tests/_common.py` (variable `COCKPIT_FUEL_MEMORY`) ;
- nouveau `tests/test_fuel_memory.py`.

**Le fichier :** `data/engineer/consommation.json`, hors Git. Pour chaque couple voiture + circuit, il garde la consommation par tour en litres et en VE, le nombre de tours et la date.
- Voiture = `car.name`, sinon `car.model`. Circuit = `session.trackName`.

**Écriture :**
- quand on a au moins 3 tours propres, à la fin d'un relais (entrée aux stands) ou de la séance ;
- c'est une moyenne pondérée par le nombre de tours ;
- le fichier est écrit en entier d'un coup, sur une copie temporaire.

**Ordre d'utilisation [choix par défaut] :**
1. vos mesures de la séance ;
2. la mémoire ;
3. le plugin.

Raison : la mémoire vient de vos propres tours sur la même voiture et le même circuit, alors que la moyenne du plugin repart de zéro.

**Tests :**
- relais de 4 tours → fichier écrit, puis nouvelle séance : la mémoire est utilisée dès le tour 1 ;
- autre voiture ou autre circuit : la mémoire n'est pas utilisée ;
- fichier abîmé : ignoré ;
- les tests écrivent dans `tests/.output/`, jamais dans `data/`.

### Tâche 3 : vérification du menu des stands (n° 3)
**Fichiers :**
- `core/engineer.py` ;
- `web/js/endurance.js` et `web/css/endurance.css` (une couleur seulement) ;
- tests `test_engineer_situation` et `test_lmu_dash`.

**Nouvelle règle de message**, priorité 44, juste avant « Rentrez » : en course, quand l'arrêt est dans 2 tours au plus et que `pitMenu` est transmis.
- Énergie ou carburant prévus par le menu < besoin : « Menu des stands : remettez au moins +42 % ».
- Pneus à changer d'après l'ingénieur, mais aucun changement prévu au menu : « Menu des stands : pneus non changés ».

**Situation « Rentrez » :** nouveau champ `tyresOver`. Sur la Samsung, la case « Pneus » passe alors en orange.

**Tests :** chaque alerte ; rien quand le menu est absent ; rien quand l'arrêt est dans plus de 2 tours.

### Tâche 4 : objectif d'économie (n° 11)
**Fichiers :** `core/engineer.py` et `tests/test_engineer_fuel.py`.

**Quand :** en course, s'il faut 1 arrêt mais qu'économiser au plus 10 % par tour permettrait de finir sans arrêt [seuil par défaut, à régler en phase 7].

**Message :** « Économisez 0,15 L / tour pour finir sans arrêt », ou « 0,3 % de VE / tour » si l'énergie limite.

**Suivi :** après chaque tour, « Objectif tenu » (vert) ou « 0,05 L de trop ce tour » (orange). Le message de plan normal revient si l'objectif devient impossible.

**Nouveaux champs :** `values.saveTarget`, `values.saveUnit` et `values.lastLapVsTarget`.

**Tests :** objectif proposé ; refusé au-delà de 10 % ; tenu ; manqué ; disparaît quand le plan passe à 0 arrêt.

### Tâche 5 : fin de phase
- Suite complète jeu fermé.
- Journal, `ESSAIS-A-FAIRE.md` (recopier les règles, vérifier le fichier de mémoire après une séance), `TRANSITIONS.md` si besoin, `CLAUDE.md`.
- Rapport, puis attendre l'accord avant la phase 4.

## Ce qui n'est pas dans cette phase
Delta en direct et tour idéal (phase 4) ; trafic, undercut, bilan de relais, freins (phase 5) ; conseil batterie (phase 6).
