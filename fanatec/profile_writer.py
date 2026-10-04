"""
Enregistrement des réglages dans un profil .pws — SOUS-ÉTAPE C.

Règles (cadrage) :
  • On ne remplace que les paires "CLÉ":valeur concernées dans la ligne JSON du
    <TuningMenuProfile>. Pas de réécriture du XML par un parseur : BOM, CRLF,
    ordre des clés, autres sections (dont les autres blocs <JSON>), bloc Device,
    CBP et SetupIDX restent identiques OCTET POUR OCTET.
  • Sauvegarde AVANT toute modification, dans un dossier de Cockpit (jamais dans
    `settings` : l'app Fanatec afficherait tout .pws de ce dossier comme un
    profil). 10 sauvegardes gardées par profil.
  • Écriture atomique : fichier temporaire SANS extension .pws dans le même
    dossier, puis remplacement.
  • Relecture : XML et JSON valides, nouvelles valeurs présentes, reste du fichier
    identique (vérifié par deux méthodes). Sinon : restauration de la sauvegarde.
  • Journal : date, profil, réglage, ancienne et nouvelle valeur.
"""

import datetime
import json
import os
import re
import time
from pathlib import Path
from xml.etree import ElementTree

from core.logger import get_logger
from fanatec.profiles import _find_tuning

logger = get_logger(__name__)

BACKUP_ROOT = Path(os.environ.get('FANATEC_BACKUP_DIR', Path(__file__).resolve().parent.parent / 'data' / 'fanatec'))
BACKUPS_KEPT = 10
TMP_SUFFIX = '.cockpit-tmp'                    # surtout pas « .pws »

# Le JSON du tuning : le premier <JSON> DANS le bloc <TuningMenuProfile> (jamais celui d'une autre section).
_TUNING_JSON_RE = re.compile(r'<TuningMenuProfile\b[^>]*>(?:(?!</TuningMenuProfile>).)*?<JSON>(.*?)</JSON>', re.DOTALL)


class SaveError(Exception):
    """Enregistrement impossible ou échoué (le fichier d'origine est intact ou a été restauré)."""


def _key_re(key: str):
    return re.compile(r'"' + re.escape(key) + r'"\s*:')


def _int_token_re(key: str):
    # valeur ENTIÈRE seulement : « 60.0 » ne correspond pas (format inattendu -> refus).
    return re.compile(r'("' + re.escape(key) + r'"\s*:\s*)(-?\d+)(?=\s*[,}])')


def plan_edits(text: str, changes: dict) -> list:
    """{clé .pws: entier} -> [(début, fin, ancien, nouveau)] positions dans `text`, triées."""
    m = _TUNING_JSON_RE.search(text)
    if not m:
        raise SaveError("bloc <TuningMenuProfile><JSON> introuvable")
    jtxt, base = m.group(1), m.start(1)
    try:
        tuning = _find_tuning(json.loads(jtxt))
    except ValueError as e:
        raise SaveError(f"JSON du tuning invalide : {e}")
    if tuning is None:
        raise SaveError("aucun réglage connu dans le JSON du tuning")
    edits = []
    for key, new in changes.items():
        if not isinstance(new, int) or isinstance(new, bool):
            raise SaveError(f"{key} : valeur {new!r} non entière")
        if key not in tuning:
            raise SaveError(f"{key} : champ absent du profil")
        if len(_key_re(key).findall(jtxt)) != 1:
            raise SaveError(f"{key} : clé présente plusieurs fois dans le JSON du tuning (ambigu)")
        mt = _int_token_re(key).search(jtxt)
        if not mt:
            raise SaveError(f"{key} : valeur du profil non entière (format inattendu)")
        if int(mt.group(2)) == new:
            continue                                    # déjà à cette valeur : rien à remplacer
        edits.append((base + mt.start(2), base + mt.end(2), mt.group(2), str(new)))
    return sorted(edits)


def apply_edits(text: str, edits: list) -> str:
    out = text
    for start, end, _old, new in sorted(edits, reverse=True):
        out = out[:start] + new + out[end:]
    return out


def _masked_tuning(text: str, keys) -> str:
    """Le fichier avec les nombres des clés visées remplacés par un repère : sert à vérifier que
    TOUT LE RESTE est identique, indépendamment de la méthode de remplacement."""
    m = _TUNING_JSON_RE.search(text)
    jtxt = m.group(1)
    for k in keys:
        jtxt = _int_token_re(k).sub(lambda mm: mm.group(1) + '\x00', jtxt)
    return text[:m.start(1)] + jtxt + text[m.end(1):]


