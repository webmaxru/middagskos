"""Høflig HTTP-klient med diskbuffer og hastighetsbegrensning.

Alle kall mot leverandørene går gjennom denne modulen, slik at verktøyet
ikke belaster nettstedene unødvendig:

* Rå svar lagres på disk per leverandør og uke (gzip-komprimert JSON).
* Bufferen har en levetid (TTL, standard 12 timer).
* Minst ``min_intervall`` sekunder mellom to kall til samme vert.
* Tydelig User-Agent som forteller hvem vi er.
* Få, rolige nye forsøk ved 429/5xx – aldri aggressiv gjentakelse.
"""

from __future__ import annotations

import datetime as dt
import gzip
import hashlib
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

from middagskos import PAKKE, __version__

# NB: HTTP-headere bør være ren ASCII. En User-Agent med «å» ble avvist (403) av
# hellofresh.no sin brannmur under testing 27.10.2026, så vi skriver uten særnorske tegn.
def kontaktinfo() -> str:
    """Kontaktinfo til User-Agent: miljøvariabelen MIDDAGSKOS_KONTAKT (e-post/URL), ellers README.

    Sett MIDDAGSKOS_KONTAKT før publisering (Odas robots.txt krever kontaktinfo fra roboter).
    """
    verdi = os.environ.get("MIDDAGSKOS_KONTAKT", "").strip()
    verdi = verdi.encode("ascii", "ignore").decode()  # headere må være ASCII
    return verdi or "se github.com/Vibeprogrammer/middagskos"


STANDARD_USER_AGENT = (
    f"{PAKKE}/{__version__} (hobbyprosjekt med apen kildekode; "
    f"henter ukemenyen et par ganger i dognet; kontakt: {kontaktinfo()})"
)


class NettFeil(RuntimeError):
    """Kall mot en leverandør feilet."""


def standard_bufferkatalog() -> Path:
    miljo = os.environ.get("MIDDAGSKOS_BUFFER")
    if miljo:
        return Path(miljo)
    xdg = os.environ.get("XDG_CACHE_HOME")
    return Path(xdg) / PAKKE if xdg else Path.home() / ".cache" / PAKKE


@dataclass
class Hurtigbuffer:
    """Diskbuffer for rå svar: ``<katalog>/<leverandør>/<uke>/<navn>.json.gz``."""

    katalog: Path
    ttl_timer: float = 12.0

    def sti(self, leverandor: str, uke: str, navn: str) -> Path:
        return Path(self.katalog) / leverandor / uke / f"{navn}.json.gz"

    def les(self, leverandor: str, uke: str, navn: str, *, ignorer_ttl: bool = False):
        """Returnerer lagret data, eller ``None`` hvis det mangler eller er utløpt."""
        sti = self.sti(leverandor, uke, navn)
        if not sti.exists():
            return None
        try:
            with gzip.open(sti, "rt", encoding="utf-8") as f:
                innpakning = json.load(f)
        except (OSError, ValueError):
            return None
        hentet = dt.datetime.fromisoformat(innpakning["hentet"])
        alder = dt.datetime.now(dt.timezone.utc) - hentet
        if not ignorer_ttl and alder > dt.timedelta(hours=self.ttl_timer):
            return None
        return innpakning["data"]

    def skriv(self, leverandor: str, uke: str, navn: str, data, *, kilde: str = "") -> Path:
        sti = self.sti(leverandor, uke, navn)
        sti.parent.mkdir(parents=True, exist_ok=True)
        innpakning = {
            "hentet": dt.datetime.now(dt.timezone.utc).isoformat(),
            "kilde": kilde,
            "data": data,
        }
        midlertidig = sti.with_suffix(".tmp")
        with gzip.open(midlertidig, "wt", encoding="utf-8") as f:
            json.dump(innpakning, f, ensure_ascii=False)
        midlertidig.replace(sti)
        return sti

    def tom(self, leverandor: str | None = None) -> int:
        """Sletter bufrede filer. Returnerer antall slettede filer."""
        rot = Path(self.katalog) / leverandor if leverandor else Path(self.katalog)
        antall = 0
        if rot.exists():
            for fil in rot.rglob("*.json.gz"):
                fil.unlink()
                antall += 1
        return antall


@dataclass
class HoefligKlient:
    """Liten HTTP-klient (kun standardbiblioteket) med hastighetsbegrensning."""

    user_agent: str = STANDARD_USER_AGENT
    min_intervall: float = 2.0
    tidsavbrudd: float = 30.0
    maks_forsok: int = 3
    frakoblet: bool = False
    _siste_kall: dict = field(default_factory=dict)
    antall_kall: int = 0

    def _vent_paa_tur(self, vert: str) -> None:
        siste = self._siste_kall.get(vert)
        if siste is not None:
            vent = self.min_intervall - (time.monotonic() - siste)
            if vent > 0:
                time.sleep(vent)
        self._siste_kall[vert] = time.monotonic()

    def hent(self, url: str, *, metode: str = "GET", data: bytes | None = None,
             headere: dict | None = None) -> bytes:
        if self.frakoblet:
            raise NettFeil(f"Frakoblet modus: ville ha hentet {url}, men nettkall er slått av.")
        vert = urllib.parse.urlparse(url).netloc
        alle_headere = {"User-Agent": self.user_agent, "Accept": "application/json"}
        alle_headere.update(headere or {})
        siste_feil: Exception | None = None
        for forsok in range(self.maks_forsok):
            self._vent_paa_tur(vert)
            foresporsel = urllib.request.Request(url, data=data, headers=alle_headere, method=metode)
            try:
                self.antall_kall += 1
                with urllib.request.urlopen(foresporsel, timeout=self.tidsavbrudd) as svar:
                    return svar.read()
            except urllib.error.HTTPError as feil:
                siste_feil = feil
                if feil.code in (429, 500, 502, 503, 504) and forsok + 1 < self.maks_forsok:
                    time.sleep(self.min_intervall * (2 ** (forsok + 1)))
                    continue
                kropp = feil.read()[:300].decode("utf-8", "replace")
                raise NettFeil(f"HTTP {feil.code} fra {vert}: {kropp}") from feil
            except (urllib.error.URLError, TimeoutError) as feil:
                siste_feil = feil
                if forsok + 1 < self.maks_forsok:
                    time.sleep(self.min_intervall * (2 ** (forsok + 1)))
                    continue
        raise NettFeil(f"Fikk ikke kontakt med {vert}: {siste_feil}")

    def hent_json(self, url: str, **kwargs):
        return json.loads(self.hent(url, **kwargs).decode("utf-8"))

    def post_json(self, url: str, kropp: dict, headere: dict | None = None):
        alle = {"Content-Type": "application/json"}
        alle.update(headere or {})
        data = json.dumps(kropp).encode("utf-8")
        return self.hent_json(url, metode="POST", data=data, headere=alle)


def kort_hash(tekst: str, lengde: int = 12) -> str:
    return hashlib.sha256(tekst.encode("utf-8")).hexdigest()[:lengde]
