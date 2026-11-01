"""Forretningslogikken bak HTTP-endepunktene – uten avhengighet til Azure Functions.

Alle funksjoner tar inn ferdige objekter (datalager, kvote, klient), slik at de kan
testes med lokale erstatninger. ``function_app.py`` gjør bare HTTP-oversettelsen.
"""

from __future__ import annotations

import re
import tomllib

from middagskos_api import API_VERSJON, konfig
from middagskos_api.datalager import INDEKS, IkkeFunnet, Minnecache, menynavn

UKE_MONSTER = re.compile(r"^\d{4}-W\d{2}$")
MAKS_ONSKER_TEGN = 2000
MAKS_REGLER_TEGN = 20000

try:  # Kjernen bygges parallelt; API-et skal starte selv om den mangler.
    import middagskos
    from middagskos import bibliotek
    from middagskos.leverandorer import LEVERANDORER
    from middagskos.partnerlenker import Partnerlenker

    KJERNE_FEIL = ""
except Exception as feil:  # pragma: no cover - avhenger av byggetrinnet
    middagskos = bibliotek = Partnerlenker = None
    LEVERANDORER = {"godtlevert": None, "hellofresh": None, "kokkeloren": None, "oda": None}
    KJERNE_FEIL = f"{type(feil).__name__}: {feil}"


class ApiFeil(Exception):
    def __init__(self, status: int, melding: str):
        super().__init__(melding)
        self.status = status
        self.melding = melding


def _krev_kjerne():
    if bibliotek is None:
        raise ApiFeil(503, "Tjenesten er under oppbygging (kjernepakken er ikke tilgjengelig).")


def _leverandor(navn) -> str:
    navn = str(navn or "").lower().strip()
    if navn not in LEVERANDORER:
        raise ApiFeil(400, f"Ukjent leverandør «{navn}». Gyldige: {', '.join(sorted(LEVERANDORER))}.")
    return navn


def _uke(cache: Minnecache, leverandor: str, uke) -> str:
    uke = str(uke or "").upper().strip()
    if not uke or uke == "NESTE":
        try:
            uke = cache.les_json(INDEKS)["leverandorer"][leverandor]["standard"]
        except (IkkeFunnet, KeyError, TypeError):
            raise ApiFeil(404, "Ingen ukemenyer er publisert ennå. Prøv igjen etter neste oppdatering.") from None
    if not UKE_MONSTER.match(uke):
        raise ApiFeil(400, f"Ugyldig uke «{uke}». Bruk formatet 2026-W45.")
    return uke


# ------------------------------------------------------------------ endepunkter


def helse() -> dict:
    return {
        "status": "ok",
        "api_versjon": API_VERSJON,
        "kjerne": getattr(middagskos, "__version__", None),
        "kjerne_feil": KJERNE_FEIL or None,
        "ki_leverandor": konfig.tekst("MIDDAGSKOS_KI_LEVERANDOR") or "ikke satt",
    }


def uker(cache: Minnecache) -> dict:
    try:
        return cache.les_json(INDEKS)
    except IkkeFunnet:
        return {"oppdatert": None, "leverandorer": {}}


def meny(cache: Minnecache, leverandor, uke) -> dict:
    leverandor = _leverandor(leverandor)
    uke = _uke(cache, leverandor, uke)
    try:
        return cache.les_json(menynavn(leverandor, uke))
    except IkkeFunnet:
        raise ApiFeil(404, f"Fant ingen meny for {leverandor} {uke}.") from None


def _regelsett(kropp: dict):
    from middagskos.regler import RegelFeil, Regelsett

    try:
        if "profil" in kropp:
            from middagskos_api.profil import til_regler

            if kropp.get("regler_toml") or "regler" in kropp:
                raise ApiFeil(400, "Bruk enten en husholdningsprofil eller avanserte regler, ikke begge.")
            return Regelsett.fra_dict(til_regler(kropp["profil"]))
        elif kropp.get("regler_toml"):
            tekst = str(kropp["regler_toml"])
            if len(tekst) > MAKS_REGLER_TEGN:
                raise ApiFeil(413, "Regelfilen er for stor.")
            regler = Regelsett.fra_dict(tomllib.loads(tekst))
        elif isinstance(kropp.get("regler"), dict):
            regler = Regelsett.fra_dict(kropp["regler"])
        else:
            regler = Regelsett.fra_fil(bibliotek.EKSEMPEL_REGLER)
    except (RegelFeil, tomllib.TOMLDecodeError, KeyError, TypeError, ValueError) as feil:
        if isinstance(feil, ApiFeil):
            raise
        raise ApiFeil(400, f"Feil i reglene: {feil}") from None
    if kropp.get("porsjoner") is not None:
        try:
            porsjoner = int(kropp["porsjoner"])
        except (TypeError, ValueError):
            raise ApiFeil(400, "porsjoner må være et heltall.") from None
        if porsjoner not in (1, 2, 3, 4, 5, 6):
            raise ApiFeil(400, "porsjoner må være mellom 1 og 6.")
        regler.porsjoner = porsjoner
    return regler