def _verify(path: Path, raw: bytes, expected: bytes, changes: dict) -> None:
    got = path.read_bytes()
    if got != expected:
        raise SaveError("le fichier relu n'est pas celui attendu")
    if got.startswith(b'\xef\xbb\xbf') != raw.startswith(b'\xef\xbb\xbf'):
        raise SaveError("BOM modifié")
    if got.count(b'\r\n') != raw.count(b'\r\n') or got.count(b'\n') != raw.count(b'\n'):
        raise SaveError("fins de ligne modifiées")
    try:
        ElementTree.fromstring(got)
    except ElementTree.ParseError as e:
        raise SaveError(f"XML invalide après écriture : {e}")
    text_new, text_old = got.decode('utf-8'), raw.decode('utf-8')
    m = _TUNING_JSON_RE.search(text_new)
    try:
        tuning = _find_tuning(json.loads(m.group(1)))
    except (ValueError, AttributeError) as e:
        raise SaveError(f"JSON invalide après écriture : {e}")
    for key, new in changes.items():
        if tuning is None or tuning.get(key) != new:
            raise SaveError(f"{key} : nouvelle valeur absente après écriture")
    if _masked_tuning(text_new, changes) != _masked_tuning(text_old, changes):
        raise SaveError("une partie du fichier autre que les valeurs visées a changé")


def _atomic_write(path: Path, data: bytes) -> None:
    tmp = path.with_name(path.name + TMP_SUFFIX)
    try:
        with open(tmp, 'wb') as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        try:
            tmp.unlink()
        except OSError:
            pass


def _backup(path: Path, raw: bytes) -> Path:
    folder = BACKUP_ROOT / re.sub(r'[^\w.\- ]', '_', path.stem)
    folder.mkdir(parents=True, exist_ok=True)
    ignore = BACKUP_ROOT / '.gitignore'
    if not ignore.exists():
        ignore.write_text('*\n', encoding='utf-8')          # les sauvegardes ne vont pas dans git
    stamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f')[:-3]
    target = folder / f'{stamp}.pws.bak'
    n = 1
    while target.exists():
        n += 1
        target = folder / f'{stamp}_{n}.pws.bak'
    target.write_bytes(raw)
    for old in sorted(folder.glob('*.pws.bak'))[:-BACKUPS_KEPT]:
        try:
            old.unlink()
        except OSError:
            pass
    return target


def _journal(entry: dict) -> None:
    try:
        BACKUP_ROOT.mkdir(parents=True, exist_ok=True)
        with open(BACKUP_ROOT / 'journal.jsonl', 'a', encoding='utf-8') as f:
            f.write(json.dumps(entry, ensure_ascii=False) + '\n')
    except OSError as e:
        logger.warning(f"Journal Fanatec non écrit : {e}")


def save_profile(path, changes: dict, labels: dict = None, profile: str = '', _verify_hook=None) -> dict:
    """Remplace les valeurs `changes` ({clé .pws: entier}) dans le .pws. `labels` : {clé: (sigle, ancien, nouveau)}
    affichés dans le journal. Retourne {'status': 'ok'|'noop', 'backup': ..., 'changes': [...]}."""
    path = Path(path)
    if path.suffix.lower() != '.pws' or not path.is_file():
        raise SaveError(f"profil introuvable : {path.name}")
    try:
        raw = path.read_bytes()
        text = raw.decode('utf-8')
    except (OSError, UnicodeDecodeError) as e:
        raise SaveError(f"lecture impossible : {e}")
    edits = plan_edits(text, changes)
    if not edits:
        return {'status': 'noop', 'backup': '', 'changes': []}
    expected = apply_edits(text, edits).encode('utf-8')
    backup = _backup(path, raw)
    try:
        _atomic_write(path, expected)
        (_verify_hook or _verify)(path, raw, expected, changes)
    except SaveError as e:
        _restore(path, raw, backup)
        raise SaveError(f"{e} — profil restauré depuis la sauvegarde")
    except OSError as e:
        _restore(path, raw, backup)
        raise SaveError(f"écriture impossible : {e} — profil restauré depuis la sauvegarde")
    done = [{'key': k, 'old': o, 'new': n} for (_s, _e, o, n), k in zip(edits, _keys_in_order(text, changes, edits))]
    _journal({'time': datetime.datetime.now().isoformat(timespec='seconds'), 'profile': profile or path.name,
              'file': path.name, 'backup': str(backup),
              'changes': [{'key': d['key'], 'label': (labels or {}).get(d['key']), 'pws_old': d['old'], 'pws_new': d['new']}
                          for d in done]})
    logger.info(f"Profil Fanatec {path.name} : " + ', '.join(f"{d['key']} {d['old']}->{d['new']}" for d in done))
    return {'status': 'ok', 'backup': str(backup), 'changes': done}


def _keys_in_order(text: str, changes: dict, edits: list) -> list:
    """Clé correspondant à chaque édition (les éditions sont triées par position)."""
    m = _TUNING_JSON_RE.search(text)
    base = m.start(1)
    by_pos = {}
    for key in changes:
        mt = _int_token_re(key).search(m.group(1))
        if mt:
            by_pos[base + mt.start(2)] = key
    return [by_pos[e[0]] for e in edits]


def _restore(path: Path, raw: bytes, backup: Path) -> None:
    try:
        _atomic_write(path, raw)
        if path.read_bytes() != raw:
            logger.error(f"Restauration de {path.name} incomplète : sauvegarde dans {backup}")
    except OSError as e:
        logger.error(f"Restauration de {path.name} impossible ({e}) : sauvegarde dans {backup}")
