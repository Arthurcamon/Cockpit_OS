# Portage de la direction 7 « Onyx » dans Cockpit OS — spécification

Source de référence : `maquettes-3/Cockpit-OS_direction-7_Onyx.html` (+ `AUDIT_tactile_Onyx.md`).
Sauvegarde avant travaux : `archive/web_avant_onyx_2026-11-04/web/` (31 fichiers ; les fichiers Endurance ne sont pas touchés).
Périmètre : nav, Raccourcis, Setup, Deezer, notch, Réglages (nouveau), puis Remote / Fanatec. **Endurance / Dashboard / Automobile inchangés.**

## 1. Stratégie : couche de compatibilité, pas de réécriture
L'app a déjà un système de tokens (`design-tokens.css`, noms `--bg-app`, `--bg-surface`, `--accent`, `--rc-*`, `--rail-*`, `--notch-*`).
Plutôt que réécrire tous les CSS :
1. **`onyx-tokens.css`** (nouveau, chargé juste après `design-tokens.css`) : définit les tokens Onyx **et** remappe les anciens noms dessus (`--bg-app: var(--bg)`, `--accent: var(--accent-onyx)`, etc.). Toute la partie principale prend la palette d'un coup.
2. **`onyx-components.css`** (nouveau, chargé après `shortcuts/setup/deezer`) : surcharge ciblée des composants (relief, verre fumé, anneaux, notch…).
3. Les anciens fichiers restent intacts → retour arrière = retirer 2 `<link>`.
Les feuilles Endurance/Dashboard/Automobile n'utilisent pas ces tokens (« propre système Automotive »), donc pas d'effet de bord attendu — à vérifier au test.

## 2. Variables (tokens)
### Palette utilisateur (4 couleurs, saisies en hexadécimal)
| Variable | Rôle | Valeur par défaut |
|---|---|---|
| `--ah / --as / --al` | Accent (pastille nav, boutons principaux, badge, toggles, anneaux de jauge) | jaune `#FFD21A` |
| `--bh / --bs / --bl` | Lueur 1 (groupe Raccourcis/macros, volumes, boutons du haut, icônes Réglages) | magenta-violet |
| `--ch / --cs / --cl` | Lueur 2 (groupe apps ouvertes, Wi‑Fi/Bluetooth) | indigo |
| `--h / --hs` | Fond (teinte du fond et des cartes) | quasi noir violacé |
Stockage : `{id,n,h,hs,ah,as,al,bh,bs,bl,ch,cs,cl}` ; palettes perso dans `localStorage` clé `cockpitos.pals` (déjà prototypé). Les luminosités des lueurs sont **plafonnées en CSS** pour garder le texte lisible.

### Tokens dérivés (par thème : `#app[data-theme="dark|light"]`)
`--bg, --card, --card2, --solid, --line, --tick, --text, --text-2, --text-3, --ink, --on-ink, --isle (noir de l'île)`, `--accent`, `--acc-ui` (accent assombri en clair), `--accent-text`, `--on-accent` (calculé selon la luminance), `--ok, --danger, --warn`, `--glowA/B/C/Ab`, `--relief`, `--ht` (trame de points), `--gw/--gw2` (voile du fond).
### Groupes de couleur (règle produit : un groupe = une couleur)
`--gh/--gs/--gb` = couleur du groupe ; `--gh2/--gs2/--gb2` = seconde lueur (coin haut‑droit).
Groupe 1 (Lueur 1) : macros, volumes, boutons d'en‑tête, icônes Réglages. Groupe 2 (Lueur 2) : apps ouvertes, Wi‑Fi/Bluetooth.
### Effet « verre fumé » (état activé)
Centre quasi noir `hsl(gh gs·0.45 7%)` + lueur douce intérieure (`inset 0 0 30px 3px`, `inset 0 0 80px`) + éclat radial faible coin haut‑droit. **Pas** de liseré dur ni de halo extérieur. Inactif = carte neutre (aucune teinte).
### Ergonomie (issus de l'audit)
Cibles ≥ 76 px (9 mm) ; écart ≥ 12–24 px ; texte ≥ 20 px (libellés 22–24 px) ; état « enfoncé » `scale(.95)` ; zones tactiles élargies par `::after`.
### Typo
Outfit (UI), Doto (chiffres en points, titres de jeux), Space Mono (petits textes). Les deux premières sont en licence OFL → embarquables ; à placer dans `assets/fonts` + `fonts.css`.
### Rayons / formes
Cartes 40–56 px, pastilles 99 px, **apps carrées arrondies 30 px**, notch 40 px (compacte) → 40 px (déployée).

