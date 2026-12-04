# Le Mans Ultimate : le dash « ingénieur de course » — document de conception

Rédigé le 2026-12-04. **Validé par l'utilisateur le 2026-12-04.** Plan des premières phases : [PLAN-ingenieur-phases-0-1.md](PLAN-ingenieur-phases-0-1.md).
Maquettes (données fictives) : [`maquette/ingenieur-2026-12/`](maquette/ingenieur-2026-12/) — `samsung-*` et `ipad-*` × `course`, `course-alerte`, `essais`, `qualif`.

Les mentions **[choix par défaut]** sont des décisions prises sans que la question ait été posée : à vérifier en priorité, elles sont toutes réversibles.

## 1. Intention

Transformer le dash Endurance en un ingénieur de course : il dit quoi faire et pourquoi, et la place donnée à une information dépend de la session et de l'état de la voiture. Le pilote court seul (pas de coéquipier), sur des courses de 15 min à plus d'1 h, parfois en plusieurs relais ; les qualifications ne dépassent pas 15 min. L'écran se lit d'un coup d'œil, en roulant.

**Réussi si :** en course, il sait sans calculer quand rentrer, quoi remettre et s'il change les pneus ; en essais et qualification, il sait où il perd du temps et où se situent les autres ; la météo et les dégâts ne prennent de place que lorsqu'ils comptent.

**Objectifs :** une disposition propre à chaque session ; un conseil prioritaire à la fois, avec sa raison ; un graphisme épuré et premium.

**Hors sujet :** liaison avec Forza Horizon 5 ; refonte du contenu du dash Cockpit ; gestion d'équipage ; réglages envoyés automatiquement au jeu (l'ingénieur conseille, il n'agit jamais) ; synthèse vocale.

**Échec si :** un conseil repose sur une donnée absente ou inventée ; le message change sans cesse ; l'écran se recompose au point de perdre ses repères ; la button box change.

## 2. Contraintes

- Samsung Galaxy Tab A8, 1920 × 1200 paysage ; ni flou ni ombres animées.
- iPad Air 2 portrait (768 × 1024), WebKit de Safari 15 : JavaScript ES5, ni `color-mix`, ni `cqw`, ni `round()` CSS.
- Design « Nothing sombre » : fonds pleins, filets fins, chiffres en Outfit léger, Doto réservé aux titres, couleur = sens (rouge, orange, vert, violet, bleu).
- Une donnée absente s'affiche « -- ».
- Interface en français. Aucun test ne commande le vrai PC.
- Données : plugin CockpitOsBridge, lignes ajoutées dans `cockpitos_bridge_rules.json` (sans recompiler la DLL) ; l'utilisateur recopie le fichier.
- Dépôt public : les relevés de séance contiennent des noms de pilotes, ils restent sur le PC (`data/`).

## 3. Approches envisagées

| | Principe | Pour | Contre |
|---|---|---|---|
| A | Cadran fixe par session, sans conseil | simple, rapide à faire | ce n'est pas un ingénieur : tout le calcul reste au pilote |
| **B (retenue)** | disposition stable par session + zone « Ingénieur » avec **un** message prioritaire et sa raison ; quelques zones changent avec l'état de la voiture | repères conservés, conseil clair, ajout de règles progressif | les règles doivent être justes et testées |
| C | écran entièrement recomposé selon la situation | très « vivant » | on perd ses repères en roulant |

B a été choisie par l'utilisateur, étendue aux deux écrans : **Samsung = « que dois-je faire ? »**, **iPad = « dans quel état est la voiture ? »**.

## 4. Ce que montre chaque écran

### 4.1 Samsung

Structure commune : en-tête (session, circuit, heure, piste/air ; chiffres clés ; quitter) → bandeau **Ingénieur** → à gauche le **classement**, à droite le **trafic** (carte + voitures juste devant et derrière) puis un bloc propre à la session. La barre « Touches » existante est conservée. **[choix par défaut]** : elle passe dans l'en-tête, à côté de « quitter » (les maquettes ne la montrent pas).

| | Essais | Qualification | Course |
|---|---|---|---|
| En-tête | temps restant, tours, dernier, meilleur, idéal | temps restant, position, dernier, meilleur, pole | position, temps restant, tour, dernier, meilleur |
| Ingénieur | où le temps est perdu | carburant suffisant ou non, pneus prêts, écart à la pole | quand rentrer, quoi remettre, pneus |
| Classement | meilleurs tours | meilleurs tours | écarts en course |
| Bloc droit | secteurs contre mon meilleur ; consommation, usure, régularité | secteurs contre le meilleur de la session ; météo | mon rythme sur le relais ; régularité, évolution, moyenne. En alerte, la rangée de chiffres passe à météo / piste / dégâts |

**Types de session :** le warm-up se présente comme les essais. « Idéal » = somme de mes meilleurs secteurs. L'écran d'attente actuel (hors course) ne change pas.

**Éléments du dash actuel absents des maquettes [choix par défaut] :**

