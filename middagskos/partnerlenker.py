"""Partnerlenker (annonselenker) per leverandør – tomme som standard.

Hvis prosjektet blir med i et partnerprogram (f.eks. via Adtraction), kan en lenkemal
legges inn per leverandør. Malen må inneholde ``{url}``, som erstattes med den
URL-kodede lenken til retten. Alle slike lenker merkes «annonselenke» i utdata, i tråd med
Forbrukertilsynets veiledning om merking av reklame.

Konfigurasjon (første treff gjelder):
* miljøvariabler: ``MIDDAGSKOS_PARTNERLENKE_GODTLEVERT``, ``MIDDAGSKOS_PARTNERLENKE_HELLOFRESH``
* TOML-fil (``--innstillinger``) med tabellen ``[partnerlenker]``
"""

from __future__ import annotations

import os
import tomllib
import urllib.parse
from dataclasses import dataclass, field

MERKING = "annonselenke"
OPPLYSNING = (
    "Lenker merket «annonselenke» er annonsørlenker: Middagskos kan få provisjon hvis du blir kunde "
    "gjennom dem. Prisen din blir ikke høyere av det, og provisjonen påvirker ikke hvilke retter som velges – "
    "rettene velges kun ut fra dine egne regler eller ønsker."
)


@dataclass
class Partnerlenker:
    maler: dict[str, str] = field(default_factory=dict)

    @classmethod
    def last(cls, innstillingsfil: str | None = None) -> "Partnerlenker":
        maler = {}
        if innstillingsfil:
            with open(innstillingsfil, "rb") as f:
                maler.update({k.lower(): v for k, v in (tomllib.load(f).get("partnerlenker") or {}).items() if v})
        for leverandor in ("godtlevert", "hellofresh"):
            verdi = os.environ.get(f"MIDDAGSKOS_PARTNERLENKE_{leverandor.upper()}")
            if verdi:
                maler[leverandor] = verdi
        for leverandor, mal in maler.items():
            if "{url}" not in mal:
                raise ValueError(f"Partnerlenken for {leverandor} må inneholde {{url}}.")
        return cls(maler)

    def lenke(self, leverandor: str, url: str) -> tuple[str, bool]:
        """Returnerer (lenke, er_annonselenke)."""
        mal = self.maler.get(leverandor.lower())
        if not mal or not url:
            return url, False
        return mal.replace("{url}", urllib.parse.quote(url, safe="")), True

    @property
    def aktiv(self) -> bool:
        return bool(self.maler)
