# Cockpit OS — Brief pour l'étude de la nouvelle interface

> **À qui s'adresse ce document** : à un Claude (autre conversation) qui doit proposer des designs pour Cockpit OS **sans avoir accès au code**. Il dit **quoi afficher, où, avec quelle action et quel sous-menu**. Rien ici ne décrit un style à reproduire : le style est à proposer.
> **Qui l'utilise ensuite** : Arthur rapportera les designs retenus au Claude qui travaille dans le projet, qui les appliquera. Les codes en gras (`SC-APPS`, `EN-TIRES`…) servent à faire le lien entre une maquette et l'élément réel : **repris dans chaque maquette** (attribut `data-fn="SC-APPS"` ou commentaire), ils évitent toute ambiguïté.

---

## 0. Ce qu'Arthur veut (et ne veut pas)

- Une **peau neuve** de l'application, pour **comparer plusieurs directions visuelles** et choisir celle qui lui correspond. Il ne sait pas encore laquelle : proposer **des directions vraiment différentes**, pas trois variantes d'une même idée.
- **Garder la disposition actuelle des onglets** : colonne de navigation verticale à gauche, 6 onglets, bandeau en haut avec le résumé musique/jeu. Ce qui est ouvert au changement : style, composants, hiérarchie visuelle, animations, iconographie, typographie, couleurs, et l'agencement **à l'intérieur** de chaque écran.
- **Aucune fonction ne disparaît.** Une fonction peut être mieux présentée, jamais retirée ni inventée.
- Cette étude se fait **hors de l'application** (rien n'est modifié dans le projet pour l'instant).

**Livrable attendu de l'étude** (à confirmer avec Arthur au début de la conversation) :
1. Pour chaque direction : un court descriptif (parti pris, ambiance, ce qui la distingue).
2. Des maquettes **HTML autonomes en 1920×1200** (un fichier par écran ou par groupe d'écrans), avec les données d'exemple du §10, tous les **états** du §9, et les codes `data-fn` de ce brief.
3. Pour la direction retenue : un **fichier de variables** (couleurs, rayons, espacements, typographies, ombres, durées d'animation) et la liste des **composants** (bouton, tuile, carte, curseur, interrupteur, onglet, modale, toast, pastille d'état…) avec leurs états (repos, appuyé, actif, désactivé, chargement, erreur).

---

## 1. Contexte d'usage et contraintes

| Sujet | Contrainte |
|---|---|
| Appareil | Tablette Android **Samsung Galaxy Tab A8**, écran **1920×1200**, **paysage seulement**, navigateur Chrome |
| Mise à l'échelle | L'interface est dessinée sur un **canevas fixe 1920×1200**, mis à l'échelle uniformément pour tenir dans l'écran. **Concevoir à 1920×1200 en pixels fixes** ; pas de design « responsive » à prévoir |
| Entrée | **Au doigt uniquement** (pas de souris, pas de survol). Cibles tactiles confortables (≥ 56 px recommandé), actions fréquentes faciles à atteindre, souvent **à bout de bras** |
| Défilement | Souhaité **le moins possible** : écrans en pages paginées (balayage + points de pagination) ; défilement acceptable seulement pour de longues listes (morceaux de musique) |
| Contexte | Posée à côté d'un PC Windows (bureau ou **cockpit de simulation de course**), **allumée en permanence**, parfois utilisée en pleine partie : lisibilité d'un coup d'œil, contraste élevé, pas d'éblouissement |
| Thème | **Sombre par conception** (la page déclare `color-scheme: dark`). Un thème clair n'est pas demandé |
| Langue | **Français** uniquement |
| Technique | HTML/CSS/JavaScript natifs, **sans framework**. Les maquettes doivent rester en HTML/CSS simples (SVG pour les icônes) pour pouvoir être transposées. Animations : CSS (transform/opacity), prévoir `prefers-reduced-motion` |
| Performances | Tablette d'entrée de gamme : **éviter flou d'arrière-plan (backdrop-filter) partout, ombres lourdes, nombreux dégradés animés**. Les tableaux de bord de course se mettent à jour **20 à 30 fois par seconde** : pas de décor coûteux autour |
| Police actuelle | **Saira Semi Condensed** (graisses 500/600/700), intégrée à l'application. Libre d'en proposer d'autres si elles peuvent être embarquées |

### Deux univers visuels aujourd'hui
- **Cœur de l'application** : en-tête, navigation, Raccourcis, Setup, Deezer, Remote, Fanatec.
- **Automobile** : lanceur Automobile, tableaux de bord **Cockpit** et **Endurance** (plein écran), avec leur propre palette.
Les deux univers peuvent être **unifiés ou volontairement distincts** : à décider avec Arthur.

### Aspect actuel (pour mémoire, pas à reproduire)
Fond bleu-nuit très sombre (`#04050a`), cartes plates (`#12172a`, `#1a2036`), **un seul accent bleu** (`#3b82f6` / `#60a5fa`), texte `#f4f6fb` / `#a3acc2` / `#6d7690`, couleurs d'état `succès #34d399`, `alerte #f2b84c`, `danger #f2726a`, tuiles d'applications en couleurs pleines (bleu, violet, ambre…). Les captures d'écran jointes montrent le rendu réel.
> Attention : d'anciens documents du projet (« Soft Glass », verre fumé) sont **périmés** ; ne pas s'y fier.

---

## 2. Arbre de navigation (disposition à conserver)

```
Cockpit OS
├─ [GLB] Éléments toujours présents : navigation gauche, bandeau haut (notch), bandeau « PC injoignable », notifications, modales
├─ Raccourcis ........... (onglet affiché au démarrage)
├─ Setup
├─ Deezer
├─ Automobile ........... lanceur → Cockpit | Endurance (plein écran, masquent bandeau et navigation)
│     ├─ Cockpit
│     └─ Endurance → pages : Course | Médias | Button box | Classement | Fanatec
├─ Remote
└─ Fanatec .............. page d'information (le réglage se fait dans Endurance > Fanatec)
```

---

## 3. Éléments présents sur (presque) tous les écrans — `GLB`

### GLB-NAV — Navigation verticale (colonne de gauche, pleine hauteur)
- En haut : **marque** de l'application (losange). Dessous : **6 boutons** icône + libellé, dans l'ordre : **Raccourcis, Setup, Deezer, Automobile, Remote, Fanatec**.
- Un **indicateur** (pastille + barre) **glisse** vers l'onglet actif. L'onglet actif est clairement distingué.
- Action : toucher un onglet l'affiche. Toujours utilisable, **même quand le PC est injoignable**.
- Masquée en plein écran Automobile.

### GLB-HEAD — Bandeau haut
- Gauche : « Cockpit OS / **nom de l'onglet** » (fil d'Ariane).
- Centre : **GLB-NOTCH** (ci-dessous), environ **25 % de la largeur**.
- Droite : **GLB-STATUS** (état de connexion) puis **heure** (HH:MM) et **date** (« Jeudi 1 octobre »).
- Masqué en plein écran Automobile.

