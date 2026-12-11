# Dash simplifié, phase 4 : chrono — plan

> Exécution : une tâche après l'autre, tests d'abord ; sauvegarde dans `archive/avant_simplifie_phase4_2026-12-11/` avant de commencer.

**But :** pendant le tour, voir si l'on est plus rapide ou plus lent que son meilleur tour (delta en direct), et connaître son tour idéal (améliorations n° 2 et 14).

**Spec :** [SPEC-dash-simplifie-LMU.md](SPEC-dash-simplifie-LMU.md) § 6 (n° 2 et 14) et § 9 (phase 4). Maquette de la page : `samsung-qualif.png` / `samsung-essais.png`.

## Ce que montrent les relevés du 2026-12-04 (13 séances)
- **Delta du plugin (`session.deltaToSessionBest`) : inutilisable.** Il reste figé pendant des minutes (−62,98 ; 22,49) et saute de ±100 s. Le delta sera donc **calculé sur le PC**.
- **Position sur la piste (`trackMap.playerPct`)** : présente dans toutes les trames, environ 4 par seconde dans les relevés. Le chrono du tour en cours n'est pas transmis ; SimHub l'a (`DataCorePlugin.GameData.CurrentLapTime`).
- **Vos meilleurs secteurs** (`sectorNBestSeconds`, = `Sector1BestTime` de SimHub) : fiables, donc **tour idéal possible**.
- **Secteurs de la pole : pas de source sûre.** `opponents.sectorsBestSplits` ne contient qu'une voiture, sans nom. **[choix par défaut]** Pas d'écart à la pole secteur par secteur dans cette phase. Écart du tour idéal à la pole (meilleur tour du 1er de votre catégorie au classement) à la place. À revoir sur un relevé avec plusieurs voitures.

## Contraintes générales
Mêmes règles que les phases précédentes : « -- » quand une donnée manque, libellés ≥ 20 px, seule l'opacité est animée, tests sans commander le PC, règles SimHub recopiées par l'utilisateur.

## Points de vigilance (à couvrir par les tests)
1. Pas encore de meilleur tour, ou un tour de référence incomplet (passage aux stands, tour invalidé) : pas de delta, « -- ».
2. Retour en arrière sur la piste, saut de la position (tête-à-queue, téléportation au stand) : pas de delta absurde. Le tour est écarté comme référence.
3. Jeu en pause : le chrono du tour ne doit pas avancer.
4. Nouveau meilleur tour : il devient la référence au tour suivant.
5. Changement de séance ou de circuit : la référence est oubliée.

---

### Tâche 1 : chrono du tour en cours
**Fichiers :**
- `../DLL_Simhub/livraison/cockpitos_bridge_rules.json`, avec sauvegarde ;
- `core/telemetry.py` ;
- `tests/test_new_data.py`.

**Règle :** `session.currentLapTimeSeconds` (`DataCorePlugin.GameData.CurrentLapTime`, `timeSpanToSeconds`, rythme `normal`). Champ ajouté à `SessionData`.

**Test :** la règle existe et la valeur est rediffusée.

### Tâche 2 : delta en direct calculé par l'ingénieur
**Fichiers :** `core/engineer.py` et un nouveau `tests/test_engineer_delta.py`.

**Enregistrement :** pendant chaque tour, l'ingénieur garde une trace (position sur la piste 0–1, temps écoulé dans le tour). Le temps vient de `currentLapTimeSeconds`. À défaut, il vient de l'horloge de la séance (arrêtée en pause), puis de l'heure des trames.

**Référence :** la trace de votre meilleur tour propre de la séance (même règle « propre » que pour la consommation). Une trace est écartée si la position recule de plus de 5 % ou saute de plus de 20 % entre deux trames.

**Delta :** temps écoulé maintenant − temps de la référence au même point (interpolation linéaire). Négatif = plus rapide.

**`state()` donne en plus `live`**, au format `{"delta": -0.31, "valid": true}` :
- `valid` faux si le tour en cours est déjà invalidé ou si c'est un tour de sortie des stands ;
- `live` vaut `None` sans référence.

**Tests :**
- delta juste sur une voiture simulée plus rapide puis plus lente ;
- aucun delta au premier tour ;
- tour aux stands écarté comme référence ;
- un nouveau meilleur tour devient la référence ;
- saut de position : pas de valeur folle ;
- pause : le delta ne dérive pas ;
- remise à zéro au changement de séance.

### Tâche 3 : affichage du delta (Samsung, Qualif et Essais)
**Fichiers :**
- `web/tabs/endurance.html`, `web/css/endurance.css`, `web/js/endurance.js` ;
- `tests/test_lmu_dash.py`.

**Où :** sous le meilleur tour, une barre « En direct contre votre meilleur ». Elle part du centre : vers la gauche en vert quand vous êtes plus rapide, vers la droite en jaune quand vous êtes plus lent. La pleine échelle vaut ±1 s. La valeur est écrite en grand (« −0,31 »). Delta « non valide » : barre et chiffre en gris. Pas de référence : « -- ».

**Page Course :** pas de delta **[choix par défaut]**. Le bloc gauche y reste consacré à l'autonomie et au relais.

**Pour garder la place :** la courbe « Vos tours » est moins haute ; la jauge de carburant ne change pas.

**Tests :** barre et chiffre pour un delta négatif, positif, non valide et absent ; rien de coupé ; libellés ≥ 20 px ; capture.

### Tâche 4 : tour idéal
**Fichiers :** `core/engineer.py`, `web/js/endurance.js`, `tests/test_engineer_delta.py`, `tests/test_lmu_dash.py`.

**Calcul :**
- `values.idealLap` = somme de vos trois meilleurs secteurs, seulement si les trois sont connus ;
- `values.idealVsPole` = tour idéal − meilleur tour du 1er de votre catégorie au classement.

**Samsung, Qualif et Essais :** sous le meilleur tour, « idéal 1:51.210 · pole −0,33 ». En rouge si le tour idéal reste plus lent que la pole. Sans pole : « idéal 1:51.210 » seul.

**Tests :** somme juste ; « -- » s'il manque un secteur ; écart à la pole et sa couleur.

### Tâche 5 : fin de phase
- Suite complète jeu fermé.
- Journal (dont la question des secteurs de la pole), `ESSAIS-A-FAIRE.md` (recopier les règles ; comparer le delta avec celui du jeu ; vérifier `opponents.sectorsBestSplits` sur un relevé avec plusieurs voitures), `CLAUDE.md`.
- Rapport, puis attendre l'accord avant la phase 5.

## Ce qui n'est pas dans cette phase
Écart à la pole secteur par secteur (faute de données sûres) ; delta sur la page Course ; delta sur l'iPad.
