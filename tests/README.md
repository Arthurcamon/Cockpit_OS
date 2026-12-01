# Tests automatiques

Tests de bout en bout : ils lancent un vrai serveur Cockpit OS sur un port dédié
(8799, modifiable avec la variable `COCKPIT_TEST_PORT`) et pilotent Microsoft Edge
en arrière-plan, comme la tablette le ferait. Le serveur habituel n'est pas touché.

## Installation (une fois)

```
pip install -r requirements.txt -r tests/requirements-dev.txt
```

## Lancer

```
python tests/run_all.py            # toutes les suites (~1 min 30)
python tests/run_all.py browser    # seulement les suites dont le nom contient « browser »
```

Chaque ligne affiche `OK` ou `FAIL`, puis un résumé par suite. Le journal du serveur
et les captures d'écran sont écrits dans `tests/.output/` (ignoré par git).

## Ce qui est couvert

| Suite | Contenu |
|---|---|
| `test_game_detect.py` | Détection du jeu en cours (registre Steam + noms de processus), sans serveur |
| `test_server_perf.py` | Politique de cache HTTP, abonnements WebSocket par sujet, client mort retiré |
| `test_server_reliability.py` | CORS, `game.state`, erreurs génériques, écho de la recherche Deezer |
| `test_browser_tabs.py` | Onglets chargés à la demande, abonnements selon l'onglet, cartes Setup réutilisées |
| `test_browser_ui.py` | Vraies icônes d'apps, toasts, Deezer sans style inline |
| `test_browser_reliability.py` | Notch « jeu en cours », réponses Deezer tardives, mode hors ligne et reconnexion |

## Qualité (lot J de l'audit)

- `python tests/run_quality.py` : `ruff` (règles dans `pyproject.toml`) puis les tests d'audit hermétiques (`--full` : avec navigateur).
- `python -m pytest tests/audit/pytest_suites.py` : les suites d'audit sous pytest (une par fichier).
- Les tests de ce dossier (`run_all.py`) ne sont pas hermétiques et restent à lancer à la main.
- ESLint (JavaScript) : non installé (Node.js absent de ce PC) ; voir `docs/Audit/resultats/sauvegardes/lot-J/RAPPORT_lot-J.md`.

## À savoir

- La recherche Deezer (`test_server_reliability.py`) a besoin d'Internet.
- Les icônes (`test_browser_ui.py`) dépendent des applications ouvertes sur le PC :
  les apps Windows « modernes » (Calculatrice…) n'ont pas d'icône extractible et
  retombent sur l'emoji, ce qui est attendu.
- Les lancements de jeux sont simulés : aucun jeu n'est réellement démarré.
- La détection Steam réelle (jeu lancé détecté par le registre) ne peut se vérifier
  qu'à la main sur le PC de jeu.

## Outils de vérification du design Nothing
`docs/nothing/outils/` (`_base.py`, `verif_deezer.py`, `verif_final.py`) : audits visuels et fonctionnels avec captures dans `docs/nothing/outils/shots/`.
Lancer : `PYTHONUTF8=1 python docs/nothing/outils/verif_final.py` (même serveur de test, port 8799 ; rien n'est lancé sur le PC).
