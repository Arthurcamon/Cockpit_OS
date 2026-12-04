# Ingénieur de course, phases 0 et 1 — plan de mise en œuvre

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** renommer les deux dashs, passer l'électronique de l'iPad au style C, puis pouvoir enregistrer une séance et la rejouer.

**Architecture:** phase 0 = interface seule. Phase 1 = un enregistreur côté serveur qui garde le corps **brut** de chaque envoi du plugin (donc aussi les trames refusées et les champs inconnus), un outil en ligne de commande qui résume et rejoue un relevé, et une carte dans l'onglet Diagnostic du compagnon.

**Tech Stack:** Python 3 (FastAPI, Pydantic, gzip, httpx), customtkinter, HTML / CSS / JavaScript ES5. Tests : scripts de `tests/` (`check` / `finish`), Playwright (Edge).

**Spec:** [SPEC-ingenieur-LMU.md](SPEC-ingenieur-LMU.md) (§ 4.4, § 7, § 8 phases 0 et 1).

Les phases 2 à 7 auront chacune leur plan : elles dépendent de ce que montreront les premiers relevés (cause de la panne du classement, unités des dégâts et de la météo).

## Global Constraints

- Avant le premier changement de code : l'utilisateur confirme que la copie est à jour.
- Une phase à la fois. Sauvegarde des fichiers modifiés dans `archive/avant_<phase>_<date>/` avant de commencer ; à la fin : journal, essais à faire, rapport, puis **attendre l'accord**.
- **Pas de commit ni d'envoi sur GitHub sans demande de l'utilisateur** (remplace les étapes « Commit » habituelles).
- iPad : JavaScript ES5, Safari 15 (ni `color-mix`, ni `cqw`, ni `round()` CSS). La button box garde sa taille et sa place.
- Interface et documentation en français. Ni flou ni ombres animées.
- Les tests ne commandent jamais le vrai PC et n'écrivent jamais dans `data/` (variables posées par `tests/_common.start_server`).
- Noms visibles : « Le Mans Ultimate » (ex-Endurance), « Forza Horizon 5 » (ex-Cockpit). Identifiants internes, noms de fichiers et « Cockpit OS » inchangés.
- Suite complète à la fin de chaque phase : `PYTHONUTF8=1 python tests/run_all.py` sans filtre (nombre de suites vérifié au résumé).

## Review Focus

1. Disque plein ou dossier non inscriptible pendant un relevé : le relevé s'arrête avec un message ; la télémétrie des tablettes continue (tâche 3).
2. Serveur arrêté ou planté pendant un relevé : le fichier reste lisible jusqu'au dernier vidage (tâches 3 et 4).
3. Trame refusée par le serveur (type inattendu dans le classement) : elle est quand même enregistrée, et le résumé la signale (tâches 3 et 4).
4. Relevé oublié : arrêt automatique à 4 h ou 1 Go (tâche 3).
5. Valeur d'électronique longue (« Detached ») ou absente : reste dans sa case ; absente = « — » (tâche 2).

---

## Phase 0 — noms et électronique

### Task 1: Noms des dashs

