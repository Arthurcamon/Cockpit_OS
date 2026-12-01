# Journal du portage Nothing (direction 8) : état, décisions, suite

> **À lire en premier** par tout assistant qui reprend ce chantier (le projet circule entre plusieurs PC,
> les assistants ne partagent aucune mémoire). Mettre à jour à la fin de chaque étape.
> Le portage Onyx (direction 7) est terminé : son journal [../onyx/JOURNAL-portage-Onyx.md](../onyx/JOURNAL-portage-Onyx.md)
> reste la référence pour la structure de l'app (repères dans le code, outils, décisions T1–T74).

Spec : [PORTAGE-Nothing-spec.md](PORTAGE-Nothing-spec.md). Maquette (rendu visuel) : [Cockpit-OS_direction-8_Nothing.html](Cockpit-OS_direction-8_Nothing.html).
Feuille source (DOM de la maquette, **non chargée telle quelle**) : [nothing-components.css](nothing-components.css).

---

## État actuel

| Étape | Contenu | Statut | Date |
|---|---|---|---|
| 0 | Sauvegarde + journal | ✅ | 2026-11-12 |
| 1 | Jetons + polices (fonds, verre retiré, titres Space Mono, nav) | ✅ validée (l'utilisateur a enchaîné) | 2026-11-12 |
| 2 | Palette à 3 couleurs (éditeur, `applyPal`, migration, défaut Nothing) + mise à jour des tests liés à la palette | ✅ validée (l'utilisateur a enchaîné) | 2026-11-12 |
| 3 | Coque et composants (header, notch, boutons, macros, appui par inversion, `vin8`, modales, Réglages) | ✅ validée (l'utilisateur a enchaîné) | 2026-11-12 |
| 4 | Jauges `.dotbar`, sliders/volumes en points mono-accent | ✅ validée (l'utilisateur a enchaîné) | 2026-11-12 |
| 5 | Jaquettes plein cadre + dégradés, logos d'apps réels, pastille « ouverte » | ✅ validée (l'utilisateur a enchaîné) | 2026-11-12 |
| 6 | Écran de veille minimal | ✅ validée (l'utilisateur a enchaîné) | 2026-11-12 |
| 7 | Deezer / Remote / Fanatec par héritage + audit final | ✅ | 2026-11-12 |
| R | Réponses aux questions N-Q1…N-Q12 + Setup fidèle à la maquette | ✅ **en attente de validation** | 2026-11-12 |

**Prochaine action :** chantier « Améliorations » terminé et validé (A1…A10). **Chantier « Fusion » (N-Q14 : ne garder que Nothing)** : F1 (feuille unique) fait, en attente de validation ; ensuite F2 (HTML / JS), F3 (nettoyage profond, rangement), F4 (documents, fichiers restants). Détail en fin de journal.
**Une étape visuelle à la fois, accord de l'utilisateur avant la suivante.**

---

## Règles (reprises d'Onyx + demande du 2026-11-12)
1. Ne pas toucher Endurance / Cockpit (dashboard) / Automobile (`endurance*.css`, `endurance.js`, `dashboard.css`, `automobile.css`, leurs onglets).
2. Réversible : `nothing-tokens.css` + `nothing-components.css` chargés **après** les feuilles Onyx ; retirer les 2 `<link>` = retour à Onyx. Les feuilles Onyx ne sont pas modifiées.
3. Rouge (`--touch`) **uniquement** sur états/actions (spec §3), jamais sur icônes, logos, jaquettes, textes courants.
4. Polices : Doto = chiffres en points ; Space Mono = titres (56 px) et petits libellés en capitales ; Outfit = tout l'interactif.
5. Cibles ≥ 76 px, texte ≥ 20 px, thèmes clair et sombre vérifiés. Pas de blur, pas d'ombre.
6. Pas de réorganisation des onglets dans Réglages > Disposition.
7. Questions de conception : les noter ci-dessous avec un choix par défaut réversible, ne pas bloquer.
8 bis. **Outils de vérification : bloquer aussi le WebSocket `/ws/remote`** (voir incident du 2026-11-18, fin du journal ; `_base.py` le fait).
8. **Outils de vérification : intercepter `**/shortcuts/system/**` ET `**/shortcuts/launch/**`** avant tout appui sur une tuile, un bouton d'alimentation ou une confirmation (le 2026-11-12, un appui de test sur une tuile a ouvert Google Chrome sur le PC : `verif_A5.py` corrigé).

---

## Questions en attente : réponses de l'utilisateur (2026-11-12)

| # | Réponse | Appliqué |
|---|---|---|
| N-Q1 | Pastille rouge gardée, **mais libellé visible sur l'onglet actif** | libellé Onyx rétabli (règle de masquage retirée, §1.5) |
| N-Q2 | **Titres en Doto** comme la maquette | `.header__crumb` Doto 700 56 px capitales (§1.2) |
| N-Q3 | **Pastille devant le titre retirée** | règle `::before` supprimée (§1.2) |
| N-Q4 | Choix appliqué | inchangé |
| N-Q5 | **Texte = Principale 2** (spec) | `applyText()` dans `onyx-settings.js` (décision N29) |
| N-Q6 | **Blanc pur** | `toNothing` : a* = 0 / 0 / 95 ; rattrapage des palettes déjà migrées non retouchées (N30) |
| N-Q7 | Rouge | inchangé |
| N-Q8 | Réglages puis Alimentation | inchangé |
| N-Q9 | Points blancs (rouge pour les curseurs fins) | inchangé |
| N-Q10 | Doto | inchangé |
| N-Q11 | *pas de réponse explicite* (la réponse « 11 » vise le point de veille = N-Q12) | **rouge gardé** ; à confirmer |
| N-Q12 | Clignote toutes les secondes (maquette) | inchangé |

### Questions d'origine (historique)

| # | Étape | Question | Choix appliqué en attendant |
|---|---|---|---|
| N-Q1 | 1 | **Pastille de l'onglet actif** : la spec (§3) la veut rouge, la maquette la dessine blanche (encre) avec icône noire. | **Rouge** (spec §3, citée par l'utilisateur). Une ligne à changer : `--rail-indicator-bg` / `--rail-tab-fg-active` dans `nothing-tokens.css` §4 → `var(--accent-onyx)` / `var(--on-accent)`. |
| N-Q2 | 1 | **Police des titres** : demande et spec = Space Mono 56 px ; la maquette affiche les titres en Doto (points). | **Space Mono** 56 px capitales (demande explicite). Les noms de jeux et l'horloge restent en Doto. |
| N-Q3 | 1 | **Pastille rouge devant le titre** : la spec (§6) la demande, la maquette l'a retirée (`.title::before{display:none}`). | **Affichée** (16 px, `--touch`). Retrait : supprimer la règle `.header .header__crumb::before` (§1.2). |
| N-Q5 | 2 | **Couleur du texte** : la spec dit « Principale 2 = texte, contours » ; la maquette garde un texte fixe (#f2f2f0 / #16140f) quelle que soit Principale 2. | **Texte fixe** (maquette) : Principale 2 colore l'encre des éléments actifs (pastilles pleines, macro active, tuile Wi-Fi…), jamais le texte courant (pas de risque de texte illisible si l'on choisit une Principale 2 sombre). |
| N-Q6 | 2 | **Migration** des palettes perso Onyx : Principale 2 = blanc légèrement teinté par l'ancienne Lueur 2 (l 95 %, saturation ≤ 10) ; Accent = ancien accent (ex. jaune Onyx). | Appliqué ; valeurs Onyx gardées dans `o4`. |
| N-Q7 | 3 | **Bouton principal** (« Enregistrer la palette », confirmations) : la spec (§3) le met en rouge, la maquette dessine `.btn-acc` à l'encre blanche. | **Rouge** (spec §3). Retour à l'encre : dans `nothing-components.css` §3.3, retirer `.btn--primary` / `.btn--primary:active` du bloc rouge. |
| N-Q8 | 3 | **Ordre des boutons du header** : la maquette met Alimentation puis Réglages ; l'app a Réglages puis Alimentation. | **Inchangé** (pas de réorganisation sans demande). |
| N-Q9 | 4 | **Remplissage des volumes** : la spec (§3) met « remplissage des sliders/volumes » en rouge ; la maquette dessine les points de volume à l'encre (blanc). Essayé en rouge : 4 colonnes rouges pleines, le chiffre devenait illisible et l'accent n'était plus rare. | **Volumes à l'encre** (maquette), **curseurs fins en rouge** (spec). Volumes en rouge : dans `nothing-components.css` §4.2, remplacer `var(--text)` par `var(--touch)` dans `.app-item-slider-wrapper::after`. |
| N-Q10 | 4 | **Chiffres des jauges** : la maquette finale (v8.8) les passe en Space Mono gras 120 px « plus lisible » ; la demande dit Doto pour les chiffres. | **Doto** 900 120 px (demande). |
| N-Q11 | 5 | **« Fermer » sur la carte du jeu en cours** : la maquette (v8.9) le dessine à contour blanc sur voile sombre ; la spec (§3) met les boutons destructifs en rouge (fermer le jeu arrête le processus). | **Rouge** (spec, cohérent avec « Quitter » de la notch). Contour : dans `nothing-components.css` §5.1, remplacer le fond `var(--touch)` de `.g-close` par `rgba(0,0,0,.35)` + `border: 1.5px solid #fff`, texte `#fff`. |
| N-Q12 | 6 | **Rythme du point de veille** : la spec dit « point pulsé (150 ms) », la maquette fait un clignotement franc d'une seconde (`steps(2)`, opacité 1 → 0,15). | **Maquette** (1 s par paliers) ; « 150 ms » lu comme la transition de page. Changer : `nothing-components.css` §6, durée de `nt-idle-pulse`. |
| N-Q13 | A6 | **Notch quand musique et jeu tournent ensemble** : elle n'affiche que deux icônes (ni titre, ni nom du jeu, ni durée de session) ; d'un autre onglet que Raccourcis, on ne peut donc pas lire la durée de session d'un coup d'œil. Afficher la durée en Doto dans la moitié « jeu » ? | **Inchangé** (le header est commun à tout et sa mise en page a été validée ; changement à décider). **Réponse (2026-11-13) : non, pas besoin.** |
| N-Q14 | A10 | **Fusion complète des couches** : fondre la couche Nothing dans les feuilles Onyx (et les anciennes feuilles `style.css` / `design-tokens.css` dans Onyx) supprimerait les surcharges croisées et les `!important`, mais **abandonnerait le retour à Onyx** (retirer les 2 `<link>`) et toucherait des feuilles partagées avec les écrans de course. | **Non fait** : seul le poids mort a été retiré, à rendu identique ; les couches restent séparées et réversibles. **Réponse (2026-11-13) : oui, « le seul design que je garde est le Nothing OS » : retirer Onyx et tout le reste** → chantier « Fusion » F1…F4 (fin du journal). |
| N-Q4 | 1 | **Sens de « Accent »** : la spec dit Accent = `a*` ; les données de la maquette mettent le blanc dans `a*` et le rouge dans `b*` (`--touch`). | **Maquette** (décision N2, validée par l'utilisateur avec le plan). |

---

## Décisions (avec la raison)

| # | Décision | Raison |
|---|---|---|
| N1 | `docs/nothing/nothing-components.css` n'est **pas** chargée telle quelle : elle cible le DOM de la maquette (344 sélecteurs `#app …`, aucun de l'app) et commence par des remises à zéro globales (`*{margin:0}`, `html,body{overflow:hidden}`, `.ic{…}` en conflit avec `setup.css`). Elle sert de **source** ; `web/css/nothing-components.css` est réécrite pour le vrai DOM. | Validé par l'utilisateur avec le plan (2026-11-12). |
| N2 | Palette : Principale 1 = `h/hs` (fond), Principale 2 = `a*` (blanc → `--accent`, encre des actifs neutres), Accent rouge = `b*` (→ `--touch`), `c*` = miroir de `b*`. Format stocké inchangé. | Données de la maquette (`P('nothing',…,0,0,95,357,85,48)`) ; validé avec le plan. |
| N3 | Les jetons Onyx gardent leurs noms (`--accent-onyx`, `--glowA`, `--relief`, `--cB`…) et sont **redéfinis** par `nothing-tokens.css` : lueurs = carte unie, `--relief: none`, groupes Lueur 1/2 = encre. Police mono nommée `--nt-mono` (pas `--font-mono` : Endurance l'emploie, cf. T6). `--border` non défini (cf. T5). | Toutes les feuilles Onyx passent au Nothing sans être réécrites ; Endurance protégé. |
| N4 | `--danger` = `--touch` (le rouge de la palette) : muet, toast d'erreur, déconnexion, actions destructives. | Spec §3 : un seul rouge, pour les états et actions. |
| N5 | Thème clair : `--on-accent: #f6f3ec !important` sur `:root[data-theme="light"]`. | L'encre devient sombre en clair (formule de la maquette) mais `onyx-settings.js` pose en ligne un `--on-accent` calculé sur l'accent clair ; `!important` dans la feuille bat le style en ligne. Sera remplacé par le calcul de l'étape 2. |
| N6 | `--ox-press: none` (plus de `scale(.95)`) ; l'inversion à l'appui viendra à l'étape 3. | Spec §6. |
| N7 | Volume (Setup) : remplissage « verre » teinté remplacé par un aplat neutre (`--card2`) en attendant les points de l'étape 4. | Sinon la recette Lueur 1 devenait une lueur rouge décorative (interdit §3). |
| N8 | Conteneur `.notch` sans fond (transparent). | Reste de la notch Onyx d'avant la phase 8 : dessinait un bandeau clair en thème clair. |
| N9 | **Deux peaux dans le même JS** : `nothing-tokens.css` pose `--nt-skin: 1`, lu une fois par `onyx-settings.js` (`NT`). En Nothing : palettes `NPALETTES`, éditeur à 3 champs, choix dans `nPalId` / `nPal` ; sinon comportement Onyx inchangé (`palId` / `pal`, 4 champs). | Le retour arrière par retrait des `<link>` doit aussi rendre l'éditeur et la palette Onyx (vérifié). |
| N10 | Migration une seule fois par palette (`v: 3`), valeurs d'origine dans `o4`, reprises par la peau Onyx (`viewPal`). Première ouverture en Nothing : la palette perso Onyx choisie (ou le brouillon) reste choisie, sinon « Nothing ». | Demande de l'utilisateur (migrer `cockpitos.pals`) sans rien perdre côté Onyx. |
| N11 | `--on-accent` et `--on-touch` calculés par `applyPal` selon le thème (recalculés au changement de thème) ; luminosité de la touche `--tl` = accent +6 (sombre) / −8 (clair), **décalée d'un point à la fois jusqu'à 4,5:1** si ni le noir ni le blanc n'y arrivent (seul cas : Bleu et Rose en clair). | Lisibilité garantie pour toutes les palettes, y compris perso ; le rouge Nothing reste exactement celui de la maquette (rgb 237,38,48 en sombre). |
| N12 | Champs de l'éditeur générés par le JS (`#rgx-pe-rows`, `#rgx-pe-sub`) au lieu de 4 `<label>` fixes dans `settings.html`. Principale 1 : seules teinte et saturation comptent (≤ 30 %), la luminosité du fond est dérivée par la CSS. | Une seule page pour les deux peaux. |
| N13 | « Supprimer » masqué par `#rgx-pal-del[hidden]{display:none}` (dans la couche Nothing). | Défaut déjà présent sous Onyx (le `display` de `.btn` battait l'attribut `hidden`) ; feuilles Onyx non modifiées. |
| N14 | Rouge (`--touch`) sur : icône du bouton Alimentation, pochette de la notch pendant la lecture, égaliseur en lecture, point « jeu en cours » de la notch, macro active, bouton principal, boutons destructifs (Éteindre, confirmations, Quitter le jeu), bouton des interrupteurs actifs, anneaux de focus. Tout le reste est neutre (encre, contour ou carte). | Spec §3 : rouge = état ou action. |
| N15 | Contour « bouton » = 1,5 px couleur du texte (macros, `.btn`, `.pill-btn`, « Retour », fermeture de modale, interrupteur au repos) ; listes et cartes gardent le filet fin `--line`. À densité 1 (Tab A8), le navigateur dessine 1,5 px sur 1 px. | Maquette v8.8 « cohérence 2 ». |
| N16 | Appui = inversion vers l'encre (`--accent-onyx` / `--on-accent`), `transform: none` ; un élément déjà rouge reste rouge ; l'icône d'app passe au rouge sous le doigt. Pas de transition (changement instantané). | Maquette v8.7 §7 ; pas de scale (spec §6). |
| N17 | Transition `vin8` (150 ms, opacité + 8 px) seulement sur Raccourcis, Setup, Deezer, Remote, Fanatec, Réglages ; Cockpit / Endurance / Automobile restent instantanés ; coupée si animations réduites. | Règle permanente (onglets de course intouchables) ; opacité et translation sont composées par le GPU (coût faible sur Tab A8). |
| N18 | Réglages : accueil regroupé dans `settings.html` en « Apparence » (Thème, Palette, Fond d'écran) et « Interface » (Disposition, Bandeau du haut). Les titres `<h2 class="rgx-t" hidden>` sont masqués sous Onyx et affichés par la couche Nothing (`.rgx-t[hidden]{display:block}`). Sous Onyx, seul le découpage des 2 cartes change (Thème rejoint Palette et Fond). | Maquette v8.7 §8 ; une seule page HTML pour les deux peaux. |
| N19 | Notch : l'île reste noire dans les deux thèmes (inchangé depuis Onyx). | Maquette. |
| N20 | Jauges : `app-ui-system.js` ajoute `<span class="dotbar"><i></i></span>` (vide, donc invisible sous Onyx) et pose `--p` sur la jauge ; l'anneau SVG reste dans le DOM (masqué par la couche Nothing). Jauge normale = points à l'encre ; chaude (≥ 80 %) = chiffre et points rouges. | Spec §6 « plus d'anneaux » ; retour Onyx intact (vérifié). |
| N21 | Niveaux dessinés par `clip-path: inset(…)` sur un calque de points fixe, arrondi à un nombre entier de points avec `round()` (repli : découpe exacte si le navigateur ne connaît pas `round()`). Plus de `translate3d` ni `will-change` sur les volumes. | Changer le niveau ne repeint qu'un petit calque, sans mise en page ; pas de demi-points. |
| N22 | Curseurs (voile, vitesse du curseur, volume de la notch) : points « percés » dans un aplat de la couleur du fond (`--sl-bg`) posé sur un dégradé rouge / gris arrêté au centre de la poignée ; poignée encre 38 px. Pas de masque CSS : il couperait aussi la poignée (enfant de la piste). `--p` posé par `remote.js` et `onyx-settings.js` (la notch le posait déjà). | Spec §6 « slider vitesse du curseur mono-accent ». |
| N23 | Cartes de jeu : les deux voiles (haut 34 %, bas 62 % jusqu'à 88 % de noir) sont dans le seul `::after` (`::before` reste au spinner de chargement) ; « Jaquettes atténuées » = 3ᵉ couche de voile uniforme (22 %) sur les jeux qui ne tournent pas, au lieu d'un `filter` (coûteux sur Tab A8). Aucun changement JS : la jaquette reste l'image de fond posée par `shortcuts.js`. | Nom blanc lisible sur toute jaquette (mesuré ≥ 14:1 sur une jaquette blanche). |
| N24 | Jeu en cours : liseré de 3 px à l'encre du texte (pas de rouge sur la jaquette) ; seuls le badge « En cours » (Space Mono 20 px capitales) et « Fermer » sont rouges. | Spec §3 : jamais de rouge sur les jaquettes. |
| N25 | Apps : une seule tuile (carte `--card2` + filet) pour le logo réel (`.icon-img`, 60 px, `object-fit: contain`) et le pictogramme de repli. Pastille « ouverte » = `::after` de l'icône (22 px rouge, cerclée de 3 px du fond, `pointer-events: none`) ; l'ancien point `.rc-app-tile__running-dot` reste masqué. Setup > Apps ouvertes : logo sur tuile carrée arrondie neutre, « Fermer » à contour (la confirmation qui suit est rouge). | Spec §6 (un seul style, logo réel, pastille 22 px non interactive). |
| N26 | Écran de veille : seul l'habillage change (CSS) ; déclenchement, préférence (désactivé par défaut), blocage sur les écrans de course et pendant un jeu restent ceux d'`onyx-settings.js`. Le point rouge est le `::before` de la date (pas de JS ajouté). Fond et texte suivent le thème (maquette v8.7 : `--text`) au lieu du fond noir fixe d'Onyx. | Réversible sans toucher au JS ; un seul accent. |
| N27 | Deezer / Remote / Fanatec : aucun réglage propre, ils héritent des étapes 1 à 6 ; seuls les écarts relevés à l'audit sont corrigés (§7 de la feuille) : Mon Flow neutre à pastille rouge (émoji ⚡ recoloré par `text-shadow`), titres Fanatec en Space Mono, état de liaison Fanatec sans cadre, icône Échap à l'encre (jamais de rouge sur une icône), badge d'état Remote neutre (texte encre, point rouge), champ de recherche Deezer pleine hauteur (76 px tactiles au lieu de 30), émoji du pavé tactile en gris. | Spec §3 et §7. |
| N28 | Défauts hérités d'Onyx corrigés au passage (dans la couche Nothing) : titre / sous-titre de Mon Flow blancs (invisibles en thème clair), champ de recherche Deezer de 30 px de haut, texte rouge du badge Remote sous 4,5:1. | Trouvés par `verif_final.py` (contraste et cibles mesurés). |
| N29 | Texte = Principale 2 (N-Q5) : `applyText()` pose `--text`, `--text-2`, `--text-3` en ligne sur `:root` (même teinte, saturation ≤ 60). Sombre : l, l − 17, l − 40 ; clair : valeurs inversées (100 − l + 4, puis +14, +26). Chaque niveau est décalé d'un point à la fois jusqu'à 7:1 / 6:1 / 4,5:1 sur `--card2` (la surface la moins contrastée) : une Principale 2 sombre reste lisible. Recalculé au changement de thème ; retiré sous Onyx. Palette Nothing par défaut : #F2F2F2 / #C7C7C7 / #8C8C8C environ (maquette : #F2F2F0 / #C8C8C4 / #8F8F8B). | Réponse de l'utilisateur ; lisibilité garantie. |
| N30 | Migration (N-Q6) : Principale 2 = blanc pur (0 / 0 / 95, le blanc de la palette Nothing). Les palettes migrées avant la réponse (blanc teinté = `ah` = ancienne Lueur 2 `o4.ch`, `as` = min(`o4.cs`, 10), `al` 95) sont repassées au blanc pur une fois ; une Principale 2 retouchée à la main ne correspond plus à cette signature et n'est pas modifiée. | Réponse de l'utilisateur, sans écraser un réglage perso. |
| N31 | Setup fidèle à la maquette (retour de l'utilisateur) : apps ouvertes en rangées de 92 px (logo dans un disque neutre 56 px, nom 24 px, bouton rond « ✕ » 76 px à contour ; le texte « Fermer » reste dans le DOM en taille 0 = nom accessible) ; **titre « Réseau » et « appui long pour plus » retirés** (l'appui long ouvre toujours le détail), tuiles réseau : pastille 76 px + nom seul ; volumes : colonne en carte pleine, « Muet » gris (l'état est porté par le bouton rouge), icône de l'app dans un cercle sous la colonne à la place du nom (nom gardé pour les lecteurs d'écran). CSS seule. | Demande de l'utilisateur. |
| N32 | Couleurs relevées **au pixel** sur la maquette (retour de l'utilisateur) : rangées « Apps ouvertes » de Setup = **fond transparent** (couleur de la page) + filet fin `--line`, plus de fond de carte ; boutons de Remote (clics, défilement, rangée du bas, fermeture de la feuille clavier) = **fond transparent + contour 1,5 px couleur du texte**, angles 24 px (plus de pilules), Outfit 500 22 px, « Clavier » comme les autres (plus d'aplat blanc ; encre pleine seulement quand le clavier est ouvert) ; rangée du bas en texte seul, l'icône reste sur « Clavier ». Appui = inversion vers l'encre. | Maquette `.orow` / `.rm-b` / `.rm-k` (v8.8 « contour blanc = boutons ; listes = ligne fine »). |
| N33 | Pavé tactile de la maquette (`.rm-pad` / `.rm-hint`) : trame de points fixe (rayon 2,5 px, pas de 38 px, couleur `--tick`) sur la carte ; consigne centrée dans un encart couleur carte (icône souris 72 px, « Glissez pour déplacer le curseur » 32 px, aide 22 px). L'aide garde l'appui long (fonction réelle) : « Toucher : clic · appui long : clic droit · deux doigts : défiler ». Nouveau bloc `.rt-touchpad__nt` dans `remote.html`, `hidden` sous Onyx ; `pointer-events: none` (le geste reste capté par le pavé, vérifié). Pavé touché : seul le contour passe à l'encre (maquette `.rm-pad:active`), plus d'aplat plein écran (étape 1). | Demande de l'utilisateur ; Onyx inchangé (vérifié). |

---

## Journal des étapes

### Étape 0 — 2026-11-12 ✅
**Sauvegarde :** `archive/web_avant_nothing_2026-11-12/` (`web/` + `fonts/` = copie de `assets/fonts/`).

### Étape 1 — 2026-11-12 ✅ (validée)
**Créés :**
- `web/css/nothing-tokens.css` : 1) `@font-face` Space Mono ; 2) palette Nothing par défaut ; 3) jetons sombres, 3 bis) clairs (valeurs calculées de la maquette) ; 4) remappage `--bg-app`, `--bg-surface*`, `--accent*`, `--text-*`, `--rc-*`, `--rail-*`, `--notch-*`.
- `web/css/nothing-components.css` : section « ÉTAPE 1 » : 1.1 verre fumé retiré partout (boutons ronds, pastilles d'icônes, macro active, tuiles réseau, pavé / raccourcis / touches Remote, volume, notch) ; 1.2 titre Space Mono 56 px + pastille rouge ; 1.3 horloge Doto + date Space Mono ; 1.4 titres de section Space Mono 20 px ; 1.5 nav sans libellé, pastille rouge.
- `assets/fonts/SpaceMono-400-latin.woff2` (extraite de la maquette ; É vérifié à l'écran) + `assets/fonts/OFL-SpaceMono.txt`.
- Outils : `docs/nothing/outils/capture_maquette.py` (captures de référence `shots/maquette-*.png`), `jetons_maquette.py` (jetons calculés de la maquette), `verif_etape1.py`, `verif_styles_course.py` (copie de l'outil Onyx, bloque `nothing-*.css`).

**Modifiés :** `web/index.html` (2 `<link>` après `onyx-settings.css`) ; `tests/test_browser_tabs.py` (icône inactive #C8C8C4, aucun libellé visible).

**Annuler l'étape 1 :** retirer les 2 `<link>` Nothing de `web/index.html` (retour Onyx immédiat) ; pour tout effacer, supprimer les deux feuilles et remettre `tests/test_browser_tabs.py` depuis l'archive / git.

**Vérifié :**
- `verif_etape1.py` : TOUT OK, sombre et clair, 6 onglets : polices Space Mono / Doto / Outfit chargées, titre Space Mono 56 px capitales, **0 ombre intérieure de verre**, aucune erreur console (hors `favicon.ico` 404 déjà connu). Captures `shots/e1-nothing-{dark,light}-*.png` et `e1-onyx-dark-*.png` (retour arrière : feuilles bloquées → Onyx intact).
- `verif_styles_course.py` : Endurance 0 propriété différente sur 847 éléments ; Cockpit seulement les 3 propriétés du marqueur GPS animé.
- `python tests/run_all.py` : 4 suites OK. `test_browser_ui.py` et `test_browser_tabs.py` : 3 assertions attendent les couleurs Onyx et **dépendent de la palette** (pastille de nav, muet, toast). Avec la palette Onyx encore par défaut, `--touch` vaut sa Lueur 1 magenta (rgb 198,47,198). Mise à jour prévue à l'étape 2, quand Nothing sera la palette par défaut.

**Écarts restants, traités aux étapes suivantes :** page Réglages centrée sans titres de groupe (maquette : alignée à gauche, groupes « Apparence / Interface ») ; anneaux de jauges (→ points, étape 4) ; appui par inversion, header (bouton Alimentation rouge), notch (pastille rouge), pilules contour (étape 3) ; pastille « app ouverte » (étape 5).

### Étape 2 — 2026-11-12 ✅ (validée)
**Sauvegarde :** `archive/web_avant_nothing_etape2_2026-11-12/` (`web/` + `tests/`).

**Modifiés :**
- `web/js/onyx-settings.js` : palettes Nothing (`NPALETTES`, 8 : Nothing, Mono, Graphite, Bleu, Sauge, Ambre, Cockpit, Rose, valeurs de la maquette), détection de la peau (`NT`), choix séparés `nPalId` / `nPal`, migration de `cockpitos.pals` (`toNothing`, `viewPal`), `applyPal` (contraste `--on-accent` / `--on-touch`, `--tl`), éditeur à 3 champs (`EDITOR_ROWS`, `renderEditorRows`), thème → recalcul de la palette.
- `web/tabs/settings.html` : les 4 champs fixes remplacés par `#rgx-pe-rows` ; sous-titre `#rgx-pe-sub`.
- `web/css/nothing-tokens.css` : `--nt-skin: 1` ; `--touch` lit `--tl` ; `--on-accent` clair sans `!important` (calculé en JS).
- `web/css/nothing-components.css` : section « ÉTAPE 2 » (vignettes fond / blanc / point rouge, sélection = nom en pilule pleine, éditeur Space Mono, « Supprimer » masqué).
- Tests : `test_browser_tabs.py` (pastille rgb(237, 38, 48)), `test_browser_ui.py` (muet et toast rgb(237, 38, 48), bouton lecture de playlist à l'encre rgb(242, 242, 242)).

**Créé :** `docs/nothing/outils/verif_etape2.py` (captures `shots/e2-*.png`).

**Annuler l'étape 2 :** restaurer `web/js/onyx-settings.js`, `web/tabs/settings.html`, `web/css/nothing-tokens.css`, `web/css/nothing-components.css` et les 2 tests depuis `archive/web_avant_nothing_etape2_2026-11-12/`. Les palettes perso migrées restent lisibles par Onyx (`o4`). Retirer seulement les `<link>` Nothing suffit pour revenir à l'éditeur et à la palette Onyx.

**Vérifié :**
- `verif_etape2.py` : TOUT OK. Palette Nothing par défaut (stockage vide), rouge rgb(237, 38, 48), 8 palettes, éditeur 3 champs (#0F0F0F / #F2F2F2 / #E2121D), cibles ≥ 76 px et texte ≥ 20 px sur la page Palette, **contraste texte / touche ≥ 4,5:1 pour les 8 palettes en sombre et en clair** (Mono et Ambre : texte noir), clair : texte clair sur l'encre, saisie au clavier hexadécimal → brouillon et aperçu direct, palette perso enregistrée (v: 3) puis supprimée, migration d'une palette perso Onyx choisie (o4 gardé, accent repris, toujours choisie), **retour Onyx** (feuilles bloquées) : éditeur 4 champs, 8 palettes Onyx + la perso, couleurs d'origine. Aucune erreur JS.
- `python tests/run_all.py` : **les 6 suites OK**.
- `verif_etape1.py` toujours OK ; `verif_styles_course.py` : Endurance 0 différence / 847, Cockpit 3 (marqueur GPS animé).
- Outil Onyx `docs/onyx/outils/verif_reglages.py` : non relancé, il attend les palettes Onyx (Cobalt…) ; valable seulement sans les feuilles Nothing.

### Étape 3 — 2026-11-12 ✅ (validée)
**Sauvegarde :** `archive/web_avant_nothing_etape3_2026-11-12/` (`web/` + `tests/`).

**Modifiés :**
- `web/css/nothing-components.css` : section « ÉTAPE 3 » : 3.1 header (icône Alimentation rouge, focus rouge) ; 3.2 notch (pochette et égaliseur rouges en lecture, point de jeu, Quitter rouge) ; 3.3 boutons (contour 1,5 px, principal et destructif rouges, `.pill-btn` à contour) ; 3.4 macros (pilule à contour, icône à l'encre, active = rouge plein) ; 3.5 modales (fermeture à contour, Éteindre rouge) ; 3.6 appui par inversion ; 3.7 `vin8` ; 3.8 Réglages (aligné à gauche sur 1100 px, titres de groupe, segments, interrupteurs).
- `web/tabs/settings.html` : accueil en deux groupes + 2 titres `hidden` (décision N18).

**Créé :** `docs/nothing/outils/verif_etape3.py` (captures `shots/e3-*.png`).

**Annuler l'étape 3 :** supprimer la section « ÉTAPE 3 » de `nothing-components.css` et restaurer `web/tabs/settings.html` depuis `archive/web_avant_nothing_etape3_2026-11-12/`.

**Vérifié :**
- `verif_etape3.py` : TOUT OK en sombre et en clair : Alimentation rouge et boutons ronds neutres ; macro à contour, active rouge, appui = encre sans scale ; notch rouge en lecture et neutre au repos ; feuille Alimentation (seul Éteindre rouge) ; `vin8` sur Setup, absent d'Automobile ; titres « Apparence / Interface » en Space Mono capitales, Réglages aligné à gauche, groupes 3 + 2 ; interrupteurs (actif encre + bouton rouge, repos contour) ; bouton principal rouge, « Retour » à contour ; **cibles ≥ 76 px et texte ≥ 20 px** sur l'accueil de Réglages et Disposition ; aucune erreur JS. Retour Onyx : titres masqués.
- La config de test n'a pas de macro : deux pilules témoins sont injectées dans la grille pour contrôler les styles.
- `python tests/run_all.py` : **les 6 suites OK**. `verif_etape1.py` et `verif_etape2.py` toujours OK.
- `verif_styles_course.py` : Endurance 0 différence / 847 ; Cockpit 3 (marqueur GPS animé).

### Étape 4 — 2026-11-12 ✅ (validée)
**Sauvegarde :** `archive/web_avant_nothing_etape4_2026-11-12/` (`web/` + `tests/`).

**Modifiés :**
- `web/css/nothing-components.css` : section « ÉTAPE 4 » : 4.1 jauges (anneau masqué, libellé Space Mono, chiffre Doto 120 px, `.dotbar`, jauge chaude rouge ; feuille Détails et graphique à l'encre) ; 4.2 volumes (points éteints `::before` / allumés `::after` entre le chiffre et le bouton muet, muet = bouton rouge) ; 4.3 curseurs en points.
- `web/js/app-ui-system.js` : `.dotbar` dans `buildGauge`, `--p` à chaque mise à jour.
- `web/js/remote.js` : `--p` du curseur « Vitesse du curseur ».
- `web/js/onyx-settings.js` : `veilFill()` → `--p` du curseur « Voile de lisibilité ».

**Créé :** `docs/nothing/outils/verif_etape4.py` (captures `shots/e4-*.png` ; sur `e4-*-setup.png`, la première jauge est volontairement passée « chaude » par le script).

**Annuler l'étape 4 :** supprimer la section « ÉTAPE 4 » de `nothing-components.css` (les anneaux et volumes de l'étape 1 reviennent) ; les 3 ajouts JS sont sans effet sous Onyx, ou se restaurent depuis l'archive.

**Vérifié :**
- `verif_etape4.py` : TOUT OK en sombre et en clair : anneaux masqués, rangée de points 14 px, Doto 120 px, libellé Space Mono ; points allumés = pourcentage (`round()` reconnu par Edge) ; jauge chaude rouge ; 4 colonnes de volume à l'encre découpées selon `--v`, muet = points éteints + bouton rouge ; **pixels** : points rouges avant la poignée et aucun après, pour la vitesse du curseur (valeurs 6 et 2), le voile et le volume de la notch ; cibles ≥ 76 px et texte ≥ 20 px sur Système / Volume ; aucune erreur JS. Retour Onyx : anneaux visibles, rangée de points invisible.
- `python tests/run_all.py` : **les 6 suites OK**. `verif_etape1/2/3.py` toujours OK.
- `verif_styles_course.py` : Endurance 0 différence / 847 ; Cockpit 3 (marqueur GPS animé).

### Étape 5 — 2026-11-12 ✅ (validée)
**Sauvegarde :** `archive/web_avant_nothing_etape5_2026-11-12/` (`web/` + `tests/`).

**Modifié :** `web/css/nothing-components.css` : section « ÉTAPE 5 » : 5.1 cartes de jeu (jaquette plein cadre, voiles haut / bas, atténuation par voile, jeu en cours : liseré encre, badge et « Fermer » rouges, durée de session en Doto) ; 5.2 apps rapides (tuile unique, logo 60 px, pastille « ouverte » 22 px) ; 5.3 Setup > Apps ouvertes (tuile du logo, « Fermer » à contour). **Aucun fichier JS ni HTML touché.**

**Créé :** `docs/nothing/outils/verif_etape5.py` (captures `shots/e5-*.png` ; le jeu en cours, les apps ouvertes et la jaquette blanche sont simulés par le script).

**Annuler l'étape 5 :** supprimer la section « ÉTAPE 5 » de `nothing-components.css`.

**Vérifié :**
- `verif_etape5.py` : TOUT OK en sombre et en clair : 3 jaquettes réelles plein cadre sans `filter`, voiles haut + bas (+ atténuation par défaut, 2 couches en mode couleurs), nom blanc Doto au-dessus des voiles, aucun rouge sur les jaquettes ; **jaquette blanche : nom lisible 16,7:1 (repos) et 14,4:1 (jeu en cours)** ; jeu en cours : liseré encre 3 px, badge rouge Space Mono 20 px, « Fermer » rouge 76 px ; 5 apps avec logo réel, une seule tuile, pastille 22 px rouge non interactive seulement sur les apps ouvertes, noms ≥ 20 px ; Setup : logo sur tuile neutre, « Fermer » à contour ; aucune erreur JS. Retour Onyx : pas de pastille, voile Onyx d'origine.
- `python tests/run_all.py` : **les 6 suites OK**. `verif_etape1` à `verif_etape4` toujours OK.
- `verif_styles_course.py` : Endurance 0 différence / 847 ; Cockpit 3 (marqueur GPS animé).

### Étape 6 — 2026-11-12 ✅ (validée)
**Sauvegarde :** `archive/web_avant_nothing_etape6_2026-11-12/` (`web/` + `tests/`).

**Modifié :** `web/css/nothing-components.css` : section « ÉTAPE 6 » (heure Doto 300 px, date Space Mono 26 px capitales espacées, point rouge 18 px clignotant par paliers, coupé si animations réduites ; pilule « musique en cours » neutre à pastille rouge ; fond et texte du thème). **Aucun fichier JS ni HTML touché.**

**Créé :** `docs/nothing/outils/verif_etape6.py` (captures `shots/e6-*.png` ; la musique en cours est simulée).

**Annuler l'étape 6 :** supprimer la section « ÉTAPE 6 » de `nothing-components.css` (l'écran de veille Onyx revient).

**Vérifié :**
- `verif_etape6.py` : TOUT OK en sombre et en clair : désactivé par défaut ; aperçu : heure Doto 300 px, date Space Mono 26 px capitales, point rouge 18 px sans lueur dont l'opacité alterne (1 / 0,15), fond = fond du thème, musique en cours = pilule neutre + pastille rouge ; animations réduites → point fixe ; un toucher referme ; aucune erreur JS. Retour Onyx : horloge Onyx 360 px, pas de point.
- `python tests/run_all.py` : **les 6 suites OK** ; `verif_etape1/3/5` OK ; Endurance 0 différence / 847, Cockpit 3 (marqueur GPS animé).

### Étape 7 — 2026-11-12 ✅ (validée)
**Sauvegarde :** `archive/web_avant_nothing_etape7_2026-11-12/` (`web/` + `tests/`).

**Modifié :** `web/css/nothing-components.css` : section « ÉTAPE 7 » (7.1 Mon Flow, 7.2 Remote, 7.3 Fanatec, 7.4 recherche Deezer pleine hauteur, 7.5 Mon Flow lisible en clair, 7.6 texte du badge Remote). **Aucun fichier JS ni HTML touché.**

**Créé :** `docs/nothing/outils/verif_final.py` : audit des 6 onglets (Raccourcis, Setup, Deezer, Remote, Fanatec, Réglages) × 2 thèmes : cibles ≥ 76 px (avec zones élargies `::after`), texte ≥ 20 px, **contraste texte / fond ≥ 4,5:1** (≥ 3:1 dès 24 px), **relevé de tout élément rouge** hors liste autorisée (spec §3), aucun flou ni ombre animée, aucune erreur JS ; retour arrière complet (feuilles bloquées : aucune trace Nothing, 5 onglets sans erreur). Captures `shots/final-*.png`.
`verif_etape4.py` : colonnes de volume témoins si aucune app ne joue de son sur le PC au moment du test.

**Annuler l'étape 7 :** supprimer la section « ÉTAPE 7 » de `nothing-components.css`.

**Vérifié (bilan du portage) :**
- `verif_final.py` : **TOUT OK** (6 onglets × 2 thèmes + retour Onyx).
- `verif_etape1` à `verif_etape6` : **TOUT OK**.
- `python tests/run_all.py` : **les 6 suites OK**.
- `verif_styles_course.py` : Endurance **0 différence / 847 éléments** ; Cockpit 3 (marqueur GPS animé, sans rapport).
- Reste à faire hors de ce poste : test tactile réel sur la Galaxy Tab A8 (fluidité des transitions `vin8`, lisibilité au soleil).

---

## Bilan : retour arrière
- **Retour à Onyx immédiat :** retirer les 2 `<link>` `nothing-*.css` de `web/index.html`. Vérifié : éditeur de palette Onyx à 4 couleurs, palette Onyx d'origine, anneaux, écran de veille Onyx, aucune erreur JS.
- Les ajouts JS / HTML (palette à deux peaux, `--p`, `.dotbar`, titres de groupe `hidden`) sont sans effet visible sous Onyx.
- Effacement complet : restaurer `web/` depuis `archive/web_avant_nothing_2026-11-12/`.

### Réponses de l'utilisateur et corrections — 2026-11-12 ✅ (en attente de validation)
**Sauvegarde :** `archive/web_avant_nothing_reponses_2026-11-12/` (`web/` + `tests/`).

**Modifiés :**
- `web/css/nothing-components.css` : §1.2 (titre Doto, sans pastille), §1.5 (libellé de l'onglet actif visible), nouvelle section « CORRECTIONS — SETUP FIDÈLE À LA MAQUETTE » (C.1 apps ouvertes, C.2 réseau, C.3 volume).
- `web/js/onyx-settings.js` : `applyText()` (N29), migration blanc pur + rattrapage (N30).
- Tests et outils mis à jour : `tests/test_browser_tabs.py` (libellé visible sur l'actif, icône inactive #C7C7C7), `verif_etape1.py` (titre Doto), `verif_etape2.py` (blanc pur + test de rattrapage), `verif_etape5.py` (logo dans un disque, « ✕ » rond), `verif_final.py` (le libellé actif est mesuré sur la pastille rouge, élément frère).

**Annuler :** restaurer `web/css/nothing-components.css`, `web/js/onyx-settings.js` et les tests depuis `archive/web_avant_nothing_reponses_2026-11-12/`.

**Vérifié :** `python tests/run_all.py` : les 6 suites OK ; `verif_final.py` (6 onglets × 2 thèmes, contraste mesuré avec le texte dérivé de Principale 2) et `verif_etape1` à `verif_etape6` : TOUT OK ; Endurance 0 différence / 847, Cockpit 3 (marqueur GPS animé).

### Corrections de couleur (Setup / Remote) — 2026-11-12 ✅ (en attente de validation)
**Modifié :** `web/css/nothing-components.css` : C.1 (`.app-card` transparente) et nouvelle section « CORRECTIONS — REMOTE : BOUTONS DE LA MAQUETTE » (décision N32). Sauvegarde : celle des réponses (`archive/web_avant_nothing_reponses_2026-11-12/`).
**Annuler :** retirer la section Remote et remettre `background: var(--card)` dans C.1.
**Vérifié :** pixels identiques à la maquette (intérieur des rangées et des boutons = fond de page rgb(15, 15, 15), contour des boutons #F2F2F0) ; `verif_final.py`, `verif_etape3/5.py` et `python tests/run_all.py` (6 suites) OK.
**Suite (accord de l'utilisateur) :** pavé tactile de la maquette (décision N33). Sauvegarde `archive/web_avant_nothing_pave_2026-11-12/`. Fichiers : `web/tabs/remote.html` (bloc `.rt-touchpad__nt` masqué), `web/css/nothing-components.css` (fin de la section Remote). Annuler : supprimer le bloc et les règles `.rt-touchpad*` de la section Remote. Vérifié : `verif_final.py` et les 6 suites OK ; toucher au centre = le pavé ; sous Onyx, ancienne légende visible et bloc masqué.

---

## Chantier « Améliorations » (après le portage) — ouvert le 2026-11-12

Direction rappelée par l'utilisateur : Nothing OS sombre, épuré ; Principale 1 noir, Principale 2 blanc, un seul accent rouge rare
(états et actions) ; plat, filets fins, pilules contour, appui = inversion ; Doto (chiffres en points, et titres : N-Q2),
Space Mono (petits libellés), Outfit (interactif) ; points pour jauges / volumes / curseurs ; jaquettes et logos réels ; veille
minimale ; cibles ≥ 76 px, texte ≥ 20 px ; sombre prioritaire + clair ; pas de réorganisation d'onglets.

10 axes proposés, réponses de l'utilisateur :

| Axe | Sujet | Réponse | Ordre |
|---|---|---|---|
| A1 | Budget de rouge (≤ 2–3 zones par page) | **Oui**, et une app lancée peut être en rouge | 1 ✅ validé |
| A5 | Retour tactile (vibration à l'appui) | Oui | 2 ✅ validé |
| A2 | Échelle typographique fermée (5 tailles, Doto ≥ 44 px) | Oui | 3 ✅ validé |
| A3 | États vides / chargement / erreur en style Nothing (+ aperçu dans Réglages) | Oui | 4 ✅ validé |
| A6 | Lisibilité en un coup d'œil | Oui, **onglets principaux seulement** (pas Endurance / Cockpit / Automobile) | 5 ✅ validé |
| A7 | Une seule famille d'icônes, sans emoji | Oui | 6 ✅ validé |
| A8 | Système de mouvement (2 durées, 1 courbe, paliers) | Oui | 7 ✅ |
| A4 | Signaler les gestes cachés (appui long) | **Non** | — |
| A9 | Encadrer l'éditeur de palette | **Non** | — |
| A10 | Fusion des couches CSS / nettoyage | Oui, **après** tous les autres axes | 8 ✅ |

### A1 — Budget de rouge — 2026-11-12 ✅ (validé)
**Règle :** au plus 3 *zones* rouges visibles par page (une zone = un sens). Rouge pour : barre latérale (N-Q1), **lancé** (jeu en
cours : badge ; apps ouvertes : pastille ; point « jeu » de la notch), alertes (jauge chaude, muet, liaison Remote perdue),
actions destructives et bouton principal, remplissage des curseurs fins.
**Passés à l'encre :** icône Alimentation (l'action destructive est dans la feuille), pochette + égaliseur de la notch musique
(ambiance), macro active (un mode, pas un lancement ; maquette : « Mode course » blanc), « Fermer » du jeu en cours (contour blanc
sur voile, maquette v8.9 ; répond de fait à N-Q11), pastille des tuiles Wi-Fi / Bluetooth actives, bouton des interrupteurs
actifs (7 rouges sur Disposition auparavant), pastille de Mon Flow.
**Sauvegarde :** `archive/web_avant_ameliorations_A1_2026-11-12/`.
**Fichiers :** `web/css/nothing-components.css` (section « AMÉLIORATION A1 ») ; `verif_final.py` (liste rouge resserrée + compte des
zones par page + **pire cas simulé** : jeu lancé, apps ouvertes, macro active, musique, jauge chaude, muet) ; `verif_etape3/5.py`
alignés.
**Annuler :** supprimer la section A1 de la feuille.
**Vérifié :** pages au calme : 0 à 3 zones (Remote : barre, liaison, curseur) ; pire cas : Raccourcis 2 zones (barre, lancé),
Setup 3 (barre, jauge chaude, muet), sombre et clair ; aucun rouge hors liste ; `python tests/run_all.py` 6 suites OK ;
`verif_etape3` à `6` OK.

### A5 — Retour tactile — 2026-11-12 ✅ (validé)
**Comportement :** vibration de 10 ms à l'appui (`pointerdown`, capture, passif) sur tout élément interactif (boutons, liens, tuiles d'apps / jeux / macros / réseau, « ✕ », touches, notch) ; **[15, 60, 15] ms** pour les actions destructives et confirmations (`.btn--danger`, « Éteindre », Quitter le jeu, confirmations Raccourcis / Setup). Un seul retour par appui (60 ms d'écart minimum). **Jamais** : pavé tactile de Remote (geste continu), champs et curseurs (glisser), cases vides, éléments désactivés, **écrans de course** (Cockpit / Endurance / Automobile et plein écran, non modifiés). Réglage « **Vibration au toucher** » (Réglages > Disposition), activé par défaut, gardé dans `cockpitos.settings` (`hap`).
**Limite connue :** Chrome ignore `navigator.vibrate` tant que la page n'a jamais été touchée : le tout premier appui après chargement ne vibre pas. Les navigateurs sans vibration l'ignorent sans erreur. À ressentir sur la Tab A8 (intensité réglable en changeant les durées).
**Sauvegarde :** `archive/web_avant_ameliorations_A5_2026-11-12/`.
**Fichiers :** `web/js/onyx-settings.js` (`haptic()`, `hap` dans les réglages, interrupteur) ; `web/tabs/settings.html` (rangée « Vibration au toucher »). Créé : `docs/nothing/outils/verif_A5.py`.
**Annuler :** restaurer les deux fichiers depuis l'archive (ou couper l'interrupteur).
**Vérifié :** `verif_A5.py` TOUT OK (10 ms sur onglet / tuile / bouton Remote ; [15, 60, 15] sur « Éteindre » ; rien sur le fond, le pavé, le curseur, Endurance ; interrupteur coupé → plus rien, gardé au rechargement ; zone tactile ≥ 76 px ; aucune action n'atteint le PC) ; `verif_final.py`, `verif_etape3/6` et `python tests/run_all.py` (6 suites) OK.
**Incident :** pendant la première exécution de `verif_A5.py`, l'appui de test sur la tuile « Google Chrome » a réellement lancé Chrome sur le PC (seules les actions système étaient interceptées). Script corrigé (interception de `/shortcuts/launch/**`, vérifiée : 0 lancement), règle n° 8 ajoutée.

### A2 — Échelle typographique — 2026-11-12 ✅ (validé)
**Échelle (variables dans `nothing-tokens.css`) :**
- Doto (chiffres en points, titres), **jamais sous 48 px** : `--nt-num-veille` 300 (veille), `--nt-num-jauge` 120 (jauges), `--nt-num-titre` 56 (titres de page, nom du jeu en cours), `--nt-num` 48 (horloge du header, valeurs de volume et de Fanatec, noms de jeux, durée de session).
- Outfit / Space Mono : `--nt-fs-xl` 32 (titres de feuille, consigne du pavé, clavier hexadécimal), `--nt-fs-l` 24 (noms en liste, rangées), `--nt-fs-m` 22 (boutons, texte courant), `--nt-fs-s` 20 (libellés, aide ; minimum).
**Inventaire avant :** Doto en 7 tailles (300, 120, 56, 52, 48, 44, **36** : noms de jeux sous le seuil de lisibilité) ; Outfit / Space Mono en 9 (36, 32, 30, 28, 26, 24, 22, 20 + glyphes).
**Ramenés à l'échelle :** noms de jeux 36 → 48 ; durée de session 52 → 48 ; valeurs de volume et de Fanatec 44 → 48 ; « Muet » (Doto 26) → Space Mono 22 capitales (ce n'est pas un chiffre) ; titres de feuille (Alimentation 36, notch déployée 30, Réseau 28) → 32 ; unité « % » des jauges 30 → 24 ; date de la veille 26 → 24.
**Hors échelle restants :** uniquement des glyphes (♪ de la notch et de la pochette, ✕ du détail réseau, ⚡ de Mon Flow, + / − de Fanatec, 📦 de secours) : remplacés par de vraies icônes à l'axe A7.
**Sauvegarde :** `archive/web_avant_ameliorations_A2_2026-11-12/`.
**Fichiers :** `web/css/nothing-tokens.css` (variables), `web/css/nothing-components.css` (section « AMÉLIORATION A2 »). Créé : `docs/nothing/outils/inventaire_typo.py` (inventaire police × taille × graisse, 6 onglets + feuilles + notch + veille). `verif_final.py` refuse désormais toute taille hors échelle (glyphes seuls exclus) ; `verif_etape6.py` aligné (date 24 px).
**Annuler :** supprimer la section A2 de la feuille et le bloc de variables.
**Vérifié :** `verif_final.py` TOUT OK (échelle respectée sur 6 onglets × 2 thèmes) ; inventaire : plus aucune taille de texte hors échelle ; `python tests/run_all.py` 6 suites OK ; `verif_etape1` à `6` OK. Noms de jeux en 48 px : tiennent sur une ligne dans les cartes.

### A3 — États vides, chargement, erreur — 2026-11-12 ✅ (validé)
**Avant :** 4 styles différents (`.empty-state` texte seul ou avec icône, `.rc-status-msg` + anneau qui tourne, squelettes gris
qui scintillent, bandeau hors ligne avec ombre), textes de 13 à 19 px ; erreurs et états vides impossibles à distinguer ;
notification d'erreur en texte rouge ; un onglet dont le fragment ne se chargeait pas restait **vide sans explication**.
**Langage commun (couche Nothing) :**
- **Vide** : anneau de points (bordure pointillée 64 px, `--text-3`) + libellé Space Mono capitales 20 px.
- **Chargement** : trois points gris, un point encre qui avance d'un cran toutes les 400 ms (`transform` par paliers, plus d'anneau
  qui tourne). Limité aux messages `.rc-status-msg` : l'anneau de la notch (jeu en lancement) est laissé tel quel (axe A8).
- **Erreur** (`.is-error`, posée par le JS) : même anneau avec **pastille rouge** au centre (ou en haut à droite de l'icône
  Wi-Fi / Bluetooth) ; texte en `--text-2`, jamais rouge. Plusieurs erreurs sur une page = un seul sens « alerte » (une zone A1).
- **Squelettes** (Deezer) : trames de points (cartes, traits pointillés sans point coupé), respiration d'opacité 1,6 s.
- **Hors ligne** : carte plate à filet, pastille rouge qui clignote comme la veille, titre Space Mono 22, aide 20, « Réessayer » 76 px.
- **Notifications** : pilule plate à filet, Outfit 22 ; erreur = pastille rouge 14 px, texte en encre (rouge réservé aux états).
- **Onglet impossible à charger** (nouveau, `app.js` `showTabLoadError`) : état d'erreur « Onglet indisponible » + « Réessayer »
  qui relance le chargement. Jamais sur Cockpit / Endurance / Automobile.
- Animations coupées si « animations réduites ».
**Aperçu :** Réglages > groupe « Aide » > **Aperçu des états** : vide, chargement, erreur, squelette, hors ligne, et deux boutons
de notification (normale / erreur). Groupe et page masqués sous Onyx (rien n'est envoyé au PC).
**Sauvegarde :** `archive/web_avant_ameliorations_A3_2026-11-12/`.
**Fichiers :** `web/css/nothing-components.css` (section « AMÉLIORATION A3 ») ; `web/js/app-ui-system.js`, `app-ui-audio.js`,
`app-ui-network.js` (classe `is-error` sur les vraies pannes) ; `web/js/app.js` (`showTabLoadError`) ; `web/js/onyx-settings.js`
(boutons `data-toast`) ; `web/tabs/settings.html` (groupe « Aide », page `states`). Créé : `docs/nothing/outils/verif_A3.py`.
Alignés : `verif_etape3.py` (3 groupes dans Réglages), `tests/test_browser_ui.py` (pastille rouge du toast, squelettes Nothing).
**Annuler :** supprimer la section A3 de la feuille (les classes `is-error` et la page restent sans effet sous Onyx) ; pour tout
retirer, restaurer les fichiers depuis l'archive.
**Vérifié :** `verif_A3.py` TOUT OK, sombre et clair (6 échantillons, textes ≥ 20 px, point de chargement qui avance, rouge limité
aux 2 pastilles d'alerte, toast d'erreur à pastille, 3 erreurs Setup marquées, Wi-Fi indisponible, audio vide, hors ligne, onglet
Remote en échec puis rechargé par « Réessayer », animations réduites, retour Onyx) ; `verif_final.py`, `verif_etape1` à `6`,
`verif_A5.py` et `python tests/run_all.py` (6 suites) OK. Aucune classe concernée n'existe dans les écrans de course.

### A6 — Lisibilité en un coup d'œil — 2026-11-13 ✅ (validé)
**Périmètre :** onglets principaux seulement (Raccourcis, Setup, Deezer, Remote, Fanatec) ; Cockpit / Endurance / Automobile
non touchés (demande de l'utilisateur).
**Méthode :** `docs/nothing/outils/coup_doeil.py` simule un état riche (jeu en cours depuis 1 h 24, musique), capture chaque onglet
net et **flouté** (réduction à 1/5 + flou : vue à ~70 cm), et liste les 8 plus grands textes. Ce qui survit au flou = la vraie
hiérarchie.
**Constat :** les grands chiffres Doto (jauges 120, volumes 48, nom du jeu 56) survivent ; **aucun texte de 20–22 px ne survit**,
même contrasté. À 70 cm on lit des chiffres et des pastilles de couleur, pas des mots. Disparaissaient : la durée de session (blanc
sur jaquette claire), le nom des jauges (gris pâle 20 px), l'état de la liaison Remote et de la base Fanatec (pastilles 6–12 px).
**Information principale par onglet et changements :**
- **Raccourcis** — le jeu en cours et sa durée : voile sombre localisé dans le coin de la durée (radial, sans flou ni ombre).
- **Setup** — les trois jauges : nom 20 → 24 px, gris pâle → `--text-2` (on sait quel chiffre est le processeur).
- **Remote** — la liaison : pastille 10 → 18 px (comme la veille), texte 22 px ; rouge si perdue.
- **Fanatec** — la base : pastilles 12 → 18 px (liaison PC : 6 → 18 px), état « présent » à l'encre.
- **Deezer** — rien d'urgent à lire d'un regard (la musique en cours est dans la notch) : inchangé.
**Question ouverte :** N-Q13 (notch double : durée de session illisible hors Raccourcis).
**Sauvegarde :** `archive/web_avant_ameliorations_A6_2026-11-13/` (copie directe de `web/`).
**Fichiers :** `web/css/nothing-components.css` (section « AMÉLIORATION A6 »). Créés : `docs/nothing/outils/coup_doeil.py`,
`docs/nothing/outils/verif_A6.py`. Captures : `shots/a6-avant-*.png`, `shots/a6-apres-*.png` (+ `-flou`).
**Annuler :** supprimer la section A6 de la feuille.
**Vérifié :** `verif_A6.py` TOUT OK (sombre et clair ; aucune règle A6 ne vise les écrans de course) ; `verif_final.py`,
`verif_etape1` à `6`, `verif_A3.py`, `verif_A5.py` et `python tests/run_all.py` (6 suites) OK.

### A7 — Une seule famille d'icônes, sans emoji — 2026-11-13 ✅ (validé)
**Avant :** 4 sources mélangées : jeu d'icônes Onyx `#i-*` (trait 1,6), SVG de Remote / Raccourcis (2 à 2,5), du réseau (1,7) ;
emojis (mixeur : 🎵 🎧 🌐 🍊 💬 🔊 ; serveur : 📦 et autres pour les apps ouvertes ; ⚡ de Mon Flow recoloré par text-shadow ;
⚠️ du bandeau Deezer ; ✋ du pavé ; 🎵 / ▶ dans des textes) ; glyphes de police (♪ ✕ − + ◄ ▲ ▼ ► ⌫) dont la forme dépendait
de la police.
**Maintenant :**
- Toutes les icônes viennent du jeu `#i-*` d'`index.html`, complété de 5 dessins dans le même style : `i-app` (icône de secours),
  `i-alert`, `i-backspace`, `i-up`, `i-down`.
- **Épaisseur de trait unique 1,75** (grille 24) pour toutes les icônes au trait des onglets principaux, du header, de la notch,
  des feuilles et du détail Réseau (règle CSS : l'attribut `stroke-width` des SVG en ligne est écrasé).
- **Une seule icône de secours** (`#i-app`, rond dans un carré arrondi) pour toute app sans logo : `renderAppIcon` (`app-core.js`)
  ignore désormais l'emoji envoyé par le serveur (`process_monitor.py` non modifié) ; `audioAppFallbackIcon` ne renvoie plus rien.
- Glyphes remplacés : ♪ (notch, sur-menu, pochettes Deezer) → `i-music` ; ✕ (recherche Deezer, détail Réseau) → `i-close` ;
  ⚡ → `i-bolt` (pastille neutre A1, éclair encre) ; ⚠️ → `i-alert` rouge ; ✋ → `i-remote` ; − / + de Fanatec → `i-minus` / `i-plus` ;
  ◄ ▲ ▼ ► ⌫ du clavier de Remote et ⌫ du clavier hexadécimal → `i-back` / `i-up` / `i-down` / `i-chev` / `i-backspace`
  (noms accessibles conservés) ; « 🎵 Deezer Desktop » et « ▶ … lancé » → texte seul.
- **Gardés** : les vrais logos (apps, jeux) ; les caractères des touches du clavier (« + » de la touche « = », etc.) et les flèches
  ↓ ↑ du débit réseau, qui sont du texte, pas des icônes.
**Portée hors Nothing :** les remplacements HTML / JS valent aussi sous Onyx (icônes au trait au lieu d'emojis) ; seuls les tailles
et l'épaisseur unique sont dans la couche Nothing.
**Sauvegarde :** `archive/web_avant_ameliorations_A7_2026-11-13/` (copie directe de `web/`).
**Fichiers :** `web/index.html` (5 symboles, pochettes de la notch) ; `web/js/app-core.js`, `app-ui-audio.js`, `app-ui-core.js`,
`app-ui-deezer.js`, `app-ws.js`, `onyx-settings.js` ; `web/tabs/deezer.html`, `fanatec.html`, `remote.html`, `setup.html` ;
`web/css/nothing-components.css` (section « AMÉLIORATION A7 »). Créé : `docs/nothing/outils/verif_A7.py`.
**Annuler :** restaurer les fichiers depuis l'archive (supprimer seulement la section CSS garde les icônes avec les épaisseurs
d'origine).
**Vérifié :** `verif_A7.py` TOUT OK, sombre et clair (aucun emoji ni glyphe-icône visible sur les 5 onglets, la notch, le détail
Réseau, le clavier de Remote ; épaisseur unique 1,75 sur 86 icônes ; icône de secours sur une app audio et une app ouverte sans
logo, emoji 📦 du serveur ignoré ; logos réels présents) ; `verif_final.py`, `verif_etape1` à `6`, `verif_A3/A5/A6.py` et
`python tests/run_all.py` (6 suites) OK ; `verif_styles_course.py` : Endurance 0 différence, Cockpit 3 (marqueur GPS animé, comme avant).

### A8 — Système de mouvement — 2026-11-13 ✅ (validé)
**Inventaire avant** (`docs/nothing/outils/inventaire_mouvement.py`, valeurs réellement appliquées, élément par élément) :
12 durées de transition (90, 150, 160, 170, 180, 200, 220, 280, 300, 320, 340, 380 ms), 8 courbes (`ease` et 7 `cubic-bezier`,
dont un **rebond** sur la barre latérale), un anneau qui tourne en continu (notch « jeu en lancement »), des squelettes qui
respirent en 1,6 s, des entrées en 150 et 200 ms.
**Système (variables dans `nothing-tokens.css`) :**
- `--nt-t-court` **120 ms** : retour d'appui, couleur, interrupteur, pastille, changement d'onglet.
- `--nt-t-long` **240 ms** : ce qui entre, sort ou se déplace (feuilles, notch et son menu, détail Réseau, feuilles Deezer,
  notifications, glissement des pages de jeux / d'apps, indicateur et barre latérale, atténuation hors ligne).
- `--nt-courbe` **cubic-bezier(.2, 0, 0, 1)** : une seule courbe, sortie franche, sans rebond.
- `--nt-cycle` **1,2 s en paliers** (`steps`) pour toute attente : point de chargement (3 crans), squelettes (3 paliers),
  anneau de la notch devenu un **anneau de points qui avance par crans** (8). Seul le clignotement d'alerte (veille, hors
  ligne) garde sa seconde, validée en N-Q12.
- Animations réduites : les deux durées tombent à 0 ; plus aucune attente animée.
**Mise en œuvre :** courbe posée sur toutes les transitions des zones principales (`:where`, spécificité nulle) ; durées
posées par liste explicite d'éléments (une règle universelle aurait fait animer des éléments sans transition) ; deux boutons
Deezer déclarés en `!important` par Onyx traités à part. Opacité et translation seulement (Tab A8).
**Sauvegarde :** `archive/web_avant_ameliorations_A8_2026-11-13/` (copie directe de `web/`).
**Fichiers :** `web/css/nothing-tokens.css` (variables A8), `web/css/nothing-components.css` (section « AMÉLIORATION A8 »).
Créés : `docs/nothing/outils/inventaire_mouvement.py`, `docs/nothing/outils/verif_A8.py`.
**Annuler :** supprimer la section A8 et le bloc de variables.
**Vérifié :** inventaire après : 235 transitions à 120 ms et 23 à 240 ms, toutes sur la même courbe ; animations : entrées
120 / 240 ms, attente 1,2 s en paliers, alerte 1 s ; `verif_A8.py` TOUT OK, sombre et clair (feuille Alimentation 240 ms et
refermée sans rien bloquer, animations réduites = rien ne bouge) ; `verif_final.py`, `verif_etape1` à `6`, `verif_A3/A5/A6/A7.py`
et `python tests/run_all.py` (6 suites) OK ; `verif_styles_course.py` : Endurance 0 différence, Cockpit 3 (marqueur GPS animé).
**À ressentir sur la Tab A8 :** fluidité des 240 ms et rythme des paliers (réglables par les 4 variables).

### A10 — Nettoyage des couches CSS — 2026-11-13 ✅ (validé)
**Principe :** retirer tout ce qui ne sert plus **sans changer un seul pixel**, et garder l'architecture en couches (retour Onyx
= retirer les 2 `<link>` Nothing). La fusion complète des couches n'est pas faite (question N-Q14).
**Audit** (`docs/nothing/outils/audit_css.py`, rapport ; `--appliquer` pour retirer), 4 sortes de poids mort :
1. **90 règles mortes** : chaque sélecteur cite une classe / un id absent de tout le HTML, JS et Python (préfixes construits en JS
   respectés). Ex. : anciennes cartes Fanatec « bientôt » (`.fz-card…`, en double dans `fanatec.css` et Onyx), tuiles d'actions
   `.rc-action-tile…`, ancien lecteur Deezer `.dz-media…`, classes de verre d'avant Onyx (`.glass`, `.pebble`, `.capsule-btn`,
   `.seg-btn`), colonnes Setup d'avant la refonte (`.setup-col-*`, `.sys-graph`).
2. **632 déclarations écrasées** : même sélecteur exact, même contexte `@media`, même propriété redéclarée plus loin avec une
   importance au moins égale. Base permanente (anciennes feuilles + Onyx) et couche Nothing traitées **séparément** : une
   déclaration Onyx n'est jamais retirée parce que Nothing la remplace (sinon le retour Onyx changerait). Ex. : tout le `:root`
   de `design-tokens.css` redéfini par Onyx ; 23 doublons internes à Nothing (étapes 3–5 réécrites par A1, A2, A6, A7, A8).
3. **Variables CSS jamais lues** (75 au premier passage, puis celles que seules les déclarations retirées lisaient ;
   audit rejoué jusqu'à 0) : `--glass-*`, `--tile-*`, jetons de maquette `--cA…--on-ink`, `--ox-gap-*`, `--nt-dur` /
   `--nt-ease` (remplacées par A8)…
4. **7 `@keyframes`** de `style.css` : 6 jamais utilisées (`flashRed`, `pulseRedGlow`…, vérifié aussi côté JS) et
   `notch-game-pulse` redéfinie par Onyx.
Puis passage d'espaces seulement (règles vidées, lignes vides en série). Fins de ligne CRLF conservées.
**Bilan :** 11 081 → 10 061 lignes, 431 → 394 Ko (−8,5 %) sur 11 feuilles ; l'audit ne trouve plus rien.
**Jamais touchées :** `dashboard.css`, `endurance*.css`, `automobile.css` (identiques octet pour octet) ; ni HTML ni JS.
**Sauvegarde :** `archive/web_avant_ameliorations_A10_2026-11-13/` (copie directe de `web/`).
**Fichiers :** `web/css/` : `design-tokens.css`, `style.css`, `shortcuts.css`, `setup.css`, `deezer.css`, `remote.css`,
`fanatec.css`, `onyx-tokens.css`, `onyx-components.css`, `nothing-tokens.css`, `nothing-components.css`.
Créés : `docs/nothing/outils/audit_css.py`, `docs/nothing/outils/verif_A10.py`.
**Annuler :** recopier `archive/web_avant_ameliorations_A10_2026-11-13/web/css/*.css` dans `web/css/`.
**Vérifié :** `verif_A10.py` (styles calculés de chaque élément, `::before` / `::after` compris, comparés aux feuilles d'avant
servies à la volée ; 22 vues : 6 onglets, Automobile, Cockpit, Endurance, Réglages et ses 5 pages, menu de la notch, feuille
Alimentation, détail Réseau, clavier Remote, veille, hors ligne, notification, jeu en cours ; peaux Nothing **et** Onyx, sombre
et clair ; bruit des données en direct écarté) : **0 différence** partout. `verif_final.py`, `verif_etape1` à `6`, `verif_A3/A5/A6/A7/A8.py` et `python tests/run_all.py` (6 suites) OK, sauf deux contrôles qui dépendent de l'état réel du PC et échouent **aussi avec les feuilles d'avant** : `verif_etape5` « pastille ouverte » en clair (aucune app rapide ouverte à cet instant) et, par intermittence, `verif_A3` Setup (la liste d'apps en direct écrase l'erreur simulée) ; `verif_styles_course.py` : Endurance 0 différence, Cockpit 3 (marqueur GPS animé, comme avant).
**Limite :** les états `:active` (appui) ne sont pas capturés par l'empreinte ; ils ne sont touchés que par la règle
« même sélecteur exact, redéclaré plus loin », neutre par construction.

---

## Chantier « Fusion » : ne garder que le design Nothing (réponse N-Q14, 2026-11-13)
**Demande :** « le seul design que je garde est le Nothing OS, tu peux retirer tout le reste (donc Onyx et autre) ».
**Contrainte permanente :** écrans de course (`dashboard.css`, `endurance*.css`, `automobile.css`, `endurance.js`, leurs onglets)
jamais modifiés, rendu identique prouvé.
**Note :** `onyx-shell.js`, `onyx-settings.js`, `onyx-fanatec.js` ne sont pas « le design Onyx » : ce sont la coque, les Réglages et
l'onglet Fanatec de l'app, dont Nothing se sert ; seules leurs branches propres à la peau Onyx disparaissent (F2).

| Phase | Contenu | État |
|---|---|---|
| F1 | Feuille unique : `fonts.css` + `nothing.css` (12 anciennes feuilles fusionnées dans leur ordre), retour Onyx supprimé, poids mort des anciennes couches retiré ; outils et tests adaptés | ✅ en attente de validation |
| F2 | HTML / JS : branches Onyx retirées (drapeau `NT` / `--nt-skin`, palettes Onyx à 4 couleurs et migration `o4`, commentaires) ; fichiers JS renommés | ✅ 2026-11-17 (éléments `hidden` révélés par la CSS : gardés tels quels) |
| F3 | Nettoyage profond (déclarations qui ne gagnent jamais dans la cascade réelle, `!important` devenus inutiles) et rangement de `nothing.css` par zone | partiel 2026-11-17 : jeton `--accent-onyx` → `--accent-ink`, `.rc-grid--onyx` → `.rc-grid--stack`, bandeaux et commentaires Onyx réécrits ; reste le rangement par zone et les `!important` (nécessite un outil de comparaison de rendu, perdu) |
| F4 | Documents et fichiers : `docs/onyx/`, `CLAUDE.md`, commentaires | ✅ 2026-11-17 (`docs/onyx/` déplacé dans `archive/docs_onyx_2026-11-17/`) |

### F1 — Feuille unique — 2026-11-13 ✅ (en attente de validation)
**Avant :** 18 feuilles chargées (socle d'origine, 6 feuilles d'onglets, 4 de course, 4 Onyx, 2 Nothing, 2 de polices).
**Après :** 6 feuilles : `fonts.css` (ex-`fonts.css` + `onyx-fonts.css`), **`nothing.css`** (ex-`design-tokens`, `style`, `shortcuts`,
`setup`, `deezer`, `remote`, `fanatec`, `onyx-tokens`, `onyx-components`, `onyx-settings`, `nothing-tokens`, `nothing-components`,
mises bout à bout dans leur ordre de chargement d'origine, chaque ancien fichier repéré par un bandeau `━━ ex-<nom> ━━`), puis les
4 feuilles de course inchangées, désormais chargées **après** `nothing.css` (empreinte : aucune différence).
**Retour Onyx :** n'existe plus (les 2 `<link>` Nothing ont disparu avec la fusion).
**Nettoyage :** `audit_css.py` passe à un seul groupe (plus de couche Onyx à protéger) : **289 déclarations Onyx** redéclarées par
Nothing avec le même sélecteur retirées, puis 11 variables qu'elles seules lisaient.
**Outils :** `verif_A10.py` compare maintenant à une sauvegarde de `web/` quel que soit le nombre de feuilles (la page de référence
reçoit toutes les anciennes feuilles bout à bout à la place de la première ; réécrire l'`index.html` servi ne marche pas : un
document fourni par Playwright n'a plus le droit d'ouvrir la WebSocket vers 127.0.0.1). Contrôles « retour Onyx » retirés de
`verif_final`, `verif_etape1` à `6`, `verif_A3` ; `verif_A6/A7/A8` lisent `nothing.css` ; `verif_styles_course.py` supprimé
(il bloquait `nothing-*.css` ; `verif_A10.py` compare Cockpit, Endurance et Automobile à la sauvegarde). Tests :
`test_server_perf.py` et `audit/test_auth_matrix.py` demandent `/css/nothing.css` au lieu de `/css/style.css`.
**Sauvegarde :** `archive/avant_fusion_F1_2026-11-13/` (`web/`, outils, tests, journal, `CLAUDE.md`).
**Annuler :** recopier `web/`, `docs/nothing/outils/` et `tests/*.py` depuis cette sauvegarde (et `tests/audit/test_auth_matrix.py`
: remettre `/css/style.css`).
**Vérifié :** (texte provisoire jamais complété ; contrôles refaits le 2026-11-17, voir « Revue de conformité et nettoyage »).

---

## Revue de conformité à la maquette et nettoyage — 2026-11-17 ✅
**Revue :** app comparée à la maquette (Raccourcis, Setup, Deezer, Remote, Fanatec, Réglages, veille ; sombre et clair). Conforme. Écarts voulus confirmés par l'utilisateur : pastille de nav rouge (N-Q1), ordre Alimentation / Réglages (N-Q8), tuiles Wi-Fi / Bluetooth à icône encre (A1) ; la grande carte de jeu n'apparaît que si le jeu est lancé. Rayons : maquette et app sont identiques (32 / 24 / 16 px, valeurs calculées sur `#app` ; les 44 / 32 / 22 de la source sont écrasés).
**Défaut corrigé :** thème clair, Réglages > Thème : le choix actif n'avait pas de fond plein (règle `:root[data-theme="light"] .rgx-seg__b` plus spécifique que `.rgx-seg__b.on`) → ajout de la variante `.on` en clair.
**Nettoyage (demande : « Nothing seul design ») — sauvegarde `archive/avant_nettoyage_F2_2026-11-17/` (`web/`, `tests/`, `CLAUDE.md`, journal) :**
- `settings.js` (ex-`onyx-settings.js`) : peau Onyx supprimée (palettes à 4 couleurs, drapeau `NT`, migration `toNothing` / `o4`, `viewPal`, branches). Clés de stockage inchangées (`nPalId` / `nPal`, `cockpitos.pals`). **Conséquence :** une palette perso Onyx jamais migrée (pas ouverte depuis le 2026-11-12) ne le serait plus.
- Renommages : `onyx-shell.js` → `shell.js`, `onyx-fanatec.js` → `fanatec-tab.js` ; `OnyxSettings` → `CockpitSettings`, `OnyxFanatec` → `FanatecPage`, `OnyxConfirm` → `CockpitConfirm` ; `#onyx-sprite` → `#icon-sprite` ; jeton CSS `--accent-onyx` → `--accent-ink`.
- Commentaires JS / HTML / CSS / tests réécrits sans référence à Onyx ; `docs/onyx/` déplacé dans `archive/`. `CLAUDE.md` mis à jour.
- Préfixes `ox-` / `rgx-` / `fzx-` conservés (historiques).
**Outils :** Playwright installé sur ce PC (`pip install -r tests/requirements-dev.txt`). Les scripts `docs/nothing/outils/verif_*.py` n'existent plus (dossier vide).
**Vérifié :** `PYTHONUTF8=1 python tests/run_all.py` : game_detect, server_perf, server_reliability, browser_tabs, browser_ui OK. **`test_browser_reliability.py` échoue avant et après le nettoyage** (mode hors ligne jamais déclenché après l'arrêt du serveur de test : `is-offline` absent après 4 s ; les 15 premiers contrôles passent) : cause non élucidée, probablement propre à ce PC (détection de coupure WebSocket) ; à vérifier sur un autre poste. Page chargée sans erreur JS (API globales présentes, 6 feuilles CSS).
**Annuler :** recopier `web/`, `tests/`, `CLAUDE.md` depuis `archive/avant_nettoyage_F2_2026-11-17/` et remettre `docs/onyx/`.

---

## Deezer : navigation par pages de la maquette + outils de vérification recréés — 2026-11-17 ✅
**Demande :** appliquer à l'app le fonctionnement Deezer de la maquette (sous-menus de playlist) et recréer l'outil de test perdu.
**Modèle de la maquette :** accueil → résultats → détail (playlist / album) → lecteur plein écran ; un bouton « Retour » dans le header et le titre de la sous-vue (« Résultats », « Playlist », « Lecture »…) ; recherche et filtres masqués dans le détail et le lecteur ; le lecteur s'ouvre par la pochette du menu de la notch ou par « Lecture ».
**Mis en place :**
- Les feuilles coulissantes (morceaux, albums d'un artiste) deviennent des **pages pleines** : une seule vue Deezer à la fois (`showView`), plus de voile ni de fil d'Ariane (masqués ; la pile `State.breadcrumb` sert toujours à « Retour »).
- Détail : pochette 480 px à gauche, titre, méta et bouton « Lecture » (lance toute la playlist **et ouvre le lecteur**), liste des titres à droite. Page artiste : portrait puis grille d'albums.
- Résultats : titres sur 2 colonnes ; artistes / albums / playlists en grille de pochettes 230 px (selon `data-filter` posé sur `#dz-search-results`).
- Lecteur plein écran (`#view-player`, ids `dzp-*`) : pochette 600 px, titre, artiste, album, barre de progression tactile (glisser = `Media.seek`), mélange / précédent / lecture / suivant / répétition (mêmes commandes que le menu de la notch), « À suivre » = prochains titres de la file de l'app (masqué sans file).
- Header : bouton `#header-back` (rond, contour, 76 px), titre de la sous-vue ; revient au titre de l'onglet en le quittant. Retour depuis le détail vers l'accueil avec une recherche saisie = retour aux résultats.
- Pochette du menu de la notch (`#notchmenu-cover-box`) : ouvre le lecteur dans l'onglet Deezer (charge l'onglet si besoin, `State.pendingPlayerView`).
- **Écart avec la maquette :** pas de filtre « Tout » ni « Podcasts », pas de bouton « favori » ni « aléatoire » dans le détail (l'app n'a ni recherche multi-types, ni API de favoris) ; le titre de la sous-vue « Lecture » est raccourci (« Lecture en cours » ne tient pas à côté de la notch) ; titre du lecteur en Outfit 56 px (hors échelle A2, comme la maquette).
**Fichiers :** `web/index.html` (bouton retour), `web/tabs/deezer.html` (vue lecteur), `web/js/app-navigation.js`, `app-ui-core.js`, `app-ui-deezer.js`, `app.js`, `notch-menu.js`, `web/css/nothing.css` (section « DEEZER — NAVIGATION PAR PAGES », en fin de feuille). Sauvegarde : `archive/avant_deezer_maquette_2026-11-17/`.
**Annuler :** restaurer `web/` depuis cette sauvegarde.
**Outils recréés (`docs/nothing/outils/`)**, tous lancent un serveur de test sur le port 8799 et pilotent Edge ; actions PC interceptées (règle n° 8) ; lancer avec `PYTHONUTF8=1 python docs/nothing/outils/<outil>.py` :
- `_base.py` : session de test commune (page 1920×1200, thème changé comme l'utilisateur via Réglages, injection de messages serveur, captures dans `shots/`).
- `verif_deezer.py` : 35 contrôles × 2 thèmes sur la navigation ci-dessus (titres, bouton retour, vues masquées, tailles, lecteur, retours successifs, pochette de la notch, aucune erreur JS, aucune action PC) + captures `shots/dz-*.png`.
- `verif_final.py` : audit compact des 6 onglets × 2 thèmes (flou et ombres : échec ; cibles < 76 px, textes < 20 px, contrastes : rapport, ou échec avec `--strict`).
Les anciens `verif_etape*.py`, `verif_A*.py` et les outils d'inventaire / de comparaison de rendu ne sont pas recréés.
**Constats de `verif_final.py` (non corrigés) :** en clair, « Connecté » (Setup) et « PC CONNECTÉ » (Remote) à 3,9:1 (vert) ; le nom du jeu sur jaquette est signalé à 1,4:1 par l'outil, qui ne voit pas l'image (faux positif : voile sombre sous le nom, voir N23) ; « Fermer » à 0 px dans Setup est voulu (nom accessible, N31).
**Corrigé au passage :** lueur verte sur le point de statut « Connexion au PC » de Fanatec (spec §1 : aucune lueur).
**Vérifié :** `verif_deezer.py` TOUT OK (sombre et clair, stable sur 3 exécutions) ; `verif_final.py` TOUT OK ; `tests/run_all.py` : mêmes résultats qu'avant (5 suites OK, `test_browser_reliability.py` en échec comme avant, cf. entrée précédente).

---

## Liste de fonctions (`docs/Liste de fonction à ajouté dans l'app.txt`) — suivi
Méthode : un lot à la fois, sauvegarde, tests, accord avant le suivant. Réponses de l'utilisateur (2026-11-17) : point 2 = le premier volume est le volume Windows, fixe, les autres par pages de 3 ; point 3 = temps entre ouverture de session et serveur prêt ; point 5 = grille 2×4 de Setup (compagnon) à comparer à la grille 1×8 de Raccourcis (app), à rendre plus lisible dans le compagnon ; point 7 = bandeau seulement sur l'onglet Deezer ; point 8 = pas de commandes média (déjà présentes), trouver autre chose.

| Lot | Points | État |
|---|---|---|
| A | 1 Wi-Fi désactivé, 4 onglet Performance retiré, 6 pochette de la notch → lecteur, 7 bandeau mini-lecteur | ✅ 2026-11-17, validé le 2026-11-18 |
| B | 2 volumes (Windows fixe + pages de 3), 8 colonne de droite de Remote | ✅ 2026-11-18, validé le 2026-11-18 |
| C | 3 « Démarrer avec Windows » (compagnon + serveur, démarrage plus rapide), 5 grille des apps du compagnon | ✅ 2026-11-18, validé le 2026-11-18 (à essayer au prochain redémarrage de session) |

### Lot A — 2026-11-17 ✅ (en attente de validation)
**Sauvegarde :** `archive/avant_liste_lotA_2026-11-17/` (`web/`, `tests/`, `companion_app/`).
- **1 — Wi-Fi :** tuile grisée (`is-disabled`, `aria-disabled`), un toucher affiche « Le Wi-Fi sera disponible dans une prochaine version. », plus d'appui long vers le sur-menu depuis cette tuile, aucune commande `wifi.command` envoyée. Réactiver : `WIFI_DISABLED = false` dans `web/js/app-ui-network.js`.
- **4 — Compagnon :** onglet Performance retiré de `companion_app/app.py`, `companion_app/tabs/performance_tab.py` supprimé (copie dans l'archive).
- **6 — Pochette de la notch :** déjà réalisée avec la navigation Deezer (lecteur plein écran avec « À suivre ») ; revérifiée.
- **7 — Bandeau mini-lecteur :** `#dz-mini` au bas de l'onglet Deezer (pochette, titre, artiste, lecture / pause, flèche) ; toucher le bandeau ouvre le lecteur, le bouton rond agit sur la lecture ; absent des autres onglets et du lecteur plein écran. Fichiers : `web/tabs/deezer.html`, `web/js/app-ui-core.js`, `notch-menu.js`, `web/css/nothing.css` (section « Liste de fonctions, lot A »).
**Corrigé au passage :** pochettes des résultats Deezer écrasées à 202 px de haut quand la place manquait (`flex: none`).
**Outil :** `docs/nothing/outils/verif_lotA.py` (Wi-Fi, onglets du compagnon, mini-lecteur, pochette de la notch ; sombre et clair).
**Annuler :** restaurer `web/` et `companion_app/` depuis la sauvegarde.
**Vérifié :** `verif_lotA.py`, `verif_deezer.py` et `verif_final.py` TOUT OK ; `tests/run_all.py` : mêmes résultats qu'avant (5 suites OK, `test_browser_reliability.py` en échec comme avant). Le compagnon (Tkinter) n'a pas été lancé : seul le source a été contrôlé.

### Lot B — 2026-11-18 ✅ (en attente de validation)
**Sauvegarde :** `archive/avant_liste_lotB_2026-11-18/` (`web/`, `tests/`). Le lot touche aussi `services/remote_input.py` (non sauvegardé : deux `elif` ajoutés).
- **2 — Volumes (Setup) :** colonne « Windows » (volume principal du PC, icône écran) toujours en tête et fixe ; les applications suivent **par pages de 3** avec des points de pagination (masqués s'il n'y a qu'une page ; zone de toucher 76 px). La page courante est gardée aux mises à jour et ramenée dans les bornes si des applis disparaissent. Réglage et muet de la colonne Windows : mêmes fonctions que le menu de la notch (`setAppVolume`, `setAppVolumeCommit`, `toggleAppMute('master')`). Le geste au doigt est extrait dans `attachColumnDrag`. Fichiers : `web/js/app-ui-audio.js`, `web/tabs/setup.html`, `web/css/nothing.css`.
- **8 — Remote :** colonne de droite = Clic gauche, Clic droit, 4 raccourcis clavier (**Copier** Ctrl+C, **Coller** Ctrl+V, **Capture d'écran**, **Fermer la fenêtre**, ces deux derniers déplacés depuis la feuille clavier) et la vitesse du curseur. Retirés : Double clic, Clic molette, boutons de défilement Haut / Bas. **Le pavé tactile garde curseur, clic gauche (toucher) et défilement (2 doigts) ; l'appui long ne fait plus de clic droit** (lecture de la parenthèse de la liste ; pour le rétablir : remettre le `setTimeout` de `remote.js` qui envoyait `mouse.click` / `right`). Serveur : `copy` et `paste` ajoutés à `run_shortcut`. Fichiers : `web/tabs/remote.html`, `web/js/remote.js`, `services/remote_input.py`, `web/css/nothing.css`.
**Annuler :** restaurer `web/` depuis la sauvegarde ; retirer les deux `elif` de `run_shortcut`.
**Outil :** `docs/nothing/outils/verif_lotB.py` (pages de volumes, Windows en tête, envois, colonne Remote, appui long sans clic droit ; sombre et clair).
**Vérifié :** `verif_lotB`, `verif_lotA`, `verif_deezer`, `verif_final` TOUT OK ; `tests/run_all.py` comme avant (5 suites OK, `test_browser_reliability.py` en échec comme avant).

### ⚠ Incident du 2026-11-18 — commandes Remote réellement envoyées au PC par un essai
Pendant la mise au point de `verif_lotB.py` (2 exécutions, ~00:05), la page de test était connectée au WebSocket `/ws/remote` du serveur de test, où `pynput` est actif : les touches simulées par l'outil (**Copier, Coller, Capture d'écran = Win+Maj+S, Fermer la fenêtre = Alt+F4**, puis un clic droit) ont donc très probablement été **exécutées sur le PC** (le client Remote reste connecté ~2 s dans `tests/.output/server.log`). Effet exact inconnu (fenêtre active fermée ? outil de capture ouvert ?). Correctif : `_base.py` intercepte désormais `/ws/remote` (`page.route_web_socket`, sans jamais joindre le serveur) et consigne les messages dans `s.remote_sent` ; le journal du serveur ne montre plus de connexion Remote pendant les exécutions suivantes. Règle n° 8 bis ajoutée.

### Lot C — 2026-11-18 ✅ (en attente de validation ; compagnon non lancé en réel)
**Sauvegarde :** `archive/avant_liste_lotC_2026-11-18/` (`companion_app/`, `tests/`, `Lancer Cockpit OS.bat`, `main.py`).
- **3 — Démarrer avec Windows (compagnon + serveur) :** le raccourci du dossier Démarrage lance maintenant `companion_app/main.py --startup`, fenêtre réduite. Avec `--startup`, `main.py` du compagnon **démarre le serveur tout de suite, avant de charger l'interface** (import léger : seulement `ServerController`), puis la fenêtre reste cachée dans le tray (« Afficher » la rouvre). Un lancement manuel du compagnon ne démarre pas le serveur. Mesures sur ce PC : serveur prêt ≈ 1,7 s après son lancement, interface du compagnon ≈ 0,6 s d'imports (les deux se chargent désormais en parallèle ; avant, il fallait ouvrir le compagnon puis cliquer « Lancer »). `reclaim_external_instance` ne ferme plus l'instance que le contrôleur vient de lancer. Le libellé devient « Lancer avec Windows — Compagnon et serveur démarrent ensemble, en arrière-plan ». Un raccourci existant sans `--startup` est détecté (`is_outdated`) et **recréé automatiquement au prochain lancement du compagnon** (même emplacement). Non fait : le délai de démarrage que Windows impose lui-même aux applications de démarrage (réglage système `StartupDelayInMSec`, hors périmètre).
- **5 — Apps du compagnon :** onglet « Apps & Jeux » : la grille 4×2 devient **une ligne de 8 cases** (`APPS_GRID_COLS = 8`), comme l'onglet Raccourcis de la tablette ; cases 96 px, nom sur 2 lignes, « Glisser ici » ; titre « Apps — ligne de l'onglet Raccourcis (de gauche à droite) ». L'emplacement n est à la colonne n (même ordre que la tablette) ; glisser-déposer et suppression inchangés.
**Fichiers :** `companion_app/main.py`, `app.py`, `startup_shortcut.py`, `server_control.py`, `tabs/server_tab.py`, `tabs/apps_games_tab.py`.
**Annuler :** restaurer `companion_app/` depuis la sauvegarde ; supprimer le raccourci recréé (`shell:startup`) ou le décocher dans l'onglet Serveur.
**Outil :** `docs/nothing/outils/verif_lotC.py` — sans toucher au système réel : dossier Démarrage redirigé vers un dossier temporaire, `shortcuts_config.json` remplacé par une copie (empreinte de l'original vérifiée identique), fenêtre du compagnon jamais ouverte (elle fermerait un serveur en cours). Capture `shots/lotC-apps.png`.
**Vérifié :** `verif_lotC.py` TOUT OK ; `verif_lotB/A/deezer/final` TOUT OK ; `tests/run_all.py` : 5 suites OK, `test_browser_reliability.py` en échec comme avant ; `tests/audit/test_config_shared.py` et `test_static_hygiene.py` OK ; `tests/audit/test_hygiene_lot_i.py` : 2 échecs sur le contenu de `docs/Note/Fonctionnalites_par_onglet.txt` (FUN-12, mentions Fanatec / mixeur), sans rapport avec ce chantier.
**À essayer sur le PC :** cocher « Lancer avec Windows », redémarrer la session, vérifier que le serveur répond sans ouvrir le compagnon (icône tray).

### Repli CDP du lecteur média — 2026-11-20 ✅ (vérifié en réel ; serveur à relancer)
**Problème :** Deezer joue mais le lecteur de l'app est vide et les commandes sont mortes. **Cause constatée en direct :** `GlobalSystemMediaTransportControlsSessionManager.request_async()` (SMTC) ne répond plus du tout, y compris dans un script indépendant (expire à 5 s puis 20 s) ; ce n'est pas l'app ni Deezer. Le port CDP 9222 de Deezer répondait normalement.
**Sauvegarde :** `archive/avant_repli_cdp_media_2026-11-20/` (`windows_media.py`, `deezer_player.py`).
- `services/deezer_player.py` : `get_media_state()` (titre, artiste, album, pochette, position, durée, shuffle/repeat via `dzPlayer`) et `media_command()` (play, pause, toggle, next, previous, seek ; `control.seek` attend une fraction 0..1).
- `services/windows_media.py` : `_cdp_fallback_state()` / `_cdp_fallback_command()`. Repli utilisé quand SMTC expire (état et commandes), pendant la fenêtre « indisponible » de 15 s (commandes CDP d'abord, plus d'attente de 5 s), quand `request_async()` échoue, et quand aucune session SMTC n'existe (Deezer en pause : état exact au lieu du dernier état mémorisé). Source `deezer-cdp`, champ `fallback`, pochette en `cover_url` (déjà acceptée par le frontend).
- **Décision :** CDP n'est qu'un repli ; SMTC reste prioritaire (tous les autres lecteurs, Spotify, navigateurs…). Sans CDP (Deezer lancé sans `--remote-debugging-port=9222`) le comportement reste l'ancien (« indisponible »).
**Non fait (proposé) :** message explicite + bouton « Réparer » quand SMTC et CDP sont tous deux en panne.
**Annuler :** restaurer les deux fichiers depuis la sauvegarde.
**Vérifié :** avec Windows Media réellement bloqué : état (Happy For You, Dua Lipa, pochette), pause puis lecture, seek −5 s, 2ᵉ appel instantané ; `tests/run_all.py` : toutes suites OK. Le serveur en cours (pythonw) tourne sur l'ancien code : le relancer.
**Débloquer Windows :** relancer Deezer, puis redémarrer l'explorateur si SMTC reste muet.

### Cibles tactiles des volumes (Setup) — 2026-11-20 ✅
**Problème :** le doigt ne correspondait pas au niveau affiché. `attachColumnDrag` (`web/js/app-ui-audio.js`) convertissait la position avec l'ancienne formule du « verre fumé » (`MIN_FILL = 94`), alors que le visuel est une zone de points (`::before`, de `top: 84px` à `bottom: 100px`, pas de 22 px). Mesuré : au milieu d'une colonne le doigt donnait 34 % pour ~47 % de points. De plus la glissière native (transparente, z-index 3) recalculait la valeur avec sa propre échelle.
**Sauvegarde :** `archive/avant_cibles_volume_2026-11-20/` (`app-ui-audio.js`, `nothing.css`).
- `app-ui-audio.js` : le niveau se mesure sur la vraie zone de points (lue dans le style calculé de `::before`) avec un demi-point (11 px) d'avance : le point touché est le dernier allumé. Au-dessus (chiffre) = 100 %, sous la zone (bouton muet) = 0 %.
- `nothing.css` : `pointer-events: none` sur `.audio-app-slider-modern` (le geste est entièrement traité par la colonne ; le clavier reste actif).
**Annuler :** restaurer les deux fichiers depuis la sauvegarde.
**Vérifié :** 54 appuis réels à la souris (9 points × bas/centre/haut × colonne Windows et colonne application) : 0 écart ; `verif_final` et `verif_lotA` TOUT OK. `verif_lotB.py` échoue par intermittence (une vérification différente à chaque lancement) **aussi avec les fichiers d'origine** : l'état audio simulé est écrasé par l'état réel du PC. Non testé : au doigt sur la vraie tablette.

### File de lecture : retour au morceau précédent — 2026-11-20 ✅
**Problème :** après « précédent » dans une liste de lecture, la file se désynchronisait (mauvais morceau surligné, enchaînement cassé, file désactivée). **Cause reproduite :** `handleCustomQueueState` (`web/js/app-ws.js`) n'a qu'une grâce de 3 s après un lancement. Si Windows rapporte encore l'ancien titre au-delà, celui-ci — qui est exactement le morceau « suivant » de la file après un retour arrière — était pris pour un enchaînement de Deezer (index +1) ; la file était ensuite désactivée (« mismatch persistant »). Même mécanisme avec « suivant » : l'ancien titre déclenchait une « reprise » qui sautait un morceau.
**Sauvegarde :** `archive/avant_file_precedent_2026-11-20/app-ws.js`.
**Correctif :** à chaque nouveau lancement, on retient le titre qui jouait juste avant (`queueLeftTitle`). Tant que le titre attendu n'a pas été vu et que Windows rapporte ce titre laissé derrière, l'état est ignoré (15 s au plus, puis ancien comportement). Un enchaînement réel de Deezer (nouveau titre = morceau suivant) avance toujours l'index.
**Annuler :** restaurer `app-ws.js` depuis la sauvegarde.
**Vérifié :** file simulée de 3 morceaux, états réels du PC filtrés : précédent + retard de 8 s, suivant + retard de 8 s, précédent avec titre à jour, enchaînement Deezer : échecs sur l'ancien code, tous OK après correction. Non testé sur la vraie tablette.

### Vue des résultats de recherche Deezer — 2026-11-20 ✅
**Problèmes constatés (rendu réel, 1920×1200, sombre et clair) :** (1) filtre « Titre » : la pochette de 72 px (`#tab-deezer .result-item__img`) débordait de la colonne de 52 px de `.result-item` et chevauchait le titre ; (2) artistes / albums / playlists : pochettes de 230 px alimentées par les vignettes `*_small` (56 px) donc floues, même chose pour les titres (72 px) ; (3) grille artistes / albums / playlists collée à gauche avec ~190 px vides à droite.
**Sauvegarde :** `archive/avant_vue_recherche_2026-11-20/` (`app-ui-deezer.js`, `nothing.css`).
- `web/css/nothing.css` : `#tab-deezer .result-item { grid-template-columns: 72px minmax(0,1fr) auto; gap: 20px }` ; `justify-content: space-between` sur la grille des pochettes.
- `web/js/app-ui-deezer.js` (`createResultItem`) : pochettes `*_medium` d'abord, `*_small` en repli.
**Annuler :** restaurer les deux fichiers depuis la sauvegarde.
**Vérifié :** résultats simulés (titres, artistes, albums, playlists) avec vraies images, thèmes sombre et clair : écart de 20 px entre pochette et titre, pochettes nettes ; `verif_deezer`, `verif_final`, `verif_lotA` et `tests/run_all.py` OK. Non testé avec de vraies pochettes Deezer ni sur la tablette.

### Repli CDP : connexions jetables et erreurs lisibles — 2026-11-20 ✅ (serveur à relancer)
**Signalement :** « quand je clique sur play, il me dit que Windows ne répond pas à la commande ». Ce message n'apparaît que si SMTC expire **et** que le repli CDP échoue.
**Constat :** le repli du même jour partageait UNE connexion WebSocket CDP entre tous les threads de `windows_media.py` (état 1x/s + commandes, chacun dans sa boucle asyncio) : sous charge, des erreurs « connexion fermée » (reproduites), et des sockets laissés ouverts (19 sur le serveur réel, en hausse). Un échec CDP n'était loggé qu'en debug, donc invisible. Non reproduit : l'échec exact vu par l'utilisateur (le test complet via une vraie page ne l'a pas montré) ; la cause la plus probable reste cette contention, à confirmer après relance.
**Sauvegarde :** `archive/avant_cdp_oneshot_2026-11-20/`.
- `services/deezer_player.py` : `_cdp_eval_oneshot()` (connexion ouverte puis fermée à chaque appel) utilisée par `get_player_state`, `set_shuffle`, `cycle_repeat`, `get_media_state`, `media_command` (`oneshot=True`) ; `play_track` garde la connexion persistante (boucle principale). `media_command` renseigne `last_media_error`.
- `services/windows_media.py` : échec du repli loggé en WARNING avec la raison ; le message d'erreur devient « Windows ne répond pas à la commande média — contrôle direct de Deezer impossible : <raison> ». Délai CDP des commandes 3 → 5 s.
**Annuler :** restaurer les deux fichiers depuis la sauvegarde.
**Vérifié :** 7 commandes (play/pause/toggle/seek) en parallèle de l'état toutes les 0,2 s, Windows Media toujours bloqué : 0 échec, plus d'erreur « connexion fermée » ; 6 clics « play/pause » via une vraie page : alternance correcte (avant : un clic sur deux ne basculait pas) ; `tests/run_all.py` OK. **Le serveur en cours (PID 4604) tourne sur l'ancien code : le relancer.**

### Test de bout en bout des listes de lecture — 2026-11-20 ✅ (aucun code modifié)
**Méthode :** serveur de test + vraie page (Playwright), vrai Deezer Desktop via CDP, **Windows Media toujours bloqué** (donc repli CDP actif). Ouverture de la 1ʳᵉ playlist réelle (25 titres), puis comparaison à chaque étape entre la file de l'app (`State.customQueue*`) et le titre réellement joué par Deezer (`dzPlayer.getSongTitle()`).
**Résultats (10 étapes, aucune erreur serveur) :** clic sur le titre 3 ; suivant ×2 ; précédent ×2 ; fin de piste → enchaînement automatique (index +1, titre surligné correct) ; bouton « tout lire » (démarre au titre 1) ; précédent sur le 1ᵉʳ titre (relance le 1ᵉʳ) ; suivant ; suivant après fermeture de la playlist : tous concordent. Les titres de l'app portent parfois un suffixe (« (Mono) », « (Live…) ») absent du titre Deezer : sans conséquence, la comparaison est tolérante.
**Non testé :** playlist de plus de 100 titres, mode aléatoire/répétition en file, tablette réelle, cas « Windows en retard » en réel (couvert en simulation par la correction du même jour).
