# Dash simplifié, phase 5 : course — plan

> Exécution : une tâche après l'autre, tests d'abord. Sauvegarde dans `archive/avant_simplifie_phase5_2026-12-11/` avant de commencer.

**But :** l'ingénieur aide pendant la course :
- trafic à doubler (n° 6) ;
- undercut (n° 7) ;
- bilan de relais (n° 8) ;
- freins (n° 9) ;
- réglages mémorisés (n° 20).

**Spec :** [SPEC-dash-simplifie-LMU.md](SPEC-dash-simplifie-LMU.md), § 6 et § 9 (phase 5).

## Ce que montrent les relevés du 2026-12-04
- **Position de chaque voiture sur la piste** (`trackMap.oppPct`, `oppClass`, `oppName`) : présente dans toutes les trames, jusqu'à 38 voitures. Avec le classement (catégorie, dernier et meilleur tour, aux stands, nombre d'arrêts, écart au leader), cela suffit pour le trafic et l'undercut.
- **Températures de freins** (`brakes.fl…rr`) : en °C, de 21 à 484 °C pour une Hypercar. Les seuils ci-dessous sont des choix par défaut, à régler en phase 7.
- **Électronique** : TC, TC slip, TC cut, ABS, répartition, migration et antiroulis sont présents dans toutes les trames.
- **Aucune nouvelle règle SimHub n'est nécessaire.**

## Contraintes générales
Mêmes règles qu'aux phases précédentes :
- « -- » quand une donnée manque ;
- libellés d'au moins 20 px ;
- seule l'opacité est animée ;
- les tests ne commandent jamais le PC et n'écrivent rien dans `data/` (`COCKPIT_SETUP_MEMORY` pour la nouvelle mémoire).

## Choix par défaut (réversibles, notés au journal)
- **Freins sur l'iPad : pas dans cette phase.** L'iPad n'affiche pas les messages de l'ingénieur ; l'alerte passe par le message de la Samsung.
- **Où a lieu le dépassement :** le secteur, appris sur le circuit (position où le numéro de secteur change). Le jeu ne donne pas les noms des virages.
- **Réglages mémorisés :** ceux de votre meilleur tour propre de la séance.

---

### Tâche 1 : trafic à doubler (n° 6)
**Fichiers :** `core/engineer.py`, nouveau `tests/test_engineer_race.py`.

**Calcul :**
- Voitures devant vous sur la piste, qui ne sont pas aux stands : écart en secondes = écart de position × votre temps au tour.
- Leur rythme : dernier tour, sinon meilleur tour (classement, retrouvé par le nom).
- Vous les rejoignez en écart ÷ (leur temps au tour − le vôtre).
- Une voiture est retenue si vous êtes plus rapide d'au moins 1 s par tour et que vous la rejoignez dans 5 à 30 s.

**Message** (course et qualif, priorité 38, clé `trafic`) : « GT3 lente dans 12 s · secteur 2 ». S'il y en a plusieurs : « 3 voitures lentes dans 12 s · secteur 2 ». Sans secteur appris : la fin « · secteur 2 » disparaît.

**Tests :**
- GT3 plus lente rejointe : temps et secteur justes ;
- voiture aux stands ignorée ;
- voiture de même rythme ignorée ;
- plus de 30 s : pas de message ;
- passage de la ligne (positions 0,95 et 0,05) bien compté ;
- essais : pas de message.

### Tâche 2 : undercut (n° 7)
**Fichiers :** `core/engineer.py`, `tests/test_engineer_race.py`.

**Calcul :**
- Gain des pneus neufs = moyenne de vos 3 derniers tours propres du relais − moyenne des 3 meilleurs de ses 5 premiers tours propres. Il faut au moins 6 tours propres.
- Rival = la voiture juste devant vous dans votre catégorie, dans le même tour et avec le même nombre d'arrêts. L'écart vient de la différence des écarts au leader.

