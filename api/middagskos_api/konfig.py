"""Lesing av konfigurasjon fra miljøvariabler (appinnstillinger i Azure)."""

from __future__ import annotations

import os

KV_PREFIKS = "@Microsoft.KeyVault("

# Hemmeligheter som kan komme som Key Vault-referanser.
HEMMELIGE = ("TYPESAFE_API_KEY", "MIDDAGSKOS_AZURE_NOKKEL")


def rydd_uloste_kv_referanser() -> list[str]:
    """Fjerner Key Vault-referanser som plattformen ikke klarte å løse.

    Når hemmeligheten ikke finnes ennå, ser appen selve referanseteksten
    («@Microsoft.KeyVault(...)»). Den skal behandles som «ikke satt», ellers ville vi
    sendt teksten som API-nøkkel. Returnerer navnene som ble fjernet (for logging).
    """
    fjernet = []
    for navn in HEMMELIGE:
        verdi = os.environ.get(navn, "")
        if verdi.startswith(KV_PREFIKS) or not verdi.strip():
            if navn in os.environ:
                os.environ.pop(navn)
                fjernet.append(navn)
    return fjernet


def tekst(navn: str, standard: str = "") -> str:
    return os.environ.get(navn, standard).strip()


def heltall(navn: str, standard: int) -> int:
    try:
        return int(os.environ.get(navn, standard))
    except (TypeError, ValueError):
        return standard


def lagringskonto() -> str:
    return tekst("MIDDAGSKOS_LAGRING_KONTO")


def lokal_datamappe() -> str:
    """Satt ved lokal kjøring/test: bruk en mappe i stedet for Blob/Table."""
    return tekst("MIDDAGSKOS_LOKAL_DATA")


def buffermappe() -> str:
    return tekst("MIDDAGSKOS_BUFFER", "/tmp/middagskos-buffer")