### GLB-NOTCH — Résumé musique + jeu (toujours visible)
Deux moitiés indépendantes :
- **Musique** : pochette (ou ♪), titre, artiste, indicateur animé (égaliseur) **seulement quand la musique joue réellement**. États : *aucune lecture* (« Aucune lecture / — »), *en pause*, *en lecture*.
- **Jeu** : icône, nom du jeu (ou « Aucun jeu »), état : *inactif*, *lancement en cours* (anneau de chargement), *en cours* (pastille).
- Action : toucher la notch ouvre **GLB-NOTCHMENU**.

### GLB-NOTCHMENU — Panneau de contrôle détaillé (sur-menu sous le bandeau)
Fermeture : bouton ✕ ou toucher en dehors. Deux colonnes :
- **Musique** : grande pochette (ou ♪), titre (« Aucune lecture en cours » par défaut), artiste, **barre de progression** (temps écoulé / durée, toucher ou glisser pour avancer/reculer), boutons **aléatoire, précédent, lecture/pause, suivant, répétition** (3 modes : désactivée, toute la liste, un seul titre), **volume général** du PC avec bouton **muet**. Quand rien ne joue, ces commandes sont **visiblement inactives**.
- **Jeu** : libellé « Jeu », visuel, nom (« Aucun jeu lancé »), statut (Inactif / Lancement / En cours), deux compteurs **Session** et **Total** (valeurs « — » aujourd'hui, prévus), bouton **« Fermer le jeu »** (inactif tant qu'aucun jeu ne tourne ; la fermeture à distance affiche un message de confirmation).

