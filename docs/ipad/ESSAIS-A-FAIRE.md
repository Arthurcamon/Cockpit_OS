# Essais et questions — à faire en une seule séance

> Préparé le 2026-11-21 (après la refonte Endurance R2). Cochez au fur et à mesure et notez ce qui ne va pas
> directement sous chaque ligne (ou renvoyez ce fichier). Chantier : [JOURNAL-combine-ipad.md](JOURNAL-combine-ipad.md).
> Tout le code est fait et testé automatiquement ; **ces essais ne peuvent se faire qu'avec le vrai matériel et le jeu.**

## 0. Avant de commencer
- [ ] Le serveur Cockpit OS a été **redémarré** depuis la dernière mise à jour du dossier (sinon les nouveautés n'y sont pas).
- [ ] La DLL du plugin `DLL_Simhub\livraison\CockpitOsBridge.dll` est dans `C:\Program Files (x86)\SimHub` (fait le 2026-11-21).
- [ ] Les touches de `buttonbox_config.json` sont assignées dans LMU (L limiteur, H phares, W essuie-glace, P demande d'arrêt, R reset FFB, I contact, S démarreur), ou le fichier est adapté à vos touches.
- [ ] Kiosk Browser (iPad) ouvre bien `http://<ip-du-pc>:8000/combine?token=<jeton>`.

## 1. Rôles et liaison (sans jeu)
- [ ] Compagnon › Appareils : la Samsung apparaît « Écran maître », l'iPad « iPad combiné ».
- [ ] Samsung fermée / déconnectée : l'iPad affiche « En attente du maître » ; elle revient : l'iPad repasse tout seul en Repos.
- [ ] (Contrôle du garde-fou) Sur l'iPad, ouvrir l'app normale `http://<ip>:8000/?token=…` : un bandeau propose « Ouvrir le combiné ». Le compagnon affiche cet appareil « non annoncé ». Revenir ensuite sur `/combine`.

> **Mise à jour S3 (2026-11-25)** : l'iPad n'a plus de scène « Repos ». Il a deux modes (maître absent / actif) et une barre d'onglets EN BAS (Média · Course · Fanatec). Le contenu de l'ancien Repos est dans l'onglet Média ; l'onglet Course affiche un écran d'attente animé quand SimHub n'envoie rien ; il bascule tout seul sur Course quand la course démarre. L'onglet Fanatec est un emplacement vide jusqu'à S6.

## 2. iPad — onglet Média (S5 : doublon de l'onglet Deezer de la Samsung)
- [ ] Au démarrage sans course : l'iPad s'ouvre sur Média ; trois onglets toujours visibles en bas.
- [ ] **Accueil** : tuile Flow puis vos playlists (jaquettes affichées) ; défilement vertical fluide.
- [ ] **Playlist** : toucher une tuile → ses pistes (les 100 premières tout de suite, la liste complète ensuite sans que l'écran saute) ; « Tout lire » et toucher une piste lancent la lecture dans Deezer, qui **enchaîne seul** ; la piste en cours est repérée en vert.
- [ ] **Recherche** : taper « daft » → résultats Titres ; filtres Artistes / Albums / Playlists ; artiste → ses albums → pistes ; album → pistes ; Retour fait revenir en arrière sans mélanger les listes. Toucher un titre trouvé le lance.
- [ ] **Clavier** : quand on tape, le clavier de l'iPad n'empêche pas de voir les résultats (le mini-lecteur se retire) ; la barre de recherche reste visible. **À noter si le clavier cache quelque chose** (l'affichage dans Kiosk Browser n'a pas pu être vérifié).
- [ ] **Mini-lecteur** : titre, jaquette, progression ; ⏮ ⏯ ⏭ agissent ; toucher le titre ouvre le lecteur plein écran (barre de lecture : toucher pour se placer ; aléatoire, répéter).
- [ ] **File** : le bouton « File » montre la file du serveur (la même que sur la Samsung) ; toucher une ligne y saute ; ✕ la retire ; « Vider ».
- [ ] **Volume** : les 4 colonnes ont les bonnes valeurs ; glisser règle le volume du PC ; muet ; une colonne grisée = application absente.
- [ ] Lancer une playlist **depuis la Samsung** : l'iPad voit la même file (bouton File) et la piste en cours.
- [ ] Listes très longues (playlist de 500 à 2 000 titres) : le défilement reste fluide sur l'iPad Air 2 (les lignes se créent au fil de l'eau).

## 2 bis. Onglet Fanatec (S6) — iPad ET onglet Fanatec de la Samsung (même panneau)
Les tests automatiques n'écrivent jamais sur la vraie base (faux serveur) : **ici, ce sont les seuls essais sur le vrai matériel.** Fermer l'app Fanatec / FanaLab avant.
- [ ] Base **débranchée / éteinte** : écran « Base non connectée » avec la raison, aucun réglage (iPad et Samsung).
- [ ] Base branchée : pastille « Connectée », voiture + profil identifiés, les **13 réglages** en 5 groupes (SEN, FFB, FFS / NDP, NFR, NIN / FOR, SPR, DPR, FEI / INT / BRF, BLI) avec les valeurs de la base.
- [ ] Un appui sur + / − = **un pas**, la base change réellement (le volant le montre) ; maintien enfoncé = 4 pas par seconde, sauf SEN (un pas par appui) ; FFS Linear / Peak bascule.
- [ ] Valeur modifiée en jaune, « profil xx » rappelé, message « n modifications non enregistrées ».
- [ ] **Enregistrer dans le profil** : la confirmation liste les écarts ; après OK, le fichier .pws est mis à jour (sauvegarde faite avant). **Revenir au profil** : la base revient aux valeurs du .pws.
- [ ] « Choisir le profil » : liste des profils, choix à la main.
- [ ] Ouvrir l'app Fanatec pendant que l'onglet est affiché : message d'avertissement / écritures désactivées. Débrancher la base : retour à « Base non connectée ».
- [ ] Sur l'iPad : la liste des 13 réglages défile bien (seulement 3 lignes visibles à la fois sur 768×921 : dites si c'est trop serré).

## 2 ter. Diagnostic et pause du jeu (S7) — compagnon PC, onglet « Diagnostic »
**Avant :** copier `DLL_Simhub/livraison/cockpitos_bridge_rules.json` vers `%LOCALAPPDATA%\CockpitOsBridge\cockpitos_bridge_rules.json` (rechargé à chaud par le plugin, **aucune nouvelle DLL**). Sans cela, les lignes « jeu lancé / pause » affichent « non transmis ».
- [ ] L'onglet Diagnostic montre EN ATTENTE au repos, EN DIRECT en piste (avec « depuis x s ») ; âge de la dernière trame < 100 ms en piste.
- [ ] Au menu / au garage : quels critères passent en ✘ ? (à noter : ils servent à régler la définition de « données cohérentes »).
- [ ] **Pause** : en piste, ouvrir le menu pause de LMU. Que dit la ligne « jeu en pause (plugin) » : « en pause » seulement pendant la pause, ou toujours ? **Question 7 ci-dessous.** Si elle suit bien la pause, activer « Une pause du jeu met les tablettes en attente » et vérifier que l'iPad passe en attente puis revient seul.
- [ ] Boutons **Forcer en direct / en attente / Automatique** : l'iPad et la Samsung suivent (la Samsung ouvre Endurance si les bascules automatiques sont activées).
- [ ] Interrupteur « Bascules automatiques » : désactivé, forcer en direct ne déplace plus aucun écran.

## 2 quater. Samsung — Endurance, colonne droite (R3a)
**Avant :** copier `DLL_Simhub/livraison/cockpitos_bridge_rules.json` vers `%LOCALAPPDATA%\CockpitOsBridge\cockpitos_bridge_rules.json` (une seule copie pour S7 et R3a, aucune nouvelle DLL).
- [ ] **Courbe des 10 derniers tours** : après quelques tours, la courbe montre les bons temps (le plus récent à droite) ; violet = meilleur de la série, orange = le plus lent. Sans la copie du fichier, elle se remplit seulement avec les tours vus depuis l'ouverture de la page.
- [ ] **Prédit** : la valeur correspond à celle de SimHub (tour prédit).
- [ ] **Relais** : « Tient jusqu'à l'arrivée » / « Arrêt dans N tours » cohérent avec votre carburant et l'énergie virtuelle ; « à ajouter » ; le repère d'arrêt sur la frise est au bon endroit. **Course à tours** et **course au temps** : le verdict reste juste (tours restants).
- [ ] **Carburant / VE** : toujours lisible dans la version compacte (rien ne se chevauche).
- [ ] Rien de cassé : classement, bandeau de session, drapeau jaune (bande), attente animée.

## 2 quinquies. Samsung — carte du circuit (R3b)
**Avant :** **recopier** `DLL_Simhub/livraison/cockpitos_bridge_rules.json` vers `%LOCALAPPDATA%\CockpitOsBridge\cockpitos_bridge_rules.json` (le fichier a 6 nouvelles lignes `trackMap.*`).
- [ ] Sur un circuit jamais roulé : la carte affiche « tracé en cours d'enregistrement · NN % » ; roulez **un tour complet** (hors stands) : la progression monte jusqu'à 95 %, puis le tracé apparaît. Le fichier est dans `data/tracks/`.
- [ ] Le tracé **ressemble au circuit** (bonne forme ; notez s'il est retourné ou tourné : dites-moi comment).
- [ ] **Votre voiture** (point blanc cerclé) suit bien votre position sur le tracé, dans le bon sens ; elle est bien à la ligne de départ quand vous y êtes.
- [ ] **Autres voitures** (course avec adversaires) : points rouges (HY), bleus (P2), blancs (GT3) ; ils avancent comme en piste ; vous n'êtes pas dessiné deux fois.
- [ ] Au changement de circuit : la carte repart de zéro (message) puis charge le tracé du nouveau circuit.
- [ ] Rien ne chevauche dans le bloc carburant / VE (version compacte).

## 3. iPad — en roulant (LMU, en piste)
- [ ] **Lancer une session** : l'iPad (et la Samsung) passent tout seuls sur Course / Endurance au bout d'environ 250 ms de données cohérentes. **Quitter la piste ou fermer le jeu** : écran d'attente animé (anneau + points, jeu détecté, durée, circuit) sans changer d'onglet ; on peut toujours changer d'onglet.
- [ ] Pas de clignotement parasite de l'écran d'attente en roulant (250 ms = environ 3 trames : si ça clignote sur un à-coup du jeu, le dire, c'est une constante à ajuster).
- [ ] L'onglet Course reste utilisable (button box, cadran) ; la Samsung reste sur Endurance quand l'attente revient.
- [ ] Pneus : température carcasse plausible (bleu < 76 °C, rouge > 95 °C) et usure (ambre < 75 %). **L'ordre des roues est-il juste ?** (AVG en haut à gauche, AVD en haut à droite, ARG / ARD en bas.)
- [ ] Électronique : les 8 cases (ABS, BB, BB-MIG, TC, TC-SLIP, TC-CUT, ARB AV, ARB AR) correspondent au jeu ; ARB affiche le libellé du jeu (« P4 »…).
- [ ] Changer TC au volant : le cadran apparaît 2 s avec **« sur 11 »** (ou le maximum de la voiture).
- [ ] Boutons qui suivent l'état du jeu : Phares (blanc quand allumés), Limiteur (ambre), Essuie-glace (mode), **Contact** (blanc contact mis), **Démarreur** (blanc pendant le démarrage).
- [ ] **Demande d'arrêt** : demander l'arrêt dans le jeu → le bouton passe-t-il en **bleu** ? Si non : sur le PC, ouvrir `http://127.0.0.1:8000/telemetry/latest`, chercher `"pitState"` juste après la demande et **noter la valeur exacte** (ex. « REQUEST », « REQUESTED », un nombre…).
- [ ] Mode nuit : passe tout seul la nuit sur la piste (20 h → 7 h, heure de piste) ; le bouton force l'inverse. Les seuils vous conviennent ?

## 4. iPad — button box (LMU au premier plan sur le PC)
- [ ] Chaque bouton fait l'effet voulu : Limiteur, Phares, Essuie-glace, Demande d'arrêt, Reset FFB, Contact, Échap.
- [ ] Démarreur : la touche reste enfoncée tant que le doigt est posé (le moteur démarre en maintenant).
- [ ] Basculer sur une autre fenêtre du PC (Alt+Tab) puis appuyer : bandeau orange « Touche non envoyée : … n'est pas au premier plan », et rien n'est tapé ailleurs.
- [ ] Réactivité : la touche part bien dès que le doigt touche (pas de retard gênant) ?
- [ ] Appui long (0,6 s) sur l'onglet « Course » de l'iPad : les lettres apparaissent / disparaissent sur les boutons.

## 5. Samsung — Endurance (refonte R1 + R2)
- [ ] Ouvrir Endurance (Automobile › Endurance) : style Nothing, onglets Course · Média · Fanatec, puce « Course · <circuit> », Touches, Quitter. Rien de coupé ni de mal aligné sur la vraie tablette ?
- [ ] Sans jeu : page Course = « En attente du jeu » ; Média et Fanatec restent utilisables.
- [ ] Toucher Média / Fanatec / Course sur la Samsung → l'iPad suit (Média = onglet Média de l'iPad ; Fanatec = l'iPad reste en vue Course). Et l'inverse depuis les onglets du bas de l'iPad.
- [ ] Bouton « Touches » de la Samsung : les lettres s'affichent / disparaissent sur l'iPad.
- [ ] Bandeau de session en roulant : Position « P9 /24 » + catégorie et position de classe, Temps restant, Tour, Heure (de piste), Piste · air + pastille du drapeau, Batterie (10 cases, rouge sous 20 %).
- [ ] Drapeau jaune : une **bande jaune** apparaît en haut de l'écran et la pastille indique « Jaune ».
- [ ] Classement (en course, plusieurs voitures) : le 1er, « ··· », puis vous et 4 voitures devant / derrière ; votre ligne en blanc ; « STAND » pour une voiture aux stands ; « +N T » pour une voiture à un tour ou plus.
- [ ] Filtres HY / P2 / GT3 : la bonne catégorie (couleur de liseré : HY rouge, P2 bleu, GT3 blanc) ; avec une autre catégorie que la vôtre, ses 9 premières puis « ··· » et votre ligne en bas.
- [ ] Glisser à gauche / droite sur le bandeau de session : change de page.

## 5 bis. File d'attente musicale (S4, sur le serveur) — Samsung, onglet Deezer, Deezer Desktop lancé
- [ ] Ouvrir une playlist, toucher une piste au milieu : elle se lance, la piste est surlignée dans la liste, la lecture enchaîne toute seule sur la suivante à la fin du morceau.
- [ ] « Tout lire » d'une playlist ou d'un album : démarre à la première piste et enchaîne.
- [ ] Boutons **Suivant / Précédent** du lecteur plein écran, de la notch et du tableau de bord : ils font avancer / reculer dans la file (et la piste surlignée suit). Sans file (musique lancée à la main dans Deezer), ils agissent sur le lecteur comme avant.
- [ ] Lancer une piste depuis la **recherche** pendant qu'une file est active : elle se lance et **la file ne reprend pas la main** (avant S4, la file « reprenait » au bout de quelques secondes).
- [ ] « À suivre » du lecteur plein écran : montre les 4 pistes suivantes de la file.
- [ ] **Fermer tous les écrans** (tablettes éteintes) pendant que la musique joue : l'enchaînement continue (le serveur suit la lecture seul).
- [ ] Recharger la page de la Samsung en cours de lecture : la piste en cours est toujours surlignée (l'état de la file vient du serveur).
- [ ] (À noter) Si l'enchaînement saute, double ou s'arrête trop tôt : noter le titre, ce qui était à l'écran, et l'heure (le journal du serveur contient les lignes « [File] … »).

## 6. À relever pour la suite (R3)
- [ ] **Catalogue SimHub pendant une vraie course** (plusieurs voitures, plusieurs catégories), même méthode que le fichier du 20/11 (`SimHub-property-catalog_….json`) : sert à confirmer les noms des catégories, le classement et le meilleur tour de la session.

- [ ] **3 relevés pour définir « données cohérentes »** (voir [TRANSITIONS.md](TRANSITIONS.md) § 4), SimHub + plugin actifs : ouvrir
  `http://127.0.0.1:8000/telemetry/latest` et **copier le texte complet** dans trois fichiers (ou me le coller) :
  1. LMU dans le **menu principal** (aucune session lancée) ;
  2. dans le **garage, moteur coupé** (session lancée) ;
  3. **en piste**.
  Idéal : relever aussi quand le jeu est **en pause** (Échap en solo).

> ⚠ Depuis le 2026-11-25, une nouvelle architecture est proposée (2 modes, onglets Média / Course / Fanatec sur l'iPad,
> Endurance en page unique, bascules automatiques — voir [TRANSITIONS.md](TRANSITIONS.md)). Dans la section 5, **ne testez pas** les
> lignes sur les onglets Média / Fanatec de la Samsung ni la synchronisation des onglets : elles vont disparaître.
> Le reste (iPad, button box, bandeau de session, classement, drapeau) reste valable.

## 7. Questions (répondez simplement à côté)
1. **Écart du classement** : la colonne « Écart » doit-elle être l'écart au **leader général** ou au **leader de la catégorie** ? (Le plugin donne `timeBehindLeader` de lmuDataPlugin ; à vérifier en course : regardez si une GT3 a un écart de quelques secondes alors qu'elle est loin derrière les Hypercar.)
2. Le **temps restant** du bandeau correspond-il à celui du jeu (même valeur, même format « 3:41:12 ») ?
3. Kiosk Browser en **plein écran** (récupère 103 px en haut de l'iPad) : voulez-vous l'activer ? Le combiné s'adapte dans les deux cas.
4. Page Média de la Samsung : voulez-vous la **file d'attente** de la maquette (prochains morceaux) en plus du lecteur et des volumes ?
5. Le **bas d'écran** (réglages TC/ABS… + batterie) reste sur la page Média de la Samsung : à garder ou à retirer (les réglages sont sur l'iPad) ?
6. **Réglage des touches depuis la Samsung** (un écran pour changer les touches sans éditer le fichier) : utile maintenant, ou plus tard ?
7. **Pause (S7)** : la ligne « jeu en pause (plugin) » du diagnostic vaut-elle « en pause » seulement pendant la pause de LMU (et « pas en pause » en piste, au garage, au menu) ?
8. **Carte du circuit (R3b)** : voulez-vous la carte (voitures sur le tracé) ? Elle demande un relevé SimHub en piste (positions des voitures) et l'enregistrement du tracé de chaque circuit (un tour). Sinon la colonne droite reste telle quelle.
9. **Carte (R3b)** : un circuit a-t-il plusieurs configurations avec le **même nom** dans SimHub (ex. circuit complet / court) ? Si oui, elles partageraient un tracé : dites-moi lesquelles.
