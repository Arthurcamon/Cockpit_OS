# Cockpit OS — Style global de l'app (état actuel)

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

- **Style principal** (ce document) — onglets Raccourcis, Setup, Médias,
  Deezer. Fond bleu-nuit uniforme, cartes plates, un seul accent.
- **Automobile** — onglet « Automobile » (lanceur) + Cockpit (Dashboard) +
  Endurance, qui s'ouvrent en plein écran (header et rail masqués). Charte
  propre (`automobile.css`, + styles embarqués de Cockpit/Endurance), pensée
  comme un habitacle plutôt qu'un OS tactile. N'hérite d'aucun token du style
  principal — un composant qui doit exister dans les deux univers est stylé
  deux fois, jamais partagé tel quel.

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
ajoutée ici, jamais dupliquée en dur dans un fichier d'onglet.

### Couleurs de base
| Token | Valeur | Usage |
|---|---|---|
| `--bg-app` | `#04050a` | fond de toute l'app (canevas + onglets du style principal) |
| `--rc-surface-1` / `--bg-surface` | `#12172a` | panneaux de niveau 1 (4 zones Raccourcis, panneaux Setup) |
| `--rc-surface-2` / `--bg-surface-2` | `#232a44` | cartes/tuiles à l'intérieur d'un panneau |
| `--bg-surface-3` | `#232a45` | état pressé/actif sur fond non translucide |
| `--rc-text-primary` / `--text-primary` | `#ffffff` / `#f4f6fb` | texte principal |
| `--rc-text-secondary` / `--text-secondary` | `#a7b3cc` / `#a3acc2` | texte secondaire, labels |
| `--rc-text-tertiary` / `--text-muted` | `#626c85` / `#6d7690` | légendes, métadonnées (réservé au texte ≥18px) |
| `--notch-blue` / `--accent` | `#6f97ff` / `#3b82f6` | **le** seul accent, états actifs/sélectionnés |
| `--accent-2` | `#a66fff` | violet, réservé au notch média/jeu du header (jamais ailleurs) |
| `--success` | `#34d399` | points « en direct »/« connecté » |
| `--rc-warn` / `--rc-danger` | `#ffab5c` / `#ff7a6b` | gravité croissante d'une action système |

### Palette d'identité (tuiles/apps)
`--tile-blue/-violet/-amber/-green/-red/-cyan/-pink/-indigo` : une couleur
pleine par élément d'un **dock/liste d'apps**, jamais pour signaler un état.
Dans l'onglet Raccourcis actuel, les tuiles d'apps utilisent en pratique une
icône neutre plutôt que ces couleurs (dérogation actée, voir commentaire dans
`shortcuts.css`) — le token reste disponible pour d'autres listes.

### Rayons
- `--radius-lg: 20px` — grands panneaux (souvent utilisé en `16px` littéral
  dans Raccourcis/Setup pour matcher la maquette exacte)
- `--radius-md: 14px` — cartes/tuiles moyennes (`12px` littéral fréquent)
- `--radius-sm: 10px` — icônes, petits badges
- `--radius-pill: 999px` — boutons capsule, tabs internes, sliders, badges —
  **pas** un défaut universel : beaucoup de tuiles restent en 12–22px.

### Ombres
Une seule ombre douce par élément, jamais empilée (contrainte de perf sur
tablette) :
- `--shadow-card: 0 10px 24px -12px rgba(0,0,0,0.5)` — carte générique
- `--rc-shadow-panel: 0 8px 26px rgba(0,0,0,0.45)` — panneaux Raccourcis/Setup
- `--rc-shadow-tile: 0 4px 14px rgba(0,0,0,0.4)` — tuiles
- `--rc-shadow-game-card: 0 3px 10px rgba(0,0,0,0.28)` — jaquettes de jeu (déjà
  chargées visuellement, ombre plus légère)

### Typographie
Police système (`-apple-system, 'Segoe UI', system-ui, sans-serif`), pas de
police custom chargée. Base `19px` sur `html/body`, puis par composant :
- Titre d'onglet (ex. `.setup-title`) : 28px, weight 700
- Titre de panneau : 18–21px, weight 600
- Corps/labels de tuile : 16–20px, weight 400–600
- Légendes/métadonnées : 12.5–16px, souvent en `--rc-text-tertiary`