### GLB-STATUS — État de la connexion au PC
3 états : **connecté**, **connexion / reconnexion en cours** (avec délai : « Reconnexion dans 8 s »), **déconnecté**.

### GLB-OFFLINE — Bandeau « PC injoignable »
Quand le PC est injoignable plus de quelques secondes : message **« PC injoignable — Commandes en pause, reconnexion automatique »** + bouton **« Réessayer »**. Le **contenu des onglets devient atténué et non actionnable**, la navigation entre onglets reste possible.

### GLB-TOAST — Notifications
Messages courts et temporaires, deux natures : **information** et **erreur** (ex. « Lancement de Firefox… », « Échec du démarrage de… »).

### GLB-MODAL — Confirmation
Pour toute action sensible : titre (question), conséquence expliquée, boutons **Annuler / Confirmer** (le bouton de confirmation reflète la gravité). Utilisée pour : éteindre, redémarrer, fermer la session, fermer une application.

### GLB-FULLEXIT — Sortie du plein écran Automobile
Bouton ✕ flottant commun aux deux tableaux de bord ; Endurance a aussi un bouton retour dans sa barre du haut.

---

## 4. Onglet **Raccourcis** — « agir sur le PC en un geste »
Aujourd'hui : **4 zones fixes en grille 2×2, sans défilement**. Libre de changer les proportions et le dessin, mais ces 4 ensembles doivent rester accessibles sans défilement.

| Code | Zone | Contenu et actions |
|---|---|---|
| **SC-APPS** | Apps rapides (haut gauche) | Jusqu'à **8 emplacements fixes** (un emplacement vide reste vide). Chaque app : **vraie icône + nom**. Toucher = lance l'app sur le PC (ou ramène sa fenêtre au premier plan). Marque **« déjà ouverte »** (mise à jour en continu) et **« lancement en cours »**. Messages : chargement, « Aucune application configurée », erreur |
| **SC-MACROS** | Macros (haut droite) | Jusqu'à **4 macros** (séquences préparées, ex. « Mode course »). Toucher = exécute. **La dernière macro lancée reste signalée « active »**. États : chargement, en cours d'exécution, aucune macro, erreur avec **« Réessayer »** |
| **SC-GAMES** | Jeux (bas gauche) | Bibliothèque : **jaquette officielle** (ou visuel de remplacement propre au jeu) + nom. **≈ 3 jeux par page**, **balayage** + indicateur de page (points). Toucher = lance le jeu. États par jeu : normal / **lancement en cours** / **en cours d'exécution**. Messages : aucun jeu, erreur avec « Réessayer » |
| **SC-SYSTEM** | Actions système (bas droite) | 5 actions, **hiérarchisées par gravité** : **Verrouiller**, **Veille** (immédiates) ; **Fermer la session**, **Redémarrer** (confirmation, gravité moyenne) ; **Éteindre** (confirmation, la plus grave, doit se distinguer pour éviter un appui accidentel) |
| SC-CONFIRM | Modale | GLB-MODAL avec titre « Confirmer l'action ? » et sous-texte sur la conséquence |

---

## 5. Onglet **Setup** — « surveiller et piloter le PC »

