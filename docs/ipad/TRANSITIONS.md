# Transitions de l'app — combiné iPad + Endurance (Samsung)

> Rédigé le 2026-11-25, **tenu à jour avec vos décisions (dernière mise à jour : corrections C1 à C4, 2026-11-26)** (500 ms à l'entrée comme à la sortie de
> l'attente, file d'attente Deezer sur le serveur, onglets de l'iPad toujours visibles et sans synchronisation,
> Fanatec à deux affichages, bascules automatiques depuis n'importe où). **Tout est codé (S1 à S7, R1 à R3b) ; reste la séance d'essais sur matériel ; T-14 abandonné.**
> La partie « EXISTANT » décrit ce qui tourne aujourd'hui. Journal : [JOURNAL-combine-ipad.md](JOURNAL-combine-ipad.md).
> Chaque transition a un identifiant (T-xx, Q-xx) pour en parler précisément.

## 0. Vocabulaire
- **Maître** = Samsung (app complète). **Esclave** = iPad (`/combine`). **Serveur** = Cockpit OS sur le PC.
- **LIVE** = SimHub envoie des données cohérentes (session de jeu en cours). **ATTENTE** = il n'en envoie pas.
- **Écran de veille** (déjà existant, Réglages) : après 120 s d'inactivité, dans la partie « principale » de l'app
  seulement. **Il ne s'active jamais dans Endurance** (déjà le cas : `RACE_TABS` dans `web/js/settings.js`).
- **Écran d'attente** (nouveau) : écran dédié et animé qui remplace la page Course quand SimHub n'envoie plus de données.
  Dans Endurance, la page Course reste donc affichée en permanence, sauf attente de données.

## 1. CIBLE — carte des écrans

```
 iPad (esclave)                                          Samsung (maître)
 ──────────────                                          ────────────────
 ┌─ MAÎTRE ABSENT ── écran fixe « En attente du maître » App complète (Raccourcis, Setup, Deezer, Remote, Fanatec…)
 │                                                        └─ Automobile › Endurance = PAGE UNIQUE (ex-onglet Course)
 └─ ACTIF ── barre d'onglets EN BAS, toujours visible        ├─ LIVE    : bandeau + classement + colonne droite
        │    (registre extensible : un onglet = une entrée)   └─ ATTENTE : écran d'attente animé
        ├─ [Média]   recherche · lecteur · playlists (+ pistes) · file d'attente · 4 volumes
        ├─ [Course]  LIVE : pneus · électronique · boutons 3×3    « Quitter » → Automobile (toujours possible)
        │            ATTENTE : écran d'attente animé (on peut changer d'onglet)
        ├─ [Fanatec] base connectée : tous les réglages · sinon « base non connectée »
        └─ [ … ]     futurs onglets
```

## 2. CIBLE — les machines d'état

### 2.1 Mode de l'iPad (2 modes)
```
                     un maître se connecte (T-02)
   ┌────────────────┐ ────────────────────────────► ┌─────────────────────────┐
   │ MAÎTRE ABSENT  │                               │ ACTIF                   │
   │ (écran fixe)   │ ◄──────────────────────────── │ onglets Média/Course/…  │
   └────────────────┘  le dernier maître part (T-03)└─────────────────────────┘
           ▲                                                  │
           └────────── connexion au PC perdue (T-04) ─────────┘
```

### 2.2 État « course » (décidé par le SERVEUR, un seul pour les deux tablettes)
```
                  ┌── données cohérentes pendant 500 ms (T-10) ─┐
                  ▼                                             │
          ┌───────────────┐                           ┌─────────┴──────┐
 démarrage│               │  aucune donnée cohérente  │                │
 serveur ►│    ATTENTE    │ ◄──────── 1 s ─────────── │      LIVE      │
 (T-12)   │               │          (T-11)           │                │
          └───────────────┘                           └────────────────┘
          effets de T-10 (front montant)                effets de T-11 : écran d'attente sur
           • iPad (ACTIF) : bascule sur [Course]          [Course] (iPad) et sur Endurance (Samsung) ;
           • Samsung : ouvre Endurance (de partout)       AUCUN changement d'onglet automatique.
```

## 3. CIBLE — tableau des transitions

| ID | Déclencheur | Condition | Effet | Décidé par | Statut |
|---|---|---|---|---|---|
| T-01 | iPad se connecte | WebSocket ouvert + `device.hello slave` | MAÎTRE ABSENT ou ACTIF selon la présence d'un maître | serveur | ✅ S3 |
| T-02 | Un maître arrive | ≥ 1 écran maître annoncé | iPad : MAÎTRE ABSENT → ACTIF, onglet = **Course si LIVE**, sinon le dernier onglet utilisé (défaut Média) | serveur → iPad | ✅ S3 |
| T-03 | Le dernier maître part (fermeture, perte réseau, « Déconnecter ») | plus aucun maître | iPad : ACTIF → MAÎTRE ABSENT, immédiat | serveur | ✅ S3 |
| T-04 | Connexion de l'iPad au PC perdue | WebSocket fermé | même écran que MAÎTRE ABSENT (« Connexion au PC… »), reconnexion avec délai croissant (≤ 8 s) | iPad | ✅ S3 |
| T-10 | ATTENTE → LIVE | **données cohérentes** (§4) sans interruption pendant **500 ms** | `race.state = live` diffusé ; **front montant seulement** : iPad (ACTIF) bascule sur [Course] ; Samsung ouvre Endurance **depuis n'importe où** ; les pages quittent l'attente | serveur | ✅ S1 (serveur) · S2 (Samsung) · S3 (iPad) |
| T-11 | LIVE → ATTENTE | **aucune donnée cohérente pendant 1 s** (absentes ou incohérentes) | `race.state = standby` diffusé ; écran d'attente animé sur [Course] (iPad) et sur Endurance (Samsung) ; **pas de changement d'onglet** ; iPad : on change d'onglet librement ; Samsung : on peut quitter Endurance | serveur | ✅ S1 · S2 · S3 |
| T-12 | Démarrage du serveur | — | état initial ATTENTE (la dernière trame mémorisée est ignorée : elle peut dater de plusieurs heures) | serveur | ✅ S1 |
| T-13 | Jeu fermé / SimHub arrêté | plus aucune trame | = T-11 | serveur | ✅ S1 |
| T-15 | Fanatec : base connectée ↔ non connectée | état de `/ws/fanatec` | onglet Fanatec : réglages complets / message « base non connectée » (iPad et onglet Fanatec de la Samsung) | Fanatec | ✅ S6 (`fanatec-panel.js`, test_combine_fanatec) |
| T-20 | Toucher un onglet de la barre du bas | — | change d'onglet (iPad seulement) ; **barre toujours affichée** ; **aucune synchronisation** avec la Samsung | iPad | ✅ S3 |
| T-21 | Appui long sur [Course] ou bouton « Touches » (Samsung) | — | lettres des touches affichées / masquées sur les boutons | iPad / Samsung | existe (le bouton « Touches » devra trouver sa place dans l'Endurance unique) |
| T-22 | Mode nuit | bouton seulement (C2 ; l'automatique selon l'heure de piste est retiré) | mode nuit de l'iPad, mémorisé | iPad | ✅ C2 |
| T-23 | Un réglage change au volant | valeur reçue ≠ précédente | cadran de réglage 2 s sur [Course] | iPad | existe |
| T-24 | Touche de la button box refusée | jeu pas au premier plan, etc. | bandeau ambre 2,5 s | serveur → iPad | existe |
| T-30 | Ouverture manuelle d'Endurance | Automobile › Endurance | page unique, en LIVE ou en ATTENTE selon l'état du serveur | Samsung | ✅ S2 |
| T-31 | « Quitter » | toujours possible, même en ATTENTE | retour Automobile | Samsung | ✅ S2 |
| T-32 | Ouverture auto d'Endurance (T-10) | **si vous la quittez pendant LIVE, elle ne se rouvre pas** tant qu'on n'est pas repassé par ATTENTE | évite de « tirer » la Samsung en boucle | Samsung | ✅ S2 |
| T-33 | Écran de veille de Réglages | inactivité 120 s, partie principale de l'app | **jamais** dans Endurance | Samsung | existe, inchangé |
| T-34 | Drapeau jaune | `session.flag = Yellow` | bande jaune en haut de la Samsung (existe) ; iPad : à décider | Samsung | existe (Samsung) |
| T-35 | Réglage « bascules automatiques » | case dans Réglages (mémorisée côté serveur) | si désactivé : T-10 ne bascule ni l'iPad ni la Samsung (l'état LIVE / ATTENTE reste calculé et affiché) | serveur | ✅ S1 (serveur, Réglages) · S2 · S3 |
| T-36 | Forçage « actif / attente » (diagnostic) | bouton dans le compagnon | simule T-10 / T-11 sans jeu ; retour à l'automatique d'un clic ; état visible partout | serveur | ✅ API (S1) ; onglet « Diagnostic » du compagnon (S7) : forcer en direct / en attente / automatique, critères ✔/✘, âge des trames |
| T-37 | Pause du jeu (`GamePaused`) / jeu non lancé (`GameRunning`) | champs facultatifs envoyés par le plugin (règles JSON, sans nouvelle DLL) | `gameRunning` faux = trame incohérente (critère « jeu lancé ») ; `gamePaused` vrai = incohérente **seulement si** le réglage « une pause met en attente » est activé (compagnon, désactivé par défaut) ; champs absents = ignorés | serveur | ✅ S7 (à valider avec l'essai § 2 ter) |

### 3 bis. File d'attente musicale — SUR LE SERVEUR (✅ S4, `services/deezer_queue.py`), partagée par les deux tablettes
Comportement repris à l'identique de l'ancienne logique du navigateur (`handleCustomQueueState`), déplacé dans `services/` :

| ID | Déclencheur | Condition | Effet | Statut |
|---|---|---|---|---|
| Q-01 | `queue.play` (n'importe quelle tablette : piste d'une playlist ou d'un album, « tout lire », playlist) | liste de pistes compactes + index | la file est remplacée ; la piste choisie et les 99 suivantes sont confiées à Deezer (« queue_isolated ») ; `queue.state` diffusé à tous | ✅ S4 |
| Q-02 | Fin de piste (suivi toutes les secondes) | statut arrêté / terminé, ou position ≥ durée − 2 s | piste suivante lancée ; un seul enchaînement par piste | ✅ S4 |
| Q-03 | « Suivant » / « Précédent » (`media.command`, de n'importe quel écran : notch, lecteur plein écran, tableau de bord, iPad) | file active | le **serveur** passe par la file : index ± 1 ; garde de 500 ms ; au début, « précédent » relance la première piste. Fichier inactif : la commande va au lecteur Windows comme avant | ✅ S4 |
| Q-04 | Titre inattendu en lecture | 3 s de grâce après un lancement ; l'ancien titre est ignoré jusqu'à 15 s | s'il correspond à la piste suivante : l'index est recalé (+1) ; sinon **une** reprise (piste suivante relancée) ; un second titre inattendu dans les 10 s désactive la file | ✅ S4 |
| Q-05 | Fin de la file | dernière piste terminée | file inactive ; la liste est gardée | ✅ S4 |
| Q-06 | `queue.jump` / `add` (fin ou « juste après ») / `remove` / `move` / `clear` | positions valides | `queue.state` diffusé, liste complète envoyée aux abonnés du sujet « queue » ; retirer la piste en cours lance la suivante ; vider ou déplacer ne coupe pas la musique | ✅ S4 |
| Q-07 | Lecture demandée HORS file (recherche, flow, favoris, playlist directe : `deezer.play`) | — | la file se désactive tout de suite (avant S4 : le suivi « reprenait » la file par erreur) | ✅ S4 (ajout) |

Messages : `queue.state` {active, index, total, current, upcoming[4], version, source} diffusé à tous (et à chaque connexion) ; `queue.tracks` {tracks} aux abonnés « queue » et à la demande ; `queue.state.request` / `queue.tracks.request`.
La file est gardée en mémoire du serveur (perdue au redémarrage). Le suivi continue même si plus aucune tablette n'est connectée.

**Ajouts C1 (2026-11-26)** : **Q-08** Deezer fermé ou muet (plus de titre pendant 10 s, ou `Deezer.exe` absent au moment d'enchaîner) → file arrêtée, liste gardée, **aucun lancement** ; un enchaînement automatique n'ouvre jamais Deezer. **Q-09** bouton aléatoire avec file active → la file mélange les pistes à venir / remet l'ordre d'origine ; sans file → réglage de Deezer.

**Ajouts C2 (2026-11-26)** : les durées d'entrée et de sortie d'attente passent de 250 à **500 ms** ; le mode nuit n'est plus automatique (bouton seul, mémorisé sur l'iPad).

**Ajouts D1 (2026-12-01)** : barre d'onglets en capsule (icône ; nom sur l'onglet actif), en-tête sur Média ; accueil Média : tri des playlists (Récentes comme la Samsung, A-Z, Nb de titres), filtres de recherche visibles dès l'accueil, chevron du mini-lecteur = lecteur plein écran.

**Ajouts D2a (2026-12-01)** : onglet Fanatec de l'iPad en deux vues (Favoris / Tous, dernière vue mémorisée) ; `fanatec.favorites` / `fanatec.favorites.set` sur `/ws/fanatec` (liste unique sur le PC) ; sur les deux écrans, un réglage n'est envoyé qu'au relâchement d'un appui immobile (un défilement n'écrit rien).

**Ajouts D2b (2026-12-01)** : curseur SEN (iPad) : choisir n'écrit rien ; « Appliquer » = `fanatec.ramp` → le PC avance d'un pas de 10° à la fois ; arrêt par « Arrêter » (iPad ou Samsung), en quittant l'onglet Fanatec (donc aussi à la bascule automatique vers Course) ou à la moindre anomalie ; les autres réglages sont bloqués pendant ce temps.

**Ajouts D3 (2026-12-01)** : onglet Course au nouveau style (aucun changement de comportement ; le bouton Limiteur affiche « activé » d'après le jeu).

### 3 ter. Onglet Média de l'iPad — navigation (✅ S5, `web/js/combine-tab-media.js`)
Une pile de vues avec un bouton **Retour** ; le mini-lecteur reste en bas (masqué dans le lecteur plein écran et quand le clavier est ouvert).

| Depuis | Action | Vers / message envoyé |
|---|---|---|
| Accueil / Recherche | carte **Mon Flow** (D1) | `deezer.play` (flow) |
| Accueil | tuile playlist | vue **Pistes** + `deezer.playlist.tracks` (100 pistes tout de suite, la liste complète ensuite) |
| partout | saisie dans la barre (350 ms) ou Entrée | vue **Recherche** + `deezer.search` {query, filter} ; filtres Titres / Artistes / Albums / Playlists ; croix = retour |
| Recherche (Titres) | toucher un titre | `deezer.play` (comme la Samsung : lecture hors file → Q-07) |
| Recherche (Albums / Playlists) | toucher | vue Pistes + `deezer.album.tracks` / `deezer.playlist.tracks` |
| Recherche (Artistes) | toucher | vue **Albums** + `deezer.artist.albums` → un album → vue Pistes |
| vue Pistes | « Tout lire » ou une piste | `queue.play` {pistes compactes, index, source} (Q-01) |
| mini-lecteur | toucher le titre | vue **Lecteur** (grande jaquette, barre de lecture = `media.command seek`, 5 commandes) ; ⏮ ⏯ ⏭ = `media.command` (Q-03) |
| barre du haut | **File** | vue **File** : abonnement « queue », liste du serveur, piste en cours repérée, toucher = `queue.jump`, ✕ = `queue.remove`, « Vider » = `queue.clear` ; en sortant : désabonnement |
| barre du haut | **Volume** | feuille des 4 volumes (Général, Jeu, Musique, Discord) |
Chaque vue Pistes / Albums garde ses propres données dans la pile : revenir en arrière ne mélange pas deux playlists. Les lignes des longues listes sont créées par paquets de 50 pendant le défilement.

### 3 quater. Dash simplifié (2026-12-11) — page de séance, siège, Repère
| Depuis | Action | Message / effet |
|---|---|---|
| iPad ou Samsung | bouton **Séance** | `dash.page.next` → le serveur diffuse `dash.page {page: practice / qualifying / race, manual: true}` aux deux tablettes |
| serveur | nouveau type de séance du jeu (ingénieur) | `dash.page {page, manual: false}` : le choix manuel est oublié |
| serveur | annonce d'une tablette (`device.hello`) | `dash.page` (état en cours) |
| iPad | **Siège** / **Retour** | local : la button box passe en mode siège et revient ; les six réglages envoient `buttonbox.press` (touche vide = refus « Aucune touche choisie ») |
| iPad | **Repère** | `diag.marker` → événement `repere` dans la boîte noire si un relevé est en cours ; réponse `diag.marker.ack {recording}` |
| iPad | onglet, **Nuit**, Séance, Siège, Repère | au premier contact du doigt (`pointerdown`) |
| Samsung | toucher le **nom de la page** (en-tête du dash) | `dash.page.next` (même effet que le bouton Séance de l'iPad) ; la page affichée suit `dash.page` (phase 2) |
| serveur | situation de l'ingénieur (`engineer.situation`) : Rentrez > Dégâts > Pluie | le bloc gauche de la Samsung est remplacé tant qu'elle dure (au moins 3 s, sauf plus urgente) |
| serveur | bandeau de l'ingénieur (`engineer.banner`) : limiteur > pénalité > jaune > bleu | le bandeau prend la place du message de l'ingénieur, cadre de couleur autour de l'écran |

## 4. CIBLE — « données cohérentes » (**validé le 2026-11-25**)
1. **Les 4 pneus** : température de carcasse **> 0 °C** (le plugin convertit les kelvins ; à 0 K il renvoie « absent »).
2. `session.trackName` non vide.
3. `session.timeOfDay` non vide.
4. `fuel.maxCapacity` > 0.
5. `session.timeLeftSeconds` est un nombre ≥ −900 (**2026-12-04** : en course au temps il passe sous zéro au dernier tour ; l'ancienne règle « ≥ 0 » mettait les tablettes en attente en pleine course).

À **éviter** : régime, vitesse, pédales (nuls au garage moteur coupé ou à l'arrêt alors que la session tourne).
Le jeu **en pause** n'est pas détecté par la cohérence ; SimHub a `DataCorePlugin.GamePaused` / `GameRunning` (catalogue) :
le plugin les envoie depuis S7 (règles JSON, sans nouvelle DLL, T-37), la pause n'agit que si le réglage du compagnon est activé.
**Aucun relevé du menu principal ni du garage pour l'instant** : voir ESSAIS-A-FAIRE.md § 6 (3 relevés) ; les critères seront
ajustés si un relevé montre qu'ils sont présents hors session.

## 5. CIBLE — paramètres (réglables, une constante chacun)
| Paramètre | Valeur | Remarque |
|---|---|---|
| Entrée en ATTENTE | **1 s** sans donnée cohérente (2026-12-04, jeu en pause : une trame toutes les 0,52 s) | ≈ 6 trames manquées à 12 Hz : 250 ms clignotait en essai réel (C2) ; un à-coup plus long peut encore faire clignoter l'écran d'attente ; le diagnostic (T-36 / panneau du compagnon) servira à ajuster |
| Sortie de l'ATTENTE | **500 ms** de données cohérentes continues | entrée en direct inchangée |
| Qui décide | le **serveur**, une seule fois | les deux tablettes restent d'accord |
| Bascule automatique | front montant seulement ; désactivable (T-35) | ne pas arracher l'utilisateur à ce qu'il fait |

## 6. EXISTANT (état au 2026-11-25) — pour mémoire

### iPad (`/combine`)
| Transition | Déclencheur | Effet |
|---|---|---|
| Sans maître → autre scène | maître présent (`devices.presence`) | scène choisie par la télémétrie et le jeu |
| 4 scènes automatiques | maître absent / pas de jeu / jeu sans télémétrie / télémétrie < 3 s | « En attente du maître » · Repos · « En attente du jeu » · Course |
| Course ↔ Média (onglets du bas) | toucher | `scene.request` → la Samsung change aussi d'onglet ; Fanatec garde la vue Course |
| Mode nuit | bouton | manuel, mémorisé sur l'iPad (C2) |
| Cadran de réglage | valeur d'électronique différente | 2 s |
| Button box | doigt posé / levé | `buttonbox.press` ; démarreur maintenu (≤ 5 s) ; refus → bandeau 2,5 s |
| Reconnexion | WebSocket fermé | délai ×1,5 jusqu'à 8 s |

### Samsung (Endurance)
| Transition | Déclencheur | Effet |
|---|---|---|
| Hors ligne / en direct | aucune trame depuis 3 s ; 2 trames reçues pour passer en direct | écran « En attente du jeu » sur Course ; Média et Fanatec restent utilisables |
| Pages Course · Média · Fanatec | onglets, glissement, demande de l'iPad (`scene.goto`) | fondu 150 ms, scène renvoyée au serveur |
| Drapeau | `session.flag` | pastille, bande jaune en haut |
| Stand imposé ce tour | carburant < 1 tour | bandeau orange sur les pages secondaires |
| Écran de veille Réglages | inactivité 120 s | jamais sur Endurance |

### Serveur
| Transition | Déclencheur | Effet |
|---|---|---|
| Rôles | `device.hello` | maître par défaut, esclave sur annonce ; commandes sensibles refusées à l'esclave |
| Présence | un maître arrive / part | `devices.presence` aux esclaves |
| Scène | `scene.set` (maître) / `scene.request` (iPad) | relayée à l'autre écran (`scene.state` / `scene.goto`) |
| Touches | `buttonbox.keys` (maître) | lettres affichées sur l'iPad |
| Button box | `buttonbox.press` | touche en code de balayage si le jeu est au premier plan ; relâchement de sécurité 5 s |
| File d'attente musicale | — | **dans le navigateur de la Samsung** (`State.customQueue`) : l'iPad ne la voit pas |
| Aucune décision « course » | — | chaque tablette décide seule (d'où des écarts possibles entre les deux) |

## 7. Conséquences (décidées)
- **Retirer** : scène Repos de l'iPad ; pages Média et Fanatec d'Endurance ; synchronisation d'onglets
  `scene.set` / `scene.goto` / `scene.request` ; file d'attente dans le navigateur (`customQueue`).
- **Ajouter** (S1 à S4 faits : état « course » serveur, registre d'onglets, file d'attente serveur) : état « course » serveur + `race.state` ; registre d'onglets de l'iPad ; écran d'attente animé (iPad et Samsung) ;
  file d'attente serveur (`queue.*`) ; onglet Média de l'iPad (recherche pistes / artistes / albums / playlists, lecteur,
  playlists + pistes, file, 4 volumes) ; panneau Fanatec **complet** (tous les réglages + enregistrement dans le profil)
  partagé par l'iPad et l'onglet Fanatec de l'app maître ; réglage « bascules automatiques » ; diagnostic.
- **Garder** : button box, cadran, mode nuit, rôles / présence, écran de veille de Réglages (hors Endurance).
