# Le Mans Ultimate : dash simplifié — document de conception

Rédigé le 2026-12-11. **Validé par l'utilisateur le 2026-12-11.** Plan de la phase 1 : [PLAN-dash-simplifie-phase1.md](PLAN-dash-simplifie-phase1.md).
Remplace, pour l'affichage, les parties 4.1 à 4.4 de [SPEC-ingenieur-LMU.md](SPEC-ingenieur-LMU.md) ; l'ingénieur côté PC (partie 5) et la boîte noire restent.
Maquettes validées (v4, données fictives) : [`maquette/simplifie-2026-12/`](maquette/simplifie-2026-12/), dont `maquette-complete.html`.

Les mentions **[choix par défaut]** n'ont pas été tranchées par l'utilisateur : elles sont réversibles et à vérifier en priorité.

## 1. Intention

Après un essai en jeu (2026-12-10), l'utilisateur trouve que le dash met trop d'informations sur de petits écrans : l'essentiel est écrasé. **Chaque information doit se comprendre d'un coup d'œil**, sans lire de petits textes, mais sans devenir énigmatique (quelques libellés courts restent).

**Ce que l'utilisateur regarde en roulant :** l'état et la température des pneus ; le carburant et la stratégie (combien remettre, combien de tours ou de temps avec ce qui reste) ; son classement et l'écart aux premiers ; les réglages électroniques ; la batterie des Hypercar.

**Réussi si :** chaque page se lit en un regard ; ce qui demande une action (rentrer, réparer, pluie, drapeau) prend la place qu'il faut, au bon endroit ; l'affichage colle à la catégorie de voiture.

**Hors sujet :** Forza Horizon 5 ; refonte de l'ingénieur côté PC (on l'enrichit seulement) ; envoi automatique de réglages au jeu.

**Échec si :** une même information apparaît deux fois sur une page ; il faut lire une phrase pour comprendre un chiffre ; une alerte masque ce dont on a besoin à ce moment-là ; la button box change de place sans raison.

## 2. Contraintes

