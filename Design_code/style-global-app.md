# Cockpit OS — Style global de l'app (état actuel)

*Mis à jour le 2026-10-01.*

Ce document décrit le langage visuel **réellement implémenté aujourd'hui** dans
`web/css/*.css`, à partir de `design-tokens.css` (source unique des tokens) et
des feuilles de style de chaque onglet. Il remplace dans les faits
`cockpit-os-design-system.md` (style « Soft Glass » — verre flouté, halos,
accents pastel par élément) : cette direction a été **abandonnée** au profit
d'un style plus plat, documenté dans le journal `refonte-ui-2026.md` et dans
les commentaires de `design-tokens.css` (« Palette bleu-nuit calme, un seul
accent bleu, cartes plates — pas de blur/glow systématique »), notamment pour
raisons de performance GPU sur la tablette cible (Mali-G52, Tab A8). Considère
`cockpit-os-design-system.md` comme obsolète pour tout ce qui est carte/verre/
halo ; ce fichier-ci est la référence à jour.

## 1. Portée

L'app a **deux systèmes visuels distincts et volontairement séparés** :

- **Style principal** (ce document) — onglets Raccourcis, Setup, Deezer,
  Remote, Fanatec, ainsi que le chrome commun (rail, header, notch, bandeau
  hors ligne, toasts, modales). Fond bleu-nuit uniforme, cartes plates, un
  seul accent.
- **Automobile** — onglet « Automobile » (lanceur) + Cockpit (Dashboard) +
  Endurance, qui s'ouvrent en plein écran (header et rail masqués). Charte
  propre (`automobile.css`, `dashboard.css`, `endurance.css`), pensée comme un
  habitacle plutôt qu'un OS tactile. N'hérite d'aucun token du style principal
  — un composant qui doit exister dans les deux univers est stylé deux fois,
  jamais partagé tel quel. Les couleurs codées en dur de ces fichiers (et de
  la section Endurance de `style.css`) relèvent de cette charte et ne sont pas
  des écarts.

L'ancien onglet Médias a été **supprimé** (remplacé par Setup) : `media.css` et
`media.html` n'existent plus.

## 2. Direction artistique en une phrase

> Tableau de bord tactile sombre, calme et lisible, inspiré Android
> Auto/Tesla : cartes plates sur fond bleu-nuit uniforme, un seul accent bleu
> réservé aux états actifs/sélectionnés, coins arrondis modérés (12–22px, pas
> systématiquement en capsule), une seule ombre douce par élément, jamais de
> flou (`backdrop-filter`) ni de halo décoratif.

