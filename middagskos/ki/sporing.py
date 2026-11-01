"""Buffernøkler og spor av modellkall.

Et spor viser bare det som ble sendt til modellen (``model``, ``state``, ``questions``), svaret
og forbruket. URL, headere, nøkler og tokens for pålogging er aldri med.
"""

from __future__ import annotations

import hashlib
import json
import math


def klientnavn(klient) -> str:
    return str(getattr(klient, "navn", "") or type(klient).__name__)


def klientmodell(klient) -> str:
    return str(getattr(klient, "modell", "") or "")


def buffernavn(klient, tilstand, sporsmal, prefiks: str = "ki") -> str:
    """Nøkkel = modell + nøyaktig forespørsel, slik at samme forespørsel aldri koster to ganger."""
    nokkel = hashlib.sha256(json.dumps(
        {"modell": f"{klientnavn(klient)}/{klientmodell(klient)}", "state": tilstand, "questions": sporsmal},
        ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:16]
    return f"{prefiks}-{nokkel}"


def _sannsynlighet(verdi):
    ok = isinstance(verdi, (int, float)) and not isinstance(verdi, bool) and math.isfinite(verdi)
    return verdi if ok else None


def loggpost(trinn: str, tittel: str, klient, tilstand, sporsmal, *, svar=None, lagret=None) -> dict:
    """Ett modellkall for utviklerpanelet. ``svar`` = ekte kall, ``lagret`` = treff i bufferen."""
    if svar is not None:
        modell = svar.modell
        foresporsel = svar.foresporsel or {"model": modell, "state": tilstand, "questions": sporsmal}
        inn, ut, varighet = svar.input_tokens, svar.output_tokens, svar.varighet_s
        sannsynligheter = svar.sannsynligheter
    else:
        modell = str(lagret.get("modell") or klientmodell(klient))
        foresporsel = {"model": klientmodell(klient) or modell, "state": tilstand, "questions": sporsmal}
        inn = ut = varighet = 0
        sannsynligheter = lagret["sannsynligheter"]
    inn, ut = int(inn or 0), int(ut or 0)
    return {
        "trinn": trinn, "tittel": tittel, "modell": modell, "fra_buffer": svar is None,
        "varighet_s": round(float(varighet or 0), 3), "input_tokens": inn, "output_tokens": ut,
        "foresporsel": foresporsel,
        "svar": {"model": modell,
                 "answers": {navn: {"type": "noul", "noul": _sannsynlighet(p)}
                             for navn, p in sannsynligheter.items()},
                 "usage": {"input_tokens": inn, "output_tokens": ut}},
    }
