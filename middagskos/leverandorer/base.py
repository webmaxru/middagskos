"""Felles grunnklasse for leverandøradaptere."""

from __future__ import annotations

from dataclasses import dataclass, field

from middagskos.modell import Rett
from middagskos.nett import HoefligKlient, Hurtigbuffer
from middagskos.uker import IsoUke


@dataclass
class Ukemeny:
    leverandor: str
    uke: IsoUke
    retter: list[Rett]
    kilde: str = ""
    merknader: list[str] = field(default_factory=list)

    def finn(self, id_: str) -> Rett | None:
        for rett in self.retter:
            if rett.id == id_:
                return rett
        return None

    def finn_navn(self, navn: str) -> list[Rett]:
        navn = navn.lower().strip()
        return [r for r in self.retter if r.fullt_navn.lower().startswith(navn) or navn in r.fullt_navn.lower()]


class Leverandor:
    """Grunnklasse. Underklasser implementerer ``hent_raa`` og ``tolk``."""

    navn: str = ""
    visningsnavn: str = ""
    # Første ISO-uke leverandørens API gir data for (brukes av «oppdater --historikk»).
    # None = API-et viser bare kommende/aktuelle uker.
    tidligste_uke: str | None = None

    def __init__(self, buffer: Hurtigbuffer | None = None, klient: HoefligKlient | None = None):
        from middagskos.nett import standard_bufferkatalog

        self.buffer = buffer or Hurtigbuffer(standard_bufferkatalog())
        self.klient = klient or HoefligKlient()

    def hent_raa(self, uke: IsoUke) -> dict:
        raise NotImplementedError

    def tolk(self, raa: dict, uke: IsoUke) -> Ukemeny:
        raise NotImplementedError

    def berik(self, retter: list[Rett], maks_kall: int | None = None) -> int:
        """Hent ekstra detaljer (ingredienser med mengder, allergener) for rettene.

        Standard: ingenting å gjøre – de fleste adaptere får alt i menykallet. Returnerer
        antall nettkall som ble brukt (bufrede svar teller ikke).
        """
        return 0

    def ukemeny(self, uke: IsoUke) -> Ukemeny:
        meny = self.tolk(self.hent_raa(uke), uke)
        # Retter uten næring fra leverandøren får beregnet næring fra ingrediensene
        # (Matvaretabellen, merket «beregnet»). Leverandørens egne tall røres ikke.
        from middagskos.matvaretabellen import beregn_for_rett

        for rett in meny.retter:
            beregn_for_rett(rett)
        return meny

    def bufret(self, uke: IsoUke, navn: str, hent):
        """Les fra bufferen, ellers kall ``hent()`` og lagre svaret."""
        data = self.buffer.les(self.navn, str(uke), navn)
        if data is not None:
            return data
        try:
            data = hent()
        except Exception:
            # Nettet feilet: bruk utløpt buffer heller enn ingenting, hvis vi har det.
            gammel = self.buffer.les(self.navn, str(uke), navn, ignorer_ttl=True)
            if gammel is not None:
                return gammel
            raise
        self.buffer.skriv(self.navn, str(uke), navn, data, kilde=self.visningsnavn)
        return data
