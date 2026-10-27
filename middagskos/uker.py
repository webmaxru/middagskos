"""Hjelpefunksjoner for ISO-uker og bestillingsfrister."""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass

try:
    from zoneinfo import ZoneInfo

    OSLO = ZoneInfo("Europe/Oslo")
except Exception:  # pragma: no cover - mangler tidssonedata
    OSLO = dt.timezone(dt.timedelta(hours=1))


@dataclass(frozen=True, order=True)
class IsoUke:
    """En ISO-uke, f.eks. 2026-W45 (leveringsuke mandag–søndag)."""

    aar: int
    uke: int

    @classmethod
    def fra_tekst(cls, tekst: str) -> "IsoUke":
        """Tolker «2026-W45», «2026-45» eller «45» (inneværende år)."""
        tekst = tekst.strip().upper()
        m = re.fullmatch(r"(\d{4})-?W?(\d{1,2})", tekst)
        if m:
            return cls(int(m.group(1)), int(m.group(2)))
        m = re.fullmatch(r"W?(\d{1,2})", tekst)
        if m:
            return cls(dt.date.today().isocalendar()[0], int(m.group(1)))
        raise ValueError(f"Ugyldig uke: «{tekst}». Bruk formatet 2026-W45.")

    @classmethod
    def fra_dato(cls, dato: dt.date) -> "IsoUke":
        aar, uke, _ = dato.isocalendar()
        return cls(aar, uke)

    def mandag(self) -> dt.date:
        return dt.date.fromisocalendar(self.aar, self.uke, 1)

    def sondag(self) -> dt.date:
        return dt.date.fromisocalendar(self.aar, self.uke, 7)

    def pluss(self, antall: int) -> "IsoUke":
        return IsoUke.fra_dato(self.mandag() + dt.timedelta(weeks=antall))

    def __str__(self) -> str:
        return f"{self.aar}-W{self.uke:02d}"

    def beskrivelse(self) -> str:
        """F.eks. «uke 45 (2.–8. november 2026)»."""
        man, son = self.mandag(), self.sondag()
        if man.month == son.month:
            return f"uke {self.uke} ({man.day}.–{son.day}. {MANEDER[son.month - 1]} {son.year})"
        return (
            f"uke {self.uke} ({man.day}. {MANEDER[man.month - 1]}–"
            f"{son.day}. {MANEDER[son.month - 1]} {son.year})"
        )


MANEDER = [
    "januar", "februar", "mars", "april", "mai", "juni",
    "juli", "august", "september", "oktober", "november", "desember",
]


def godtlevert_frist(uke: IsoUke) -> dt.datetime:
    """Bestillingsfrist hos Godtlevert: tirsdag uken før levering kl. 23:59 norsk tid.

    Observert i sidens data 27.10.2026: uke 45 hadde frist 2026-10-27T22:59:59Z.
    """
    tirsdag = uke.pluss(-1).mandag() + dt.timedelta(days=1)
    return dt.datetime.combine(tirsdag, dt.time(23, 59, 59), tzinfo=OSLO)


def neste_salgsuke(naa: dt.datetime | None = None, frist=godtlevert_frist) -> IsoUke:
    """Første leveringsuke som fortsatt kan bestilles (fristen er ikke passert)."""
    naa = naa or dt.datetime.now(tz=OSLO)
    if naa.tzinfo is None:
        naa = naa.replace(tzinfo=OSLO)
    uke = IsoUke.fra_dato(naa.astimezone(OSLO).date()).pluss(1)
    while frist(uke) < naa:
        uke = uke.pluss(1)
    return uke
