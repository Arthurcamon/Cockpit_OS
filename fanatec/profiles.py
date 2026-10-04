"""
Lecture des profils de l'app Fanatec — LECTURE SEULE, aucun fichier n'est écrit.

  • Profils  : <SETTINGS_DIR>/<sous-dossier>/*.pws — XML en UTF-8 avec BOM ; le
    tuning est une ligne de JSON compact dans <TuningMenuProfile><JSON>…</JSON>.
  • Liaisons : <BINDINGS_FILE> — lignes
    <BaliseVoiture Profile="Nom du profil.pws" CarName="Modèle - Équipe #nn"/>.

Le dossier AppData\\Local\\Fanatec\\FanaLab est périmé : il est ignoré.
Chemins modifiables par variables d'environnement (tests, autre installation).
"""

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from xml.etree import ElementTree

from core.logger import get_logger
from fanatec.settings import SETTINGS, decode_pws

logger = get_logger(__name__)

_ROOT = Path(os.environ.get('FANATEC_DIR', r'C:\Users\Public\Fanatec\OneFanatec'))
SETTINGS_DIR = Path(os.environ.get('FANATEC_SETTINGS_DIR', _ROOT / 'settings'))
BINDINGS_FILE = Path(os.environ.get('FANATEC_BINDINGS_FILE', _ROOT / 'xml' / 'ProfileCarsList_LMU.xml'))

_TUNING_RE = re.compile(r'<TuningMenuProfile\b[^>]*>.*?<JSON>(.*?)</JSON>', re.DOTALL)
_PWS_KEYS = {s.pws_key for s in SETTINGS}


@dataclass
class Profile:
    file: str                      # nom du fichier, ex. « LMU BMW M Hybrid V8.pws »
    name: str                      # sans l'extension
    values: dict                   # {clé: valeur affichée}, None pour un champ absent
    error: str = ''                # non vide si le fichier n'a pas pu être lu
    path: str = ''                 # chemin complet du fichier (utilisé par l'enregistrement, sous-étape C)

    @property
    def complete(self) -> bool:
        return not self.error and all(v is not None for v in self.values.values())


@dataclass
class Binding:
    tag: str                       # nom de la balise, ex. « LMUBMWMTeamWRT202415LM »
    profile_file: str
    car_name: str


@dataclass
class Library:
    profiles: dict = field(default_factory=dict)      # fichier -> Profile
    bindings: list = field(default_factory=list)
    errors: list = field(default_factory=list)

    def cars_using(self, profile_file: str) -> int:
        """Nombre de voitures liées à ce profil."""
        return sum(1 for b in self.bindings if b.profile_file.lower() == profile_file.lower())


def _find_tuning(obj):
    """Le dictionnaire qui porte les réglages (au premier niveau, ou imbriqué)."""
    if isinstance(obj, dict):
        if len(_PWS_KEYS & obj.keys()) >= 3:
            return obj
        for v in obj.values():
            found = _find_tuning(v)
            if found is not None:
                return found
    elif isinstance(obj, list):
        for v in obj:
            found = _find_tuning(v)
            if found is not None:
                return found
    return None


def read_profile(path: Path) -> Profile:
    empty = {s.key: None for s in SETTINGS}
    full = str(path)
    try:
        text = path.read_bytes().decode('utf-8-sig')
    except (OSError, UnicodeDecodeError) as e:
        return Profile(path.name, path.stem, empty, f"lecture impossible : {e}", full)
    m = _TUNING_RE.search(text)
    if not m:
        return Profile(path.name, path.stem, empty, "bloc <TuningMenuProfile><JSON> introuvable", full)
    try:
        tuning = _find_tuning(json.loads(m.group(1)))
    except ValueError as e:
        return Profile(path.name, path.stem, empty, f"JSON du tuning invalide : {e}", full)
    if tuning is None:
        return Profile(path.name, path.stem, empty, "aucun réglage connu dans le JSON du tuning", full)
    return Profile(path.name, path.stem, decode_pws(tuning), '', full)


def read_bindings(path: Path) -> list:
    try:
        root = ElementTree.fromstring(path.read_bytes())
    except (OSError, ElementTree.ParseError) as e:
        logger.warning(f"Liaisons Fanatec illisibles ({path}) : {e}")
        return []
    out = []
    for el in root.iter():
        prof, car = el.attrib.get('Profile'), el.attrib.get('CarName')
        if prof:
            out.append(Binding(el.tag, prof, car or ''))
    return out


def load_library() -> Library:
    """Les .pws sont dans des SOUS-DOSSIERS de SETTINGS_DIR (un par jeu/plateforme,
    ex. « 11_2 » pour LMU). Une liaison ne donne que le NOM du fichier : on ne
    garde que les dossiers qui contiennent au moins un profil lié à une voiture
    (ceux du jeu), pour ne pas mêler les profils des autres jeux ni un fichier de
    test posé ailleurs. Sans aucune liaison résolue, on garde tous les dossiers."""
    lib = Library()
    if BINDINGS_FILE.is_file():
        lib.bindings = read_bindings(BINDINGS_FILE)
    else:
        lib.errors.append(f"fichier de liaisons introuvable : {BINDINGS_FILE}")
    if not SETTINGS_DIR.is_dir():
        lib.errors.append(f"dossier des profils introuvable : {SETTINGS_DIR}")
        return lib
    files = sorted(SETTINGS_DIR.rglob('*.pws'))
    referenced = {b.profile_file.lower() for b in lib.bindings}
    game_dirs = {p.parent for p in files if p.name.lower() in referenced}
    if game_dirs:
        files = [p for p in files if p.parent in game_dirs]
    for path in files:
        if path.name in lib.profiles:
            lib.errors.append(f"{path.name} : doublon dans {path.parent.name} ignoré")
            continue
        p = read_profile(path)
        lib.profiles[p.file] = p
        if p.error:
            lib.errors.append(f"{p.file} : {p.error}")
    known = {f.lower() for f in lib.profiles}
    for name in sorted({b.profile_file for b in lib.bindings if b.profile_file.lower() not in known}):
        lib.errors.append(f"profil lié à une voiture mais introuvable : {name}")
    return lib