Celles de SPEC-ingenieur-LMU § 2 (Samsung 1920 × 1200 ; iPad 768 × 1024, Safari 15, ES5 ; design « Nothing sombre » ; « -- » quand une donnée manque ; français ; tests sans commander le PC ; règles SimHub recopiées par l'utilisateur ; relevés hors Git). En plus :
- **Taille minimale des libellés :** 17 px sur l'iPad, 20 px sur la Samsung ; pas de petites capitales espacées.
- **Pas de redite** d'une information sur une même page.
- **Cibles tactiles :** boutons de la button box ≥ 230 × 110 ; onglets ≥ 230 × 84 ; réaction au premier contact.

## 3. Approches

| | Principe | Pour | Contre |
|---|---|---|---|
| A | un seul écran pour toutes les séances | le plus stable | le bouton de séance ne sert presque à rien |
| **B (retenue)** | trois pages simplifiées (essais, qualification, course), blocs communs à la même place ; la page suit la séance du jeu, un bouton passe à la suivante | ce que l'utilisateur a décrit ; repères fixes | trois pages à tenir |
| C | pages par thème (stratégie, classement, voiture) | très simple par page | il faut chercher l'information en roulant |

Répartition inchangée : **Samsung** = stratégie, chrono, classement ; **iPad** = pneus, énergie, électronique, button box.

## 4. Samsung

### 4.1 Structure commune
En-tête : nom de la séance, temps restant (« restant »), tour ou nombre de tours, ✕. Sous l'en-tête, le **message de l'ingénieur** en quelques mots (une ligne, sans explication). Deux blocs : **gauche** (chrono ou stratégie, et les situations ci-dessous), **droite** (position en grand, puis classement).

### 4.2 Pages
- **Course :** gauche = tours d'autonomie en grand (+ VE ou litres) ; frise du relais (blanc = à bord jusqu'à l'arrêt « arrêt T18 », orange = « remettre +42 % ») ; courbe de votre rythme sur le relais (meilleur en violet, moyenne en pointillé, « régularité ±0,34 s »). Droite = « P9 /24 · +33,6 s du leader » ; classement (le 1er, « ··· », vous ±2) avec colonnes « Écart » et « Dernier tour » (écart face à vous en rouge / vert) et la légende « rouge : vous êtes plus lent · vert : plus rapide ».
- **Qualification :** gauche = meilleur tour (violet, « meilleur »), le dernier tour en secteurs colorés (« S1 +0,04 », jaune plus lent, vert mieux), courbe de vos tours, jauge « carburant : 3 tours ». Droite = « P4 /24 », classement au meilleur tour (« Meilleur tour », « Face à vous »).
- **Essais :** comme la qualification, jauge « carburant : 17 tours ».
- L'écart à la pole n'apparaît **que** dans le classement (ligne du 1er).

### 4.3 Situations dans le bloc de gauche (sans cadre autour de l'écran)
Le bloc de gauche est remplacé tant que la situation dure, avec un contour de couleur sur le bloc seulement. Priorité : rentrez > dégâts > pluie.
- **Rentrez ce tour** (rouge, titre clignotant) : autonomie restante en grand ; « Le jeu va remettre » = valeur du menu des stands (`LMU_NeoRedPlugin.PitMenu.Virtual_Energy_Text`, ex. « 100 % · 31 tours » ; `PitMenu.Fuel` pour les voitures sans VE) ; « Il faut au moins » = besoin calculé par l'ingénieur, en orange s'il dépasse ce que le jeu va remettre ; pneus prévus (`PitMenu.Tyre.*_TyreChange_Name`) ; durée d'arrêt estimée. Déclenchement : l'autonomie ne couvre pas un tour de plus + la réserve.
- **Dégâts critiques** (rouge) : plan de la voiture (aéro, quatre roues ; orange = touché, rouge = crevaison ou roue perdue), liste, durée de réparation, « réparer : oui / non » (`PitMenu.RepairDamage`). Déclenchement : crevaison, roue perdue, suspension ≥ 30 %, aéro ≥ 30 % **[choix par défaut : seuil aéro]**.
- **Pluie** (bleu) : « PLUIE DANS 3 MIN » ; barres du risque aux 5 points de prévision du jeu ; conseil (« pneus pluie T16 », « arrêt avancé de 2 tours »). Déclenchement : risque ≥ 30 % dans les 10 minutes, ou piste ≥ 15 % de mouillage en slicks (et l'inverse : sèche en pneus pluie).

### 4.4 Bandeaux (avec cadre de couleur autour de l'écran)
À la place du message de l'ingénieur : **drapeau jaune** (« ne doublez pas »), **drapeau bleu** (« laissez passer »), **limiteur oublié** dans la voie des stands (rouge clignotant), **pénalité à purger** (orange). **Dernier tour** = message de l'ingénieur seulement, sans cadre. Plus d'alerte sur l'iPad.

## 5. iPad

### 5.1 Zone d'état (262 px)
Pneus en **2 × 2** (AVG, AVD / ARG, ARD) : température en grand (bleu froid, rouge chaud), barre et % de gomme restante. **Case centrale** selon la catégorie : Hypercar = batterie (% et barre), Deploy, Regen, VE ; GT3 = énergie virtuelle et tours ; autres = carburant (litres) et tours.

### 5.2 Électronique selon la catégorie (tableau de l'utilisateur, fait foi)

| | HY | LMP2 | LMP3 | GT3 | GTE |
|---|---|---|---|---|---|
| Énergie virtuelle | oui | non | non | oui | non |
| TC, TC Cut, TC Slip | oui | oui | oui | oui | oui |
| ABS | non | non | non | oui | non |
| BB | oui | oui | oui | oui | oui |
| BB-MIG | oui | oui | oui | non | non |
| Batterie (charge, deploy, regen) | oui | non | non | non | non |
| Barres antiroulis | oui | non | non | non | non |

Pas de cartographie moteur en GT3. Catégorie lue dans la télémétrie (`car.class` / classement) ; inconnue → on affiche ce que la voiture transmet **[choix par défaut]**.

### 5.3 Button box 3 × 4 (places fixes)

| | | |
|---|---|---|
| Limiteur | Phares | **Séance** (page en cours) |
| Arrêt stand | Reset FFB | **Siège** ↔ Retour |
| Contact | Démarreur | Échap |
| Essuie-glace (mode) | Nuit | Libre → **Repère** |

- **Séance :** passe à la page suivante (essais → qualif → course) sur les deux écrans ; le choix manuel tient jusqu'au prochain changement de séance dans le jeu **[choix par défaut]**.
- **Siège :** la button box passe en mode siège : Vision −, Vision +, (Séance), Reculer, Avancer, **Retour** (même case que Siège), Descendre, Monter, (Échap), et un rappel « Siège » sur la dernière ligne. Chaque appui = une touche ; les 6 réglages doivent avoir une touche dans les contrôles de LMU, choisie aussi dans les Réglages de Cockpit OS (éditeur des touches existant).
- **Repère** (amélioration 17) : marque l'instant dans la boîte noire **[choix par défaut : à la place de « Libre »]**.
- Sous-libellés seulement quand ils disent un état (essuie-glace, page de séance).

### 5.4 Fenêtre de réglage (2 s quand un réglage change au volant)
Au-dessus de la zone d'état : nom du réglage en grand dans la couleur du groupe, « 4 → 5 », la nouvelle valeur en très grand, l'échelle des crans (« 5 sur 11 »).

### 5.5 Onglets
Icône + nom (Média, Course, Fanatec), 84 px de haut, réaction au premier contact (aujourd'hui au clic, ce qui peut se perdre si le doigt glisse) ; idem pour « Nuit ».

## 6. Améliorations retenues

Retenues le 2026-12-10/11 (numéros des propositions) :

| N° | Amélioration | Où | Données |
|---|---|---|---|
| 1 | Consommation mémorisée par voiture et circuit (plan d'arrêt dès le premier tour) | PC | fichier sur le PC, hors Git |
| 2 | Delta en direct contre votre meilleur tour (barre qui se remplit) | Samsung, bloc gauche | `session.deltaToSessionBest` / delta au meilleur personnel (à ajouter) |
| 3 | Vérification du menu des stands avant l'arrêt (trop peu d'énergie, pneus usés non changés) | Samsung, « Rentrez » et ingénieur | `PitMenu.*` |
| 6 | Trafic à doubler (voitures plus lentes rejointes bientôt, où) | ingénieur | positions en piste, rythmes |
| 7 | Fenêtre d'undercut (rentrer plus tôt fait gagner une place ?) | ingénieur, course | écarts, durée d'arrêt estimée |
| 8 | Bilan de relais à chaque arrêt | Samsung, après la sortie des stands | mémoire des tours |
| 9 | Températures de freins (trop chaudes / trop froides) | ingénieur ; iPad si alerte | `brakes.*` (déjà transmis) |
| 10 | Annonces vocales courtes des alertes importantes, **désactivables dans les Réglages** | PC (synthèse vocale de Windows) | — |
| 11 | Objectif d'économie (« économisez 0,15 L / tour pour finir sans arrêt ») et suivi tour par tour | Samsung, course | conso, tours restants |
| 14 | Tour idéal et écart à la pole secteur par secteur | Samsung, qualif / essais | secteurs (déjà transmis) |
| 15 | Procédure de départ (tour de formation) | Samsung, écran dédié | type de séance, état du départ (à identifier dans SimHub) |
| 16 | Bilan de séance automatique, **affiché sur l'écran d'attente** | Samsung, écran d'attente | boîte noire |
| 17 | Bouton Repère vers la boîte noire | iPad | — |
| 19 | Conseil deploy / regen en Hypercar, **adapté au règlement** | ingénieur, HY | VE, batterie, `PitMenu.FuelRatio` |
| 20 | Mémoire des réglages électroniques par circuit, signal si différent | iPad / ingénieur | électronique |

**Sur le n° 19 :** d'après les guides de LMU (à confirmer, pas le règlement officiel), l'énergie virtuelle est le budget total du relais (carburant + batterie) ; la carte moteur électrique et le niveau de regen règlent la part venant de la batterie, ce qui économise du carburant ; une batterie pleine nuit au freinage. Le conseil visera donc à finir le relais avec le carburant et l'énergie limitants au même tour, sans batterie pleine. **À valider avec l'utilisateur sur des relevés.** Sources : [Hypercar Category (guide LMU)](https://guide.lemansultimate.com/hc/en-gb/articles/13152322265231-Hypercar-Category-LMH-LMDh), [Hypercar electric motor maps (Coach Dave)](https://coachdaveacademy.com/tutorials/hypercar-electric-motor-maps-in-le-mans-ultimate-explained/), [Virtual energy (Traxion)](https://traxion.gg/how-to-manage-virtual-energy-in-le-mans-ultimate/).

Refusées : pneus froids après un arrêt, menace derrière, suivre un rival, pressions à chaud, carte des limites de piste.

## 7. Carburant et stratégie

L'ingénieur s'appuie sur les valeurs des plugins SimHub tant qu'il n'a pas ses propres mesures : consommation moyenne (`LiterPerLap_Average`), tours restants (`Computed_RemainLaps`, énergie et carburant), quantité à remettre (`toRefill_safe_L`), puis sur la consommation mémorisée (n° 1). Plus de message « je mesure votre consommation ». Toute valeur de plugin incohérente (ex. négative, ou supérieure au réservoir) est ignorée.

## 8. Données à ajouter (règles SimHub)
`PitMenu.Virtual_Energy_Text`, `PitMenu.Virtual_Energy`, `PitMenu.Fuel`, `PitMenu.FuelRatio`, `PitMenu.RepairDamage`, `PitMenu.Tyre.{FL,FR,RL,RR}_TyreChange_Name`, consommation et tours restants des plugins s'ils ne sont pas déjà transmis, delta au meilleur tour personnel, état du départ (à chercher). Vérifiés sur un relevé avant usage.

## 9. Ordre de construction
Une phase à la fois, sauvegarde avant, accord après.
1. **iPad** : 2 × 2, case centrale, électronique par catégorie, button box 3 × 4 (Séance, Siège, Repère), mode siège, fenêtre de réglage, onglets plus grands et réactifs.
2. **Samsung** : trois pages simplifiées, bandeaux, situations du bloc gauche ; nouvelles règles SimHub (§ 8).
3. **Ingénieur** : sources des plugins et consommation mémorisée (1), vérification du menu des stands (3), objectif d'économie (11).
4. **Chrono** : delta en direct (2), tour idéal (14).
5. **Course** : trafic à doubler (6), undercut (7), bilan de relais (8), freins (9), réglages mémorisés (20).
6. **Autour** : procédure de départ (15), bilan sur l'écran d'attente (16), Repère (17), annonces vocales + réglage (10), conseil batterie (19, après validation).

## 10. Vérifications
Chaque phase : tests automatiques (rendu des trois pages et des cinq catégories, aucune donnée inventée, aucun texte coupé, aucune redite, tailles des cibles, places des boutons), suite complète jeu fermé, puis essai en jeu suivi par la boîte noire, sur les **vraies tablettes**.

## 11. Laissé au développement
Noms internes, découpage des fichiers, formes exactes des courbes et du plan de la voiture, animation (discrète, sans flou).
