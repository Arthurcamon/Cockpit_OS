# Portage de la direction 8 « Nothing sombre » dans Cockpit OS — spécification

Référence visuelle : `Cockpit-OS_direction-8_Nothing.html`. Remplace/surcharge le skin Onyx (direction 7) : même structure de composants, nouvelle peau.
Périmètre : identique à Onyx (nav, Raccourcis, Setup, Deezer, notch, Réglages, Remote, Fanatec). Endurance / Dashboard / Automobile inchangés.

## 1. Principe
Noir et blanc, **un seul accent rouge, rare**. Aucun verre, aucune lueur, aucune ombre portée. Cartes plates, filets fins, langage « Nothing OS » : chiffres en points, pilules contour, inversion à l'appui.

## 2. Palette (3 couleurs, saisie en hexadécimal)
| Rôle | Éditeur | Défaut |
|---|---|---|
| Principale 1 | fond (carte/fond dérivés) | noir `#000`-ish |
| Principale 2 | texte, contours, éléments actifs neutres | blanc cassé `#f2f2f0` |
| Accent | rouge | hsl(357 85% 48%) |
Format stocké inchangé : `{id,n,h,hs,ah,as,al,bh,bs,bl,ch,cs,cl}` (Principale 1 = `h/hs`, Principale 2 = `ch/cs/cl`, Accent = `ah/as/al`, `b*` = miroir de l'accent, non éditable). 8 palettes : Nothing (défaut), Mono, Graphite, Bleu, Sauge, Ambre, Cockpit, Rose.
Variables calculées par `applyPal` : `--touch` (couleur de touche = accent), `--on-touch` et `--on-accent` (blanc ou noir selon contraste, important pour Mono/Ambre aux accents clairs). Thème clair : accent assombri pour garder le contraste.
Stockage : `localStorage` `cockpitos.pals`.

## 3. Règles d'usage du rouge (strict)
Rouge = **état/action**, jamais décor : pastille d'onglet actif de la nav, badge « en cours », macro active, remplissage des sliders/volumes, pastille de titre, point de l'écran de veille, bouton principal et destructif, anneau de focus. **Jamais** sur logos, icônes, jaquettes ni textes courants.

## 4. Typographies
- **Doto** : chiffres en points (jauges, horloge, valeurs).
- **Space Mono** : titres de page (56 px), petits libellés en capitales.
- **Outfit** : tout l'interactif (boutons, pilules, listes).
Polices OFL → `assets/fonts` + `fonts.css`.

## 5. Tokens
`--bg, --card, --card2, --line, --text #f2f2f0, --text-2 #c8c8c4, --text-3 #8f8f8b, --touch, --on-touch, --accent, --on-accent` ; rayons `--r-xl 32, --r-l 24, --r-m 16`. Thème clair = mêmes noms, valeurs inversées (rail reste sombre avec filet).
Compat : les anciens noms (`--bg-app`, `--bg-surface`, `--rc-*`, `--rail-*`) sont remappés dans `nothing-tokens.css` comme pour Onyx.

## 6. Composants
| Composant | Rendu |
|---|---|
| Titre de page | Space Mono 56 px, pastille ronde accent devant |
| Jauges système | grosse valeur mono + barre de points (`.dotbar`) ; plus d'anneaux |
| Volumes / sliders | remplissage en points ; pas de multicolore (slider « vitesse du curseur » mono-accent) |
| Macros / pilules | contour fin ; actif = accent plein |
| Apps | **un seul style** d'icône (carte neutre, contour). En production : **logo réel de l'app** dans la tuile ; fallback icône générique. Pastille « ouverte » (22 px, non interactive) |
| Jeux | **jaquette réelle** plein cadre + dégradés haut/bas (scrims) pour lisibilité du nom en blanc, quelle que soit la jaquette (testé avec jaquettes très claires). Carte « en cours » : badge accent |
| Tuiles Wi‑Fi / Bluetooth | blanches (validé) |
| Nav latérale | sans libellé, pastille accent ; **pas de réorganisation des onglets** (non voulu) |
| Écran de veille | horloge 300 px en points + date + point pulsé (150 ms, pas de lueur) |
| Appui | inversion (fond/texte) ; pas de scale |
| Transition de page | `vin8` 150 ms, 8 px |
| États de test (Réglages > Aperçu des états) | offline, loading, empty, login, error, Jaquettes, Jaquettes claires |

## 7. Ergonomie (vérifiée sur 11 vues)
Cibles ≥ 76 px (points de pagination : zone de toucher élargie par `::after` à 76 px), texte ≥ 20 px, écarts ≥ 12 px. Seuls éléments < 76 px : pastilles « ouverte » (indicateurs) et mini-rail de l'aperçu de palette (non interactifs).

## 8. Fichiers fournis
- `nothing-components.css` (base3 + onyx + ivoire concaténés, lisible) et `.min.css` : couche complète, à charger après les feuilles existantes. Retour arrière = retirer le `<link>`.
- `app3.js` : référence pour `applyPal` (3 couleurs), jauges `.dotbar`, remplissage slider `--p`.
- Le HTML de maquette est la source de vérité visuelle.

## 9. Ordre de travail conseillé
1. Tokens + palette (`applyPal`, éditeur 3 couleurs). 2. Feuille de composants. 3. Jauges/sliders en points. 4. Jaquettes et logos réels (fallbacks). 5. Veille. 6. Remote / Fanatec par héritage. 7. Test tactile sur la tablette.
