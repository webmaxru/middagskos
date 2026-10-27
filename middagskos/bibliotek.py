"""Enkle, rene funksjoner for bruk som bibliotek (f.eks. fra et HTTP-API).

    from middagskos.bibliotek import hent_meny, velg_uten_ki, velg_med_ki, oppdater

Funksjonene returnerer vanlige Python-strukturer (dict/list) som kan sendes som JSON.
"""

from __future__ import annotations

from pathlib import Path

from middagskos.leverandorer import hent_leverandor
from middagskos.leverandorer.base import Ukemeny
from middagskos.modell import Rett
from middagskos.nett import HoefligKlient, Hurtigbuffer, standard_bufferkatalog
from middagskos.regler import Regelsett
from middagskos.regler import velg as _velg
from middagskos.uker import IsoUke, neste_salgsuke
from middagskos.utdata import som_dict

EKSEMPEL_REGLER = Path(__file__).resolve().parent.parent / "eksempler" / "regler.toml"


def _uke(uke) -> IsoUke:
    if uke is None:
        return neste_salgsuke()
    return uke if isinstance(uke, IsoUke) else IsoUke.fra_tekst(str(uke))


def hent_meny(leverandor: str, uke=None, *, bufferkatalog: str | None = None, ttl_timer: float = 12.0,
              frakoblet: bool = False) -> dict:
    """Ukemenyen som dict: ``{"leverandor", "uke", "retter": [...]}``."""
    meny = hent_ukemeny(leverandor, uke, bufferkatalog=bufferkatalog, ttl_timer=ttl_timer, frakoblet=frakoblet)
    return {"leverandor": meny.leverandor, "uke": str(meny.uke), "kilde": meny.kilde,
            "merknader": meny.merknader, "retter": [r.til_dict() for r in meny.retter]}


def hent_ukemeny(leverandor: str, uke=None, *, bufferkatalog: str | None = None, ttl_timer: float = 12.0,
                 frakoblet: bool = False) -> Ukemeny:
    buffer = Hurtigbuffer(Path(bufferkatalog) if bufferkatalog else standard_bufferkatalog(), ttl_timer)
    return hent_leverandor(leverandor, buffer=buffer, klient=HoefligKlient(frakoblet=frakoblet)).ukemeny(_uke(uke))


def _retter(meny) -> tuple[list[Rett], str, str]:
    if isinstance(meny, Ukemeny):
        return meny.retter, meny.leverandor, str(meny.uke)
    return [Rett.fra_dict(r) for r in meny["retter"]], meny.get("leverandor", ""), meny.get("uke", "")


def _regler(regler) -> Regelsett:
    if regler is None:
        return Regelsett.fra_fil(EKSEMPEL_REGLER)
    if isinstance(regler, Regelsett):
        return regler
    if isinstance(regler, dict):
        return Regelsett.fra_dict(regler)
    return Regelsett.fra_fil(regler)


def velg_uten_ki(meny, regler=None) -> dict:
    """Regelmodus. ``meny`` er en Ukemeny eller dict fra ``hent_meny``; ``regler`` er sti/dict/Regelsett."""
    retter, leverandor, uke = _retter(meny)
    return som_dict(_velg(retter, _regler(regler), leverandor=leverandor, uke=uke))


def velg_med_ki(meny, tekst: str, regler=None, *, klient=None, bruker: str = "anonym",
                bufferkatalog: str | None = None, kvotefil: str | None = None) -> dict:
    """KI-modus med serverens konfigurerte beslutningsmodell (se ``middagskos.ki.klient``)."""
    from middagskos.ki import klient_fra_miljo, ki_velg
    from middagskos.ki.kvote import Kvoteteller
    from middagskos.ki.velger import standard_regler

    retter, leverandor, uke = _retter(meny)
    buffer = Hurtigbuffer(Path(bufferkatalog) if bufferkatalog else standard_bufferkatalog())
    kvote = Kvoteteller(kvotefil or Path(buffer.katalog) / "ki-kvoter.json")
    regelsett = _regler(regler) if regler is not None else standard_regler()
    res = ki_velg(retter, tekst, klient or klient_fra_miljo(), regler=regelsett, leverandor=leverandor, uke=uke,
                  buffer=buffer, kvote=kvote, bruker=bruker, logg=None)
    return som_dict(res)


def oppdater(databasefil: str | None = None, **kwargs) -> dict:
    """Henter kommende uker fra alle leverandører og lagrer dem i SQLite-databasen."""
    from middagskos.database import oppdater as _oppdater

    return _oppdater(databasefil, **kwargs)
