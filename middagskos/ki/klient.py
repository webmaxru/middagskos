"""Klienter for beslutningsmodeller med «System One»-API.

TypeSafe (Jev) og Microsoft-Decision-1 bruker samme forespørselsform:

    POST <url>
    {"model": "...", "state": <tekst eller JSON>, "questions": {
        "<navn>": {"type": "noul", "instructions": "..."}, ...}}

og svarer med ``{"model": ..., "answers": {"<navn>": {"type": "noul", "noul": 0.93}},
"usage": {"input_tokens": ..., "output_tokens": ...}}``.

Konfigurasjon skjer KUN på serveren via miljøvariabler (brukerne trenger ingen nøkkel):

* ``MIDDAGSKOS_KI_LEVERANDOR`` = ``typesafe`` | ``azure`` | ``mock``
* TypeSafe: ``TYPESAFE_API_KEY`` (påkrevd), ``MIDDAGSKOS_KI_MODELL`` (standard ``jev-latest``)
* Azure/Microsoft Foundry: ``MIDDAGSKOS_AZURE_ENDPOINT`` (f.eks.
  ``https://<ressurs>.services.ai.azure.com``), ``MIDDAGSKOS_AZURE_NOKKEL`` og
  ``MIDDAGSKOS_AZURE_DEPLOYMENT`` (navnet på deploymenten av Microsoft-Decision-1)
* ``MIDDAGSKOS_KI_PRIS_USD_PER_MILLION`` – pris per million input-tokens
  (standard 0,042 USD – publisert pris for både Jev og Microsoft-Decision-1 per 27.10.2026)
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field

STANDARD_PRIS_USD_PER_MILLION = 0.042  # kilde: docs.typesafe.ai/models.md og Microsofts kunngjøring 9.10.2026

PRESETS = {
    "typesafe": {
        "url": "https://api.typesafe.ai/v1/systemone",
        "header": "Authorization",
        "verdi_mal": "Bearer {nokkel}",
        "nokkel_miljo": "TYPESAFE_API_KEY",
        "modell": "jev-latest",
    },
    "azure": {
        # <endpoint>/providers/microsoft/v1/systemone – «model» er deploymentnavnet.
        "url_mal": "{endpoint}/providers/microsoft/v1/systemone",
        "header": "api-key",
        "verdi_mal": "{nokkel}",
        "nokkel_miljo": "MIDDAGSKOS_AZURE_NOKKEL",
        "modell_miljo": "MIDDAGSKOS_AZURE_DEPLOYMENT",
    },
}


class KIFeil(RuntimeError):
    """Feil fra beslutningsmodellen eller i konfigurasjonen av den."""


@dataclass
class Svar:
    sannsynligheter: dict[str, float]
    modell: str
    input_tokens: int = 0
    output_tokens: int = 0
    varighet_s: float = 0.0
    raa: dict = field(default_factory=dict)
    # Nøyaktig forespørsel som ble sendt: {"model", "state", "questions"}. Aldri URL, headere eller nøkler.
    foresporsel: dict = field(default_factory=dict)


class Beslutningsklient:
    navn = "ukjent"
    modell = ""

    def vurder(self, tilstand, sporsmal: dict[str, dict]) -> Svar:
        raise NotImplementedError


class SystemOneKlient(Beslutningsklient):
    """Generisk klient for System One-API (TypeSafe og Microsoft Foundry)."""

    def __init__(self, url: str, header: str, header_verdi: str, modell: str, navn: str = "systemone",
                 tidsavbrudd: float = 60.0):
        self.url = url
        self._header = header
        self._header_verdi = header_verdi  # holdes privat – skrives aldri til logg
        self.modell = modell
        self.navn = navn
        self.tidsavbrudd = tidsavbrudd

    def __repr__(self) -> str:  # aldri vis nøkkelen
        return f"SystemOneKlient(navn={self.navn!r}, url={self.url!r}, modell={self.modell!r})"

    def vurder(self, tilstand, sporsmal: dict[str, dict]) -> Svar:
        sendt = {"model": self.modell, "state": tilstand, "questions": sporsmal}
        kropp = json.dumps(sendt).encode("utf-8")
        foresporsel = urllib.request.Request(self.url, data=kropp, method="POST", headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
            self._header: self._header_verdi,
            "User-Agent": "middagskos-ki/0.1",
        })
        start = time.monotonic()
        for forsok in range(3):
            try:
                with urllib.request.urlopen(foresporsel, timeout=self.tidsavbrudd) as svar:
                    data = json.loads(svar.read().decode("utf-8"))
                break
            except urllib.error.HTTPError as feil:
                tekst = feil.read()[:400].decode("utf-8", "replace")
                if feil.code in (429, 529, 502, 503) and forsok < 2:
                    time.sleep(2 ** (forsok + 1))
                    continue
                raise KIFeil(f"{self.navn} svarte HTTP {feil.code}: {tekst}") from feil
            except (urllib.error.URLError, TimeoutError) as feil:
                if forsok < 2:
                    time.sleep(2 ** (forsok + 1))
                    continue
                raise KIFeil(f"Fikk ikke kontakt med {self.navn}: {feil}") from feil
        varighet = time.monotonic() - start
        sannsynligheter = {}
        for navn, svar in (data.get("answers") or {}).items():
            if isinstance(svar, dict) and "noul" in svar:
                sannsynligheter[navn] = float(svar["noul"])
            elif isinstance(svar, dict) and "score" in svar:
                sannsynligheter[navn] = float(svar["score"])
        bruk = data.get("usage") or {}
        return Svar(sannsynligheter, data.get("model", self.modell), int(bruk.get("input_tokens", 0)),
                    int(bruk.get("output_tokens", 0)), varighet, data, sendt)


class MockKlient(Beslutningsklient):
    """Deterministisk testklient uten nett. Gir høy sannsynlighet når ord fra ønskene
    finnes i spørsmålsteksten. Kan også konfigureres med faste svar (``faste``)."""

    navn = "mock"
    modell = "mock-1"

    def __init__(self, faste: dict[str, float] | None = None, ekstra_svar: dict[str, float] | None = None):
        self.faste = faste
        self.ekstra_svar = ekstra_svar or {}
        self.kall: list[dict] = []

    def vurder(self, tilstand, sporsmal: dict[str, dict]) -> Svar:
        self.kall.append({"state": tilstand, "questions": sporsmal})
        tekst = json.dumps(tilstand, ensure_ascii=False).lower()
        onsker = {o.strip(".,:;!?()«»\"'") for o in tekst.split() if len(o) > 3}
        sannsynligheter = {}
        for navn, spm in sporsmal.items():
            if self.faste is not None:
                if navn in self.faste:
                    sannsynligheter[navn] = self.faste[navn]
                continue
            ord_ = {o.strip(".,:;!?()|=") for o in str(spm.get("instructions", "")).lower().split()}
            treff = len(onsker & ord_)
            sannsynligheter[navn] = round(min(0.95, 0.2 + 0.15 * treff), 3)
        sannsynligheter.update(self.ekstra_svar)  # f.eks. et svar på et spørsmål vi aldri stilte
        tokens = len(json.dumps({"state": tilstand, "questions": sporsmal}, ensure_ascii=False)) // 4
        return Svar(sannsynligheter, self.modell, tokens, len(sporsmal) * 2, 0.0, {},
                    {"model": self.modell, "state": tilstand, "questions": sporsmal})


def klient_fra_miljo(leverandor: str | None = None) -> Beslutningsklient:
    """Lager klient ut fra serverens miljøvariabler. Nøkler leses aldri fra fil i repoet."""
    leverandor = (leverandor or os.environ.get("MIDDAGSKOS_KI_LEVERANDOR") or "").lower()
    if leverandor == "mock":
        return MockKlient()
    if leverandor == "typesafe":
        p = PRESETS["typesafe"]
        nokkel = os.environ.get(p["nokkel_miljo"])
        if not nokkel:
            raise KIFeil("Mangler miljøvariabelen TYPESAFE_API_KEY på serveren.")
        modell = os.environ.get("MIDDAGSKOS_KI_MODELL", p["modell"])
        return SystemOneKlient(os.environ.get("MIDDAGSKOS_KI_URL", p["url"]), p["header"],
                               p["verdi_mal"].format(nokkel=nokkel), modell, navn="typesafe")
    if leverandor == "azure":
        p = PRESETS["azure"]
        endpoint = os.environ.get("MIDDAGSKOS_AZURE_ENDPOINT", "").rstrip("/")
        nokkel = os.environ.get(p["nokkel_miljo"])
        deployment = os.environ.get(p["modell_miljo"])
        if not (endpoint and nokkel and deployment):
            raise KIFeil("Azure krever MIDDAGSKOS_AZURE_ENDPOINT, MIDDAGSKOS_AZURE_NOKKEL og "
                         "MIDDAGSKOS_AZURE_DEPLOYMENT.")
        return SystemOneKlient(p["url_mal"].format(endpoint=endpoint), p["header"],
                               p["verdi_mal"].format(nokkel=nokkel), deployment, navn="azure")
    raise KIFeil("KI-modus er ikke konfigurert. Sett MIDDAGSKOS_KI_LEVERANDOR til typesafe, azure eller mock.")


def pris_per_million() -> float:
    try:
        return float(os.environ.get("MIDDAGSKOS_KI_PRIS_USD_PER_MILLION", STANDARD_PRIS_USD_PER_MILLION))
    except ValueError:
        return STANDARD_PRIS_USD_PER_MILLION
