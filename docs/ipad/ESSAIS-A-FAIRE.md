# Essais qui restent à faire

> Remise au propre le 2026-12-01 : seul ce qui n'a pas encore été validé figure ici. Les essais déjà réussis sont dans
> [RESULTATS-essais-2026-11-26.md](RESULTATS-essais-2026-11-26.md) ; l'ancienne liste complète est dans l'historique Git.
> Cochez au fur et à mesure et notez ce qui ne va pas sous la ligne.

## Avant de commencer
- [ ] **Redémarrer le serveur Cockpit OS**, puis recharger la Samsung et l'iPad.
- [ ] Pour la courbe des tours, la carte et le diagnostic : copier `DLL_Simhub\livraison\cockpitos_bridge_rules.json` vers `%LOCALAPPDATA%\CockpitOsBridge\`. Au 2026-12-01, la copie active d'un des PC n'avait pas les 6 lignes `trackMap` de la carte.

## C1
**Redémarrer le serveur Cockpit OS avant.**
- [ ] Lancer une playlist, puis **fermer Deezer** : il ne se rouvre pas ; après environ 10 s la file n'est plus active ; la liste est toujours là ; toucher une piste relance.
- [ ] Laisser deux ou trois morceaux s'enchaîner normalement (rien ne doit avoir changé), dont un **long fondu** ou un morceau court.
- [ ] Playlist en cours : toucher **aléatoire** (Samsung, puis iPad) : le bouton s'allume sur les deux ; « À suivre » / « File » montrent un nouvel ordre ; la musique n'est pas coupée ; à la fin du morceau, c'est la piste annoncée qui part (noter un éventuel faux départ d'une seconde).
- [ ] Retoucher aléatoire : l'ordre d'origine revient.
- [ ] Aléatoire pendant le **Flow** ou après une recherche (sans file) : fonctionne-t-il ?
- [ ] iPad, une playlist : les quatre tris ; « Ajouts récents » proposé par défaut comme sur la Samsung ; « Tout lire » suit l'ordre affiché.

## C2
**Redémarrer le serveur Cockpit OS, puis recharger la page de l'iPad.**
- [ ] En roulant : l'écran d'attente ne clignote plus ; au retour au garage ou à la fermeture du jeu il arrive toujours vite (environ une demi-seconde).
- [ ] De nuit sur la piste : le mode nuit ne s'active **pas** tout seul ; le bouton l'active et le désactive ; après rechargement de la page, le choix est conservé.
- [ ] Essuie-glaces : à chaque position, le libellé du bouton (arrêt, auto, lent, rapide) correspond au jeu. Sinon, notez ce qui s'affiche pour chaque position.

## C3 (Samsung)
**Recharger la page de la Samsung** (ou relancer l'app kiosque).
- [ ] Onglet Deezer, toucher la recherche : le clavier s'ouvre **sans que l'app rétrécisse** ; la barre de recherche et le début des résultats restent visibles.
- [ ] Fermer le clavier (touche « retour » de la tablette comprise) : l'app revient exactement comme avant, sans bande vide ni décalage.
- [ ] Les autres endroits où l'on tape (par exemple les fenêtres des Raccourcis) : le champ reste visible.
- [ ] Faire défiler les résultats clavier ouvert : si le bas de la liste est inaccessible sous le clavier, le noter.

## C4
**Redémarrer le serveur Cockpit OS, puis recharger la Samsung et l'iPad.**
- [ ] Samsung : Réglages › « Touches de la button box (iPad) » : la liste montre vos touches actuelles.
- [ ] Changer une touche (la même que dans les commandes de LMU), enregistrer : la lettre change sur l'iPad (avec « Touches » affiché) et le bouton agit en jeu.
- [ ] Essayer une combinaison (par exemple Ctrl + une lettre) et une touche F ou du pavé numérique : LMU la reconnaît-il ?
- [ ] Le démarreur (touche maintenue) fonctionne toujours après changement de sa touche.
- [ ] Redémarrer le serveur : les touches choisies sont conservées.

## D1 (iPad : nouveau design de Média et de la barre d'onglets)
**Redémarrer le serveur, puis recharger la page de l'iPad** (au besoin, vider le cache de l'app kiosque).
- [ ] Tailles : à côté de la Samsung, les éléments de Média paraissent-ils de la même famille ? Lisibles depuis le siège ? Boutons faciles à toucher ?
- [ ] Barre d'onglets : capsule noire, onglet actif en rouge ; l'appui long sur l'icône **Course** affiche toujours les lettres des touches.
- [ ] En-tête : heure et date justes.
- [ ] Les playlists sont dans le **même ordre que sur la Samsung** (tri « Récentes ») ; le bouton de tri change l'ordre et le garde après rechargement.
- [ ] « Mon Flow », recherche et filtres, playlist → pistes, lecteur (chevron du mini-lecteur), file, volumes : rien de coupé ni de chevauché.
- [ ] Clavier ouvert : la barre de recherche et les résultats restent visibles.
- [ ] Course et Fanatec fonctionnent comme avant (seule la barre du bas a changé).

## D2a (Fanatec sur l'iPad : deux vues et favoris)
**Redémarrer le serveur, puis recharger l'iPad et la Samsung.** Sans la base : seul l'écran « Base non connectée » est visible. Les cases ci-dessous demandent la base **(copier d'abord vos profils `.pws`)**.
- [ ] **D'abord, le défilement** : dans « Tous les réglages », faire défiler en posant le doigt **sur les boutons − et +** : **aucune valeur ne doit changer** sur la base. Même essai sur la Samsung. Si une valeur change, arrêter et le noter.
- [ ] Un appui bref = un pas ; maintien immobile = pas répétés ; SEN et Linear / Peak : un seul changement par appui.
- [ ] Étoiles : les choisir dans « Tous », les retrouver dans « Favoris » ; après redémarrage du serveur et rechargement de l'iPad, la liste et la dernière vue sont conservées.
- [ ] Modifier un réglage hors favoris : la vue Favoris l'annonce (« dont 1 hors favoris »).
- [ ] Lignes lisibles et boutons faciles à toucher.

## D2b (curseur de rotation SEN) — JAMAIS essayé sur la vraie base
**Avant :** copier vos profils `.pws` ; **voiture à l'arrêt, mains hors du volant ou posées sans forcer**, jeu hors piste ; redémarrer le serveur et recharger les tablettes. Faire d'abord les essais D2a.
- [ ] **Petit écart d'abord** : 900° → 880° (2 pas). La base affiche-t-elle bien 880° ? Le volant se comporte-t-il normalement ?
- [ ] Glisser le curseur puis « Annuler » : **rien ne change** sur la base.
- [ ] 900° → 820° puis **Arrêter** en cours : le changement s'arrête aussitôt ; la valeur de la base est celle affichée.
- [ ] Pendant un changement, **quitter l'onglet Fanatec** : le changement s'arrête (vérifier la valeur en revenant).
- [ ] Pendant un changement, l'arrêter **depuis la Samsung**.
- [ ] Changer la rotation **au volant** pendant un changement : il s'arrête et ne réécrit rien par-dessus.
- [ ] Un grand écart (900° → 540°) : durée réelle (estimée à 22 s) ? Un message d'anomalie, un blocage, un comportement bizarre du volant ?
- [ ] Au moindre doute : « Arrêter », puis noter le message affiché.

## D3 (iPad : onglet Course, nouveau style)
- [ ] En piste : pneus et électronique lisibles d'un coup d'œil depuis le siège ; le cadran de réglage s'affiche toujours 2 s.
- [ ] Les boutons sont faciles à trouver et à toucher sans le contour blanc ; un bouton actif (blanc, orange, bleu) se voit tout de suite.
- [ ] Limiteur : orange et « activé » quand il est en route. Demande d'arrêt en bleu. Essuie-glaces : le libellé suit le jeu.
- [ ] Le mode nuit reste lisible la nuit.
- [ ] Appui long sur l'icône Course : les lettres des touches s'affichent sur les boutons.

## Phase 6 : zone d'état de l'iPad (2026-12-04)
**Avant :** redémarrer Cockpit OS, recharger l'iPad.
- [ ] Depuis le siège : température et gomme lisibles ; case centrale lisible.
- [ ] La case centrale change selon essais, qualification, course.
- [ ] Un choc : le schéma apparaît ~10 s, puis les pneus avec « Dégâts · toucher » ; toucher bascule ; disparaît après réparation.
- [ ] La button box a la même taille et répond comme avant.

## Phase 5 : nouveau dash Samsung (2026-12-04)
**Avant :** redémarrer Cockpit OS, recharger la tablette.
- [ ] Depuis le siège : message de l'ingénieur lisible d'un coup d'œil ; classement lisible.
- [ ] Essais, qualification, course : la bonne disposition s'affiche.
- [ ] Écarts colorés : rouge quand vous êtes plus lent que le pilote.
- [ ] Trafic : les voitures juste devant et derrière sont les bonnes ; les écarts « ≈ » sont crédibles.
- [ ] Pluie ou dégâts en course : le bas de droite passe à météo / piste / dégâts.
- [ ] La Samsung reste fluide ; « Touches », « ✕ » et les filtres répondent au doigt.

## Limites de piste (2026-12-04)
**Avant :** recopier les règles de livraison, redémarrer Cockpit OS. Noter à chaque fois le tour et les points affichés par le jeu.
- [ ] Deux tours propres.
- [ ] Coupe légère (petits points), un tour propre, une autre coupe légère.
- [ ] Continuer jusqu'au plafond de la séance (noter ce plafond), recevoir la drive-through.
- [ ] La purger sans excès de vitesse.

## Volant : essai de détection (sur le PC de jeu)
Volant allumé, dans le dossier de l'application : `python tools/volant.py` ; appuyer sur les boutons voulus, puis Ctrl+C.
- [ ] Le volant (ou la base) est dans la liste.
- [ ] Chaque bouton voulu affiche « appuyé » puis « relâché », toujours avec le même numéro.
- [ ] Recommencer avec Le Mans Ultimate au premier plan : les boutons s'affichent encore.
- [ ] Choisir deux boutons qui ne servent à rien dans le jeu, et noter leurs numéros.
- [ ] M'envoyer le compte rendu (`data/volant/essai_….txt`).

## Relecture des widgets (2026-12-12)
- [ ] Après avoir doublé (ou été doublé), Devant / derrière ne dit pas « il reprend » à l'envers.
- [ ] Voiture du même tour avec le leader entre vous : un écart en secondes, pas « +1 tour ».
- [ ] Essais, niveau bas : Énergie indique la quantité à remettre.
- [ ] Au départ d'une course : pas de « Relais terminé » vide.
- [ ] Point de pénalité reçu juste après la ligne : quel tour est annulé (celui coupé ou le suivant) ?

## Widgets de la Samsung, phase 3 (2026-12-12)
- [ ] Devant / derrière, en course : les deux noms et les écarts collent au classement ; « vous reprenez » / « il reprend » est cohérent au bout de deux tours.
- [ ] Devant / derrière, en essais : leurs meilleurs tours face au vôtre.
- [ ] Météo : température, heure, prévisions comparables au jeu ; sous la pluie, « Pluie en cours ».
- [ ] Voiture : après un choc, la bonne roue (gauche / droite, avant / arrière) se colore ; les points de pénalité sont ceux du jeu.
- [ ] Réglages : les sept widgets se cochent, sans défiler.

## Widgets de la Samsung, phase 2 : la carte (2026-12-12)
- [ ] Toucher un emplacement jusqu'à « Carte » (ou la choisir dans les Réglages).
- [ ] Circuit jamais roulé : « faites un tour », puis le tracé apparaît au bout d'un tour.
- [ ] Le circuit est dans le bon sens ; votre point blanc avance comme vous.
- [ ] Les numéros correspondent au classement ; les voitures aux stands disparaissent.
- [ ] La carte reste fluide et lisible avec un plateau complet.

## Widgets de la Samsung, phase 1 (2026-12-12)
**Avant :** `git pull` ; redémarrer Cockpit OS ; recharger les deux tablettes. (Règles SimHub inchangées.)
- [ ] Samsung : une seule page ; à gauche Chrono, à droite Classement.
- [ ] Toucher un emplacement : widget suivant, jamais deux fois le même.
- [ ] iPad « Widgets » : appui bref change à gauche, appui long à droite.
- [ ] Réglages › Widgets du dash : choisir un « coup d'œil », puis maintenir l'emplacement → il s'affiche tant que le doigt reste.
- [ ] Énergie : tours et minutes, VE et litres, « remplir à … % » comparables au menu des stands.
- [ ] Rentrez ce tour, dégâts, pluie : remplacent le widget de gauche puis il revient.
- [ ] iPad, Hypercar : plus de % de VE sous la batterie.

## Tour annulé (2026-12-12)
**Avant :** `git pull` ; redémarrer Cockpit OS.
- [ ] Essais : sortir de la piste sans prendre de point → pas de « Tour annulé », le tour compte.
- [ ] Essais : prendre un point (même un quart) → « Tour annulé », puis le tour suivant compte de nouveau.
- [ ] Noter si un point arrive après la ligne (dernier virage) : quel tour le jeu annule-t-il ?

## Deuxième série de corrections (2026-12-12)
**Avant :** `git pull` ; redémarrer Cockpit OS ; recharger les deux tablettes. (Règles SimHub inchangées.)
- [ ] Course : à la sortie des stands, le bilan du relais s'affiche 45 s.
- [ ] Course, Hypercar ou GT3 : « Il faut au moins … % » comparable au « … % » du menu des stands, jamais plus de 100.
- [ ] Tour de formation : écarts en « — ».
- [ ] Au garage : pas de « Tour annulé ».
- [ ] iPad : la case batterie affiche « Deploy » seul.

## Corrections après les premiers essais (2026-12-11)
**Avant :** `git pull` ; SimHub fermé, recopier `DLL_Simhub/livraison/cockpitos_bridge_rules.json` dans `%LOCALAPPDATA%\CockpitOsBridge\` ; redémarrer Cockpit OS ; recharger les deux tablettes.
- [ ] iPad, Hypercar : changer l'antiroulis avant et arrière au volant → la case suit (et le cadran s'affiche).
- [ ] iPad : changer la carte moteur → « Deploy » suit.
- [ ] Changer la regen plusieurs fois, appuyer sur Repère, puis `python tools/diagnostic.py` : laquelle de `electronics.regenNative` / `electronics.regenLovely` a bougé ?
- [ ] Samsung, essais ou qualif : les trois barres comparent à vos meilleurs secteurs de la séance (vert sur un nouveau meilleur secteur).
- [ ] Essais : rouler jusqu'à la réserve → « Rentrez ce tour » avec « Il faut au moins + … » et le message rouge « …, remettez + … » (dit une fois par la voix).

## Dash simplifié, phase 6 : autour (2026-12-11)
**Avant :** SimHub fermé, recopier `DLL_Simhub/livraison/cockpitos_bridge_rules.json` dans `%LOCALAPPDATA%\CockpitOsBridge\` (départ, batterie) ; redémarrer Cockpit OS ; recharger les deux tablettes.
- [ ] Course avec départ lancé : « TOUR DE FORMATION » (place, pneus, freins) puis « DÉPART » avec les feux qui s'allument, puis la page normale au vert.
- [ ] Une alerte (pénalité, freins chauds, « Rentrez ce tour ») est dite par la voix du PC, une seule fois ; la voix est compréhensible pendant la course.
- [ ] Réglages › disposition : « Annonces vocales » décoché → plus rien n'est dit ; recoché → de nouveau.
- [ ] Fin de séance puis écran d'attente : « Dernière séance » juste (tours, meilleur, moyenne, place, arrêts) ; toujours là après un redémarrage de Cockpit OS.
- [ ] Appuyer sur Repère pendant la séance, puis `python tools/diagnostic.py` : le repère apparaît avec son tour.
- [ ] Hypercar : le rapport du relevé montre `fuel.batteryPercent` et `electronics.motorMap` (pour préparer le conseil batterie, n° 19).

## Dash simplifié, phase 5 : course (2026-12-11)
**Avant :** redémarrer Cockpit OS ; recharger la Samsung (pas de nouvelle règle SimHub).
- [ ] Course multi-catégories : « GT3 lente dans … s · secteur … » apparaît avant de rejoindre une voiture plus lente ; le secteur et le délai sont justes.
- [ ] Fin de relais derrière une voiture de votre catégorie à moins d'une seconde : « Undercut possible sur … » ; le gain des pneus neufs paraît réaliste.
- [ ] Sortie des stands : « RELAIS n TERMINÉ » dans le bloc gauche pendant environ 45 s ; tours, moyenne, meilleur et consommation justes.
- [ ] Freins : noter les températures en relevé (`brakes.*`) ; les seuils (carbone 850 / 250 °C, acier 750 / 200 °C) déclenchent-ils trop ou pas assez ?
- [ ] Après une séance : `data/engineer/reglages.json` existe ; séance suivante avec un TC différent : message « Réglages différents… ».

## Dash simplifié, phase 4 : chrono (2026-12-11)
**Avant :** SimHub fermé, recopier `DLL_Simhub/livraison/cockpitos_bridge_rules.json` dans `%LOCALAPPDATA%\CockpitOsBridge\` (chrono du tour) ; redémarrer Cockpit OS ; recharger la Samsung.
- [ ] Qualif ou essais : après un premier tour propre complet, la barre « En direct contre votre meilleur » bouge ; comparer avec le delta du jeu (écart attendu : quelques centièmes).
- [ ] Tour invalidé (sortie de piste) : barre et chiffre en gris ; tour avec passage aux stands : il ne devient pas la référence.
- [ ] Après un tour plus rapide, le delta repart de ce tour.
- [ ] « idéal … · pole … » : l'idéal vaut la somme de vos meilleurs secteurs ; la pole est le meilleur tour de votre catégorie.
- [ ] Relevé avec plusieurs voitures : regarder si `opponents.sectorsBestSplits` donne les secteurs de chaque voiture (écart à la pole par secteur, reporté).

## Dash simplifié, phase 3 : ingénieur, carburant (2026-12-11)
**Avant :** SimHub fermé, recopier `DLL_Simhub/livraison/cockpitos_bridge_rules.json` dans `%LOCALAPPDATA%\CockpitOsBridge\` ; redémarrer Cockpit OS.
- [ ] Premier tour d'une séance : un plan d'arrêt s'affiche déjà (valeurs du plugin), jamais « Je mesure votre consommation ».
- [ ] Après un relais d'au moins 3 tours propres puis un passage aux stands : le fichier `data/engineer/consommation.json` existe, avec la voiture et le circuit.
- [ ] Séance suivante, même voiture et même circuit : plan juste dès le tour 1 (même consommation que la séance précédente).
- [ ] À 2 tours de l'arrêt, régler le menu des stands avec trop peu d'énergie : « Menu des stands : remettez au moins … » ; pneus très usés non changés : « pneus non changés ».
- [ ] Course où il manque un peu de carburant : « Économisez … / tour pour finir sans arrêt », puis « Objectif tenu » ou « … de trop ce tour » selon votre conduite.

## Dash simplifié, phase 2 : Samsung (2026-12-11)
**Avant :** SimHub fermé, recopier `DLL_Simhub/livraison/cockpitos_bridge_rules.json` dans `%LOCALAPPDATA%\CockpitOsBridge\` (nouvelles règles du menu des stands) ; redémarrer Cockpit OS ; recharger les deux tablettes.
- [ ] Essais, Qualif, Course : la Samsung change de page seule ; toucher le nom de la page passe à la suivante (et l'iPad suit).
- [ ] Course : autonomie, frise « arrêt T.. » / « remettre … » cohérentes avec le jeu ; courbe du relais ; classement de votre catégorie (le 1er, vous ±2), écarts et couleurs justes.
- [ ] Qualif / Essais : meilleur tour, secteurs colorés du dernier tour, jauge carburant.
- [ ] Course avec arrêt : « Rentrez ce tour » au dernier tour possible ; « Le jeu va remettre » = ce que montre le menu des stands du jeu ; changer la quantité dans le menu : la valeur suit.
- [ ] Un choc : « Dégâts » avec les bonnes pièces ; « réparer : oui / non » suit le menu (noter le texte exact affiché par le jeu).
- [ ] Pluie annoncée : « Pluie dans N min » et les barres de prévision.
- [ ] Drapeau jaune, drapeau bleu, pénalité, sortie des stands sans limiteur : bandeau et cadre de la bonne couleur ; « Dernier tour » en fin de course.
- [ ] Après la séance : `python tools/diagnostic.py` ; vérifier dans le relevé les valeurs `pitMenu` (texte VE, réparation, pneus).

## Dash simplifié, phase 1 : iPad (2026-12-11)
**Avant :** redémarrer Cockpit OS, recharger l'iPad. Dans LMU, donner une touche aux six réglages du siège (vision, avancer / reculer, monter / descendre), puis les mêmes touches dans les Réglages de Cockpit OS (éditeur de la button box, lignes « Siège : … »).
- [ ] Lisibilité en roulant : températures, gomme, case centrale, électronique ; rien de coupé.
- [ ] Hypercar : batterie, Deploy et Regen suivent les réglages au volant ; VE juste. GT3 : VE et tours ; LMP2 ou autre : litres et tours.
- [ ] Électronique : seulement les cases de la catégorie (pas d'ABS en Hypercar, pas de MIG en GT3).
- [ ] Changer TC au volant : fenêtre « 4 → 5 » avec les crans, 2 s.
- [ ] Button box : chaque bouton à sa place, réagit au premier contact (gants compris) ; onglets idem ; Nuit idem.
- [ ] Siège → les six réglages agissent dans le jeu ; Retour ; sans touche choisie, le rappel « à choisir dans les Réglages ».
- [ ] Séance : Essais → Qualif → Course ; revient seul à la séance du jeu à la séance suivante.
- [ ] Repère en roulant, puis `python tools/diagnostic.py` : l'événement « repere » apparaît.
- [ ] Kiosk sans plein écran : tout tient.

## Phase 3 : données de l'ingénieur (2026-12-04)
**Avant :** recopier les règles de livraison, redémarrer Cockpit OS. Réglages du jeu : dégâts activés, météo avec pluie.
- [ ] Course courte avec pluie annoncée ou en cours.
- [ ] Un choc volontaire (avant, puis un côté) : noter ce que le jeu affiche (aéro, suspension, durée de réparation).
- [ ] Sortir des limites de piste jusqu'à une pénalité ; la purger.
- [ ] Un passage aux stands : noter la durée annoncée par le jeu.

## Phase 2 : classement et carte (2026-12-04)
**Avant :** recopier les règles de livraison, redémarrer Cockpit OS, recharger les pages.
- [ ] Essais : toutes les voitures au classement, noms des pilotes, meilleurs tours identiques à ceux du jeu.
- [ ] Course : ordre et écarts identiques au jeu ; pilotes aux stands marqués « STAND » ; voitures à un tour.
- [ ] Carte : le tracé apparaît après 3 ou 4 tours, les points avancent au bon endroit.
- [ ] La Samsung reste fluide avec 38 voitures.

## Boîte noire et phase 0 (2026-12-04)
**Avant :** SimHub fermé, recopier `DLL_Simhub/livraison/cockpitos_bridge_rules.json` dans `%LOCALAPPDATA%\CockpitOsBridge\` ; redémarrer le serveur ; recharger les deux tablettes.
- [ ] Compagnon, onglet Diagnostic : la carte « Boîte noire » est là, « Enregistrer tout seul » activé.
- [ ] Jouer : une séance d'essais, une qualification, une course, **avec d'autres voitures** ; si possible une avec pluie et un choc. Rien à faire de plus : le relevé démarre et se ferme seul.
- [ ] Pendant ou après : noter à voix haute ce qui ne va pas (écran, moment), cela suffit pour retrouver l'instant dans le relevé.
- [ ] Noms « Le Mans Ultimate » et « Forza Horizon 5 » sur la Samsung.
- [ ] iPad : électronique en trois blocs lisible depuis le siège ; la case change de couleur quand un réglage change.

## Base Fanatec (jamais essayée avec le nouveau panneau)
**D'abord, copier vos profils `.pws` en lieu sûr.** Fermer l'app Fanatec / FanaLab. Mêmes essais sur l'iPad et sur l'onglet Fanatec de la Samsung.
- [ ] Base éteinte : « Base non connectée » avec la raison, aucun réglage.
- [ ] Base allumée : voiture, profil et les 13 réglages avec les valeurs de la base.
- [ ] Un appui sur + / − = un pas réel ; maintien = 4 pas par seconde, sauf SEN ; FFS Linear / Peak.
- [ ] « Enregistrer dans le profil » : la confirmation liste les écarts, le fichier est mis à jour. « Revenir au profil » : la base reprend les valeurs.
- [ ] Choix du profil à la main ; app Fanatec ouverte (écritures bloquées) ; base débranchée.
- [ ] Sur l'iPad : la liste des réglages est-elle trop serrée ?

## Reportés (à reprendre ensemble)
- [ ] **Classement** : ne fonctionne pas en jeu. Il faut un relevé SimHub pendant une course avec des adversaires.
- [ ] **Carte du circuit** : ne fonctionnait pas à l'essai (règles `trackMap` absentes sur un des PC). Vous fournirez des plans de circuits, avec leurs variantes ; il faudra aussi le point de départ et le sens de chacun.
- [ ] **Relevés SimHub** : catalogue des propriétés en course ; `http://127.0.0.1:8000/telemetry/latest` au menu, au garage et en piste.

