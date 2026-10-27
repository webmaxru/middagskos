"""Lagring av ferdige ukemenyer (JSON) og SQLite-databasen.

Oppsett i skyen (container ``data`` i lagringskontoen):

    data/indeks.json                      – oversikt over tilgjengelige uker per leverandør
    data/meny/<leverandør>/<uke>.json     – ferdig normalisert ukemeny (fra ``bibliotek.hent_meny``)
    data/db/middagskos.sqlite             – hele historikken (kanonisk database)

Menyene leses ofte og endres én gang i uka, så de holdes i minnet i hver instans
(``CACHE_SEKUNDER``). Det gjør lesekostnaden i Blob nesten null.
"""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path

from middagskos_api import konfig

CACHE_SEKUNDER = 600


class IkkeFunnet(KeyError):
    pass


class Datalager:
    def les_bytes(self, navn: str) -> bytes:
        raise NotImplementedError

    def skriv_bytes(self, navn: str, data: bytes, innholdstype: str = "application/json") -> None:
        raise NotImplementedError

    # -- felles hjelpere
    def les_json(self, navn: str):
        return json.loads(self.les_bytes(navn).decode("utf-8"))

    def skriv_json(self, navn: str, data) -> None:
        self.skriv_bytes(navn, json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))

    def last_ned_fil(self, navn: str, mal: Path) -> bool:
        try:
            data = self.les_bytes(navn)
        except IkkeFunnet:
            return False
        mal.parent.mkdir(parents=True, exist_ok=True)
        mal.write_bytes(data)
        return True

    def last_opp_fil(self, kilde: Path, navn: str, innholdstype: str = "application/octet-stream") -> None:
        self.skriv_bytes(navn, kilde.read_bytes(), innholdstype)


class LokaltLager(Datalager):
    """Mappe på disk – for lokal utvikling og tester."""

    def __init__(self, mappe: str | Path):
        self.mappe = Path(mappe)

    def les_bytes(self, navn: str) -> bytes:
        sti = self.mappe / navn
        if not sti.is_file():
            raise IkkeFunnet(navn)
        return sti.read_bytes()

    def skriv_bytes(self, navn: str, data: bytes, innholdstype: str = "application/json") -> None:
        sti = self.mappe / navn
        sti.parent.mkdir(parents=True, exist_ok=True)
        sti.write_bytes(data)


class BlobLager(Datalager):
    """Azure Blob Storage med administrert identitet (ingen nøkler)."""

    def __init__(self, konto: str, container: str):
        from azure.identity import DefaultAzureCredential
        from azure.storage.blob import BlobServiceClient

        self._tjeneste = BlobServiceClient(f"https://{konto}.blob.core.windows.net",
                                           credential=DefaultAzureCredential())
        self._container = self._tjeneste.get_container_client(container)

    def les_bytes(self, navn: str) -> bytes:
        from azure.core.exceptions import ResourceNotFoundError

        try:
            return self._container.download_blob(navn).readall()
        except ResourceNotFoundError as feil:
            raise IkkeFunnet(navn) from feil

    def skriv_bytes(self, navn: str, data: bytes, innholdstype: str = "application/json") -> None:
        from azure.storage.blob import ContentSettings

        self._container.upload_blob(navn, data, overwrite=True,
                                    content_settings=ContentSettings(content_type=innholdstype))


class Minnecache:
    def __init__(self, lager: Datalager, sekunder: int = CACHE_SEKUNDER):
        self.lager = lager
        self.sekunder = sekunder
        self._data: dict[str, tuple[float, object]] = {}
        self._laas = threading.Lock()

    def les_json(self, navn: str):
        naa = time.monotonic()
        with self._laas:
            treff = self._data.get(navn)
            if treff and naa - treff[0] < self.sekunder:
                return treff[1]
        verdi = self.lager.les_json(navn)
        with self._laas:
            self._data[navn] = (naa, verdi)
        return verdi

    def tom(self) -> None:
        with self._laas:
            self._data.clear()


def menynavn(leverandor: str, uke: str) -> str:
    return f"meny/{leverandor}/{uke}.json"


INDEKS = "indeks.json"
DATABASE = "db/middagskos.sqlite"

_standard: Datalager | None = None


def standard_lager() -> Datalager:
    """Velger lager ut fra miljøet: lokal mappe hvis satt, ellers Blob."""
    global _standard
    if _standard is None:
        mappe = konfig.lokal_datamappe()
        if mappe:
            _standard = LokaltLager(mappe)
        else:
            konto = konfig.lagringskonto()
            if not konto:
                raise RuntimeError("Mangler MIDDAGSKOS_LAGRING_KONTO (eller MIDDAGSKOS_LOKAL_DATA lokalt).")
            _standard = BlobLager(konto, konfig.tekst("MIDDAGSKOS_DATA_CONTAINER", "data"))
    return _standard
