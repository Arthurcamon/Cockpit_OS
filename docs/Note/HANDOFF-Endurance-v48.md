# Handoff Claude Code — Cockpit OS « Endurance » (design v48)

Référence visuelle et source de vérité : `Endurance-Main.dc.html` (Main.dc.html de la maquette, version 48).
Écran cible : Galaxy Tab A8, 1920×1200 paysage, tactile uniquement, UI en français, aucun scroll.
Règle : le HTML de la maquette fait foi pour les valeurs (px, couleurs). Ce document liste les changements à reporter dans l'app (FastAPI + WebSocket + HTML/CSS/JS) et la logique associée.

## 0. Principes transverses (à implémenter en premier : tokens CSS)

Échelle typographique unique (police Saira Semi Condensed 500–700, chiffres tabulaires) :
`--fs-caption: 16px; --fs-label: 20px; --fs-body: 24px; --fs-value-m: 32px; --fs-value-l: 42px; --fs-value-xl: 56px`
Hors échelle (héros) : rapport 290, température pneu 100, carburant 124, delta 72, vitesse centre 84, rapport bandeau 81.
Rayons : panneaux 27px, contrôles/cartes 18px, pastilles/pill selon hauteur. Bordures panneaux 2px #3A4363 (widget central Course : 1.5px #232A44). Séparateurs bandeau haut : 1.5px #3A4363.
Espacement des libellés majuscules : `letter-spacing: .12em`.
Couleurs : fond #000, widget #0A0D18, texte #FFF / #A7B3CC / #626C85, bleu #6F97FF, violet #A66FFF, vert #4ADE95, orange #FFAB5C (alertes/réglages), rouge #FF7A6B, cyan #22D3EE, jaune drapeau #FACC15. Pas de blur ni backdrop-filter.
Règle boutons : secondaires = contour 2px #3A4363 sur fond transparent ; un seul bouton plein par zone (principal).
Cibles tactiles ≥ 72px.

## 1. Navigation (haut de page, toutes pages)

