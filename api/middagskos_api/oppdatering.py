"""Ukentlig oppdatering: henter kommende uker, lagrer historikk og publiserer JSON.

Flyt (kjøres av tidsutløseren i ``function_app.py``, eller manuelt via
``POST /api/oppdater``):

1. Last ned den kanoniske SQLite-databasen fra Blob (``db/middagskos.sqlite``), hvis den finnes.
2. Kjør kjernens ``bibliotek.oppdater`` – henter ``antall_uker`` uker fra og med neste
   salgsuke for matkassene, men inneværende ukes middagstips fra Oda
   (høflig klient med buffer og hastighetsbegrensning).
3. For hver uke som ble hentet: skriv ferdig normalisert meny til ``meny/<lev>/<uke>.json``
   (leses fra bufferen fra trinn 2 – ingen ekstra kall mot leverandørene).
4. Oppdater ``indeks.json`` og last databasen opp igjen. Leverandører som ikke lenger finnes i
   ``LEVERANDORER`` tas ut av indeksen (gamle menyfiler og databaserader slettes ikke).
   Rapporten lagres i ``rapporter/``.

Én leverandør eller uke som feiler stopper ikke resten.
"""

from __future__ import annotations

import datetime as dt
import json
import logging
import tempfile
from pathlib import Path

from middagskos_api import konfig
from middagskos_api.datalager import DATABASE, INDEKS, Datalager, IkkeFunnet, menynavn

logg = logging.getLogger("middagskos.oppdatering")


def _naa() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def _fjern_ukjente_leverandorer(indeks: dict, kjente) -> list[str]:
    """Tar leverandører uten adapter ut av indeksen. Oppføringen (navn, uker, standardvalg) går samlet."""
    leverandorer = indeks.setdefault("leverandorer", {})
    borte = sorted(lev for lev in leverandorer if lev not in kjente)
    for lev in borte:
        del leverandorer[lev]
    return borte


def kjor(lager: Datalager, *, antall_uker: int | None = None, leverandorer: list[str] | None = None) -> dict:
    from middagskos import bibliotek
    from middagskos.leverandorer import LEVERANDORER
    from middagskos.uker import neste_salgsuke

    antall_uker = antall_uker or konfig.heltall("MIDDAGSKOS_OPPDATER_ANTALL_UKER", 3)
    buffer = konfig.buffermappe()
    with tempfile.TemporaryDirectory(prefix="middagskos-") as tmp:
        dbfil = Path(tmp) / "middagskos.sqlite"
        hadde_db = lager.last_ned_fil(DATABASE, dbfil)
        rapport = bibliotek.oppdater(str(dbfil), leverandorer=leverandorer, antall_uker=antall_uker,
                                     bufferkatalog=buffer, logg=None)
        rapport["database"] = DATABASE
        rapport["hadde_database"] = hadde_db

        try:
            indeks = lager.les_json(INDEKS)
        except IkkeFunnet:
            indeks = {"leverandorer": {}}
        fjernet = _fjern_ukjente_leverandorer(indeks, LEVERANDORER)
        rapport["fjernet_fra_indeks"] = fjernet
        if fjernet:
            logg.info("Fjernet fra indeksen (ingen adapter lenger): %s", ", ".join(fjernet))
        publisert = []
        for rad in rapport.get("uker", []):
            if rad.get("status") != "ok":
                continue
            lev, uke = rad["leverandor"], rad["uke"]
            try:
                meny = bibliotek.hent_meny(lev, uke, bufferkatalog=buffer)
            except Exception as feil:  # pragma: no cover - nett/leverandør
                rad["publisering"] = f"feil: {feil}"[:200]
                continue
            meny["publisert"] = _naa()
            lager.skriv_json(menynavn(lev, uke), meny)
            klasse = LEVERANDORER.get(lev)
            oppforing = indeks["leverandorer"].setdefault(lev, {"navn": getattr(klasse, "visningsnavn", lev),
                                                                "uker": {}})
            oppforing["uker"][uke] = {"retter": len(meny.get("retter", [])), "hentet": meny["publisert"]}
            publisert.append(f"{lev}/{uke}")

        salgsuke = str(neste_salgsuke())
        for oppforing in indeks["leverandorer"].values():
            kommende = sorted(u for u in oppforing.get("uker", {}) if u >= salgsuke)
            oppforing["standard"] = kommende[0] if kommende else max(oppforing.get("uker", {}) or [None])
        indeks["oppdatert"] = _naa()
        indeks["neste_salgsuke"] = salgsuke
        lager.skriv_json(INDEKS, indeks)

        if dbfil.exists():
            lager.last_opp_fil(dbfil, DATABASE, "application/vnd.sqlite3")
        rapport["publisert"] = publisert
        rapport["ferdig"] = _naa()
        lager.skriv_json(f"rapporter/{rapport['ferdig'].replace(':', '')}.json", rapport)
        logg.info("Oppdatering ferdig: %s", json.dumps({"publisert": publisert}, ensure_ascii=False))
        return rapport
