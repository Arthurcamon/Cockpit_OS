"""Page de séance du dash Le Mans Ultimate (dash simplifié, 2026-12-11 ; docs/ipad/SPEC-dash-simplifie-LMU.md § 5.3).

La page suit le type de séance du jeu (essais, qualification, course). Le bouton « Séance » (iPad ou Samsung) passe à la
suivante ; ce choix tient jusqu'au prochain changement de séance du jeu. Le serveur diffuse {"type": "dash.page", ...}.
"""
from typing import Optional

PAGES = ("practice", "qualifying", "race")


class DashPage:
    def __init__(self) -> None:
        self.page = "race"
        self.manual = False
        self.kind: Optional[str] = None      # dernière séance du jeu vue

    def state(self) -> dict:
        return {"type": "dash.page", "page": self.page, "manual": self.manual}

    def next(self) -> dict:
        self.page = PAGES[(PAGES.index(self.page) + 1) % len(PAGES)]
        self.manual = True
        return self.state()

    def on_session(self, kind: Optional[str]) -> Optional[dict]:
        """Type de séance du jeu (celui de l'ingénieur) ; renvoie le nouvel état seulement s'il change."""
        if kind not in PAGES or kind == self.kind:
            return None
        first, self.kind = self.kind is None, kind
        if first and self.manual:            # choisi à la main avant toute séance : gardé
            return None
        before = (self.page, self.manual)
        self.page, self.manual = kind, False
        return self.state() if (self.page, self.manual) != before else None


dash_page = DashPage()