## 3. Composants à porter et correspondance avec l'app
| Composant Onyx | Existant dans l'app | Travail |
|---|---|---|
| Barre latérale sans libellé, pastille d'accent qui s'étire, pilule adaptée au nombre d'onglets | `.tab-nav`, `.tab-nav__btn`, `app-navigation.js`, `--rail-*` | Restyle + variable `--rail-n` + animation 170 ms |
| Header : titre, notch, horloge, boutons Alimentation/Réglages (80 px) | `.header`, `style.css` | Restyle |
| Notch type Dynamic Island (bulles musique/jeu/sys/alerte, déployée avec pochette) | `#header-notch`, `.notch__*`, `.notch-menu*`, `notch-menu.js`, `app-ui-core.js` (`updateHeaderNotch`, `updateHeaderGame`) | Le plus gros chantier JS : états compact/déployé, multi‑bulles, alerte |
| Tuile jeu + tuile héros « en cours » (durée, Fermer) | `.rc-games-grid`, `.rc-action-tile`, `shortcuts.js` | Restyle + durée de session (donnée à fournir côté serveur) |
| Macros (pilules, actif = verre fumé) | `.rc-macro-grid`, `.rc-action-tile` | Restyle |
| Apps carrées arrondies, icônes monochromes, app ouverte mise en évidence | `.rc-apps-grid`, `services/app_icons.py` | Restyle ; **bibliothèque d'icônes + champ icône par raccourci** (à créer) |
| Jauges système en anneau (états bas/moyen/haut) | `.sys-row`, `.sys-bar*`, `app-ui-system.js` | Remplacer barres par SVG anneau |
| Volume : colonnes pleines jusqu'en haut, glissement relatif, muet 76 px | `.audio-app-*-modern`, `app-ui-audio.js` | Restyle + logique de glisser |
| Apps ouvertes (liste + Fermer 76 px + confirmation) | `.app-card`, `.close-badge` | Restyle |
| Wi‑Fi / Bluetooth (tuiles verre fumé, volets) | `.net-card`, `.net-switch`, `app-ui-network.js` | Restyle |
| Deezer : recherche, **filtres (Tout/Titres/Artistes/Albums/Playlists/Podcasts)**, grille de playlists | `deezer.html`, `deezer.css`, `app-ui-deezer.js` | Restyle + filtres reliés à l'API de recherche |
| **Réglages (nouvel onglet)** : Thème, Palette (+ éditeur hex + clavier hex), Fond d'écran, Disposition (mode édition, onglets actifs, jaquettes), Bandeau, Écran de veille | à créer (`tabs/settings.html`, `settings.css`, `app-settings.js`) | Création complète |
| Écran de veille (horloge à points + lecture en cours), désactivé pendant un jeu | à créer | Création |
| Modales / feuilles (confirmation, alimentation, détails) | `.modal-card*`, `.modal-overlay` | Restyle |
Remote, Fanatec, Automobile : **non dessinés** dans les maquettes → phase finale, d'abord héritage automatique via les tokens.

## 4. Persistance des réglages
Phase 1 : `localStorage` (thème, palette active, palettes perso, fond, onglets actifs, jaquettes, veille).
Phase 2 (si souhaité) : stockage côté PC via `core/config_io.py` pour retrouver les réglages après changement de tablette et les piloter depuis l'app compagnon.

## 5. Plan par phases (chaque phase testable seule)
0. **Tokens + compat** (`onyx-tokens.css`, polices) — l'app change de couleur sans casser.
1. **Coque** : barre latérale, header, boutons, modales.
2. **Raccourcis** (jeux, héros, macros, apps, mode édition).
3. **Setup** (anneaux, volumes, apps ouvertes, Wi‑Fi/Bluetooth).
4. **Notch** (états, pochette, alertes).
5. **Deezer** (+ filtres).
6. **Réglages** (+ palettes, fond, veille).
7. Remote / Fanatec / Automobile, audit final (contraste, tactile, perf tablette).
Avant chaque phase : copie de sauvegarde du dossier concerné.

## 6. Contraintes
Tablette à ressources limitées : pas de `backdrop-filter`, pas d'ombres lourdes, pas de dégradés animés, fonds statiques, animations courtes ; `prefers-reduced-motion` respecté. Contraste ≥ 4,5:1 (3:1 grand texte). Les `inset box-shadow` flous du verre fumé sont les effets les plus coûteux : à mesurer sur la Tab A8 (fallback : dégradé radial seul).

## 7. Questions ouvertes (à trancher avant la phase 2/3)
1. Source de la **durée de session** du jeu en cours (SimHub / suivi du processus ?).
2. **Bibliothèque d'icônes** : Lucide (licence ISC) en sprite SVG local, avec un champ « icône » par raccourci côté app compagnon ?
3. Filtres Deezer : l'API `deezer_api.py` supporte‑t‑elle la recherche par type (track/artist/album/playlist/podcast) ?
4. Réglages : stockage tablette seulement, ou aussi côté PC ?
5. Mode clair : conservé sur toute l'app, y compris Remote/Fanatec ?
