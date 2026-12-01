# Cockpit OS — consignes pour les assistants

Ce projet est repris sur plusieurs PC par des assistants qui ne partagent aucune mémoire.
**La mémoire commune, ce sont les fichiers du dépôt.** Lis-les avant d'agir, mets-les à jour avant de rendre la main.

## Design de l'app : « Nothing sombre » (direction 8), seul design existant
- Le portage, les améliorations (A1…A10) et la fusion sont terminés ; Onyx et les anciens styles ont été supprimés (nettoyage du 2026-11-17).
- **Lire d'abord : [docs/nothing/JOURNAL-portage-Nothing.md](docs/nothing/JOURNAL-portage-Nothing.md)** : décisions (N1…), historique, outils.
- Spec : [docs/nothing/PORTAGE-Nothing-spec.md](docs/nothing/PORTAGE-Nothing-spec.md). Maquette : `docs/nothing/Cockpit-OS_direction-8_Nothing.html`.
- Feuilles : `web/css/fonts.css` + **`web/css/nothing.css`** (feuille unique) ; feuilles de course à part.
- JS de la coque : `web/js/shell.js` (alimentation, confirmations), `web/js/settings.js` (Réglages, palette à 3 couleurs, veille), `web/js/fanatec-tab.js`. Les préfixes de classes `ox-` / `rgx-` / `fzx-` sont historiques, sans lien avec un autre design.
- Les anciens documents Onyx sont rangés dans `archive/docs_onyx_2026-11-17/` (ne plus s'y référer).

## Chantier en cours : combiné iPad (écran esclave vertical, depuis le 2026-11-20)
- iPad Air 2 vertical sous la Samsung (maître) : combiné d'instruments + button box pour Le Mans Ultimate. iPadOS 15 = WebKit de Safari 15 (navigateur « Kiosk Browser »).
- **Lire d'abord : [docs/ipad/JOURNAL-combine-ipad.md](docs/ipad/JOURNAL-combine-ipad.md)** puis [docs/ipad/SPEC-combine-ipad.md](docs/ipad/SPEC-combine-ipad.md).
- **Avant tout code : demander à l'utilisateur de confirmer que la copie est à jour** (le projet circule entre plusieurs PC) et lister les fichiers touchés.
- **Architecture à 2 modes (depuis le 2026-11-25)** : voir [docs/ipad/TRANSITIONS.md](docs/ipad/TRANSITIONS.md) (toutes les transitions et leur statut) ; phases S1 à S7 dans le journal. **Les tests ne doivent jamais commander le vrai PC** : `tests/_common.start_server` pose `COCKPIT_KEYS_DRY_RUN`, `COCKPIT_QUEUE_DRY_RUN` et `COCKPIT_RACE_SETTINGS` (touches, Deezer et réglages sont simulés) ; lancer `python tests/run_all.py` avec `PYTHONUTF8=1`.

## Méthode
- Une phase à la fois. Sauvegarde dans `archive/` avant chaque phase. Rapport puis **attendre l'accord** de l'utilisateur avant la phase suivante.
- Ne pas poser de questions de conception à chaque phase : les noter dans le journal et appliquer le choix par défaut réversible.
- À la fin de chaque étape : compléter le journal (état, décisions et leur raison, fichiers touchés, comment annuler, vérifications).

## Règles permanentes
- Ne jamais modifier Cockpit (dashboard) / Automobile (`dashboard.css`, `automobile.css` et leurs onglets).
- **Endurance** (`endurance*.css`, `endurance.js`, `tabs/endurance.html`) : règle levée par l'utilisateur le 2026-11-20 **pour sa refonte dans le chantier combiné iPad uniquement** (voir `docs/ipad/`). En dehors de ce chantier, ne pas y toucher.
- Interface et documentation en français.
- Tablette cible : Galaxy Tab A8, 1920×1200 paysage, tactile ; ressources limitées (pas de blur ni d'ombres animées lourdes).
- Tests de bout en bout : `python tests/run_all.py` (voir `tests/README.md`) ; sous Windows, lancer avec `PYTHONUTF8=1` si la sortie est redirigée. `playwright` est installé (Edge).
