"""Felles hjelpefunksjoner for testene: laster lagrede API-svar (uke 45, hentet 27.10.2026)."""

from __future__ import annotations

import gzip
import json
import tempfile
from pathlib import Path

from middagskos.leverandorer import hent_leverandor
from middagskos.nett import HoefligKlient, Hurtigbuffer
from middagskos.uker import IsoUke

FIXTURER = Path(__file__).parent / "fixtures"
UKE45 = IsoUke(2026, 45)


def les_fixtur(navn: str):
    with gzip.open(FIXTURER / navn, "rt", encoding="utf-8") as f:
        return json.load(f)


def buffer_med_fixturer(katalog: str | None = None) -> Hurtigbuffer:
    """En buffer forhåndsfylt med de lagrede svarene, så testene aldri går mot nettet."""
    buffer = Hurtigbuffer(Path(katalog or tempfile.mkdtemp(prefix="middagskos-test-")), ttl_timer=24 * 365 * 100)
    gl = les_fixtur("godtlevert_2026-W45.json.gz")
    buffer.skriv("godtlevert", str(UKE45), "meny-v2", gl["meny"])
    buffer.skriv("godtlevert", str(UKE45), "ingredienser-v2", gl["ingredienser"])
    buffer.skriv("hellofresh", str(UKE45), "meny", les_fixtur("hellofresh_2026-W45.json.gz"))
    with open(FIXTURER / "kokkeloren" / "2026-W45.json", encoding="utf-8") as f:
        buffer.skriv("kokkeloren", str(UKE45), "meny", json.load(f))
    return buffer


def meny(leverandor: str, buffer: Hurtigbuffer | None = None):
    buffer = buffer or buffer_med_fixturer()
    return hent_leverandor(leverandor, buffer=buffer, klient=HoefligKlient(frakoblet=True)).ukemeny(UKE45)