**Files:**
- Modify: `web/tabs/automobile.html` (titres des deux cartes, vers les lignes 25 et 38), `web/js/app.js` (table des titres, vers les lignes 142-143), `companion_app/tabs/diagnostic_tab.py` (texte de l'interrupteur « Bascules automatiques », ligne 101)
- Create: `tests/test_dash_names.py`
- Modify: `tests/run_all.py` (ajouter la suite avant `test_browser_tabs.py`)

**Interfaces:** aucune. Les identifiants `dashboard` / `endurance` ne changent pas.

- [ ] **Step 1:** écrire `tests/test_dash_names.py` (lecture des fichiers, sans navigateur) avec ces contrôles : `automobile.html` contient `>Forza Horizon 5</span>` et `>Le Mans Ultimate</span>`, et plus `>Cockpit</span>` ni `>Endurance</span>` ; `app.js` contient `dashboard: 'Forza Horizon 5'` et `endurance: 'Le Mans Ultimate'` ; `diagnostic_tab.py` contient `la Samsung sur Le Mans Ultimate`.
- [ ] **Step 2:** `python tests/test_dash_names.py` → `RESULTAT: ECHECS`.
- [ ] **Step 3:** faire les trois remplacements. Vérifier que « Le Mans Ultimate » tient sur la carte du lanceur sans modifier `automobile.css` (règle permanente) ; si ce n'est pas le cas, s'arrêter et le signaler.
- [ ] **Step 4:** `python tests/test_dash_names.py` → `RESULTAT: TOUT OK` ; capture du lanceur à 1920 × 1200 contrôlée à l'œil.
- [ ] **Step 5:** noter dans `CLAUDE.md` les nouveaux noms et l'autorisation accordée pour les dashs Cockpit et Endurance (2026-12-04).

### Task 2: Électronique de l'iPad, style C

**Files:**
- Modify: `web/combine.html` (bloc `#elec`, lignes 132-141), `web/css/combine.css` (règles `.elec`, lignes 107-113), `web/js/combine-tab-course.js` (seulement si une classe change), `tests/test_combine_page.py`
- Référence visuelle : `docs/ipad/maquette/ingenieur-2026-12/ipad-electronique-C.png`

**Interfaces:**
- Produces: `#elec` contient trois `section` (`h4` + `div.grp`), chaque case garde `data-e="abs|bb|bbm|tc|tcs|tcc|arbf|arbr"`, `.num`, `.cap` et la classe `.flash` : le JavaScript existant fonctionne sans changement de nom.

- [ ] **Step 1:** dans `tests/test_combine_page.py`, remplacer le sélecteur `'#elec > div, .ty, .btn'` par `'#elec [data-e], .ty, .btn'` et ajouter :

```python
grp = ev("""[...document.querySelectorAll('#elec section')].map(s => [s.querySelector('h4').textContent,
    [...s.querySelectorAll('[data-e]')].map(c => c.dataset.e + ':' + c.querySelector('.cap').textContent)])""")
check(grp == [["Freinage", ["abs:ABS", "bb:BB", "bbm:MIG"]], ["Antipatinage", ["tc:TC", "tcs:Slip", "tcc:Cut"]],
              ["Barres", ["arbf:AV", "arbr:AR"]]], f"électronique en trois blocs ({grp})")
h = ev("Math.round(document.getElementById('elec').getBoundingClientRect().height)")
check(h == 150, f"bloc électronique : 150 px comme avant, la button box ne bouge pas ({h})")
```

  Le contrôle existant « aucun texte ne sort de sa case, même Detached » reste (Review Focus 5). Ajouter, avec une trame sans `abs` : `check(ev("document.querySelector('[data-e=abs] .num').textContent") == "—", "ABS absent : —")`.
- [ ] **Step 2:** `python tests/run_all.py combine_page` → échec sur « trois blocs ».
- [ ] **Step 3:** réécrire le balisage et le style. Valeurs de la maquette : bloc 150 px de haut, `gap` 10 px, largeurs proportionnelles `flex` 3 / 3 / 2, fond `var(--card)`, rayon 22 px ; titre 13 px mono majuscules, couleur du groupe (`--red`, `--blue`, `--orange`), centré, filet de 2 px dessous ; valeur en `var(--ui)` 400, 38 px (remplace la police à points pour ces cases uniquement) ; nom court 12 px dessous ; `.num.long` à 17 px ; `.flash` = fond `var(--ink)`, texte `var(--on-ink)`, rayon 14 px.
- [ ] **Step 4:** `python tests/run_all.py combine_page` → OK. Capture à 768 × 1024 comparée à la référence ; rejouer à 768 × 954 (hauteur sans plein écran) : rien de coupé.
- [ ] **Step 5 (fin de phase 0):** suite complète → toutes OK ; journal, `ESSAIS-A-FAIRE.md` (noms sur la Samsung, électronique lisible depuis le siège, surbrillance au réglage) ; rapport ; **attendre l'accord**.

---

## Phase 1 — enregistreur et rejoueur

### Task 3: Enregistreur côté serveur

**Files:**
- Create: `core/recorder.py`, `tests/test_recorder.py`
- Modify: `core/telemetry.py` (route `/telemetry/ingest`), `core/app.py` (routes `/api/recorder`, fermeture du relevé à l'arrêt du serveur), `tests/_common.py` (`COCKPIT_RECORD_DIR=str(OUT / "recordings")`), `tests/run_all.py`

**Interfaces — Produces:**
- `core.recorder.record_dir() -> Path` : `COCKPIT_RECORD_DIR` sinon `data/recordings`.
- `Recorder(clock=time.monotonic, min_interval=0.2, max_seconds=4*3600, max_bytes=1_000_000_000)` ; instance partagée `recorder`.
- `.start() -> dict`, `.stop() -> dict`, `.status() -> dict`, `.ingest_raw(body: bytes) -> None` (ne lève jamais).
- `status` : `{"recording": bool, "file": str | None, "frames": int, "seconds": float, "bytes": int, "error": str | None, "folder": str}`.
- Fichier `seance_AAAA-MM-JJ_HHhMMmSS.jsonl.gz` ; une ligne par trame : `{"t": secondes depuis le début (3 décimales), "raw": corps de la requête en texte}`. Vidage (`flush`) au plus toutes les 2 s.
- `GET /api/recorder`, `POST /api/recorder/start`, `POST /api/recorder/stop` (jeton obligatoire), réponse = `status`.

- [ ] **Step 1:** écrire `tests/test_recorder.py`. Partie unitaire (horloge simulée, dossier temporaire) : `start` crée le fichier et `recording` est vrai ; deux trames à 0,05 s d'écart → 1 ligne ; à 0,25 s → 2 lignes ; `stop` ferme et le fichier se relit avec `gzip` ; `ingest_raw` hors relevé n'écrit rien ; `start` deux fois garde le même fichier ; après `max_seconds` simulé → `recording` faux et `error == "arrêt automatique : durée maximale"` ; avec `max_bytes=1` → `error == "arrêt automatique : taille maximale"` ; écriture qui lève `OSError` (fichier remplacé par un faux) → `ingest_raw` ne lève pas, `recording` faux, `error` commence par `écriture impossible`. Partie serveur (`BASE`, `TOKEN` de `_common`) : sans jeton → 401 ou 403 ; démarrer ; envoyer une trame valide (200) puis, 0,3 s après, `{"timestamp": 1, "standings": [{"position": "premier"}]}` (422) ; arrêter ; le fichier sous `tests/.output/recordings` contient **les deux** corps.
- [ ] **Step 2:** `python tests/run_all.py recorder` → échec (module absent).
- [ ] **Step 3:** écrire `core/recorder.py`. Brancher la capture par une **dépendance** de la route d'ingestion, qui s'exécute aussi quand le corps est refusé :

```python
async def _record_raw(request: Request) -> None:
    from core.recorder import recorder
    recorder.ingest_raw(await request.body())

@router.post("/telemetry/ingest", dependencies=[Depends(_record_raw)])
```

  La réponse et le comportement de la route restent identiques. Les trois routes `/api/recorder` suivent le modèle de `/api/race-state` (`Depends(verify_token)`). Si le test 422 ne voit pas le corps refusé, capturer dans un gestionnaire d'exception de validation limité à `/telemetry/ingest`.
- [ ] **Step 4:** `python tests/run_all.py recorder` puis `server` → OK (`test_server_perf` ne se dégrade pas).

### Task 4: Résumer et rejouer un relevé

**Files:**
- Create: `core/replay.py`, `tools/rejouer.py`
- Modify: `tests/test_recorder.py`

**Interfaces:**
- Consumes: format de fichier de la tâche 3.
- Produces: `read_recording(path) -> Iterator[tuple[float, str]]` (s'arrête sans erreur sur un fichier tronqué) ; `summarize(path) -> dict` avec `{"frames": int, "seconds": float, "rejected": int, "first_error": str | None, "session_types": list[str], "tracks": list[str], "max_standings": int, "unknown_keys": list[str]}` (`unknown_keys` = clés de premier et second niveau absentes de `TelemetryIngestModel`) ; `replay(path, post: Callable[[str], None], speed=1.0, start=0.0, sleep=time.sleep) -> int` (nombre de trames envoyées).
- Commande : `python tools/rejouer.py <fichier> --resume` (résumé seul) ou `[--url http://127.0.0.1:8000/telemetry/ingest] [--speed 1] [--from 0]`.

- [ ] **Step 1:** ajouter les tests, sur un fichier fabriqué de 3 trames (t = 0, 1, 3 ; la 3ᵉ invalide ; la 2ᵉ avec 2 pilotes et une clé `damage`) :

```python
s = summarize(path)
check((s["frames"], s["seconds"], s["rejected"], s["max_standings"]) == (3, 3.0, 1, 2), f"résumé ({s})")
check("position" in s["first_error"] and "damage" in s["unknown_keys"], "refus expliqué, clé inconnue signalée")
sent, waits = [], []
check(replay(path, sent.append, speed=2, sleep=waits.append) == 3 and waits == [0.5, 1.0], f"rejoué deux fois plus vite ({waits})")
check(replay(path, sent.append, start=1.0, sleep=lambda s: None) == 2, "départ à 1 s")
```

  Puis tronquer les 10 derniers octets du fichier : `list(read_recording(path))` ne lève pas (Review Focus 2).
- [ ] **Step 2:** `python tests/run_all.py recorder` → échec.
- [ ] **Step 3:** écrire les deux fichiers. `tools/rejouer.py` ajoute la racine du dépôt à `sys.path`, affiche le résumé en français et envoie avec `httpx` ; un refus du serveur est compté, pas fatal.
- [ ] **Step 4:** tests OK ; `python tools/rejouer.py <relevé de test> --resume` affiche un résumé lisible.

### Task 5: Carte « Relevé de séance » dans le Diagnostic

**Files:**
- Modify: `companion_app/tabs/diagnostic_tab.py`, `tests/test_companion_diagnostic.py`

**Interfaces:**
- Consumes: routes de la tâche 3, `_api(method, path)` existant.
- Produces: `recorder_text(status: dict) -> str` : en cours → `"Enregistrement · 3 min 12 s · 4,1 Mo · 960 trames"` ; arrêté après un relevé → `"Dernier relevé : <nom du fichier>"` ; erreur → le texte de `error` ; sinon `"Aucun relevé"`.

- [ ] **Step 1:** ajouter les tests des quatre textes, puis, dans la fenêtre simulée (`fake_api` renvoie un statut pour `/api/recorder`) : un libellé « Relevé de séance » et un bouton « Démarrer le relevé » existent, et `/api/recorder` est interrogé.
- [ ] **Step 2:** `python tests/test_companion_diagnostic.py` → échec.
- [ ] **Step 3:** ajouter la carte sous « Forcer l'état » : état, bouton « Démarrer le relevé » / « Arrêter le relevé », bouton « Ouvrir le dossier » (`os.startfile(status["folder"])`), phrase « Les relevés contiennent les noms des pilotes : ils restent sur ce PC. ». Vérifier que la carte est visible à la taille par défaut de la fenêtre du compagnon ; sinon rendre le panneau défilant.
- [ ] **Step 4:** `python tests/test_companion_diagnostic.py` → OK.
- [ ] **Step 5 (fin de phase 1):** suite complète → toutes OK ; vérifier que `git status` ne montre aucun relevé (`data/` ignoré) ; journal, `ESSAIS-A-FAIRE.md` avec la marche à suivre pour les relevés demandés (un essai, une qualification et une course **avec d'autres voitures**, dont si possible une avec pluie et un choc) ; rapport ; **attendre l'accord**.
