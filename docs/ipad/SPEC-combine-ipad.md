# Combiné iPad (écran esclave vertical) — spécification

> Chantier ouvert le 2026-11-20. Journal : [JOURNAL-combine-ipad.md](JOURNAL-combine-ipad.md).
> Design : « Nothing sombre » (voir `docs/nothing/`), seul design de l'app.

## 1. Idée
Dans le simulateur, deux tablettes en **T** :
- **Samsung Galaxy Tab A8** horizontale, en haut : **maître** (l'app actuelle : Raccourcis, Setup, Deezer, Remote…).
- **iPad Air 2** vertical, en dessous, incliné vers le pilote : **esclave**, un **combiné d'instruments** qui suit le jeu en cours ou ce que fait le maître : informations de course, contrôle média, **button box** en course.

## 2. Décisions de l'utilisateur (2026-11-20)
| # | Décision |
|---|---|
| D1 | Combiné d'instruments qui suit le jeu en cours **ou** ce que fait le maître ; affiche des infos, propose des contrôles (média, button box en course). |
| D2 | Jeu prioritaire : **Le Mans Ultimate**. Le dash associé aujourd'hui est **Endurance** ; une refonte avec les nouvelles possibilités est souhaitée (voir Q1 : règle « ne jamais modifier Endurance »). |
| D3 | iPad **vertical**, sous l'écran maître, **incliné vers le pilote** (à portée de main). |
| D4 | L'iPad **ne fonctionne pas sans le maître** (sans maître connecté : écran d'attente). |
| D6 | **Refondre Endurance** (2026-11-20) : la règle « ne jamais modifier Endurance » est levée pour ce chantier ; le dash LMU est repensé sur les deux écrans (Samsung + iPad). |
| D5 | Navigateur de l'iPad : application **« Kiosk Browser »** (App Store) : plein écran, pas de veille, URL verrouillée. |

