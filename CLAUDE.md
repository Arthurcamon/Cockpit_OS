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
- iPad Air 2 vertical sous la Samsung (maître) : combiné d'instruments + button box pour Le Mans Ultimate. iPadOS 15 = WebKit de Safari 15 (navigateur « Kiosk Browser »), JavaScript écrit en ES5. Les deux tablettes utilisent une app kiosque en plein écran.
- **Lire d'abord : [docs/ipad/JOURNAL-combine-ipad.md](docs/ipad/JOURNAL-combine-ipad.md)** (état et « Prochaine action »), puis [docs/ipad/TRANSITIONS.md](docs/ipad/TRANSITIONS.md) (comportement). [SPEC-combine-ipad.md](docs/ipad/SPEC-combine-ipad.md) est la spec d'origine : en cas de désaccord, TRANSITIONS fait foi.
- **Où on en est (2026-12-04)** : la refonte « ingénieur de course » ([SPEC-ingenieur-LMU.md](docs/ipad/SPEC-ingenieur-LMU.md)) est codée jusqu'à la phase 6 et essayée en jeu depuis des pages ouvertes sur le PC : boîte noire, classement et carte du circuit (réparés), ingénieur côté PC, nouveau dash Samsung, zone d'état de l'iPad. Reste la **phase 7** (séances réelles, réglage des seuils) et l'essai sur les **vraies tablettes** : [ESSAIS-A-FAIRE.md](docs/ipad/ESSAIS-A-FAIRE.md). Avant : combiné iPad, corrections C1 à C4 et proportions D1 à D3 (maquettes `docs/ipad/maquette/proportions-2026-12/` ; un point d'iPad paraît 1,63 fois plus grand qu'un pixel de la Samsung). Reportés : base Fanatec.
- **Avant tout code : demander à l'utilisateur de confirmer que la copie est à jour** (le projet circule entre plusieurs PC) et lister les fichiers touchés.
- **Les tests ne doivent jamais commander le vrai PC** : `tests/_common.start_server` pose `COCKPIT_KEYS_DRY_RUN`, `COCKPIT_QUEUE_DRY_RUN`, `COCKPIT_RACE_SETTINGS`, `COCKPIT_TRACKS_DIR`, `COCKPIT_BUTTONBOX_CONFIG` et `COCKPIT_FANATEC_FAVORITES` (touches, Deezer, réglages, tracés et fichier des touches sont simulés ou écrits à part). Les tests Fanatec et Média utilisent de faux serveurs.
- **Lancer les tests :** `PYTHONUTF8=1 python tests/run_all.py` sans filtre = toutes les suites de la liste (`SUITES`). Avec des filtres, vérifier le nombre de suites au résumé avant d'écrire « tout passe ». `tests/audit/` et quelques tests matériels ne sont pas dans la liste.
- **Plugin SimHub** : `../DLL_Simhub` (hors de ce dépôt, **sans sauvegarde Git**). Les règles actives sont `%LOCALAPPDATA%\CockpitOsBridge\cockpitos_bridge_rules.json` : après une modification de `livraison/`, c'est l'utilisateur qui le recopie. Ne jamais compiler le projet principal sans empêcher la copie dans SimHub (voir son README et le journal).

