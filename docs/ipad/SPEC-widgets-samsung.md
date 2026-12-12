# Spec : widgets de la Samsung (dash Le Mans Ultimate)

**État : validée et codée jusqu'à la phase 3 (2026-12-12), à essayer en jeu ; phase 4 (volant) à faire.** Maquettes : [maquette/widgets-2026-12/](maquette/widgets-2026-12/).
Remplace, pour la Samsung, les trois pages de [SPEC-dash-simplifie-LMU.md](SPEC-dash-simplifie-LMU.md) (§ 4.2) ; l'en-tête, le message de l'ingénieur, les situations et les bandeaux (§ 4.1, 4.3, 4.4) restent.

## 1. Intention
La disposition « ingénieur en haut, deux emplacements dessous » est validée par l'utilisateur. La suite du travail porte sur le contenu des emplacements : une liste de widgets prêts, que le pilote choisit lui-même pour chaque côté.

**Objectifs :** une seule page ; choisir chaque côté sans quitter la conduite ; un widget Énergie consacré à l'énergie de la voiture ; une carte du circuit.
**Non-buts :** composer librement un widget ; plus de deux emplacements ; changer le classement (design terminé).
**Raté si :** il faut regarder et viser longtemps pour changer de widget, ou si un changement fait disparaître une alerte.

## 2. Page unique
- Plus de pages Course / Qualif / Essais. Le type de séance détecté continue de s'afficher dans l'en-tête et d'adapter les messages et les colonnes du classement.
- Deux emplacements (gauche, droit). Chacun a sa propre liste de widgets actifs (§ 4) ; le widget affiché de l'autre côté est sauté (jamais deux fois le même).
- La sélection et le widget affiché sont mémorisés sur le PC (`data/widgets.json`, variable `COCKPIT_WIDGETS` pour les tests). Au redémarrage du serveur, chaque côté revient au widget « Au départ ».
- Première fois : tout est actif des deux côtés, gauche Chrono au départ, droit Classement, aucun coup d'œil.
- **Situations** (Rentrez, Dégâts, Pluie, Formation, Bilan de relais) : elles remplacent le widget de **gauche** tant qu'elles durent, puis il revient. Les bandeaux ne changent pas.
- Des points en haut de chaque emplacement disent combien de widgets sont actifs ; aucun point s'il n'y en a qu'un.

## 3. Widgets
| Widget | Contenu |
|---|---|
| **Classement** | Tel quel. En course : Écart / Dernier tour ; sinon : Meilleur tour / Face à vous. |
| **Chrono** | Meilleur tour, dernier tour (nouveau), tour idéal (sans l'écart à la pole), delta en direct, trois secteurs, courbe de vos tours. La jauge carburant disparaît (widget Énergie). |
| **Énergie** | Tours et temps tenables avec ce qui est à bord ; jauge ; VE et litres à bord ; consommation par tour (VE et litres) ; quantité à remettre et tour de l'arrêt ; objectif d'économie s'il existe. Pas de courbe. Sans énergie virtuelle : litres seulement. |
| **Carte** | Tracé du circuit (déjà enregistré par `core/track_map.py`), ligne de départ, voitures avec leur place, couleur par catégorie, vous en blanc. Circuit pas encore enregistré : « Tracé en cours d'enregistrement, faites un tour ». |

**Widgets en plus, retenus :**
- **Devant / derrière :** les deux voitures de votre catégorie autour de vous, écart en grand, gain ou perte par tour.
- **Météo :** pluie dans combien de temps, les cinq prévisions, piste, air, mouillage, heure en jeu.
- **Voiture :** un schéma de la voiture avec les dégâts (orange = touché, rouge = crevaison ou roue perdue) et le nombre de points de pénalité pris. Rien d'autre. (Codé : la carrosserie n'a pas de zone, elle se colore en entier.)
- En essais et qualif, **Devant / derrière** compare les meilleurs tours (choix pris à la phase 3).

## 4. Sélection des widgets (ajoutée le 2026-12-12, d'après la photo de l'utilisateur)
Dans les **Réglages** de la Samsung, une page « Widgets » : une ligne par widget avec sa vignette, et pour chaque côté trois réglages. Maquette : `maquette/widgets-2026-12/5-selection.png`.

| Réglage | Effet |
|---|---|
| **Actif** (case) | le widget fait partie du défilement de ce côté. Au moins un par côté. |
| **Au départ** (un par côté) | widget affiché à l'ouverture. Le cocher l'active ; le décocher de « Actif » passe le départ au widget actif suivant. Celui déjà pris par l'autre côté est grisé. |
| **Coup d'œil** (un par côté, ou aucun) | widget affiché tant qu'on maintient, puis retour. Il n'a pas besoin d'être actif. Retoucher le rond le retire. |

Coup d'œil : en maintenant l'emplacement à l'écran, ou le bouton du volant. Le bouton de l'iPad ne le fait pas.

## 5. Changer de widget
1. **Toucher un emplacement** : widget actif suivant de ce côté ; maintenir : coup d'œil.
2. **iPad :** le bouton « Séance » devient « Widgets » : appui = suivant à gauche ; appui long = suivant à droite.
3. **Volant :** deux boutons, un par côté (appui : suivant ; maintien : coup d'œil), désignés dans Réglages (« Appuyez sur le bouton voulu »). Le PC lit le volant lui-même. Ces boutons ne doivent servir à rien dans LMU. **À confirmer d'abord par un essai sur le PC de jeu** (le volant et ses boutons sont-ils vus ?).

### Approches étudiées pour le volant
| Approche | Pour | Contre |
|---|---|---|
| **Le PC lit le volant** (retenue) | rien à régler dans SimHub, marche jeu ouvert ou non | code Windows à écrire et à essayer sur le vrai volant |
| Boutons transmis par SimHub | passe par le plugin existant | réglage SimHub en plus ; un appui bref peut être manqué entre deux envois |
| Bouton du volant → touche clavier inutilisée | simple côté PC | réglage Fanatec en plus ; la touche part aussi vers le jeu |

## 6. iPad
En Hypercar, la case du milieu ne montre que la batterie (et « Deploy ») : le % de VE en est retiré. Les autres catégories ne changent pas.

## 7. Tour annulé : points de pénalité (correction demandée le 2026-12-12)
Un tour n'est annulé que s'il a pris au moins un point de pénalité (`trackLimitSteps` en hausse pendant le tour), ou si le jeu le dit (`lapInvalidated`). L'indicateur `countLapFlag`, utilisé jusqu'ici, passe à 1 à chaque sortie de piste, même à 0 point (vérifié sur les relevés du 2026-12-11) : il n'est plus utilisé. Cela change le message « Tour annulé », les tours « propres » (courbe, consommation, bilan de relais), les secteurs de référence et le delta.

## 8. Découpage
0. Correction du tour annulé (§ 7), petite et indépendante.
1. Page unique, sélection des widgets (§ 4), changement au toucher et à l'iPad, Chrono, Énergie, case batterie de l'iPad.
2. Carte.
3. Widgets en plus retenus.
4. Volant (l'essai de détection peut se faire dès la phase 1).

## 9. Décisions prises pour vous (à corriger si besoin)
- Courbe des tours gardée dans Chrono ; pas de widget « Rythme » à part.
- Situations toujours à gauche.
- Tour idéal gardé (seul l'écart à la pole est retiré).