## Questions ouvertes
1. **Écart du classement** : par rapport au leader général ou au leader de la catégorie ?
2. **Pause** : la pause fonctionne ; faut-il activer « pause = attente » par défaut ? (Aujourd'hui : désactivé tant qu'on ne le coche pas.)
3. **Garage** : les pneus y sont à 0, les tablettes restent en attente. Par défaut : on garde.

## Pluie en essais et volant (2026-12-13)
- [ ] Essais ou qualifs avec pluie annoncée : rien avant les 10 dernières minutes, puis « Pluie dans … min » sans mention d'arrêt.
- [ ] iPad rechargé : bouton « Widgets » présent ; en Hypercar, batterie et « Deploy » seuls.
- [ ] `python tools/volant.py`, couche 3 : molette gauche un cran dans un sens puis dans l'autre, puis molette droite de même (noter l'ordre des numéros).

## Plan d'arrêts et molettes (2026-12-13)
**Avant :** SimHub fermé, recopier `DLL_Simhub/livraison/cockpitos_bridge_rules.json` dans `%LOCALAPPDATA%\CockpitOsBridge\` ; redémarrer Cockpit OS ; recharger les deux tablettes.
- [ ] Widget Énergie : « remplir à X % », tour de l'arrêt, « 1er de N », arrêts suivants ; comparer avec ce que vous feriez.
- [ ] Couche 3 : la molette gauche change le widget de gauche, la droite celui de droite ; sinon « Inverser » dans Réglages › Widgets.
- [ ] La couche 3 ne commande rien dans Le Mans Ultimate.
- [ ] iPad : la pastille en bas de la case centrale suit la molette centrale (nom et couleur). Sinon, dire ce qui s'affiche.

## Chrono, énergie, devant / derrière (2026-12-13)
**Avant :** redémarrer Cockpit OS ; recharger les deux tablettes (sur l'iPad aussi : une page restée ouverte garde l'ancienne version).
- [ ] Chrono : chaque case se remplit dès que le secteur est fini ; à la ligne, les trois restent 5 s puis repassent en gris.
- [ ] Les écarts et les couleurs : violet (meilleur de la séance, toutes voitures), vert (votre record), jaune (plus lent).
- [ ] Le tour idéal n'est jamais plus lent que votre meilleur tour ; les secteurs collent au temps du tour.
- [ ] « 5 derniers tours » : lisible d'un coup d'œil ; « record » sur le bon tour.
- [ ] Énergie : prochain arrêt, barre des relais jusqu'à l'arrivée ; le tour d'arrivée annoncé est-il juste (course au temps) ?
- [ ] « Rentrez ce tour » remplit le bloc.
- [ ] Devant / derrière : millièmes ; en essais et qualif, devant en rouge et derrière en vert.

## Consommation du PC (2026-12-15)
**Avant :** redémarrer Cockpit OS.
- [ ] Grosse séance avec beaucoup de monde : le moteur physique ne bugue plus ?
- [ ] Sinon : capture du Gestionnaire des tâches, onglet « Détails » trié par processeur, pendant la séance.
- [ ] Réglages du PC ouverts : la liste Bluetooth apparaît (en quelques secondes au premier affichage) et connecter / déconnecter fonctionne.
- [ ] Onglet Média : volume général et par application comme avant (jusqu'à 2 s de retard en séance pour un changement fait sur le PC).
- [ ] Fermer complètement l'app compagnon (icône près de l'horloge → Quitter) puis la relancer : sans cela l'ancienne version reste en marche.
- [ ] App compagnon : les onglets Serveur, Appareils et Diagnostic se remplissent quand on les ouvre.
