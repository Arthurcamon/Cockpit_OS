"""
Table UNIQUE des 13 réglages du Podium DD1 — la seule du code. La lecture HID,
(plus tard) l'écriture HID et l'écriture .pws, et l'interface s'appuient toutes
sur elle ; l'état envoyé à la page embarque cette table (voir `public_table`).

Source : mesures du spike (fanatec_spike/RAPPORT_FINAL.md) et prompt de cadrage.

Trois représentations d'un réglage :
  • octet   : valeur brute du rapport de lecture `FF 03` (0..255) ;
  • affiché : ce que voit le pilote (degrés, %, 'Linear'/'Peak'...) ;
  • .pws    : valeur du champ dans le JSON du profil.

Conventions de la valeur AFFICHÉE :
  • SEN : degrés (entier). AUTO = SEN_AUTO (2530), soit 10 × la valeur .pws 253.
  • BLI : 101 = « OFF ».
  • FFS : 'Linear' ou 'Peak'.

PLAGES — PROVISOIRES. Elles n'ont pas encore été relevées dans l'app Fanatec :
bornes prudentes, à vérifier puis corriger ICI seulement (rien d'autre à
modifier). Depuis la sous-étape B elles bornent aussi l'ÉCRITURE : une valeur
hors plage est refusée par le serveur.
"""

from dataclasses import dataclass
from typing import Optional, Union

Display = Union[int, str]

SEN_AUTO = 2530          # valeur affichée conventionnelle de SEN = AUTO
SEN_AUTO_BYTE = 126      # octet lu quand SEN = AUTO
BLI_OFF = 101


def _int8(b: int) -> int:
    return b - 256 if b > 127 else b


@dataclass(frozen=True)
class Setting:
    key: str                 # identifiant côté page (minuscules)
    abbr: str                # sigle affiché
    name: str                # nom complet
    group: str               # panneau de la page
    read_byte: int           # octet du rapport de lecture ; l'octet d'écriture est read_byte + 1
    pws_key: str             # clé dans le JSON <TuningMenuProfile> du .pws
    kind: str                # 'direct' | 'x10' | 'sen' | 'toggle'
    unit: str = ''
    minimum: int = 0         # plage PROVISOIRE, en valeur affichée
    maximum: int = 100
    step: int = 1            # pas, en valeur affichée
    options: tuple = ()      # pour kind='toggle' : libellés dans l'ordre des octets 0, 1, ...

    @property
    def write_byte(self) -> int:
        return self.read_byte + 1

    # ── octet -> affiché ────────────────────────────────────────────────────
    def from_byte(self, b: int) -> Optional[Display]:
        if self.kind == 'sen':
            return SEN_AUTO if b == SEN_AUTO_BYTE else 1270 + 10 * _int8(b)
        if self.kind == 'x10':
            return b * 10
        if self.kind == 'toggle':
            return self.options[b] if 0 <= b < len(self.options) else None
        return b

    # ── affiché -> octet (écriture HID, sous-étape B) ───────────────────────
    def to_byte(self, v) -> Optional[int]:
        """Valeur affichée -> octet de lecture ; None si elle n'a pas d'octet valide."""
        if isinstance(v, bool):
            return None
        if self.kind == 'toggle':
            return self.options.index(v) if isinstance(v, str) and v in self.options else None
        if not isinstance(v, int):
            return None
        if self.kind == 'sen':
            if v == SEN_AUTO:
                return SEN_AUTO_BYTE
            n, r = divmod(v - 1270, 10)
            return (n & 0xFF) if r == 0 and -128 <= n <= 127 else None
        if self.kind == 'x10':
            return v // 10 if v % 10 == 0 and 0 <= v // 10 <= 255 else None
        return v if 0 <= v <= 255 else None

    def writable_range_ok(self, v) -> bool:
        """Dans la plage autorisée à l'écriture. AUTO de SEN n'est jamais écrit (jamais testé)."""
        if self.kind == 'toggle':
            return isinstance(v, str) and v in self.options
        return isinstance(v, int) and not isinstance(v, bool) and self.minimum <= v <= self.maximum

    # ── affiché -> .pws (enregistrement dans le profil, sous-étape C) ───────
    def to_pws(self, v) -> Optional[int]:
        """Valeur affichée -> valeur du champ .pws (entier) ; None si impossible. AUTO de SEN -> 253."""
        if isinstance(v, bool):
            return None
        if self.kind == 'toggle':
            return self.options.index(v) if isinstance(v, str) and v in self.options else None
        if not isinstance(v, int):
            return None
        if self.kind == 'sen':
            return v // 10 if v % 10 == 0 else None      # 2530 (AUTO) -> 253
        return v                                          # 'direct' et 'x10' : le .pws contient la valeur affichée

    # ── .pws -> affiché ─────────────────────────────────────────────────────
    def from_pws(self, v) -> Optional[Display]:
        if v is None or isinstance(v, bool):
            return None
        try:
            n = int(round(float(v)))
        except (TypeError, ValueError):
            return None
        if self.kind == 'sen':
            return n * 10                      # 253 -> 2530 = AUTO
        if self.kind == 'toggle':
            return self.options[n] if 0 <= n < len(self.options) else None
        return n                               # 'direct' et 'x10' : le .pws contient la valeur affichée


