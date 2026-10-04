"""
Identification du profil actif, dans cet ordre — on s'arrête au premier niveau
qui donne UN profil unique :

  1. « voiture » : nom exact du véhicule (« BMW M Team WRT 2024 #15:LM ») ->
     « LMU » + caractères alphanumériques -> balise exacte de la liaison.
  2. « equipe »  : équipe (+ numéro) comparés au CarName des liaisons.
  3. « etat »    : état de la base identique au tuning d'un seul profil
     candidat. Valable seulement juste après un chargement, avant toute
     modification : c'est le service qui décide QUAND relancer la résolution.
  4. « manuel »  : choix fait sur la page parmi les candidats.

L'identité de la voiture (niveaux 1 et 2) n'est pas encore dans la télémétrie :
`car` peut être vide, les niveaux 3 et 4 fonctionnent alors seuls.
"""

import re
from dataclasses import dataclass, field
from typing import Optional

from fanatec.profiles import Library, Profile


@dataclass
class Resolution:
    profile: Optional[Profile] = None
    method: str = ''                 # 'voiture' | 'equipe' | 'etat' | 'manuel' | ''
    level: int = 0
    candidates: list = field(default_factory=list)   # fichiers proposés au choix manuel


def _alnum(s: str) -> str:
    return re.sub(r'[^0-9a-z]', '', (s or '').lower())


def vehicle_tag(vehicle_name: str) -> str:
    """« BMW M Team WRT 2024 #15:LM » -> « LMUBMWMTeamWRT202415LM »."""
    return 'LMU' + re.sub(r'[^0-9A-Za-z]', '', vehicle_name or '')


def _unique(files) -> Optional[str]:
    distinct = {f.lower(): f for f in files}
    return next(iter(distinct.values())) if len(distinct) == 1 else None


def resolve(lib: Library, car: dict, base_values: Optional[dict], manual_file: Optional[str]) -> Resolution:
    known = {f.lower(): p for f, p in lib.profiles.items()}

    def usable(file: str) -> Optional[Profile]:
        return known.get((file or '').lower())

    # 1. nom exact du véhicule -> balise exacte
    name = (car or {}).get('vehicle_name')
    if name:
        tag = vehicle_tag(name).lower()
        hit = _unique(b.profile_file for b in lib.bindings if b.tag.lower() == tag and usable(b.profile_file))
        if hit:
            return Resolution(usable(hit), 'voiture', 1)

    # 2. équipe (+ numéro) comparés au CarName
    narrowed = []
    team = _alnum((car or {}).get('team'))
    if team:
        hits = [b for b in lib.bindings if team in _alnum(b.car_name) and usable(b.profile_file)]
        number = str((car or {}).get('number') or '').strip()
        if number:
            exact = [b for b in hits if re.search(r'#0*' + re.escape(number.lstrip('0') or '0') + r'\b', b.car_name)]
            hits = exact or hits
        narrowed = sorted({usable(b.profile_file).file for b in hits})
        if len(narrowed) == 1:
            return Resolution(usable(narrowed[0]), 'equipe', 2)

    # Candidats pour les niveaux 3 et 4 : ceux du niveau 2 s'il en a trouvé, sinon tous les profils.
    candidates = narrowed or sorted(f for f, p in lib.profiles.items() if not p.error)   # jamais un fichier illisible

    # 3. état de la base identique au tuning d'un seul candidat
    if base_values:
        same = [f for f in candidates if usable(f).complete and usable(f).values == base_values]
        if len(same) == 1:
            return Resolution(usable(same[0]), 'etat', 3, candidates)

    # 4. choix manuel
    if manual_file and usable(manual_file):
        return Resolution(usable(manual_file), 'manuel', 4, candidates)

    return Resolution(None, '', 0, candidates)
