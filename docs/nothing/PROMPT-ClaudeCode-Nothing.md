Tu travailles sur Cockpit OS (FastAPI + WebSocket + HTML/CSS/JS vanilla, tablette 1920×1200 tactile). Le skin Onyx (direction 7) est déjà intégré. Je veux maintenant intégrer la **direction 8 « Nothing sombre »**.

Lis d'abord `PORTAGE-Nothing-spec.md`, puis ouvre `Cockpit-OS_direction-8_Nothing.html` comme référence visuelle.

Étapes :
1. Sauvegarde `web/` dans `archive/web_avant_nothing_<date>/`.
2. Ajoute `nothing-components.css` (chargé après les feuilles Onyx) et `nothing-tokens.css` (remap des anciens noms de variables).
3. Remplace le modèle de palette à 4 couleurs par **3 couleurs** (Principale 1, Principale 2, Accent) dans l'éditeur Réglages, avec calcul de `--on-touch`/`--on-accent` par contraste. Migre les palettes perso existantes de `cockpitos.pals`.
4. Jauges système en barre de points (`.dotbar`), sliders et volumes avec remplissage en points, un seul accent.
5. Tuiles de jeux : affiche la **jaquette réelle** + scrims ; tuiles d'apps : **logo réel** de l'app (fallback icône générique, un seul style).
6. Écran de veille minimal (horloge Doto 300 px, point pulsé).
7. Rouge uniquement sur états/actions (voir §3 de la spec), jamais sur icônes/logos.
8. Pas de réorganisation d'onglets dans Réglages > Disposition.
9. Vérifie : cibles ≥ 76 px, texte ≥ 20 px, thème clair et sombre, retour arrière possible en retirant les `<link>`. Ne touche pas Endurance / Dashboard / Automobile.
Commence par me proposer ton plan de fichiers à modifier avant d'écrire du code.
