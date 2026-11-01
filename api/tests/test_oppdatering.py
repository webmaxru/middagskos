"""Tester for oppdateringsjobbens indeks: leverandører uten adapter skal ikke bli stående i indeks.json."""

import pytest

from middagskos_api import oppdatering
from middagskos_api.datalager import INDEKS, LokaltLager, menynavn

pytest.importorskip("middagskos.modell")
from middagskos import bibliotek  # noqa: E402

GAMMEL_UKE = "2020-W10"
NY_UKE = "2099-W01"


def _oppforing(navn, uke):
    return {"navn": navn, "uker": {uke: {"retter": 3, "hentet": "2026-10-27T05:00:00+00:00"}}, "standard": uke}


@pytest.fixture
def lager(tmp_path, monkeypatch):
    """Indeksen slik den ble publisert før «kokkeloren» ble fjernet: den står fortsatt sammen med de andre."""
    monkeypatch.setenv("MIDDAGSKOS_BUFFER", str(tmp_path / "buffer"))
    monkeypatch.setattr(bibliotek, "hent_meny", lambda lev, uke, **kw: {
        "leverandor": lev, "uke": uke, "retter": [{"id": f"{lev}-1", "navn": "Rett"}]})
    lager = LokaltLager(tmp_path / "data")
    lager.skriv_json(INDEKS, {"oppdatert": "2026-10-27T05:00:00+00:00", "leverandorer": {
        "godtlevert": _oppforing("Godtlevert", GAMMEL_UKE),
        "hellofresh": _oppforing("HelloFresh", GAMMEL_UKE),
        "kokkeloren": _oppforing("Kokkeløren", NY_UKE),
        "oda": _oppforing("Oda", GAMMEL_UKE)}})
    lager.skriv_json(menynavn("kokkeloren", NY_UKE), {"leverandor": "kokkeloren", "uke": NY_UKE, "retter": []})
    return lager


def _hentet(monkeypatch, *rader):
    monkeypatch.setattr(bibliotek, "oppdater", lambda db, **kw: {"uker": list(rader)})


def test_fjernet_leverandor_forsvinner_fra_indeksen_mens_resten_oppdateres(lager, monkeypatch):
    _hentet(monkeypatch,
            {"leverandor": "godtlevert", "uke": NY_UKE, "status": "ok", "retter": 1},
            {"leverandor": "hellofresh", "uke": NY_UKE, "status": "feil: 403"},
            {"leverandor": "oda", "uke": NY_UKE, "status": "ok", "retter": 1})
    rapport = oppdatering.kjor(lager, antall_uker=1)
    indeks = lager.les_json(INDEKS)
    assert set(indeks["leverandorer"]) == {"godtlevert", "hellofresh", "oda"}
    assert "kokkel" not in lager.les_bytes(INDEKS).decode("utf-8").lower()
    assert rapport["fjernet_fra_indeks"] == ["kokkeloren"]
    assert rapport["publisert"] == [f"godtlevert/{NY_UKE}", f"oda/{NY_UKE}"]
    for lev in ("godtlevert", "oda"):
        assert set(indeks["leverandorer"][lev]["uker"]) == {GAMMEL_UKE, NY_UKE}
        assert indeks["leverandorer"][lev]["standard"] == NY_UKE
    assert indeks["leverandorer"]["hellofresh"] == _oppforing("HelloFresh", GAMMEL_UKE)  # feilet: som før
    assert lager.les_json(menynavn("godtlevert", NY_UKE))["retter"][0]["id"] == "godtlevert-1"


def test_fjernet_leverandor_ryddes_bort_selv_uten_nye_uker(lager, monkeypatch):
    _hentet(monkeypatch)
    rapport = oppdatering.kjor(lager, antall_uker=1)
    indeks = lager.les_json(INDEKS)
    assert set(indeks["leverandorer"]) == {"godtlevert", "hellofresh", "oda"}
    assert indeks["leverandorer"]["oda"] == _oppforing("Oda", GAMMEL_UKE)
    assert rapport["publisert"] == []
    assert rapport["fjernet_fra_indeks"] == ["kokkeloren"]
    # Gamle menyfiler slettes ikke (API-et slipper dem ikke ut, siden leverandøren er ukjent).
    assert lager.les_json(menynavn("kokkeloren", NY_UKE))["uke"] == NY_UKE