### Transitions
`--transition: 160ms cubic-bezier(0.4,0,0.2,1)` par défaut ; feedback tactile
systématique sur les éléments cliquables : `scale(0.96–0.98)` au `:active`,
jamais de `translateY` au survol (pas de souris sur la cible = tablette
tactile).

## 4. Composants partagés (`design-tokens.css`)

Ces classes sont consommées par `shortcuts.css`, `setup.css`, `media.css`,
`deezer.css` — ne pas en recréer une variante locale sans besoin réel.

| Composant | Classe | Description |
|---|---|---|
| Carte plate | `.glass` | conteneur de base : fond uni `--bg-surface`, 1px de bordure discrète (`--border`), une ombre. **Pas** de blur/dégradé malgré le nom (hérité de l'ancien style, jamais renommé). |
| Carte avec transition | `.glow-card` | comme `.glass`, avec `scale(.98)` au clic |
| Bouton capsule | `.capsule-btn` | pilule, icône + label, action secondaire |
| Bouton pilule simple | `.pill-btn` | texte seul en pilule |
| Bouton générique | `.btn` / `.btn--primary` / `.btn--danger` / `.btn--ghost` / `.btn--block` | boutons pleine hauteur (48px), variante pleine couleur pour primaire/danger |
| Onglets internes | `.segmented` + `.seg-indicator` + `.seg-btn` | tabs avec fond qui glisse (`transform`) vers l'onglet actif |
| Toast | `.toast` | notification pilule discrète en bas d'écran |
| Modale générique | `.modal-overlay` / `.modal-card` (+ `__header/__body/__footer`) | **un seul composant pour toute l'app** : confirmation d'action, vue détail. Scrim flouté (`blur(6px)`, seul flou toléré dans toute l'app, appliqué au fond derrière la modale, jamais à la carte elle-même) |
| Spinner | `.loading-ring` | anneau qui tourne, couleur accent |
| Scrollbars | règles `::-webkit-scrollbar*` | fines (4–6px), quasi invisibles |

## 5. Chrome applicatif (`style.css`)

- **Canevas figé 1920×1200** (`.app-shell`), mis à l'échelle globalement par
  un `transform: scale()` calculé en JS pour tenir dans n'importe quelle
  fenêtre en préservant les proportions (letterboxing sinon) — jamais de vrai
  reflow responsive du chrome.
- **Rail de navigation** (`.tab-nav`) : bandeau vertical gauche, largeur
  `--nav-w` (148px × `--nav-scale`), icône + libellé par onglet, item actif =
  fond `--rc-accent-soft` + icône/texte en `--notch-blue` (pas de pilule
  isolée, tout le bouton se teinte).
- **Header** (`.header`) : 3 zones en grid (fil d'Ariane / notch média-jeu
  centrée / statut+horloge), pas de fond ni bordure propre — une seule ligne
  de séparation fine (`--rc-hairline`) en bas.
- **Notch** (`.notch`) : bouton composite musique/jeu au centre du header,
  seul élément de toute l'app à porter une bordure en dégradé
  (`--notch-border`, bleu→violet) et un glow (`--notch-glow`) — traitement
  volontairement unique pour signaler la lecture en cours, pas un pattern à
  réutiliser ailleurs.
- **Fond d'onglet uniforme** : `--bg-app` sur tous les onglets du style
  principal (Raccourcis/Médias/Deezer/Setup), pas de dégradé de fond par
  onglet.

## 6. Onglet Raccourcis (`shortcuts.css`)

Grille fixe en 4 zones (`.rc-grid`, 2×2), **sans scroll** : Apps rapides,
Macros, Jeux, Système.

- `.rc-panel` : conteneur de zone — `--rc-surface-1`, `border-radius: 16px`,
  `--rc-shadow-panel`.
- **Apps rapides** (`.rc-apps-grid`, 4×2) : `.rc-app-tile` sur
  `--rc-surface-2`, icône neutre blanche dominante (pas de couleur
  d'identité par app — dérogation actée), point vert `.rc-app-tile__running-dot`
  si l'app tourne déjà côté PC.
- **Macros** (`.rc-macro-grid`, 2×2) : grandes tuiles `.rc-macro-tile`,
  fond neutre au repos, passe en `--rc-accent-soft` + bordure `--notch-blue`
  quand `.is-active` (scène activée). Icône dans un badge accent permanent.
- **Jeux** (`.rc-games-grid`, 3 par page + pagination par points `.rc-pager`) :
  `.rc-game-card` = jaquette en fond (`cover_path` récupérée côté serveur, ou
  dégradé de substitution en JS), `filter: saturate(0.55) brightness(0.85)`
  pour un rendu sourd, voile sombre en pied de carte pour la lisibilité du
  titre. Spinner au lancement, point vert pulsant si en cours d'exécution.
- **Système** (`.rc-actions-grid`) : tuiles carrées + une tuile pleine largeur
  (Éteindre). Hiérarchie de gravité à 2 paliers : neutre (Verrouiller/Veille,
  pas de teinte), `--rc-warn-soft` (Fermer session/Redémarrer),
  `--rc-danger-soft` (Éteindre, seule action réellement destructrice) —
  actions sensibles → modale de confirmation plein écran, animée en
  scale-up depuis le bouton pressé (`.modal-card--from-origin`).

## 7. Onglet Setup (`setup.css`)

Même vocabulaire visuel que Raccourcis (`.setup-panel` ≈ `.rc-panel`), mise en
page en colonnes : Système (30%, `.sys-row` avec mini-graphe + barre) à
gauche, colonne principale (70%) à droite = Applications ouvertes
(`.app-grid`, 3×2 avec swipe horizontal) au-dessus de Mixeur de volume
(`.audio-app-slider-modern`, poignée native visible via `accent-color`) et
Réseau (`.net-card` pleine carte cliquable, sur-menu Wi-Fi/Bluetooth
`.net-overlay` en 2 colonnes avec liste de réseaux/appareils).

Éléments propres à cet onglet :
- Vue détaillée d'un composant système (`.setup-detail`) : sur-menu qui ne
  recouvre que la colonne principale, un seul graphique agrégé par composant
  (pas de grille par cœur/sous-unité — essayé puis abandonné, illisible).
- Toggle réseau (`.net-switch`) : piste `--rc-surface-2` → dégradé
  bleu/violet quand actif, seul autre endroit de l'app (avec le notch) à
  utiliser ce dégradé à deux couleurs.

## 8. Onglet Médias (`media.css`)

Réutilise `.widget-card` (variante locale de carte plate) pour le lecteur
principal + panneau droit (mixeur, Bluetooth, périphériques audio). Composants
propres : `.bluetooth-item` (liste d'appareils, badge batterie en
`--success`), `.bluetooth-toggle-switch` (toggle natif stylé), `.device-pill`
(sortie/entrée audio, pilule cliquable). Mêmes tokens de surface/texte que
Raccourcis/Setup.

## 9. Onglet Deezer (`deezer.css`)

Suffixe `-modern` sur ses classes (`.card`, `.grid-playlists-modern`,
`.playlist-hero-modern`, `.flow-btn-modern`…) — historique, pas une
convention à reprendre pour de nouveaux onglets. S'appuie sur les mêmes
tokens que le reste (surfaces, accent, rayons) mais avec ses propres grilles
de cartes (playlists/albums/résultats de recherche) et son propre en-tête de
lecture (hero avec jaquette).

## 10. Onglet Automobile (`automobile.css`) — hors périmètre du style principal

Écran de lancement uniquement : fond `#050508`, police `Inter`, cartes
`.automobile-launch-card` avec **bordure visible** et fond translucide léger
(`rgba(255,255,255,0.04)`) — pattern normalement proscrit ailleurs, toléré ici
car ce groupe a sa propre charte. Cockpit et Endurance (lancés depuis cet
écran) s'ouvrent en plein écran (header + rail masqués) avec leur propre
feuille de style, non couverte par ce document.

## 11. Règles à toujours respecter (style principal)

1. Jamais de flou (`backdrop-filter`) sur une carte — coût GPU trop élevé sur
   la tablette cible. Le seul flou toléré est le scrim derrière une modale.
2. Une seule ombre par élément, jamais empilée.
3. `--notch-blue`/`--accent` est **le** seul accent d'état actif/sélectionné
   de tout le style principal — ne pas introduire un deuxième bleu ou une
   autre teinte pour le même rôle.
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
   local doit rester scopé à son onglet (préfixe `.rc-*`, `.setup-*`,
   `.net-*`…), jamais générique et potentiellement collisionnant.
