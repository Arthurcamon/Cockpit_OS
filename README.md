# Cockpit OS

Interface tactile locale (tablette) pour piloter un PC de simulation de course : musique, audio, raccourcis, supervision du
PC et tableaux de bord de course. Le serveur (FastAPI) tourne sur le PC Windows ; la tablette ouvre une page web.

## Onglets

| Onglet | Rôle |
|---|---|
| Raccourcis | Applications, jeux (jaquettes) et macros, lancés depuis la tablette |
| Setup | Système (CPU, mémoire, disques, réseau), applications ouvertes, mixeur audio, Wi-Fi, Bluetooth, actions système |
| Deezer | Bibliothèque (playlists, albums, artistes, recherche) et lecture dans Deezer Desktop |
| Automobile | Tableaux de bord de course temps réel (télémétrie SimHub) : Cockpit et Endurance (page Fanatec, classement, pneus/freins, button box, médias) |
| Remote | Pavé tactile, clavier et touches du PC à distance |
| Fanatec | Point d'entrée ; le réglage de la base Podium DD1 est dans Endurance > Fanatec |

La spécification détaillée de chaque onglet est dans `Note/Fonctionnalites_par_onglet.txt`.

## Installation (Windows)

```bash
pip install -r requirements.txt
pip install -r requirements-windows.txt     # winsdk, pycaw, comtypes, pynput, hidapi
```

`requirements.lock` donne les versions de référence testées (voir le fichier). Sans les paquets Windows, le serveur fonctionne en
**mode simulation** (données d'exemple) ; l'onglet Fanatec affiche « Base Fanatec non détectée » sans `hidapi`.

## Lancement

Double-clique sur `Lancer Cockpit OS.bat` : il ouvre l'**application compagnon** (`companion_app/`), qui démarre et arrête le
serveur, affiche le QR code de connexion de la tablette, les appareils connectés et la configuration des raccourcis.

Sans le compagnon : `python main.py`. Le serveur écrit dans son journal l'adresse à ouvrir :

```
http://<ip-de-ce-pc>:8000/?token=<jeton>
```

**Le jeton est obligatoire** : l'adresse sans `?token=` renvoie 403. Il est créé au premier lancement dans `.cockpit_token`
(jamais commité) ; la variable d'environnement `COCKPIT_TOKEN` a priorité. Il peut être régénéré depuis le compagnon (puis
redémarrer le serveur et refaire le favori de la tablette).

## Configuration

| Variable | Rôle |
|---|---|
| `PORT` | Port du serveur (8000 par défaut) |
| `COCKPIT_HOST` | Adresse d'écoute. Par défaut `0.0.0.0` (toutes les interfaces) ; mettre l'IP de la carte réseau pour exclure un VPN |
| `COCKPIT_TOKEN` | Jeton d'accès (sinon `.cockpit_token`) |
| `DEEZER_USER_ID` | Identifiant du profil Deezer (sinon fichier `.deezer_user_id`, sinon pas de playlists personnelles) |
| `FANATEC_APP_PROCESSES` | Fragments du nom du processus de l'application Fanatec (défaut `fanalab`) |
| `FANATEC_BLOCK_WRITES_IF_APP` | `1` = refuser les écritures Fanatec tant que cette application tourne (sinon avertissement seulement) |
| `COCKPIT_WS_PING_INTERVAL` / `COCKPIT_WS_PING_TIMEOUT` | Pings WebSocket (30 s / 20 s) |

## Sécurité réseau

Le serveur est prévu pour un réseau local de confiance. Le jeton protège l'accès, mais le trafic n'est pas chiffré. Voir
`docs/Audit/resultats/sauvegardes/lot-I/RAPPORT_lot-I.md` (pare-feu : règle limitée au port 8000 et au sous-réseau) ; l'exposition au-delà du réseau
local (VPN, Internet) n'est pas prévue.

## Architecture

```
main.py              Point d'entrée (uvicorn)
config.py            Configuration centralisée
core/                app FastAPI, WebSocket, raccourcis, télémétrie, sécurité, tâches de fond
services/            Deezer, Windows (média, audio, Wi-Fi, Bluetooth), supervision, saisie à distance
fanatec/             Base Podium DD1 : lecture, écriture sur liste blanche, profils .pws
companion_app/       Application compagnon (interface graphique du PC)
web/                 Interface de la tablette (HTML, CSS, JavaScript sans framework)
scripts/             Tâche planifiée à droits élevés (Bluetooth)
tests/               Tests existants (tests/README.md) et tests d'audit (tests/audit/README.md)
docs/Audit/          Audit complet : constats, corrections par lot, rapports
```

## Protocole WebSocket (extrait)

Le client envoie des messages JSON `{"type": ..., ...}` sur `/ws?token=...` ; le serveur répond par des messages d'état
(`media.state`, `audio.state`, `system.state`, `apps.state`, …) et `error`. Principaux types entrants : `media.command`,
`audio.command`, `deezer.search`, `deezer.playlists`, `deezer.play`, `game.action`, `bluetooth.command`, `wifi.command`,
`topics` (abonnements). Les champs sont validés côté serveur (voir `core/websocket.py::_validate_message`). La page Fanatec
utilise un canal séparé, `/ws/fanatec`.

## Tests

```bash
pip install -r tests/requirements-dev.txt
python tests/run_all.py                    # tests existants
python tests/audit/run_audit_tests.py      # tests d'audit (hermétiques : aucune action réelle sur le PC)
```