def velg_regler(cache: Minnecache, kropp: dict) -> dict:
    """Regelmodus (uten KI) – alltid gratis, ingen kvote."""
    _krev_kjerne()
    leverandor = _leverandor(kropp.get("leverandor"))
    data = meny(cache, leverandor, kropp.get("uke"))
    from middagskos.regler import velg
    from middagskos.modell import Rett
    from middagskos.utdata import som_dict

    retter = [Rett.fra_dict(r) for r in data["retter"]]
    res = velg(retter, _regelsett(kropp), leverandor=leverandor, uke=data["uke"])
    return som_dict(res, Partnerlenker.last())


def velg_ki(cache: Minnecache, kropp: dict, kvote, lag_klient) -> dict:
    """KI-modus: kjernens ``ki_velg`` med serverens nøkkel og kvoten i Table Storage."""
    _krev_kjerne()
    from middagskos.ki import ki_velg
    from middagskos.ki.klient import KIFeil
    from middagskos.ki.kvote import KvoteOverskredet
    from middagskos.modell import Rett
    from middagskos.nett import Hurtigbuffer
    from middagskos.utdata import som_dict

    onsker = str(kropp.get("onsker") or "").strip()
    if not onsker:
        raise ApiFeil(400, "Skriv hva dere liker (feltet «onsker» er tomt).")
    if len(onsker) > MAKS_ONSKER_TEGN:
        raise ApiFeil(413, f"Ønskene kan være maks {MAKS_ONSKER_TEGN} tegn.")
    bruker = str(kropp.get("bruker") or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9-]{8,64}", bruker):
        raise ApiFeil(400, "Mangler gyldig bruker-ID (lages automatisk av nettsiden).")

    leverandor = _leverandor(kropp.get("leverandor"))
    data = meny(cache, leverandor, kropp.get("uke"))
    retter = [Rett.fra_dict(r) for r in data["retter"]]
    regler = _regelsett(kropp) if ("profil" in kropp or kropp.get("regler_toml") or kropp.get("regler")) else None
    if regler is None:
        from middagskos.ki.velger import standard_regler

        regler = standard_regler(porsjoner=int(kropp.get("porsjoner") or 4))
    try:
        klient = lag_klient()
        res = ki_velg(retter, onsker, klient, regler=regler, leverandor=leverandor, uke=data["uke"],
                      buffer=Hurtigbuffer(konfig.buffermappe(), 24 * 7), kvote=kvote, bruker=bruker, logg=None)
    except KvoteOverskredet as feil:
        raise ApiFeil(429, str(feil)) from None
    except KIFeil as feil:
        raise ApiFeil(502, f"KI-modus feilet: {feil}") from None
    return som_dict(res, Partnerlenker.last())


def kvote_status(cache: Minnecache, kvote, bruker: str, leverandor, uke) -> dict:
    leverandor = _leverandor(leverandor or "godtlevert")
    uke = _uke(cache, leverandor, uke)
    return {"uke": uke, "gratis_per_uke": kvote.gratis_per_uke, "gjenstaar": kvote.gjenstaar(bruker, uke)}


def tolk_onsker(cache: Minnecache, kropp: dict, kvote, lag_klient) -> dict:
    from middagskos.ki.klient import KIFeil
    from middagskos.ki.kvote import KvoteOverskredet
    from middagskos.regler import RegelFeil
    from middagskos_api import profil

    onsker = kropp.get("onsker")
    if not isinstance(onsker, str) or not onsker.strip():
        raise ApiFeil(400, "Skriv litt om hvilke middager dere ønsker.")
    if len(onsker) > MAKS_ONSKER_TEGN:
        raise ApiFeil(413, f"Ønskene kan være maks {MAKS_ONSKER_TEGN} tegn.")
    bruker = kropp.get("bruker")
    if not isinstance(bruker, str) or not re.fullmatch(r"[A-Za-z0-9-]{8,64}", bruker):
        raise ApiFeil(400, "Mangler gyldig bruker-ID.")
    leverandor = _leverandor(kropp.get("leverandor"))
    uke = _uke(cache, leverandor, kropp.get("uke"))
    try:
        utgangspunkt = profil.valider(kropp.get("profil", {}))
        kvote.sjekk(bruker, uke)
        klient = lag_klient()
        kvote.registrer(bruker, uke)
        resultat = profil.tolk(onsker.strip(), klient, utgangspunkt)
    except RegelFeil as feil:
        raise ApiFeil(400, str(feil)) from feil
    except KvoteOverskredet as feil:
        raise ApiFeil(429, str(feil)) from feil
    except KIFeil as feil:
        raise ApiFeil(502, str(feil)) from feil
    resultat["ki"]["gjenstaende_gratis"] = kvote.gjenstaar(bruker, uke)
    return resultat
