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
    LEVERANDORER = {"godtlevert": None, "hellofresh": None, "oda": None}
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
        indeks = cache.les_json(INDEKS)
    except IkkeFunnet:
        return {"oppdatert": None, "leverandorer": {}}
    # Den publiserte indeksen kan ha leverandører uten adapter (til oppdateringsjobben har tatt dem ut).
    return {**indeks, "leverandorer": {navn: oppforing for navn, oppforing in indeks.get("leverandorer", {}).items()
                                       if navn in LEVERANDORER}}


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
    """«Velg selv»: filteret fra klienten, alltid gratis og uten kvote."""
    _krev_kjerne()
    leverandor = _leverandor(kropp.get("leverandor"))
    data = meny(cache, leverandor, kropp.get("uke"))
    from middagskos.regler import velg
    from middagskos.modell import Rett
    from middagskos.utdata import som_dict

    retter = [Rett.fra_dict(r) for r in data["retter"]]
    res = velg(retter, _regelsett(kropp), leverandor=leverandor, uke=data["uke"])
    return som_dict(res, Partnerlenker.last())


def _heltall(kropp: dict, felt: str, lav: int, hoy: int):
    verdi = kropp.get(felt)
    if verdi is None:
        return None
    if type(verdi) is not int or not lav <= verdi <= hoy:
        raise ApiFeil(400, f"{felt} må være et heltall mellom {lav} og {hoy}.")
    return verdi


def _boolsk(kropp: dict, felt: str):
    verdi = kropp.get(felt)
    if verdi is None:
        return None
    if type(verdi) is not bool:
        raise ApiFeil(400, f"{felt} må være true eller false.")
    return verdi


class _Maaler:
    """Klienten som sjekker kvoten rett før det første ekte modellkallet og teller de ekte kallene.

    Svar fra bufferen kommer aldri hit, så en gjentatt, identisk forespørsel verken koster kvote eller modellkall."""

    def __init__(self, klient, kvote, bruker: str, uke: str):
        from middagskos.ki.sporing import klientmodell, klientnavn

        self._klient, self._kvote, self._bruker, self._uke = klient, kvote, bruker, uke
        self.navn, self.modell = klientnavn(klient), klientmodell(klient)
        self.ekte_kall = 0
        self._sjekket = False

    def vurder(self, tilstand, sporsmal):
        if not self._sjekket:
            self._kvote.sjekk(self._bruker, self._uke)
            self._sjekket = True
        svar = self._klient.vurder(tilstand, sporsmal)
        self.ekte_kall += 1
        return svar


IKKE_TOLKET = ("Vi klarte ikke å gjøre teksten om til et vanlig filter denne gangen, så ingenting kan lagres. "
               "KI valgte likevel ut fra ordene dine.")
INGEN_RETTER_PASSER = ("Ingen retter på denne menyen passer filteret vi lagde av teksten din, så KI ble ikke spurt om "
                       "rettene. Ta bort noe dere vil unngå, og prøv igjen.")


def _tilpass_porsjoner(tolket: dict, base: dict, retter) -> dict:
    """Beholder grunnverdien for personer når menyen ikke har retter for tallet teksten nevnte."""
    onsket = tolket["profil"]["porsjoner"]
    tilbudt = {p for rett in retter for p in rett.porsjoner}
    if onsket == base["porsjoner"] or not tilbudt or onsket in tilbudt:
        return tolket
    from middagskos_api import profil

    ny = {**tolket["profil"], "porsjoner": base["porsjoner"]}
    advarsel = (f"Teksten nevner {onsket} personer, men denne menyen har ikke retter for det. "
                f"Vi beholdt {base['porsjoner']} personer.")
    return profil.bygg_filter(ny, tolket["advarsler"] + [advarsel], tomt=tolket["tomt"] or ny == base)


