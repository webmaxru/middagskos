"""KI-kvote i Table Storage: per bruker og uke, per IP og uke, og et globalt døgntak.

Tre lag med vern, fordi bruker-ID-en kommer fra nettleseren og kan nullstilles:

1. ``bruker``  – gratis KI-valg per bruker per uke (MIDDAGSKOS_KI_GRATIS_PER_UKE, standard 3)
2. ``ip``      – maks KI-kall per IP-adresse per uke (MIDDAGSKOS_KI_MAKS_PER_IP_PER_UKE, standard 20).
                 IP-en lagres aldri i klartekst, bare som saltet SHA-256-hash.
3. ``dogn``    – globalt tak per døgn (MIDDAGSKOS_KI_MAKS_PER_DOGN, standard 5000) – kostnadsbrems.

Klassen har samme grensesnitt som ``middagskos.ki.kvote.Kvoteteller`` (``sjekk``,
``registrer``, ``gjenstaar``), så den kan sendes rett inn i ``ki_velg``. Bufrede KI-svar
(samme meny og samme ønsker) teller ikke – det håndterer ``ki_velg`` selv.

Tabelloppsett: PartitionKey = ISO-uke (f.eks. «2026-W45») eller dato for døgntaket,
RowKey = «bruker:<id>» / «ip:<hash>» / «dogn», kolonne ``antall``.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import threading

from middagskos_api import konfig

try:
    from middagskos.ki.kvote import KvoteOverskredet
except Exception:  # kjernen mangler (stubmodus)
    class KvoteOverskredet(RuntimeError):
        pass


class Tellerlager:
    def hent(self, partisjon: str, rad: str) -> int:
        raise NotImplementedError

    def ok(self, partisjon: str, rad: str) -> int:
        raise NotImplementedError


class Minnetellere(Tellerlager):
    """For tester og lokal kjøring."""

    def __init__(self):
        self._d: dict[tuple[str, str], int] = {}
        self._laas = threading.Lock()

    def hent(self, partisjon: str, rad: str) -> int:
        return self._d.get((partisjon, rad), 0)

    def ok(self, partisjon: str, rad: str) -> int:
        with self._laas:
            self._d[(partisjon, rad)] = self._d.get((partisjon, rad), 0) + 1
            return self._d[(partisjon, rad)]


class Tabelltellere(Tellerlager):
    """Azure Table Storage med optimistisk samtidighet (ETag) og administrert identitet."""

    def __init__(self, konto: str, tabell: str):
        from azure.data.tables import TableClient
        from azure.identity import DefaultAzureCredential

        self._tabell = TableClient(f"https://{konto}.table.core.windows.net", tabell,
                                   credential=DefaultAzureCredential())

    def hent(self, partisjon: str, rad: str) -> int:
        from azure.core.exceptions import ResourceNotFoundError

        try:
            return int(self._tabell.get_entity(partisjon, rad).get("antall", 0))
        except ResourceNotFoundError:
            return 0

    def ok(self, partisjon: str, rad: str) -> int:
        from azure.core import MatchConditions
        from azure.core.exceptions import ResourceExistsError, ResourceModifiedError, ResourceNotFoundError
        from azure.data.tables import UpdateMode

        for _ in range(8):
            try:
                enhet = self._tabell.get_entity(partisjon, rad)
            except ResourceNotFoundError:
                try:
                    self._tabell.create_entity({"PartitionKey": partisjon, "RowKey": rad, "antall": 1})
                    return 1
                except ResourceExistsError:
                    continue
            ny = int(enhet.get("antall", 0)) + 1
            enhet["antall"] = ny
            try:
                self._tabell.update_entity(enhet, mode=UpdateMode.REPLACE, etag=enhet.metadata["etag"],
                                           match_condition=MatchConditions.IfNotModified)
                return ny
            except ResourceModifiedError:
                continue
        raise RuntimeError("Kunne ikke oppdatere kvotetelleren (for mange samtidige skrivinger).")


def hash_ip(ip: str) -> str:
    salt = konfig.tekst("MIDDAGSKOS_IP_SALT") or konfig.lagringskonto() or "middagskos"
    return hashlib.sha256(f"{salt}|{ip}".encode()).hexdigest()[:32]


class KvoteVakt:
    """Kvote for én forespørsel (én bruker, én IP)."""

    def __init__(self, tellere: Tellerlager, ip: str = "", *, gratis_per_uke: int | None = None,
                 maks_per_ip: int | None = None, maks_per_dogn: int | None = None, idag: dt.date | None = None):
        self.tellere = tellere
        self.ip_nokkel = f"ip:{hash_ip(ip)}" if ip else ""
        self.gratis_per_uke = gratis_per_uke if gratis_per_uke is not None else \
            konfig.heltall("MIDDAGSKOS_KI_GRATIS_PER_UKE", 3)
        self.maks_per_ip = maks_per_ip if maks_per_ip is not None else \
            konfig.heltall("MIDDAGSKOS_KI_MAKS_PER_IP_PER_UKE", 20)
        self.maks_per_dogn = maks_per_dogn if maks_per_dogn is not None else \
            konfig.heltall("MIDDAGSKOS_KI_MAKS_PER_DOGN", 5000)
        self.dogn = (idag or dt.datetime.now(dt.timezone.utc).date()).isoformat()

    @staticmethod
    def _bruker(bruker: str) -> str:
        return "bruker:" + hashlib.sha256(bruker.encode()).hexdigest()[:32]

    def brukt(self, bruker: str, uke: str) -> int:
        return self.tellere.hent(uke, self._bruker(bruker))

    def gjenstaar(self, bruker: str, uke: str) -> int:
        return max(0, self.gratis_per_uke - self.brukt(bruker, uke))

    def sjekk(self, bruker: str, uke: str) -> None:
        if self.gjenstaar(bruker, uke) <= 0:
            raise KvoteOverskredet(
                f"Gratiskvoten på {self.gratis_per_uke} KI-valg for {uke} er brukt opp. "
                "Prøv igjen neste uke, eller bruk «Velg selv», som alltid er gratis.")
        if self.ip_nokkel and self.maks_per_ip > 0 and self.tellere.hent(uke, self.ip_nokkel) >= self.maks_per_ip:
            raise KvoteOverskredet("For mange KI-valg fra denne nettverksadressen denne uka. "
                                   "«Velg selv» virker fortsatt og er alltid gratis.")
        if self.maks_per_dogn > 0 and self.tellere.hent(self.dogn, "dogn") >= self.maks_per_dogn:
            raise KvoteOverskredet("KI-modus har nådd dagens tak for hele tjenesten. Prøv igjen i morgen, "
                                   "eller bruk «Velg selv», som alltid er gratis.")

    def registrer(self, bruker: str, uke: str) -> int:
        antall = self.tellere.ok(uke, self._bruker(bruker))
        if self.ip_nokkel:
            self.tellere.ok(uke, self.ip_nokkel)
        self.tellere.ok(self.dogn, "dogn")
        return antall


_standard: Tellerlager | None = None


def standard_tellere() -> Tellerlager:
    global _standard
    if _standard is None:
        if konfig.lokal_datamappe() or not konfig.lagringskonto():
            _standard = Minnetellere()
        else:
            _standard = Tabelltellere(konfig.lagringskonto(), konfig.tekst("MIDDAGSKOS_KVOTE_TABELL", "kikvote"))
    return _standard