La couleur est **réservée au sens** (état actif, gravité d'une action,
identité d'une app/tuile) et n'est jamais purement décorative.

## 3. Tokens (`web/css/design-tokens.css`)

C'est le **seul point de définition** des tokens partagés — `style.css` ne
déclare plus son propre `:root`. Toute nouvelle couleur/rayon/ombre doit être
ajoutée ici, jamais dupliquée en dur dans un fichier d'onglet. Un token
inexistant (ex. `--error`, utilisé par erreur jusqu'au 2026-10-01) donne une
valeur invalide silencieuse : toujours vérifier qu'il est bien déclaré.

### Couleurs de base
| Token | Valeur | Usage |
|---|---|---|
| `--bg-app` | `#04050a` | fond de toute l'app (canevas + onglets du style principal) |
| `--rc-surface-1` / `--bg-surface` | `#12172a` | panneaux de niveau 1 (zones Raccourcis, panneaux Setup, bandeau hors ligne) |
| `--rc-surface-2` / `--bg-surface-2` | `#232a44` | cartes/tuiles à l'intérieur d'un panneau |
| `--bg-surface-3` | `#232a45` | état pressé/actif, fond des toasts |
| `--bg-elevated` | `rgba(255,255,255,0.06)` | surface translucide légère (boutons secondaires, placeholders) |
| `--border` / `--border-strong` | `rgba(255,255,255,0.08 / 0.16)` | séparations discrètes (à n'utiliser que là où une bordure est justifiée) |
| `--rc-text-primary` / `--text-primary` | `#ffffff` / `#f4f6fb` | texte principal |
| `--rc-text-secondary` / `--text-secondary` | `#a7b3cc` / `#a3acc2` | texte secondaire, labels |
| `--rc-text-tertiary` / `--text-muted` | `#626c85` / `#6d7690` | légendes, métadonnées (réservé au texte ≥18px) |
| `--notch-blue` / `--accent` | `#6f97ff` / `#3b82f6` | **le** seul accent, états actifs/sélectionnés |
| `--rc-accent-soft` / `--rc-accent-border` | bleu à 16 % / 30 % | fond et bordure d'un élément actif (onglet du rail, macro active, carte réseau allumée) |
| `--accent-2` | `#a66fff` | violet, réservé au dégradé du notch et à ses dérivés (voir §5) |
| `--success` / `--rc-connected-dot` | `#34d399` / `#4ade95` | « en direct », « connecté », « app lancée » |
| `--rc-warn` / `--rc-warn-soft` | `#ffab5c` / orange à 15 % | action sensible réversible |
| `--rc-danger` / `--rc-danger-soft` | `#ff7a6b` / rouge à 18 % | action destructrice, état muet, erreur, PC injoignable |

### Palette d'identité (tuiles/apps)
`--tile-blue/-violet/-amber/-green/-red/-cyan/-pink/-indigo` : une couleur
pleine par élément d'un **dock/liste d'apps**, jamais pour signaler un état.
Inutilisée en pratique aujourd'hui (les apps affichent leur vraie icône), mais
disponible pour d'autres listes.

### Rayons
- `--radius-lg: 20px` — grands panneaux (souvent `16px` littéral dans
  Raccourcis/Setup pour matcher la maquette exacte)
- `--radius-md: 14px` — cartes/tuiles moyennes (`12px` littéral fréquent)
- `--radius-sm: 10px` — icônes, petits badges
- `--radius-pill: 999px` — boutons capsule, tabs internes, sliders, badges,
  toasts, bandeau hors ligne — **pas** un défaut universel : beaucoup de
  tuiles restent en 12–22px.

### Ombres
Une seule ombre douce par élément, jamais empilée (contrainte de perf sur
tablette) :
- `--shadow-card: 0 10px 24px -12px rgba(0,0,0,0.5)` — carte générique
- `--rc-shadow-panel: 0 8px 26px rgba(0,0,0,0.45)` — panneaux, bandeau hors ligne
- `--rc-shadow-tile: 0 4px 14px rgba(0,0,0,0.4)` — tuiles
- `--rc-shadow-game-card: 0 3px 10px rgba(0,0,0,0.28)` — jaquettes de jeu

### Typographie
Police système (`-apple-system, 'Segoe UI', system-ui, sans-serif`), pas de
police custom chargée. Base `19px` sur `html/body`, puis par composant :
- Titre d'onglet (ex. `.setup-title`) : 28px, weight 700
- Titre de panneau : 18–21px, weight 600
- Corps/labels de tuile : 16–20px, weight 400–600
- Légendes/métadonnées : 12.5–16px, souvent en `--rc-text-tertiary`

### Transitions
`--transition: 160ms cubic-bezier(0.4,0,0.2,1)` par défaut ; feedback tactile
systématique sur les éléments cliquables : `scale(0.92–0.98)` au `:active`,
jamais de `translateY` au survol (pas de souris sur la cible = tablette
tactile).

## 4. Composants partagés

### Dans `design-tokens.css`
Consommés par `shortcuts.css`, `setup.css`, `deezer.css`, `remote.css`,
`fanatec.css` et le JS — ne pas en recréer une variante locale sans besoin réel.

| Composant | Classe | Description |
|---|---|---|
| Carte plate | `.glass` | conteneur de base : fond uni `--bg-surface`, 1px de bordure discrète (`--border`), une ombre. **Pas** de blur/dégradé malgré le nom (hérité de l'ancien style, jamais renommé). |
| Carte avec transition | `.glow-card` | comme `.glass`, avec `scale(.98)` au clic |
| Bouton capsule | `.capsule-btn` | pilule, icône + label, action secondaire |
| Bouton pilule simple | `.pill-btn` | texte seul en pilule — utilisé pour « Réessayer » (bandeau hors ligne, erreur de chargement des jeux) |
| Bouton générique | `.btn` / `.btn--primary` / `.btn--danger` / `.btn--ghost` / `.btn--block` | boutons pleine hauteur (48px), variante pleine couleur pour primaire/danger |
| Onglets internes | `.segmented` + `.seg-indicator` + `.seg-btn` | tabs avec fond qui glisse (`transform`) vers l'onglet actif |
| Toast | `.toast` (+ `.is-visible`) | notification pilule discrète, `--bg-surface-3` + `--border-strong` |
| Modale générique | `.modal-overlay` / `.modal-card` (+ `__header/__body/__footer`) | **un seul composant pour toute l'app** : confirmation d'action, vue détail. Scrim flouté (`blur(6px)`, seul flou toléré dans toute l'app, appliqué au fond derrière la modale, jamais à la carte elle-même) |
| Spinner | `.loading-ring` | anneau qui tourne, couleur accent |
| Scrollbars | règles `::-webkit-scrollbar*` | fines (4–6px), quasi invisibles |

### Ajoutés au chrome (`style.css`, `app-core.js`, `deezer.css`)
| Composant | Où | Description |
|---|---|---|
| Toast global | `UI.showToast(msg, type)` → `.toast.app-toast` (+ `.toast--error`) | réutilise `.toast` ; `.app-toast` le fixe au-dessus de tout (z-index 9999, y compris le sur-menu de la notch) ; erreur = texte `--rc-danger`. Aucun style inline. |
| Bandeau hors ligne | `.offline-banner`, piloté par `body.is-offline` (`UI.setOffline`) | pilule `--rc-surface-1` + `--rc-shadow-panel`, point `--rc-danger` pulsant, titre « PC injoignable », sous-titre, bouton `.pill-btn` « Réessayer ». Apparaît après 2,5 s de coupure (pas de clignotement sur micro-coupure). Le contenu des onglets passe à `opacity: 0.35` + `pointer-events: none` (opacité seule, aucun filtre GPU) ; le rail reste actif. |
| Icône d'application | `renderAppIcon(container, iconUrl, emoji)` → `img.app-icon-img` | vraie icône extraite de l'exécutable par le serveur (`/assets/app_icons/`, `services/app_icons.py`) ; emoji uniquement en repli (applis UWP, extraction impossible). Taille fixée par le contexte (36px dans une carte d'app, 20px dans le mixeur). |
| Squelettes de liste | `.skeleton-row`, `.skeleton-row__body`, `.skeleton-bar` (+ `--faint`, `--sub`, `--num`, `--dur`, `--cover`, `--w25/30/40/50`) dans `deezer.css` | lignes de chargement (morceaux, résultats de recherche), animation `shimmer`. Complètent `.skeleton-grid` / `.skeleton-card`. |

## 5. Chrome applicatif (`style.css`)

- **Canevas figé 1920×1200** (`.app-shell`), mis à l'échelle globalement par
  un `transform: scale()` calculé en JS pour tenir dans n'importe quelle
  fenêtre en préservant les proportions (letterboxing sinon) — jamais de vrai
  reflow responsive du chrome.
- **Bandeau d'onglets** (`.tab-nav`) : référence
  `docs/design/bandeau-onglets-reference.html`, dimensions × `--rail-scale`
  (1,5). Colonne `--nav-w` (156px) avec le logo seul en haut et une pilule
  centrée verticalement (`.tab-nav__rail`, `--rail-bg`). Onglet actif
  (`aria-current="page"`) : pastille `.tab-nav__indicator` (`#1A2644`,
  contour et halo bleus, anneau `--bg-app` qui creuse l'encoche) qui glisse
  avec un léger rebond (`--rail-ease-spring`, `--rail-dur`) et dépasse de
  `--rail-pop-out` à droite, barre `--rail-accent` sur le bord gauche qui la
  suit ; icône + libellé `--rail-tab-fg-active` gras, inactifs
  `--rail-tab-fg`. Position mesurée par `moveRailIndicator()` (app.js).
  Respecte `prefers-reduced-motion`. Reste utilisable hors ligne.
- **Header** (`.header`) : 3 zones en grid (fil d'Ariane / notch média-jeu
  centrée / statut+horloge), pas de fond ni bordure propre — une seule ligne
  de séparation fine (`--rc-hairline`) en bas. Statut de connexion = point +
  texte (`--rc-connected-dot` connecté, `--accent-strong` reconnexion avec
  compte à rebours, `--danger` déconnecté).
- **Notch** (`.notch`) : bouton composite musique/jeu au centre du header,
  seul élément du chrome à porter une bordure en dégradé (`--notch-border`,
  bleu→violet) et un glow (`--notch-glow`) — traitement volontairement unique
  pour signaler la lecture en cours. Moitié jeu à 3 états (`idle` /
  `launching` avec anneau / `running` avec point violet pulsant), désormais
  alimentés par la **détection réelle** du jeu sur le PC (message
  `game.state`). Atténuée et inactive en mode hors ligne.
  Dérivés autorisés du dégradé bleu→violet : sur-menu de la notch (bouton
  lecture, barre de progression), interrupteur `.net-switch` actif (Setup),
  pavé tactile actif (Remote). Nulle part ailleurs.
- **Fond d'onglet uniforme** : `--bg-app` sur tous les onglets du style
  principal, pas de dégradé de fond par onglet.

## 6. Onglet Raccourcis (`shortcuts.css`)

Grille fixe en 4 zones (`.rc-grid`, 2×2), **sans scroll** : Apps rapides,
Macros, Jeux, Système.

- `.rc-panel` : conteneur de zone — `--rc-surface-1`, `border-radius: 16px`,
  `--rc-shadow-panel`.
- **Apps rapides** (`.rc-apps-grid`, 4×2, emplacements fixes) : `.rc-app-tile`
  sur `--rc-surface-2`, icône réelle de l'app dominante (pas de couleur
  d'identité), nom en `--rc-text-secondary`, point vert
  `.rc-app-tile__running-dot` si l'app tourne côté PC (calculé depuis le flux
  `apps.state`).
- **Macros** (`.rc-macro-grid`, 2×2) : grandes tuiles `.rc-macro-tile`, fond
  neutre au repos, passe en `--rc-accent-soft` + bordure `--notch-blue` quand
  `.is-active`. Icône dans un badge accent permanent.
- **Jeux** (`.rc-games-grid`, 3 par page + pagination par points `.rc-pager`,
  swipe) : `.rc-game-card` = jaquette en fond (seul style inline toléré de
  l'onglet : l'image ou le dégradé de substitution est une donnée),
  `filter: saturate(0.55) brightness(0.85)` pour un rendu sourd, voile sombre
  en pied de carte. Spinner au lancement, point vert pulsant si le jeu tourne
  réellement.
- **Système** (`.rc-actions-grid`) : tuiles carrées + une tuile pleine largeur
  (Éteindre). Hiérarchie de gravité à 2 paliers : neutre (Verrouiller/Veille),
  `--rc-warn-soft` (Fermer session/Redémarrer), `--rc-danger-soft` (Éteindre)
  — actions sensibles → modale de confirmation, animée en scale-up depuis le
  bouton pressé (`.modal-card--from-origin`).

## 7. Onglet Setup (`setup.css`)

Même vocabulaire visuel que Raccourcis (`.setup-panel` ≈ `.rc-panel`), mise en
page en colonnes : Système (30%, `.sys-row` avec mini-graphe + barre) à
gauche, colonne principale (70%) à droite = Applications ouvertes
(`.app-grid`, 3×2 avec swipe horizontal) au-dessus de Mixeur de volume et
Réseau.

Éléments propres à cet onglet :
- **Cartes d'application** (`.app-card`) : vraie icône 36px (`.app-icon-img`),
  stats CPU/RAM/Disque/Réseau, badge `--rc-danger-soft` « Fermer l'app ».
  Mises à jour en place à chaque tick (jamais reconstruites).
- **Vue détaillée d'un composant** (`.setup-detail`) : sur-menu qui ne
  recouvre que la colonne principale, un seul graphique agrégé par composant
  (pas de grille par cœur — essayé puis abandonné, illisible).
- **Mixeur** : icône réelle 20px dans une pastille `--rc-surface-2`, slider
  `.audio-app-slider-modern` (poignée native via `accent-color`), bouton muet
  `.audio-app-mute-btn` (cercle 36px, `--rc-text-secondary` au repos,
  `--rc-danger` sur fond `--rc-danger-soft` quand `.muted` — l'état muet est
  enfin visible depuis le 2026-10-01).
- **Réseau** : `.net-card` pleine carte cliquable (appui court = bascule,
  appui long = sur-menu `.net-overlay`) ; pictogrammes Wi-Fi / Bluetooth /
  localisation en **SVG au trait** (voir règle 8), dimensionnés en `1em` sur
  la taille de police de leur conteneur `.ic` ; barres de signal à hauteurs
  fixes en CSS (`.signal-bars span:nth-child(n)`).
- **Interrupteur réseau** (`.net-switch`) : piste `--rc-surface-2` → dégradé
  bleu/violet quand actif.

## 8. Onglets Remote (`remote.css`) et Fanatec (`fanatec.css`)

- **Remote** : classes préfixées `rt-`, tokens du style principal uniquement.
  Écran plein cadre sans défilement (le clavier doit rester entièrement
  visible). Pavé tactile neutre au repos, bordure en dégradé + glow de la
  notch tant qu'un doigt est posé (`.is-active`). Rangée de raccourcis
  (Échap en variante danger), clavier AZERTY complet avec modificateurs
  maintenus (`.rt-key--mod`) et Verr. Maj persistant.
- **Fanatec** : classes préfixées `fz-`, cartes simples sur
  `--rc-surface-1/2`, statut de connexion en miroir du header
  (`[data-ws-status-mirror]`), un lien principal vers l'app officielle.

## 9. Onglet Deezer (`deezer.css`)

Suffixe `-modern` sur ses classes (`.card`, `.grid-playlists-modern`,
`.playlist-hero-modern`, `.flow-btn-modern`…) — historique, pas une
convention à reprendre pour de nouveaux onglets. S'appuie sur les mêmes
tokens que le reste mais avec ses propres grilles de cartes (playlists /
albums / résultats de recherche) et ses panneaux coulissants (détail de
playlist/album, albums d'un artiste).

- **Liste de playlists dépliée** (`.playlist-row-*`) : stylée entièrement en
  CSS (plus aucun style inline dans le JS) — bouton lecture rond `--accent` +
  ombre `--accent-glow`, bouton « Ouvrir » `--bg-elevated` + `--border`, titre
  `--rc-text-primary`, méta `--rc-text-secondary`.
- **Vignette sans pochette** : `.result-item__img--placeholder`.
- **En-tête « Mes Playlists »** : `.section-header-modern--playlists` +
  `.playlists-controls` ; le tri des playlists réutilise `.sort-label` /
  `.sort-select`, comme le tri des pistes. Seuls styles inline restants dans
  `deezer.html` : les `display: none` initiaux que le JS bascule.
- **Reste à nettoyer** : les dégradés pastel de `.result-item__img` / `.card`
  sont des vestiges de l'ancien style.

## 10. Onglet Automobile (`automobile.css`) — hors périmètre du style principal

Écran de lancement uniquement : fond `#050508`, police `Inter`, cartes
`.automobile-launch-card` avec **bordure visible** et fond translucide léger
(`rgba(255,255,255,0.04)`) — pattern normalement proscrit ailleurs, toléré ici
car ce groupe a sa propre charte. Cockpit et Endurance (lancés depuis cet
écran) s'ouvrent en plein écran (header + rail masqués) avec leur propre
feuille de style, non couverte par ce document. Ils restent concernés par le
mode hors ligne (contenu atténué, bandeau affiché).

## 11. Règles à toujours respecter (style principal)

1. Jamais de flou (`backdrop-filter`) ni de `filter` animé sur une carte —
   coût GPU trop élevé sur la tablette cible. Le seul flou toléré est le scrim
   derrière une modale.
2. Une seule ombre par élément, jamais empilée.
3. `--notch-blue`/`--accent` est **le** seul accent d'état actif/sélectionné
   — ne pas introduire un deuxième bleu ou une autre teinte pour le même rôle.
   Le dégradé bleu→violet est réservé à la notch et à ses dérivés listés §5.
4. La couleur porte toujours un sens (état, gravité, identité) — jamais
   ajoutée pour « faire joli ».
5. Feedback tactile systématique sur tout élément cliquable : `scale()` au
   `:active`, transition 150–260ms, jamais de `:hover` seul comme unique
   retour (public tactile, pas de souris).
6. Gravité des actions sensibles à 2 paliers maximum (avertissement →
   destructeur), toujours confirmées par la modale générique
   (`.modal-overlay`/`.modal-card`), jamais d'exécution directe.
7. Un nouveau composant réutilise en priorité les tokens/classes de
   `design-tokens.css` avant d'en inventer un nouveau ; un nom de composant
   local reste scopé à son onglet (préfixe `.rc-*`, `.setup-*`, `.net-*`,
   `.rt-*`, `.fz-*`…), jamais générique et potentiellement collisionnant —
   et jamais emprunté à la charte Automobile (ex. l'ancienne classe
   `sim-mixer-icon-btn` utilisée à tort dans le mixeur de Setup).
8. **Icônes** : pictogrammes SVG au trait (`stroke-width` 1.7, `stroke-linecap`
   / `linejoin` arrondis, `fill="none"`, couleur `currentColor`), ou vraie
   icône d'application via `renderAppIcon`. Les emojis ne servent que de
   repli quand aucune icône réelle n'est disponible.
9. **Pas de style inline dans le JS** sauf pour une valeur réellement
   dynamique (largeur d'une barre de progression, remplissage d'un slider,
   jaquette d'un jeu, affichage/masquage). Tout le reste passe par une classe
   CSS.
10. **Pas de couleur codée en dur** dans le style principal : toujours un
    token. Seule exception tolérée : le blanc pur (`#fff`) pour un texte ou
    une icône posé sur un fond accent ou une image.
11. **Tout contrôle doit avoir un état visible** pour chacun de ses états
    fonctionnels (actif, muet, en cours, désactivé, hors ligne) : une classe
    d'état posée par le JS sans règle CSS correspondante est un bug.