def velg_ki(cache: Minnecache, kropp: dict, kvote, lag_klient) -> dict:
    """KI-modus: kjernens ``ki_velg`` med serverens nøkkel og kvoten i Table Storage.

    Med ``tolk: true`` gjøres teksten først om til et validert filter (som returneres som ``filter``), og filteret
    brukes som harde regler når KI-en vurderer rettene. Med ``logg: true`` følger modellkallene med i ``info.ki.logg``."""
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
    tolk = _boolsk(kropp, "tolk")
    logg = _boolsk(kropp, "logg")
    antall_retter = _heltall(kropp, "antall_retter", 1, 7)
    unnga_tillegg = _boolsk(kropp, "unnga_tillegg")
    if tolk:
        if any(kropp.get(felt) is not None for felt in ("profil", "regler", "regler_toml")):
            raise ApiFeil(400, "Bruk enten «tolk» eller en profil/avanserte regler, ikke begge.")
        _heltall(kropp, "porsjoner", 1, 6)

    leverandor = _leverandor(kropp.get("leverandor"))
    data = meny(cache, leverandor, kropp.get("uke"))
    retter = [Rett.fra_dict(r) for r in data["retter"]]
    uke = data["uke"]
    buffer = Hurtigbuffer(konfig.buffermappe(), 24 * 7)
    sporing: list[dict] = []

    if not tolk:
        regler = _regelsett(kropp) if ("profil" in kropp or kropp.get("regler_toml") or kropp.get("regler")) else None
        if regler is None:
            from middagskos.ki.velger import standard_regler

            regler = standard_regler(porsjoner=int(kropp.get("porsjoner") or 4), antall=antall_retter or 5,
                                     maks_tillegg_kr=None if unnga_tillegg is False else 0.0)
        try:
            klient = lag_klient()
            res = ki_velg(retter, onsker, klient, regler=regler, leverandor=leverandor, uke=uke, buffer=buffer,
                          kvote=kvote, bruker=bruker, logg=None, sporing=sporing if logg else None)
        except KvoteOverskredet as feil:
            raise ApiFeil(429, str(feil)) from None
        except KIFeil as feil:
            raise ApiFeil(502, f"KI-modus feilet: {feil}") from None
        if logg:
            res.info["ki"]["logg"] = sporing
        return som_dict(res, Partnerlenker.last())

    from middagskos.ki.klient import pris_per_million
    from middagskos.regler import RegelFeil, Regelsett, harde_filtre, velg
    from middagskos_api import profil

    grunnvalg = {felt: kropp[felt] for felt in ("porsjoner", "antall_retter", "unnga_tillegg")
                 if kropp.get(felt) is not None}
    try:
        base = profil.valider(grunnvalg)
    except RegelFeil as feil:
        raise ApiFeil(400, str(feil)) from None
    try:
        maaler = _Maaler(lag_klient(), kvote, bruker, uke)
        try:
            tolket = profil.tolk(onsker, maaler, base, buffer=buffer, leverandor=leverandor, uke=uke,
                                 sporing=sporing)
        except KIFeil:
            tolket = profil.bygg_filter(base, [IKKE_TOLKET], tomt=True)
        tolket = _tilpass_porsjoner(tolket, base, retter)
        regelsett = Regelsett.fra_dict(tolket["regler"])
        if harde_filtre(retter, regelsett)[0]:
            res = ki_velg(retter, onsker, maaler, regler=regelsett, leverandor=leverandor, uke=uke, buffer=buffer,
                          logg=None, sporing=sporing)
        else:
            # Tolkingen var et ekte modellkall, så den teller. Uten kandidater er det ingenting å spørre om.
            res = velg(retter, regelsett, leverandor=leverandor, uke=uke, modus="ki")
            res.advarsler.insert(0, INGEN_RETTER_PASSER)
            res.info["ki"] = {"modell": next((post["modell"] for post in sporing if post["modell"]), maaler.modell),
                              "antall_sporsmal": 0}
    except KvoteOverskredet as feil:
        raise ApiFeil(429, str(feil)) from None
    except KIFeil as feil:
        raise ApiFeil(502, f"KI-modus feilet: {feil}") from None

    if maaler.ekte_kall:
        kvote.registrer(bruker, uke)
    inn = sum(post["input_tokens"] for post in sporing)
    res.info["ki"] = {
        "modell": res.info["ki"]["modell"], "input_tokens": inn,
        "output_tokens": sum(post["output_tokens"] for post in sporing),
        "kostnad_usd": inn / 1_000_000 * pris_per_million(),
        "fra_buffer": all(post["fra_buffer"] for post in sporing),
        "antall_sporsmal": res.info["ki"]["antall_sporsmal"],
        "varighet_s": round(sum(post["varighet_s"] for post in sporing), 3),
        "gjenstaende_gratis": kvote.gjenstaar(bruker, uke),
    }
    if logg:
        res.info["ki"]["logg"] = sporing
    svar = som_dict(res, Partnerlenker.last())
    svar["filter"] = {felt: tolket[felt] for felt in ("profil", "oppsummering", "advarsler", "tomt")}
    return svar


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