**Message** (course, arrêt prévu dans 3 tours au plus, gain d'au moins 0,3 s et écart plus petit que le gain ; priorité 47, clé `undercut`, blanc) : « Undercut possible sur Bianchi : 1,2 s devant, pneus neufs ≈ 1,8 s ». **[choix par défaut]** Pas d'overcut.

**Tests :**
- undercut proposé ;
- écart trop grand ;
- rival déjà arrêté (nombre d'arrêts différent) ;
- moins de 6 tours propres ;
- arrêt encore loin ;
- autre catégorie devant : ignorée.

### Tâche 3 : bilan de relais (n° 8)
**Fichiers :**
- `core/engineer.py` ;
- `web/tabs/endurance.html`, `web/css/endurance.css` et `web/js/endurance.js` ;
- `tests/test_engineer_race.py` et `tests/test_lmu_dash.py`.

**Calcul :** à la sortie des stands, situation `stint` dans le bloc gauche de la page Course, avec :
- le numéro du relais et le nombre de tours ;
- le tour moyen (tours propres) ;
- le meilleur tour ;
- la consommation par tour (L ou %) ;
- l'écart du tour moyen avec le relais précédent.

**Durée d'affichage :** 45 s, ou jusqu'à la fin du tour de sortie si elle arrive plus tôt. La situation passe après « Rentrez », « Dégâts » et « Pluie » (`SITUATION_ORDER`).

**Samsung :** titre « Relais 2 terminé », 4 cases (« 18 tours », « moyen 1:52.4 », « meilleur 1:51.7 », « 3,1 L / tour ») et une ligne « −0,4 s par tour contre le relais 1 », en vert si plus rapide, en jaune si plus lent. Cette ligne n'apparaît pas pour le premier relais.

**Tests :**
- bilan juste après un arrêt ;
- disparaît après 45 s ;
- pas de bilan sans tour propre ;
- page Course : cases, rien de coupé, capture.

### Tâche 4 : freins (n° 9)
**Fichiers :** `core/engineer.py`, `tests/test_engineer_race.py`.

**Seuils par catégorie (`car_category`)** :

| Freins | Catégories | Trop chauds | Trop froids |
|---|---|---|---|
| Carbone | HY, LMP2 | 850 °C | 250 °C |
| Acier | GT3, GTE, LMP3 et inconnues | 750 °C | 200 °C |

- **Trop chauds :** au-dessus du seuil pendant plus de 3 s.
- **Trop froids :** le maximum du dernier tour propre est sous le seuil.

**Message** (priorité 41, clé `freins`) :
- « Freins avant trop chauds (870 °C) » en orange ;
- « Freins arrière froids (190 °C au plus) » en blanc.

**Tests :**
- chaud pendant 3 s ;
- pic bref ignoré ;
- froid sur un tour ;
- seuils GT3 et Hypercar ;
- pas de freins transmis : rien.

### Tâche 5 : réglages mémorisés (n° 20)
**Fichiers :** nouveau `core/setup_memory.py`, `core/engineer.py`, nouveau `tests/test_setup_memory.py`, `tests/_common.py` (`COCKPIT_SETUP_MEMORY`).

**Mémoire :** `data/engineer/reglages.json`, hors Git, par voiture et par circuit. On y garde TC, TC slip, TC cut, ABS, répartition, migration, carte moteur, antiroulis avant et arrière, regen et deploy, tels qu'ils étaient pendant votre meilleur tour propre. La mémoire est écrite quand ce meilleur tour s'améliore, en fin de relais et en fin de séance (même méthode que la consommation, écriture atomique).

**Message** (priorité 30, clé `reglages`, jusqu'à votre premier tour propre ou jusqu'à ce que tout soit identique) : « Réglages différents de votre meilleur tour : TC 4 (5), répartition 54,0 (55,5) ». Au plus 3 réglages sont cités, puis « … ».

**Tests :**
- mémoire écrite au meilleur tour ;
- différence signalée à la séance suivante ;
- rien si tout est identique ;
- autre voiture ou autre circuit : rien ;
- fichier abîmé sans plantage ;
- les tests n'écrivent pas dans `data/`.

### Tâche 6 : fin de phase
- Lancer la suite complète, jeu fermé, et rejouer un relevé avec `tools/ingenieur.py`.
- Mettre à jour le journal, `ESSAIS-A-FAIRE.md` (trafic contre réalité, seuils des freins, undercut, bilan, fichier des réglages) et `CLAUDE.md`.
- Faire le rapport, puis attendre l'accord avant la phase 6.

## Ce qui n'est pas dans cette phase
- l'overcut ;
- les noms de virages ;
- l'alerte des freins sur l'iPad ;
- la stratégie de pneus.