| Élément actuel | Devenir |
|---|---|
| Drapeaux (bande jaune en haut, puce) | conservés tels quels |
| Énergie virtuelle | dans la case centrale de l'iPad (à côté du carburant) et dans les calculs de l'ingénieur |
| Batterie de l'hypercar | petite ligne dans la case centrale de l'iPad, seulement si la voiture en a une |
| Heure en piste, température piste / air | en-tête |
| Tour prédit | retiré |
| Courbe des 10 derniers tours, frise du relais | remplacées par le rythme du relais et le message de l'ingénieur |

### 4.2 Classement

- **Nom du pilote**, jamais celui de l'équipe ou de la voiture. Couleur de la catégorie en repère. Filtres Tous / HY / P2 / GT3 conservés ; ma ligne reste toujours visible ; « STAND » quand le pilote est aux stands.
- **Essais et qualification :** classés par meilleur tour. Colonnes : P, pilote, meilleur tour, **face à vous**, tours. Sans tour chronométré : en fin de liste, « -- ».
- **Course :** classés par position. Colonnes : P, pilote, écart au leader, intervalle, **dernier tour face à vous**.
- **Code couleur :** rouge « + » = vous êtes plus lent que ce pilote ; vert « − » = vous êtes plus rapide. En course, ma ligne garde mon temps ; pilote au stand ou sans temps : « — ». **[choix par défaut]** (sens des couleurs, comparaison sur le dernier tour seul, colonne « face à vous » aussi en essais et qualification).

### 4.3 Trafic

Carte du circuit (existante) et liste courte : jusqu'à 2 voitures devant et 2 derrière **en piste**, quelle que soit leur position au classement. Écarts estimés à partir de la position sur la piste et du temps au tour, donc affichés avec « ≈ ». Mention utile à côté du nom : en course « à doubler » / « vous prend un tour » ; en essais et qualification « tour lent », « sortie des stands », « lancé ». Orange quand la voiture compte dans les prochaines secondes (**[choix par défaut]** : moins de 3 s). Sans tracé du circuit, la liste reste affichée sans la carte.

### 4.4 iPad

Seule la zone au-dessus de l'électronique change. La button box et la barre d'onglets ne bougent pas.

- **Zone d'état (300 px) :** 4 pneus (température, gomme restante) + case centrale :
  - essais : consommation par tour, litres et tours à bord, usure par tour ;
  - qualification : tours possibles d'ici la fin, « suffisant » ou non, pneus à température ; températures en vert dans la plage ;
  - course : tours à bord, litres, consommation, tour d'arrêt prévu.
- **Dégâts :** à l'apparition ou à l'aggravation, la zone montre le schéma de la voiture et la liste (carrosserie, suspension, roues, temps de réparation) pendant 10 s, puis les pneus reviennent avec un rappel orange « Dégâts » ; toucher la zone bascule entre les deux. Disparaît après réparation. **[choix par défaut]**.
- **Cadran de réglage** (2 s quand un réglage change) : inchangé.
- **Électronique, style C (choisi) :** trois blocs, « Freinage » (ABS, BB, MIG), « Antipatinage » (TC, Slip, Cut), « Barres » (AV, AR), titre et filet dans la couleur du groupe, valeur centrée, nom court dessous. Les libellés longs du jeu (« Detached ») sont réduits pour tenir. Le style s'applique quelle que soit la session.

## 5. L'ingénieur

### 5.1 Où il vit

**Sur le PC** (nouveau module serveur), qui reçoit déjà chaque trame. **[choix par défaut]** Raisons : les deux tablettes disent la même chose ; la mémoire du relais survit à un rechargement de page ; les règles se testent en rejouant des séances. Il envoie aux tablettes un état calculé (message, valeurs, bilan du relais) ; elles n'affichent que cela.

### 5.2 Ce qu'il retient

Pour chaque tour : temps, secteurs, validité, passage aux stands, consommation de carburant et d'énergie virtuelle, usure de chaque pneu. Un **relais** va d'une sortie des stands à la suivante. Les tours de sortie, de rentrée, invalidés ou sous drapeau jaune sont exclus des moyennes. Tout repart à zéro à chaque nouvelle session ou nouveau circuit.

- Régularité = écart-type des tours propres du relais.
- Évolution = pente des tours propres (s par tour).
- Consommation et usure = moyenne des derniers tours propres (**[choix par défaut]** : 5).
- Tant qu'il n'y a pas 2 tours propres : « -- », et le message dit « Je mesure votre consommation ».

### 5.3 Messages et priorités (un seul affiché)

Couleur : rouge = agir maintenant, orange = changement à anticiper, blanc = plan normal, vert = tout est bon.

1. Rouge : moins d'un tour d'autonomie → « Rentrez maintenant ».
2. Rouge/orange : dégâts nouveaux → réparer à ce tour, au prochain arrêt prévu, ou continuer, avec le temps de réparation.
3. Orange : pénalité à purger.
4. Orange : changement météo prévu (pluie, piste qui sèche) → avancer ou reculer l'arrêt, pneus à monter.
5. Blanc/orange : plan d'arrêt (course) ; carburant et pneus (qualification).
6. Orange : pneus hors plage ou usés.
7. Blanc : trafic proche à gérer.
8. Selon la session : essais « Vous perdez surtout dans le secteur N : + x s » ; qualification écart à la pole ; course « Plan inchangé ».