- Bandeau 96px : retour (82×82) | séparateur | 5 onglets | séparateur | Race / Pos / Lap / Time | drapeau (82×82).
- Onglets : Course, Médias, Button box, Classement, Fanatec. Hauteur 82px, radius 18px, police 22px/700, gap 8px, onglet actif = contour blanc 2px, pression = fond rgba(255,255,255,.16).
- Répartition : zone nav flex 56 / zone infos flex 44. Plus d'affichage circuit/session.
- Infos course : valeurs 42px/700 blanc (TIME en #A7B3CC), libellés RACE/POS/LAP/TIME 16px/600, `.12em`.
- Changement de page : fondu 150 ms (opacity 1→0, changement de page, 0→1).
- **Swipe horizontal** pour changer de page (boucle course → médias → boutons → classement → fanatec → course) :
  - Zones actives : widget central (page Course) et bandeau compact (autres pages). Pas sur sliders, boutons +/-, widget Fuel/VE.
  - `touch-action: pan-y` sur ces zones. pointerdown mémorise (x, y, t) ; pointerup : |dx| ≥ 80px, |dx| ≥ 1.8×|dy|, durée ≤ 700 ms. dx<0 = page suivante, dx>0 = précédente.
  - À tester sur la tablette (non testable dans la maquette).

## 2. Page Course

Grille : 650px | 1fr | 690px, lignes 1fr / 186px, gap 18px.

Colonne gauche : voyants (phares, essuie-glace A, PIT, alerte, DRS) puis panneau Pneus & freins en croix 2×2.
- Ordre d'importance : température pneu (100px) > usure % (42px) > température frein + pression (24px) > type de pneu (pastille « M · Medium »).
- Libellés USURE / unités psi, °C : 20px. Pastille d'état pneu (vert/rouge) conservée.

Colonne centrale (widget central, contour d'origine) :
- Delta (72px) dans un cadre coloré, S1/S2/S3 en pastilles sans temps, rapport 290px, régime gris, barre RPM, vitesse 84px, pied AIR / PISTE.
- États « prise de contrôle » du widget (fond/contour coloré, seulement vitesse + rapport) : PIT LIMITER (bleu), IGN OFF, ENG OFF.
- Pied remplacé par la pastille orange « STAND CE TOUR » quand carburant ou VE < 1 tour (1 animation à la fois, priorité : prise de contrôle > stand > drapeau > alerte carburant > pneu ; pulsation < 1 Hz, `pulse = 0.5+0.5*cos(2π·(t%10)/10)`, opacité `0.45+0.55*pulse`).

Colonne droite (ordre : temps au tour en haut) :
1. Temps au tour (150px, sans titre) : Prédit / Dernier (encadré) / Meilleur, valeurs 42px, libellés 24px. « Dernier » surligné ; flash violet sur meilleur tour.
2. Widget Fuel/VE : un seul affichage à la fois, un tap sur le widget bascule. Onglets FUEL/VE avec mini-valeur et tag « LIMITANT ».
   - Fuel : jauge verticale, valeur 124px, « N tours estimés » (N en 56px), 4 cases : À ajouter (« + » et vert si > 0, blanc sinon), Tenable, Dernier tour, Moy. 5 tours. Valeurs 42px, libellés 20px.
   - VE : jauge, % VE, ratio estimé VE/fuel optimal, tours estimés, % à ajouter, conso dernier tour et moyenne 5 tours (conso des deux onglets sur la même ligne, la dernière).
3. Batterie hybride (186px, sans titre) : % 56px, barre 32px, Régén. (vert) / Déploi. (rouge) 42px + kW 24px, alerte CRITIQUE / PLEINE à droite de la barre.

Bande du bas : Réglages (sans titre, 8 colonnes : TC, TC CUT, TC SLIP, ARB AV, ARB AR, ABS, BB BIAS, BB MIGR) : libellé 24px gris, valeur 48px/700 colorée, séparateurs verticaux.

## 3. Pages secondaires (Médias, Button box, Classement, Fanatec)

- Bandeau compact 114px sous la barre : rapport (81px), VITESSE, DELTA, DERNIER, MEILLEUR, CARBURANT (valeurs 42px, libellés 20px). Remplacé par un bandeau orange « STAND CE TOUR » (64px) quand stand actif. Sert de zone de swipe.
- Bande du bas commune (186px) : Réglages + Batterie (sauf Fanatec).

### Médias
- Lecteur (gauche) : pochette 280px, source 20px, titre 56px, artiste 32px, barre de progression 14px, temps 24px/600. Commandes : lecture/pause = seul bouton plein (138px, #6F97FF) ; précédent/suivant = cercles 100px contour ; aléatoire/répétition = carrés 84px contour 2px, radius 18.
- Mixeur (droite, 860px, sans titre) : 4 colonnes (Général, Jeu, Musique, Discord), de haut en bas : nom (24px/600 gris) + pourcentage (42px/700 blanc, « Muet » en rouge si coupé), fader vertical de 110px de large (zone tactile = largeur de colonne), boutons − / + (88px de haut, contour, pas de 5 %, répétition à l'appui long), bouton mute 88px (contour ; coupé = rouge, fond rgba(255,122,107,.16), jauge grise).
- Fader : tap ou glissement, valeur = (bas − clientY) / hauteur, pointer capture, `touch-action: none`.

### Button box
Grille 3×3 de tuiles (radius 30px), titre 32px/600, sous-titre 24px/700 coloré (état), icône 60px. Phares, Appel de phares (maintien), Contact, Démarreur (maintien), Essuie-glaces (mode Auto), Limiteur stand, Vue caméra, Échap, Quitter (confirmation).

### Classement
Tableau (POS, N°, CAT, PILOTE, GAP, INT), ligne joueur surlignée, pastilles de catégorie HY/P2/GT3 ; panneau Résumé des tours (prédit, dernier, meilleur, tour moyen, arrêts, positions gagnées).

### Fanatec
Bandeau profil (+ « modifications non enregistrées », boutons Revenir / Enregistrer), grille de réglages (Direction : SEN/FFB/FFS, Effets naturels : NDP/NFR/NIN, Base Podium DD1, Effets du jeu : FOR/SPR/DPR/FEI, Filtre INT, Pédales BRF/BLI) avec − / + par réglage ; états sans profil et base absente. Pas de bande du bas.

## 4. Comment travailler avec Claude Code

1. Mettre `Endurance-Main.dc.html` et ce fichier dans le dépôt (ex. `design/endurance/`).
2. Ouvrir Claude Code à la racine du dépôt et lancer, dans cet ordre :
   - « Lis design/endurance/HANDOFF-Endurance-v48.md et Endurance-Main.dc.html. Fais l'inventaire des écarts avec le front actuel, sans rien modifier. »
   - « Crée les tokens CSS de la section 0, puis applique-les écran par écran dans l'ordre : navigation → Course → Médias → Button box → Classement → Fanatec. Un commit par écran. »
   - « Branche les données live (WebSocket) sur les nouveaux composants : états stand / takeovers, bascule Fuel/VE, mixeur, swipe. »
3. Après chaque écran, comparer en 1920×1200 avec la maquette (captures Playwright côte à côte) et vérifier : aucun texte coupé, aucun scroll, cibles tactiles ≥ 72px.
4. Tester sur la tablette : swipe de page, glissement des faders, appui long sur − / +, tap de bascule Fuel/VE.

Rappel : dans la maquette, `.dc.html` est un format de design (balises `<x-dc>`, `{{...}}`). Ce n'est pas du HTML directement exécutable : Claude Code doit en reprendre le balisage, les styles et la logique pour les réécrire dans le front de l'app.