## Diagnostiquer une séance de jeu : la boîte noire (depuis le 2026-12-04)
- L'utilisateur joue ; le serveur enregistre seul (jeu en direct) dans `data/diag/<séance>/` : trames brutes du plugin (refusées comprises), état de course, avertissements, écrans et erreurs des deux tablettes (`web/js/diag-probe.js`). **Ces fichiers contiennent des noms de pilotes : jamais dans Git.**
- `python tools/diagnostic.py` = rapport du dernier relevé ; `--liste` ; `--direct` = ce que voit le serveur maintenant ; `python tools/rejouer.py <séance>` = rejouer sans le jeu.
- Après un changement de code Python, le serveur doit être redémarré (le demander à l'utilisateur) ; les tablettes, rechargées.
- Noms des dashs : « Le Mans Ultimate » (dossiers et identifiants `endurance`) et « Forza Horizon 5 » (`dashboard`). L'utilisateur a autorisé la modification de ces deux dashs pour la refonte (2026-12-04) ; `automobile.css` reste intouché.

- **Lancer les tests jeu fermé** : avec Le Mans Ultimate en cours, des suites se bloquent et celles qui attendent « aucun jeu détecté » échouent (2026-12-04).

- **Dash simplifié (depuis le 2026-12-11)** : refonte par séance et par catégorie de voiture, [SPEC-dash-simplifie-LMU.md](docs/ipad/SPEC-dash-simplifie-LMU.md) (validée) ; phase 1 (iPad), phase 2 (Samsung : trois pages, situations, bandeaux ; règles SimHub `pitMenu.*`) phase 3 (ingénieur : consommation des plugins et mémorisée dans `data/engineer/`, menu des stands, objectif d'économie) phase 4 (delta en direct calculé sur le PC, tour idéal ; règle SimHub `session.currentLapTimeSeconds`) phase 5 (trafic, undercut, bilan de relais, freins, réglages mémorisés dans `data/engineer/reglages.json`) et phase 6 (procédure de départ, bilan de séance sur l'écran d'attente, repères dans le diagnostic, annonces vocales `services/voice.py` désactivables ; les tests posent `COCKPIT_VOICE_DRY_RUN`) codées ; premiers essais en jeu le 2026-12-11 (essais Hypercar) et quatre corrections (antiroulis, deploy et sources de regen à départager, secteurs contre vos meilleurs de la séance, carburant bas hors course), à réessayer ; attendre l'accord avant la phase 7. Voir le journal.

- **Widgets de la Samsung (depuis le 2026-12-12)** : une seule page, deux emplacements au choix, [SPEC-widgets-samsung.md](docs/ipad/SPEC-widgets-samsung.md) (validée) et [PLAN-widgets-samsung.md](docs/ipad/PLAN-widgets-samsung.md). Phases 1 (Classement, Chrono, Énergie, sélection dans les Réglages, bouton « Widgets » de l'iPad), 2 (Carte, toutes les voitures numérotées) et 3 (Devant / derrière, Météo, Voiture) codées, à essayer ; phase 4 (volant) codée le 2026-12-13, à essayer : les molettes du multilink (couche 3 par défaut, `core/wheel_knobs.py`) changent les widgets, couche affichée sur l'iPad seulement, en bas de la case centrale (règles SimHub `wheel.*`) ; le widget Énergie donne le plan d'arrêts complet (`values.plan`), en course comme en essais et qualif. Les pages Course / Qualif / Essais et `core/dash_page.py` n'existent plus (`core/widgets.py`). Chrono (secteurs en direct, cinq derniers tours), Énergie (prochain arrêt et barre des relais), « Rentrez ce tour » et Devant / derrière (millièmes) refaits d'après les maquettes validées (`docs/ipad/maquette/widgets-2026-12-13/`), codés le 2026-12-13, à essayer.

- **Consommation du PC de jeu (2026-12-15)** : rien de coûteux en boucle (PC de jeu modeste). Les PowerShell et lectures lourdes ne tournent que si une page les affiche (`has_subscribers`) ; ce qui change pendant une séance est dans `core/perf.py`. App compagnon : passer par `companion_app/api.py` (jamais `httpx.get` isolé, ≈ 400 ms de processeur) et `poll_while_visible` pour tout rafraîchissement.

- **Dash « Le Mans Ultimate » (phase 5, 2026-12-04)** : ingénieur de course (`core/engineer.py`, calculs sur le PC ; la page n'affiche que). Conception : `docs/ipad/SPEC-ingenieur-LMU.md`. `tools/ingenieur.py` rejoue un relevé à travers l'ingénieur.

## Dépôt Git (public)
- GitHub : `Arthurcamon/Cockpit_OS`, branche `main` ; **dépôt public**. Ne rien y envoyer sans demande de l'utilisateur.
- Restent sur chaque PC (`.gitignore`) : `archive/`, `data/`, `docs/Audit/`, `docs/nothing/outils/shots/`, `docs/ipad/simhub/SimHub-property-catalog*.json`. Avant un envoi : chercher jetons, mots de passe et données personnelles.
- D'un PC à l'autre : `git pull` / `git clone`, **pas** de copie ni de synchronisation du dossier `.git` (dépôt réparé le 2026-12-01 après perte d'objets, voir le journal).

## Méthode
- Une phase à la fois. Sauvegarde dans `archive/` avant chaque phase. Rapport puis **attendre l'accord** de l'utilisateur avant la phase suivante.
- Ne pas poser de questions de conception à chaque phase : les noter dans le journal et appliquer le choix par défaut réversible.
- À la fin de chaque étape : compléter le journal (état, décisions et leur raison, fichiers touchés, comment annuler, vérifications).

## Règles permanentes
- Ne jamais modifier Cockpit (dashboard, « Forza Horizon 5 ») / Automobile (`dashboard.css`, `automobile.css` et leurs onglets) hors des changements demandés par l'utilisateur (renommage du 2026-12-04).
- **Endurance** (`endurance*.css`, `endurance.js`, `tabs/endurance.html`) : règle levée par l'utilisateur le 2026-11-20 **pour sa refonte dans le chantier combiné iPad uniquement** (voir `docs/ipad/`). En dehors de ce chantier, ne pas y toucher.
- Interface et documentation en français.
- Tablette cible : Galaxy Tab A8, 1920×1200 paysage, tactile ; ressources limitées (pas de blur ni d'ombres animées lourdes).
- Tests de bout en bout : `python tests/run_all.py` (voir `tests/README.md`) ; sous Windows, lancer avec `PYTHONUTF8=1` si la sortie est redirigée. `playwright` est installé (Edge).
- Écrans : Samsung 1920×1200 ; iPad en portrait, 768 de large (hauteur utile à confirmer sur l'appareil avec l'app kiosque en plein écran).