S = Setting
SETTINGS: tuple = (
    #  clé    sigle  nom                         panneau            octet .pws   type      unité  min  max   pas
    S('sen', 'SEN', 'Sensitivity',              'DIRECTION',        3,  'SEN', 'sen',    '°',   90, 2520, 10),
    S('ffb', 'FFB', 'Force Feedback',           'DIRECTION',        4,  'FF',  'direct', '%',    0,  100,  1),
    S('ffs', 'FFS', 'FFB Scale',                'DIRECTION',        7,  'FFS', 'toggle', '',     0,    1,  1, ('Linear', 'Peak')),
    S('ndp', 'NDP', 'Natural Damper',           'EFFETS NATURELS', 13,  'NDP', 'direct', '%',    0,  100,  1),
    S('nfr', 'NFR', 'Natural Friction',         'EFFETS NATURELS', 14,  'NFR', 'direct', '%',    0,  100,  1),
    S('nin', 'NIN', 'Natural Inertia',          'EFFETS NATURELS', 21,  'NIN', 'direct', '%',    0,  100,  1),
    S('for', 'FOR', 'Force Effect',             'EFFETS DU JEU',   10,  'FOR', 'x10',    '%',    0,  100, 10),
    S('spr', 'SPR', 'Spring Effect',            'EFFETS DU JEU',   11,  'SPR', 'x10',    '%',    0,  100, 10),
    S('dpr', 'DPR', 'Damper Effect',            'EFFETS DU JEU',   12,  'DPR', 'x10',    '%',    0,  100, 10),
    S('fei', 'FEI', 'Force Effect Intensity',   'EFFETS DU JEU',   17,  'FEI', 'direct', '',     0,  100, 10),
    S('int', 'INT', 'FFB Interpolation Filter', 'FILTRE',          20,  'INT', 'direct', '',     0,   20,  1),
    S('brf', 'BRF', 'Brake Force',              'PÉDALES',         15,  'BRF', 'direct', '%',    1,  100,  1),
    S('bli', 'BLI', 'Brake Level Indicator',    'PÉDALES',          6,  'BLI', 'direct', '',     1,  BLI_OFF, 1),
)
BY_KEY = {s.key: s for s in SETTINGS}

# Octets du rapport de lecture qui ne correspondent à aucun réglage géré : ils
# ne seront jamais écrits, toujours recopiés tels que lus (2 = numéro de setup).
UNMANAGED_BYTES = (2, 5, 8, 9, 16, 18, 19, 22, 23, 24, 25)

assert len(SETTINGS) == 13 and len({s.read_byte for s in SETTINGS}) == 13
assert not {s.read_byte for s in SETTINGS} & set(UNMANAGED_BYTES)


def decode_report(report: bytes) -> dict:
    """Rapport de lecture `FF 03` (64 octets) -> {clé: valeur affichée}."""
    return {s.key: s.from_byte(report[s.read_byte]) for s in SETTINGS}


def decode_pws(tuning: dict) -> dict:
    """JSON <TuningMenuProfile> d'un .pws -> {clé: valeur affichée} (None si champ absent)."""
    return {s.key: s.from_pws(tuning.get(s.pws_key)) for s in SETTINGS}


def public_table() -> list:
    """La table telle qu'envoyée à la page (elle n'en garde aucune copie en dur)."""
    return [{
        'key': s.key, 'abbr': s.abbr, 'name': s.name, 'group': s.group, 'unit': s.unit,
        'min': s.minimum, 'max': s.maximum, 'step': s.step,
        'options': list(s.options), 'kind': s.kind,
    } for s in SETTINGS]
