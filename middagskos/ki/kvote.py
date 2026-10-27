"""Enkel kvoteteller for KI-modus: et lite antall gratis KI-valg per bruker per uke.

Tellerne lagres i en JSON-fil på serveren (én linje per bruker og ISO-uke).
Bufrede svar (samme meny + samme ønsker) teller ikke mot kvoten.
For en større tjeneste bytter man filen ut med en database – grensesnittet er det samme.
"""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path

STANDARD_GRATIS_PER_UKE = 3


class KvoteOverskredet(RuntimeError):
    pass


class Kvoteteller:
    def __init__(self, sti: str | Path, gratis_per_uke: int | None = None):
        self.sti = Path(sti)
        miljo = os.environ.get("MIDDAGSKOS_KI_GRATIS_PER_UKE")
        self.gratis_per_uke = gratis_per_uke if gratis_per_uke is not None else int(miljo or STANDARD_GRATIS_PER_UKE)
        self._laas = threading.Lock()

    def _les(self) -> dict:
        if not self.sti.exists():
            return {}
        try:
            return json.loads(self.sti.read_text(encoding="utf-8"))
        except ValueError:
            return {}

    def brukt(self, bruker: str, uke: str) -> int:
        return int(self._les().get(f"{bruker}|{uke}", 0))

    def gjenstaar(self, bruker: str, uke: str) -> int:
        return max(0, self.gratis_per_uke - self.brukt(bruker, uke))

    def sjekk(self, bruker: str, uke: str) -> None:
        if self.gjenstaar(bruker, uke) <= 0:
            raise KvoteOverskredet(
                f"Gratiskvoten på {self.gratis_per_uke} KI-valg for {uke} er brukt opp. "
                "Prøv igjen neste uke, eller bruk regelmodus (uten KI), som alltid er gratis."
            )

    def registrer(self, bruker: str, uke: str) -> int:
        with self._laas:
            data = self._les()
            nokkel = f"{bruker}|{uke}"
            data[nokkel] = int(data.get(nokkel, 0)) + 1
            self.sti.parent.mkdir(parents=True, exist_ok=True)
            midlertidig = self.sti.with_suffix(".tmp")
            midlertidig.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
            midlertidig.replace(self.sti)
            return data[nokkel]