| Code | Zone | Contenu et actions |
|---|---|---|
| **ST-SYS** | Système (colonne de gauche) | Une ligne par composant, rafraîchie **chaque seconde** : **mini-courbe** des dernières secondes, nom, ligne de détail, **barre** d'utilisation, chevron. Composants : **Processeur** (« 4 % · 3,99 GHz »), **Mémoire** (« 10,7 / 15,7 Go (68 %) »), **chaque disque** (« SSD NVMe · 4 % »), **Wi-Fi** (« ↓ 0,1 · ↑ 4,4 Mbit/s », absent si pas de carte Wi-Fi), **chaque GPU** (« RTX 4070 · 18 % (62 °C) »). Une couleur d'identité par composant |
| **ST-DETAIL** | Vue détaillée d'un composant | Toucher une ligne ST-SYS l'ouvre dans la zone droite (le reste reste visible : on peut toucher une autre ligne sans revenir). **« ‹ Retour »**. Titre + modèle, **grand graphique** d'utilisation sur 30 s à 1 min (axe 0-100 %), **statistiques** (utilisation, vitesse, nombre de processus, de threads, durée de fonctionnement du PC), **caractéristiques techniques** (processeur : vitesse de base, cœurs, processeurs logiques, virtualisation, caches L2/L3) |
| **ST-APPS** | Applications ouvertes | Une **fiche par application** ayant une fenêtre ouverte : **vraie icône**, nom, **CPU %, mémoire (Mo), disque (Mo/s), réseau** (« — » aujourd'hui), bouton **« ✕ Fermer l'app »**. Liste triée alphabétiquement (stable), rafraîchie toutes les 2 s, **≈ 6 fiches par page**, balayage + points. Message si aucune application |
| ST-APPCONFIRM | Modale | GLB-MODAL : « Fermer l'application ? — Toute donnée non enregistrée sera perdue » |
| **ST-MIX** | Mixeur de volume | Une ligne par application qui émet du son : **icône, nom, bouton muet (état muet bien visible), curseur 0-100 % avec valeur**. Reflète en direct les changements faits sur le PC. États : mixeur indisponible (« Contrôle audio indisponible »), liste vide |
| **ST-NET** | Réseau (2 cartes) | **Wi-Fi** (nom du réseau connecté ou raison d'absence) et **Bluetooth** (nombre d'appareils connectés), chacune **activée / désactivée**. **Appui court** = activer/désactiver ; **appui long** = ST-NETPANEL. **Le geste d'appui long doit être suggéré** à l'utilisateur (aujourd'hui : « appui long pour plus ») |
| **ST-NETPANEL** | Panneau réseau détaillé (2 colonnes) | Pour **Wi-Fi** et **Bluetooth** : titre, **interrupteur** on/off, liste. Wi-Fi : réseaux à proximité avec **force du signal (3 niveaux)**, réseau connecté signalé, toucher = se connecter. Bluetooth : appareils **déjà appairés**, connecté/déconnecté, toucher = (dé)connecter. Bouton de fermeture ✕. **États vides à prévoir** : Wi-Fi indisponible (adaptateur introuvable), Wi-Fi désactivé, réseaux non détectables (localisation Windows désactivée : expliquer comment l'activer), aucun réseau, Bluetooth désactivé, aucun appareil connu, Bluetooth indisponible |

---

## 6. Onglet **Deezer** — « parcourir sa bibliothèque et lancer la lecture sur le PC »
Grande liste de contenu : **défilement vertical autorisé** pour les morceaux.

| Code | Zone | Contenu et actions |
|---|---|---|
| **DZ-HEAD** | En-tête | Titre **« Ma Musique »** + bouton d'**actualisation** des playlists |
| DZ-WARN | Avertissement (conditionnel) | Si Deezer tourne sur le PC mais pas via le raccourci dédié : la lecture précise, l'aléatoire et la répétition ne marcheront pas ; expliquer comment y remédier (fermer Deezer complètement puis le relancer par le raccourci Cockpit) |
| **DZ-SEARCH** | Recherche | Champ avec bouton d'**effacement**, recherche **automatique pendant la frappe**. **Filtres** : Titre (par défaut), Artiste, Album, Playlist. Vider la recherche ramène à l'accueil |
| **DZ-NAV** | Navigation | **Fil d'Ariane** (Accueil › Artiste › Album…) avec retour à n'importe quel niveau + bouton **Retour/Fermer** |
| **DZ-HOME** | Accueil | **« Mon Flow »** : grand bouton de lecture du mix infini (« Votre mix personnalisé infini »). **« Mes Playlists »** : couverture, nom, nombre de pistes ; **tri** (Mises à jour, Récemment écoutées, A-Z, Nombre de pistes décroissant) ; vue réduite ou **« Tout afficher » / « Réduire »** ; en vue complète chaque playlist propose **« Lire »** (immédiat) et **« Ouvrir »**. État de chargement (grille de squelettes) |
| **DZ-RESULTS** | Résultats de recherche | Liste selon le filtre : image, titre, sous-titre (artiste, nb d'albums, nb de pistes…). Toucher un **titre** le lance ; un **artiste / album / playlist** s'ouvre. Message « Aucun résultat » |
| **DZ-TRACKS** | Détail playlist / album (feuille qui recouvre le contenu, avec poignée, bouton ✕ et voile) | Couverture, titre, infos (nb de pistes ou artiste), bouton **« Lire tout »**, **tri** des morceaux (défaut, ajoutés récemment, titre A-Z, artiste A-Z), liste de morceaux (**peut dépasser 1 000 titres**) : numéro, titre, artiste, durée ; **le morceau en cours est signalé** (égaliseur animé) ; toucher un morceau le lance et enchaîne la suite |
| **DZ-ARTIST** | Détail artiste (même type de feuille) | Photo et nom, **grille d'albums** (toucher un album ouvre DZ-TRACKS **par-dessus**) |
| États | | Chargements (playlists, morceaux, albums, résultats), listes vides (« Aucune playlist trouvée », « Aucun résultat »), erreurs de lecture |

---

## 7. Onglet **Automobile** et ses tableaux de bord

### AU-LAUNCH — Lanceur
Titre « Automobile », phrase « Choisissez un tableau de bord — il s'ouvre en plein écran ». **Deux cartes** (icône, titre, description) : **Cockpit** (« Navigation, lecture en cours, statistiques ») et **Endurance** (« Tableau de bord SimHub temps réel »). Toucher = ouvre en plein écran (GLB-FULLEXIT pour revenir).

### CK — Tableau de bord « Cockpit » (esprit infodivertissement automobile)
> **Réel / démonstration** : seule la **musique est branchée**. La navigation GPS et les statistiques sont des **données de démonstration** (aucune source de données aujourd'hui) : on peut les concevoir librement.
| Code | Contenu |
|---|---|
| **CK-NAV** | Carte avec itinéraire et position, badge « Guidage actif », prochaine instruction (flèche, « Dans 350 m », nom de rue), barre d'arrivée : **durée, distance, heure d'arrivée** |
| **CK-MEDIA** | « Lecture en cours » : pochette, titre, artiste, progression (temps écoulé/durée, toucher pour se déplacer), **précédent, lecture/pause, suivant** |
| **CK-STATS** | 3 grandes valeurs : **Vitesse (km/h), Batterie (%), Autonomie (km)** |

### EN — Tableau de bord « Endurance » (course de simulation, SimHub, 20 à 30 mises à jour/s)
Écran à **fort enjeu de lisibilité** : le pilote le regarde en roulant. Le **rapport engagé** doit être lisible de très loin.
**Barre du haut — EN-TOP** (présente sur toutes les pages) : bouton retour (quitter le plein écran), **5 onglets de page** (Course, Médias, Button box, Classement, Fanatec), puis **RACE** (temps restant HH:MM:SS), **POS** (position), **LAP** (tour), **TIME** (heure dans le jeu), **drapeau** de course (couleur/libellé, aucun drapeau par défaut).
**Bandeau de données — EN-BAND** : rapport engagé, **vitesse, delta, dernier tour, meilleur tour, tours de carburant restants**. **Alerte « STAND CE TOUR »** quand l'arrêt aux stands est annoncé. État **hors ligne** (aucune télémétrie reçue) à prévoir sur toute la page : les valeurs affichent « -- ».

| Code | Page | Contenu et actions |
|---|---|---|
| **EN-LEDS** | Course | 5 voyants : **Phares, Essuie-glaces (avec leur mode 1/2/auto), PIT (limiteur des stands), Moteur, DRS** (disponible/activé). **Affichage seulement aujourd'hui** (la commande depuis la tablette n'est pas branchée) ; ils peuvent être dessinés comme boutons |
| **EN-TIRES** | Course | **Pneus et freins, 4 roues** (AVG, AVD, ARG, ARD) : type de gomme (H, M, S, Pluie, Intermédiaire), **température du pneu**, **usure %**, **pression (psi)**, **température du frein** (seuils froid / optimal / chaud) |
| **EN-CENTER** | Course | Zone centrale : **delta** (en avance / en retard), **rapport engagé** (énorme), **régime moteur**, **pédales** accélérateur et frein (0-100 %), **vitesse (km/h)**, températures **air** et **piste**, **temps des secteurs** (S1, S2, S3 d'après la spécification : record de la piste, meilleur personnel, ou normal ; remis à zéro à chaque tour) |
| **EN-PIT** | Course | **Mode limiteur de stand** : l'écran central bascule en grand « PIT LIMITER » avec vitesse et rapport (+ indication moteur coupé/allumé) |
| **EN-LAPS** | Course | **Tour prédit, dernier tour, meilleur tour** |
| **EN-FUEL** | Course | Panneau **bascule Carburant (FU) / Énergie virtuelle (VE)** par toucher : valeur restante et jauge, **tours estimés**, **« À ajouter »** pour finir, **« Tenable »** (temps de course), ratio VE/Fuel, **dernier tour**, **moyenne 5 tours** |
| **EN-HYB** | Course | Batterie hybride : charge %, puissance en régénération et en déploiement (kW), alerte < 10 % ou > 95 % (prévu dans la spécification) |
| **EN-PLAYER** | Médias | Lecteur complet : pochette, **source** (ex. Deezer / « AUCUNE LECTURE »), titre, artiste, **barre de progression** (toucher pour se déplacer), aléatoire, précédent, lecture/pause, suivant, répétition (3 modes) |
| **EN-MIXER** | Médias | **Mixeur de course à 4 canaux : Général, Jeu, Musique, Discord** — chacun avec **volume (curseur) et muet** |
| **EN-BB** | Button box | **9 boutons** : Phares (bleu), Appel de phares (maintenir), Contact (vert), Démarreur (maintenir, orange), Essuie-glaces (mode), Limiteur stand (PIT, orange), Vue caméra (vue actuelle), **Échap** (« Menu / pause du jeu »), **Quitter** (danger, confirmation). **Aujourd'hui seuls Échap et Quitter agissent** ; les 7 autres sont affichés mais inactifs (commande SimHub non réalisée) : les concevoir comme des boutons normaux, leur état « inactif » reste à prévoir |
| **EN-STAND** | Classement | Tableau **10 lignes** : **POS, N°, CAT (catégorie), PILOTE, GAP (écart au leader), INT (écart avec la voiture devant)** ; en-tête « P x / total » ; **la ligne du joueur doit ressortir**. Aujourd'hui N°, CAT et INT s'affichent « -- » faute de données |
| **EN-FZ** | Fanatec | Voir §7bis |

### §7bis — Page Fanatec de l'Endurance (réglages de la base Podium DD1)
Écran de **réglage de matériel** : sûreté avant tout (jamais d'écriture sans action explicite).
- **EN-FZ-STATUS** : nom de la **voiture** détectée, **profil** associé (nom, indication « identifié d'après la télémétrie / la base » et s'il est partagé entre plusieurs voitures), bouton **« Choisir »** (ouvre EN-FZ-PICKER quand l'identification est incertaine), **ligne de message** d'état (ex. « Base non détectée », « Application Fanatec ouverte : écritures désactivées », « Modifié »), actions **« Réactiver »** (si verrouillé), **« Revenir au profil »**, **« Enregistrer dans le profil »** (inactives tant qu'aucun écart).
- **EN-FZ-ROWS** : **13 réglages en 6 groupes**, chacun avec sigle, nom, **valeur avec « − » / « + » (un pas à la fois)** ou choix à bascule, et **marque d'écart** quand la valeur diffère du profil :
  - **DIRECTION** : SEN (Sensitivity, ° — peut valoir « AUTO »), FFB (Force Feedback, %), FFS (FFB Scale : *Linear* / *Peak*)
  - **EFFETS NATURELS** : NDP (Natural Damper), NFR (Natural Friction), NIN (Natural Inertia) — en %
  - **EFFETS DU JEU** : FOR (Force Effect), SPR (Spring Effect), DPR (Damper Effect), FEI (Force Effect Intensity)
  - **FILTRE** : INT (FFB Interpolation Filter)
  - **PÉDALES** : BRF (Brake Force, %), BLI (Brake Level Indicator, peut être « désactivé »)
- **EN-FZ-PICKER** : liste de profils candidats + « Fermer ».
- **EN-FZ-CONFIRM** : confirmation **listant les écarts** (valeur actuelle → valeur du profil, ou l'inverse) avant « Enregistrer » ou « Revenir ». Contient un **avertissement** si l'identification de la voiture vient de la télémétrie. Boutons Annuler / Confirmer.
- **États à prévoir** : base absente / non détectée, base trouvée en lecture seule, **réglages verrouillés** (avec raison), application Fanatec ouverte (avertissement, ou écritures désactivées), valeurs en cours de lecture (« -- »), échec d'écriture, écart détecté, tout est identique au profil.

---

## 8. Onglets **Remote** et **Fanatec** (cœur de l'app)

### RM — Remote : la tablette devient souris et clavier du PC
| Code | Contenu et actions |
|---|---|
| **RM-STATUS** | Indicateur de connexion propre à cette fonction : *connexion…*, *connecté*, *indisponible*, *déconnecté* |
| **RM-PAD** | **Pavé tactile**. Glisser = déplacer le curseur ; **toucher = clic gauche** ; **appui long = clic droit** ; **deux doigts = défilement**. Un **rappel des gestes** doit rester disponible (aujourd'hui : « Glisser / Tap / Appui long / 2 doigts »). **Retour visuel pendant le contact** |
| **RM-SHORTCUTS** | 7 raccourcis en un geste : **Alt + Tab** (à maintenir : un second doigt change de fenêtre, relâcher valide), **Win**, **Échap** (danger léger), **Capture d'écran**, **Ctrl + Alt + Suppr**, **Fermer fenêtre**, **Bureau** |
| **RM-KEYBOARD** | **Clavier AZERTY complet toujours visible**, 5 rangées : chiffres avec symbole principal et **second caractère (Maj)** visible sur la touche ; lettres ; **Retour arrière, Entrée, Verr. Maj** (état persistant visible), **Maj ×2, Ctrl ×2, Alt, Alt Gr, Win** (**maintenus tant que le doigt est posé** pour faire des combinaisons), **Espace**, **flèches** (gauche, haut/bas empilées, droite). Accents français (é è ç à ù) |

### FZ — Onglet Fanatec (page d'information)
Titre « Fanatec » + phrase : « Les réglages de la base se font depuis le tableau de bord Endurance, page Fanatec ». **3 cartes** : **FZ-PC** (état de connexion au PC — c'est la même connexion que GLB-STATUS, **pas** une liaison avec le volant), **FZ-APP** (explication + bouton **« Ouvrir l'app Fanatec »**, lien vers la fiche Play Store), **FZ-SOON** (explication des 13 réglages dans Endurance + avertissement : ne régler que depuis un seul programme à la fois, fermer l'app Fanatec/FanaLab avant). Cet onglet pourrait aussi devenir un raccourci direct vers Endurance > Fanatec.

---

## 9. États à maquetter (pour toutes les directions)
- **Connexion** : connecté / reconnexion (avec compte à rebours) / déconnecté / **PC injoignable** (GLB-OFFLINE avec contenu atténué).
- **Chargement** (anneau, squelettes), **liste vide**, **erreur** (avec « Réessayer »).
- **Éléments interactifs** : repos, appuyé, actif/sélectionné, désactivé, **en cours de lancement**, **en cours d'exécution**, « déjà ouvert ».
- **Gravité** : normal, sensible (confirmation), critique (Éteindre, Quitter, Fermer l'app).
- **Musique** : aucune lecture / pause / lecture ; **jeu** : aucun / lancement / en cours.
- **Endurance** : hors ligne (« -- » partout), en piste, **limiteur de stand actif**, **« STAND CE TOUR »**, drapeau jaune/rouge/bleu…, carburant critique, usure/température hors plage, jour/nuit non requis.
- **Fanatec** : voir §7bis.

---

## 10. Données d'exemple réalistes (pour des maquettes crédibles)
- **Apps rapides** : Firefox, Discord, Spotify, SimHub, OBS Studio, Explorateur, Steam, Paramètres.
- **Macros** : « Mode course » (SimHub → attendre 5 s → jeu), « Mode bureau », « Streaming », « Réunion ».
- **Jeux** : Le Mans Ultimate, Forza Horizon 5, EA SPORTS WRC, Assetto Corsa, Cities: Skylines II, Euro Truck Simulator 2.
- **Setup** : CPU 4 % · 3,99 GHz ; Mémoire 10,7 / 15,7 Go (68 %) ; Disques C: et D: (SSD NVMe) ; Wi-Fi ↓ 0,1 · ↑ 4,4 Mbit/s ; GPU RTX 4070 · 18 % (62 °C) ; applications : Chrome, Steam, Discord, OBS Studio, Deezer, SimHub ; mixeur : Deezer 70 %, Discord 45 %, Chrome 30 % ; réseau « Freebox-8A2C », 2 appareils Bluetooth (casque Sony WH-1000XM4).
- **Deezer** : playlists (« Road Trip », « Focus », « Sessions de nuit »…), artistes et albums fictifs, morceau long (durées 3:20 à 6:45).
- **Endurance** : voiture LMU hypercar, rapport 4, 7 000 / 8 500 tr/min, 200 km/h, delta −0,312 s, dernier 3:27.481, meilleur 3:26.903, pneus 85 à 97 °C, usure 12 à 18 %, 28,4 psi, freins 480 à 620 °C, carburant 41,2 L (≈ 9 tours), P3 sur 24, tour 12, 02:14:36 restant, air 21 °C, piste 28 °C.
- **Fanatec** : voiture « Toyota GR010 », profil « Hypercar LMU », SEN 900°, FFB 70 %, FFS Linear, NDP 20 %, etc.

---

## 11. Ce qui est libre / ce qui est figé
**Libre** : couleurs, typographie, formes, rayons, ombres, matières, iconographie (icônes SVG), animations et transitions, tailles relatives, hiérarchie, agencement intérieur de chaque écran, regroupements, densité, unification (ou non) des deux univers visuels, style des tableaux de bord de course.
**À conserver** : navigation verticale à gauche avec ses 6 onglets, bandeau haut avec notch musique/jeu, plein écran pour Cockpit et Endurance, toutes les fonctions listées ci-dessus, la hiérarchisation des actions sensibles, les confirmations, l'absence de défilement quand c'est possible, la lisibilité d'Endurance en roulant, le français.
**À éviter** : thème clair, gros flous plein écran, effets qui scintillent en permanence (batterie, chauffe, distraction), animations > 400 ms sur les actions fréquentes, cibles tactiles < 48 px.

---

## 12. Questions à poser à Arthur avant de commencer (si pas déjà réglées)
1. Combien de directions comparer (2, 3, 4) et sur **quels écrans** les illustrer d'abord (suggestion : Raccourcis, Setup, Deezer, Endurance-Course) ?
2. **Unifier** le cœur de l'app et les tableaux de bord de course, ou garder deux ambiances ?
3. Ambiance recherchée (mots-clés, applications ou voitures qu'il aime, ce qu'il n'aime pas dans l'actuel) ?
4. Contraintes de **lisibilité** (taille minimale du texte, daltonisme, luminosité nocturne) ?
5. Souhaite-t-il aussi repenser les **icônes** et les **animations** (transitions d'onglet, indicateur glissant) ?

---

## 13. Pièces à joindre à ce brief (dans le projet, dossier `docs/`)
| Fichier | Intérêt |
|---|---|
| `docs/Audit/resultats/captures/emulation/*.png` (44 captures : `02-onglet-*.png`, `03-notch-*.png`, `10-setup.png` à `14-setup-reseau-panneau.png`, `20-deezer-*.png` à `26-*.png`, `30-automobile-choix.png`, `31-cockpit.png`, `33-endurance-course-en-direct.png`, `34-endurance-*.png`, `35-endurance-button-box.png`, `40-remote-*.png`, `50-fanatec-onglet.png`, `51-endurance-fanatec-base-absente.png`) | **Aspect actuel de chaque écran** (1920×1200). Captures prises pendant un audit, avant ses corrections : quelques détails mineurs ont pu changer depuis (état de l'onglet Fanatec, textes), la structure est la même |
| `docs/Audit/resultats/captures/existants/*.png` (Endurance course, pit, classement, Fanatec…) | Autres états d'Endurance (pit limiter, carburant VE, contact moteur) |
| `docs/Note/Fonctionnalites_par_onglet.txt` | Spécification **fonctionnelle** détaillée (sans style) : référence pour les comportements |
| `docs/design/bandeau-onglets-reference.html`, `docs/design/Cockpit OS — Endurance.html` | Maquettes de référence existantes (navigation, Endurance) |
| `web/css/design-tokens.css` et `web/css/endurance-tokens.css` | Variables de couleurs actuelles, si besoin d'un point de départ |

*(Les documents `Design_code/cockpit-os-design-system.md` et `refonte-ui-2026.md` décrivent d'anciens partis pris (verre fumé) et sont en partie périmés : ne pas s'y fier.)*

---

## 14. Au retour dans le projet
Arthur donnera au Claude du projet : la **direction retenue**, les **maquettes HTML** (avec les `data-fn` de ce brief), le **fichier de variables** et la **liste des composants**. L'application sera alors adaptée **onglet par onglet** (avec test automatisé de chaque écran et validation sur la tablette entre chaque), en conservant tous les identifiants existants utilisés par le code. Les parties marquées « démonstration » ou « affichage seulement » (§7 Cockpit, voyants, Button box) resteront telles quelles fonctionnellement.