## 3. Contraintes de l'iPad Air 2
- Bloqué en **iPadOS 15** (dernière version 15.8) : **WebKit de Safari 15** (Kiosk Browser utilise WKWebView, donc le même moteur).
- Écran 9,7″ 2048×1536, densité 2 : **768×1024 pixels CSS en vertical**. 2 Go de RAM, puce A8X (2014) : interface légère.
- Pas de vibration (`navigator.vibrate` absent), pas d'API de verrouillage d'écran ni de plein écran : le kiosque s'en charge.
- Écran LCD (pas d'OLED) : le noir n'économise pas d'énergie ; luminosité à régler.

## 4. Audit de compatibilité (2026-11-20, analyse du code)
**JavaScript : compatible.** Tout le code de `web/js/` est écrit en ES5 (pas de `=>`, `class` de syntaxe moderne, `async`, `?.`, `??`, ni lookbehind) ; `requestIdleCallback` et `navigator.vibrate` sont déjà testés avant usage.

**CSS (`nothing.css`) :**
| Fonction | Safari 15.4+ | Usage | Effet sur l'iPad |
|---|---|---|---|
| `:has()` (18 règles) | ✅ | Deezer, Réglages, notch… | OK |
| `round()` (2) | ✅ | niveaux en points | OK |
| `aspect-ratio`, `inset`, `gap`, `translate:`/`rotate:` | ✅ | partout | OK |
| `accent-color`, `:focus-visible` | ✅ | | OK |
| **unités de conteneur `cqh`/`cqw`, `container-type`** | ❌ (16.0) | colonnes de volume (Setup) | glissière tournée mal dimensionnée |
| **`color-mix()`** (2) | ❌ (16.2) | fond des jaquettes absentes | déclaration ignorée, fond de repli |
| `backdrop-filter` sans préfixe | ❌ (préfixe `-webkit-` requis) | Endurance (6), désactivé ailleurs | pas de flou (sans gravité) |
| `user-select` sans préfixe (11) | ❌ (préfixe requis) | | sélection de texte / menu au toucher long possibles |
| `-webkit-touch-callout`, `overscroll-behavior` | absents | | menu contextuel iOS, rebond du défilement |

**Conclusion :** l'app actuelle n'est **pas faite** pour 768×1024 (pensée pour 1920×1200 paysage) ; le combiné sera une **page dédiée**, écrite pour WebKit 15 : préfixes `-webkit-user-select` / `-webkit-touch-callout`, pas de requêtes de conteneur ni de `color-mix`, `viewport` sans zoom.

## 5. Données disponibles pour Le Mans Ultimate
Le plugin SimHub (`../DLL_Simhub`, `CockpitOsBridge`) pousse ~12 fois par seconde vers `POST /telemetry/ingest`, rediffusé sur `/ws/telemetry` (`core/telemetry.py`) :
- **Pilotage :** vitesse, rapport, régime, régime max, voyants de passage (2 seuils), accélérateur / frein / embrayage, limiteur de stand, dans les stands, phares, essuie-glaces, moteur, DRS.
- **Électronique :** TC (niveau, actif, slip, cut), ABS (niveau, actif), répartition de freinage, cartographie moteur, barres antiroulis, migration de freinage, régénération, boost électrique, déploiement, batterie hypercar.
- **Carburant :** litres, capacité, %, tours estimés, conso moyenne / dernier tour, ravitaillement prévu, ERS.
- **Pneus (×4) :** température (surface, carcasse, intérieur), pression, usure, gomme. **Freins (×4) :** température.
- **Session :** type, temps restant, tour / total, position / adversaires, delta au meilleur, dernier / meilleur tour, secteurs (courant, temps, meilleurs perso et session), températures air / piste, heure.
- **Course :** classement complet (position, écart, classe, numéro, équipe, gomme, tours, aux stands), adversaire devant / derrière (nom, écart).

## 6. Proposition d'architecture
1. **Rôles d'appareil.** Chaque tablette s'annonce (`device.hello` : `master` ou `slave`). Le serveur tient la présence du maître ; l'esclave sans maître affiche « En attente du maître » (D4). Rôle attribué dans le compagnon, onglet « Appareils connectés » (jeton par appareil : l'esclave n'a pas les actions sensibles, ni alimentation, ni lancement d'apps).
2. **Scènes.** Le combiné change de scène tout seul selon l'état : **Course** (jeu lancé et télémétrie active), **Stand / garage** (dans les stands), **Repos** (pas de jeu : musique, heure, état du PC). Le maître peut imposer une scène (diffusion `scene.state`).
3. **Page dédiée** `web/combine.html` (+ `combine.css`, `combine.js`), indépendante de `index.html` : légère, WebKit 15, 768×1024 vertical, style Nothing (Doto pour les chiffres, Space Mono pour les libellés, Outfit pour l'interactif, un seul accent rouge pour les alertes).
4. **Button box** (envoi par **codes de balayage** SendInput + KEYEVENTF_SCANCODE : seule méthode acceptée par LMU, essai du 2026-11-21). Boutons qui envoient au PC les raccourcis clavier assignés dans LMU (TC ±, ABS ±, répartition ±, carto ±, limiteur, phares, essuie-glaces, menu des stands…), via le canal existant (`services/remote_input.py`, `game.action` avec contrôle « le jeu est au premier plan »). Correspondance touches ↔ boutons réglable (fichier de config, puis écran de réglage sur le maître).
5. **Endurance refondu (D6)** : le dash LMU est réparti sur les deux écrans. **Samsung (en haut, à hauteur des yeux)** : lecture stratégique, peu de touchers (classement, session, stratégie carburant, secteurs, météo). **iPad (en bas, à portée de main)** : combiné (rapport, vitesse, voyants, delta, carburant, pneus) **et** commandes (électronique ±, button box, menu des stands, média). Le design passe au style Nothing.

## 7. Ergonomie (iPad incliné, à portée de main)
- Lecture à ~60–70 cm, en roulant : **gros chiffres** (rapport, vitesse, delta, carburant en tours), alertes par **couleur et position**, jamais par texte seul.
- Cibles tactiles **≥ 88 px CSS** en course (gants, vibrations du volant), zones mortes entre boutons ; confirmation pour les actions irréversibles.
- Pas d'animation lourde ; rafraîchissement limité à ce que l'œil lit (≈ 10 Hz pour les chiffres).

## 8. Phases proposées
| Phase | Contenu |
|---|---|
| 0 | Audit de compatibilité + inventaire des données + cette spec ✅ |
| 1 | **Maquette** du combiné (3 scènes : Course, Stand, Repos ; button box) en style Nothing, 768×1024 — à valider |
| 2 | **Essais techniques** : page de test WebKit 15 ouverte dans Kiosk Browser ; envoi de touches à LMU par `remote_input` (le jeu accepte-t-il les touches simulées ?) |
| 3 | Serveur : rôles, présence du maître, scènes |
| 4 | Page `combine.html` : scène Course puis Repos et Stand |
| 5 | Button box : correspondance des touches, réglage depuis le maître |

## 9. Questions ouvertes
- ~~Q1 — Endurance~~ : **réglée (D6)**, refonte autorisée.
- **Q2 — Contenu de la scène Course :** quels 4–6 éléments en priorité (ex. rapport + vitesse + voyants, delta, carburant en tours, pneus, écarts devant / derrière, électronique TC/ABS/BB) ?
- **Q3 — Boutons de la button box :** liste et assignations de touches dans LMU.