**Stabilité [choix par défaut] :** un message reste au moins 8 s, sauf si un message plus prioritaire arrive ; les seuils ont une marge pour ne pas osciller.

### 5.4 Calculs de course

- **Tours restants** : d'après le nombre de tours, sinon le temps restant divisé par le rythme moyen, plus le tour du drapeau.
- **Autonomie** : la plus petite des deux entre carburant et énergie virtuelle ; la ressource limitante est nommée.
- **Réserve** : 0,5 tour **[choix par défaut]**.
- **Arrêt :** si l'autonomie couvre l'arrivée plus la réserve : « Vous finissez sans arrêt ». Sinon : dernier tour possible pour rentrer, nombre d'arrêts, quantité à remettre. Pour les voitures à énergie virtuelle, la quantité est donnée en **% d'énergie virtuelle** (et en litres à titre indicatif).
- **Sans tour chronométré** (tous invalidés) : rythme estimé par la durée mesurée de mes tours complets (horloge de la séance), sinon la médiane des meilleurs tours de ma catégorie ; signalé dans le message (2026-12-04).
- **Pneus pluie :** conseillés à partir de 15 % de mouillage ; retour en slicks sous 5 % (2026-12-04).
- **Pneus :** gomme projetée à l'arrivée au rythme d'usure mesuré ; changement conseillé sous un seuil réglable (**[choix par défaut]** : 50 % restants, à ajuster après les premières courses) ou si la météo l'impose.
- **Qualification :** tours possibles = temps restant et carburant, en comptant le tour de sortie.
- L'ingénieur ne conseille jamais sur une donnée manquante : il dit ce qui manque ou se tait.

### 5.5 Météo et dégâts

En course : affichés seulement s'il y a des dégâts ou un changement prévu (**[choix par défaut]** : risque de pluie d'au moins 30 %, piste mouillée qui évolue, ou température de piste qui varie d'au moins 5°). En qualification : la météo est toujours visible (demande de l'utilisateur). En essais : comme en course.

## 6. Données

| Besoin | État |
|---|---|
| Carburant, énergie virtuelle, pneus (température, usure), électronique, secteurs, historique des tours, drapeau, session | transmis |
| Classement (nom, position, meilleur et dernier tour, écarts, stands, classe) | transmis par les règles, **mais ne fonctionne pas en jeu : à diagnostiquer d'abord** |
| Position des voitures sur la piste, tracé | transmis ; à revérifier en jeu avec les règles à jour (plans de circuits à fournir par l'utilisateur) |
| Dégâts (carrosserie, aéro, suspension), météo et prévisions, pénalités, tour invalidé, température idéale des pneus, temps d'arrêt estimé | présents dans le catalogue SimHub, **pas encore transmis** |
| Sens exact de l'usure, unités des dégâts et de la météo | **à vérifier sur un relevé** avant d'écrire les règles |
| Où le temps est perdu, plus fin que les 3 secteurs | non prévu dans cette version (demanderait de comparer les tours point par point) |

L'iPad reçoit aujourd'hui un flux allégé : il faudra y ajouter l'état calculé, le carburant et les dégâts.

## 7. Noms des dashs

« Endurance » devient **« Le Mans Ultimate »**, « Cockpit » devient **« Forza Horizon 5 »** partout où le nom est visible (lanceur Automobile, titres, réglages). Les noms internes des fichiers ne changent pas. Autorisation donnée pour les dashs Cockpit et Endurance ; **[choix par défaut]** elle couvre les deux libellés de la page de lancement Automobile, sans autre changement.

## 8. Ordre de construction

Une phase à la fois, sauvegarde avant, rapport puis accord avant la suivante.

0. Noms des dashs ; électronique de l'iPad en style C (indépendants du reste).
1. **Enregistreur de séance** (dans le diagnostic : démarrer / arrêter un relevé) et **rejoueur**.
2. Classement et carte réparés à partir d'un relevé avec d'autres voitures.
3. Nouvelles données (règles + serveur), vérifiées sur un relevé.
4. Ingénieur côté PC, sans affichage, testé en rejouant des séances.
5. Nouveau dash Samsung.
6. Nouvelle zone d'état de l'iPad.
7. Séances réelles et ajustement des seuils.

**L'utilisateur est nécessaire** pour : des relevés avec d'autres voitures (essais, qualification, course avec pluie et choc), la recopie du fichier de règles, les essais sur les tablettes.

## 9. Vérifications

- Règles de l'ingénieur testées une par une sur des trames fabriquées, puis sur les relevés rejoués.
- Pages : aucun texte coupé ni hors cadre aux tailles des deux tablettes, dans chaque session, avec et sans alerte, avec des données absentes.
- `PYTHONUTF8=1 python tests/run_all.py` sans filtre à chaque phase ; les enregistrements de test vont dans un dossier temporaire.

## 10. Laissé au développement

Découpage des modules, format du message envoyé aux tablettes et des relevés, nom des classes CSS, détails d'animation (discrets).
