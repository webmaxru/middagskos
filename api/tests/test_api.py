"""Tester for HTTP-laget uten Azure: lokalt datalager, minnetellere og mock-KI."""

import datetime as dt
import json

import pytest

from middagskos_api import konfig, tjenester
from middagskos_api.datalager import INDEKS, LokaltLager, Minnecache, menynavn
from middagskos_api.kvote import KvoteOverskredet, KvoteVakt, Minnetellere

kjerne = pytest.importorskip("middagskos.modell")
from middagskos.modell import Rett  # noqa: E402

UKE = "2026-W45"


def _rett(i, navn, protein, **kw):
    return Rett(leverandor="godtlevert", id=f"GL-{i}", navn=navn, uke=UKE, hovedprotein=protein,
                tillegg={4: 0.0, 2: 0.0}, porsjoner=[2, 4], lenke=f"https://www.godtlevert.no/r/{i}", **kw)


RETTER = [
    _rett(1, "Ovnsbakt laksefilet med potet", "laks", tilbehor=["potet"], stikkord=["laksefilet"]),
    _rett(2, "Pasta med biffstrimler", "storfe", rettstyper=["pasta"], tilbehor=["pasta"]),
    _rett(3, "Burger med cheddar", "storfe", rettstyper=["burger"], stikkord=["kjottdeig"]),
    _rett(4, "Taco med kylling", "kylling", rettstyper=["taco"]),
    _rett(5, "Karbonader med potetmos", "storfe", rettstyper=["karbonader"], tilbehor=["potet"],
          stikkord=["kjottdeig"]),
    _rett(6, "Indrefilet av svin med ris", "svin", tilbehor=["ris"]),
    _rett(7, "Kyllinggryte med ris", "kylling", tilbehor=["ris"]),
    _rett(8, "Vegetarlasagne", "vegetar", rettstyper=["pasta"]),
    _rett(9, "Entrecôte med potet (tillegg)", "storfe", tilbehor=["potet"]),
]
RETTER[-1].tillegg = {4: 129.0, 2: 69.0}


@pytest.fixture
def lager(tmp_path):
    lager = LokaltLager(tmp_path)
    lager.skriv_json(menynavn("godtlevert", UKE),
                     {"leverandor": "godtlevert", "uke": UKE, "retter": [r.til_dict() for r in RETTER]})
    lager.skriv_json(INDEKS, {"leverandorer": {"godtlevert": {"navn": "Godtlevert", "uker": {UKE: {}},
                                                               "standard": UKE}}})
    return lager


@pytest.fixture
def cache(lager):
    return Minnecache(lager)


def test_helse():
    h = tjenester.helse()
    assert h["status"] == "ok"
    assert h["ki_leverandor"] == "mock"


def test_oppdateringsrute_kan_registreres_og_krever_nokkel():
    from azure.functions import AuthLevel, HttpMethod
    from function_app import app

    funksjoner = app.get_functions()
    oppdater = next(f for f in funksjoner if f.get_function_name() == "admin_oppdater")
    utloser = oppdater.get_trigger().get_dict_repr()
    assert utloser["route"] == "oppdater"
    assert utloser["authLevel"] == AuthLevel.FUNCTION
    assert utloser["methods"] == [HttpMethod.POST]
    for funksjon in funksjoner:
        binding = funksjon.get_trigger().get_dict_repr()
        if binding["type"] == "httpTrigger":
            assert not binding.get("route", "").lower().startswith("admin")


def test_meny_og_standarduke(cache):
    assert len(tjenester.meny(cache, "godtlevert", UKE)["retter"]) == len(RETTER)
    assert tjenester.meny(cache, "Godtlevert", "neste")["uke"] == UKE


@pytest.mark.parametrize("lev,uke,status", [("finnesikke", UKE, 400), ("godtlevert", "45", 400),
                                            ("godtlevert", "2026-W44", 404)])
def test_meny_feil(cache, lev, uke, status):
    with pytest.raises(tjenester.ApiFeil) as feil:
        tjenester.meny(cache, lev, uke)
    assert feil.value.status == status


def test_tomt_lager_gir_404(tmp_path):
    with pytest.raises(tjenester.ApiFeil) as feil:
        tjenester.meny(Minnecache(LokaltLager(tmp_path)), "hellofresh", "neste")
    assert feil.value.status == 404


def test_velg_regler_med_eksempelregler(cache):
    res = tjenester.velg_regler(cache, {"leverandor": "godtlevert", "uke": UKE, "porsjoner": 4})
    assert res["modus"] == "regler"
    valgte = {v["id"] for v in res["valgt"]}
    assert "GL-8" not in valgte  # vegetar
    assert "GL-9" not in valgte  # tillegg @4p
    json.dumps(res, ensure_ascii=False)  # må kunne serialiseres


def test_velg_regler_med_egen_toml(cache):
    toml = '[husholdning]\nantall_retter = 2\nporsjoner = 2\n'
    res = tjenester.velg_regler(cache, {"leverandor": "godtlevert", "uke": UKE, "regler_toml": toml})
    assert res["porsjoner"] == 2
    assert len(res["valgt"]) <= 2


def test_noytral_profil_og_personlige_valg(cache):
    res = tjenester.velg_regler(cache, {"leverandor": "godtlevert", "profil": {}})
    forkastet = {r["id"] for r in res["forkastet"]}
    assert "GL-8" not in forkastet  # ingen skjult vegetarbegrensning
    assert "GL-6" not in forkastet  # ingen skjult svinebegrensning
    res = tjenester.velg_regler(cache, {"leverandor": "godtlevert",
                                      "profil": {"unnga_protein": ["svin"], "antall_retter": 3,
                                                 "favoritter": ["pasta"], "pasta_maks": 1}})
    assert len(res["valgt"]) == 3
    assert all(r["hovedprotein"] != "svin" for r in res["valgt"])
    assert sum("pasta" in r["rettstyper"] for r in res["valgt"]) <= 1
    assert "GL-2" in {r["id"] for r in res["valgt"]}


@pytest.mark.parametrize("profil", [
    {"porsjoner": True}, {"porsjoner": 4.2}, {"antall_retter": 100000},
    {"maks_kcal": float("nan")}, {"kosthold": []}, {"favoritter": ["ukjent"]},
    {"glutenfri": "false"}, {"fisk_min": 3, "antall_retter": 2},
    {"kosthold": "vegetar", "fisk_min": 1}, {"versjon": 2}, {"hemmelig_regel": True},
])
def test_profil_avviser_ugyldige_og_motstridende_valg(cache, profil):
    with pytest.raises(tjenester.ApiFeil) as feil:
        tjenester.velg_regler(cache, {"leverandor": "godtlevert", "profil": profil})
    assert feil.value.status == 400


def test_profil_kosthold_forkaster_ukjente_allergener(cache):
    res = tjenester.velg_regler(cache, {"leverandor": "godtlevert", "profil": {"glutenfri": True}})
    assert res["valgt"] == []
    with pytest.raises(tjenester.ApiFeil) as feil:
        tjenester.velg_regler(cache, {"leverandor": "godtlevert", "profil": {}, "regler": {}})
    assert feil.value.status == 400


class TolkKlient:
    def __init__(self, *, ufullstendig=False, utenfor=False):
        self.kall = 0
        self.ufullstendig = ufullstendig
        self.utenfor = utenfor

    def vurder(self, tilstand, sporsmal):
        from middagskos.ki.klient import Svar

        self.kall += 1
        verdier = {}
        for navn, s in sporsmal.items():
            instruks = s["instructions"]
            ja = instruks.endswith(("based on: Svin", "maximum): Pasta", "dinners: 3"))
            verdier[navn] = 0.99 if ja else 0.01
        verdier["utenfor"] = 0.99 if self.utenfor else 0.01
        if self.ufullstendig:
            verdier.pop("p0")
        verdier["modellgenerert_ukjent"] = 1  # ukjente svar må aldri bli konfigurasjon
        return Svar(verdier, "test-decision", input_tokens=100)


def test_tolk_onsker_blir_gjenbrukbare_regler_uten_nye_ki_kall(cache):
    klient = TolkKlient(utenfor=True)
    vakt = KvoteVakt(Minnetellere(), gratis_per_uke=1, maks_per_ip=0, maks_per_dogn=0)
    kropp = {"leverandor": "godtlevert", "bruker": "tolk-bruker", "onsker":
             "Tre middager. Ingen svin, gjerne pasta. Helst under 20 minutter."}
    resultat = tjenester.tolk_onsker(cache, kropp, vakt, lambda: klient)
    profil = resultat["profil"]
    assert profil["antall_retter"] == 3
    assert profil["unnga_protein"] == ["svin"]
    assert profil["favoritter"] == ["pasta"]
    assert any("ikke sikkert" in a for a in resultat["advarsler"])
    for _ in range(2):
        res = tjenester.velg_regler(cache, {"leverandor": "godtlevert", "profil": profil})
        assert len(res["valgt"]) == 3
        assert all(r["hovedprotein"] != "svin" for r in res["valgt"])
    assert klient.kall == 1
    with pytest.raises(tjenester.ApiFeil) as feil:
        tjenester.tolk_onsker(cache, kropp, vakt, lambda: klient)
    assert feil.value.status == 429
    assert klient.kall == 1


def test_tolk_avviser_ufullstendig_modell_og_teller_forsok(cache):
    klient = TolkKlient(ufullstendig=True)
    vakt = KvoteVakt(Minnetellere(), gratis_per_uke=1, maks_per_ip=0, maks_per_dogn=0)
    with pytest.raises(tjenester.ApiFeil) as feil:
        tjenester.tolk_onsker(cache, {"leverandor": "godtlevert", "bruker": "tolk-bruker",
                                     "onsker": "Pasta."}, vakt, lambda: klient)
    assert feil.value.status == 502
    assert vakt.gjenstaar("tolk-bruker", UKE) == 0


def test_tolk_spor_ikke_om_mat_eller_grenser_som_ikke_er_nevnt():
    from middagskos.ki.klient import Svar
    from middagskos_api import profil

    class OverivrigModell:
        def vurder(self, tilstand, sporsmal):
            tekst = " ".join(s["instructions"] for n, s in sporsmal.items() if n != "utenfor")
            assert "Storfe" not in tekst
            assert "gluten" not in tekst
            assert "calories" not in tekst
            return Svar({n: 0.99 if n != "utenfor" else 0.01 for n in sporsmal}, "test")

    resultat = profil.tolk("Ingen svin. Gjerne supper og gryter.", OverivrigModell(), profil.STANDARD)
    assert resultat["profil"]["unnga_protein"] == ["svin"]
    assert set(resultat["profil"]["favoritter"]) == {"suppe", "gryte"}
    assert resultat["profil"]["maks_kcal"] is None


@pytest.mark.parametrize("onsker", [
    "Fem middager for fire personer. Minst to fiskemiddager og maks én pastamiddag.",
    "Vi vil ha minst 2 middager med fisk.",
    "Gjerne to sjømatretter.",
])
def test_tolk_fisketall_forankres_i_teksten_ikke_underforstatte_minimum(onsker):
    from middagskos.ki.klient import Svar
    from middagskos_api import profil

    class MinimumModell:
        def vurder(self, tilstand, sporsmal):
            # A lower minimum can also be true; do not ask about unmentioned counts.
            return Svar({
                n: 0.99 if "count or minimum" in s["instructions"] else 0.01
                for n, s in sporsmal.items()
            }, "test")

    resultat = profil.tolk(onsker, MinimumModell(), profil.STANDARD)
    assert resultat["profil"]["fisk_min"] == 2
    assert resultat["regler"]["krav"][0]["antall"] == 2


def test_tolk_fisketall_overstyrer_ikke_modellens_avvisning():
    from middagskos.ki.klient import Svar
    from middagskos_api import profil

    class Avvisning:
        def vurder(self, tilstand, sporsmal):
            return Svar({n: 0.01 for n in sporsmal}, "test")

    resultat = profil.tolk("Vi vil ikke ha to fiskemiddager.", Avvisning(), profil.STANDARD)
    assert resultat["profil"]["fisk_min"] == 0


@pytest.mark.parametrize("endring,status", [
    ({"onsker": ""}, 400), ({"onsker": "x" * 2001}, 413), ({"bruker": "x"}, 400),
    ({"profil": {"kosthold": []}}, 400),
])
def test_tolk_validerer_for_modellkall(cache, endring, status):
    klient = TolkKlient()
    kropp = {"leverandor": "godtlevert", "bruker": "tolk-bruker", "onsker": "Liker pasta.", **endring}
    with pytest.raises(tjenester.ApiFeil) as feil:
        tjenester.tolk_onsker(cache, kropp, KvoteVakt(Minnetellere()), lambda: klient)
    assert feil.value.status == status
    assert klient.kall == 0


def test_velg_regler_med_kosthold(cache):
    toml = '[husholdning]\nantall_retter = 5\n[kosthold]\nmaks_kcal = 1\n'
    res = tjenester.velg_regler(cache, {"leverandor": "godtlevert", "uke": UKE, "regler_toml": toml})
    assert res["valgt"] == []  # ingen retter under 1 kcal (eller uten kjent næring)


def test_alle_fire_leverandorer_kjennes(cache):
    for lev in ("godtlevert", "hellofresh", "kokkeloren", "oda"):
        assert tjenester._leverandor(lev) == lev


def test_velg_regler_ugyldig_toml(cache):
    with pytest.raises(tjenester.ApiFeil) as feil:
        tjenester.velg_regler(cache, {"leverandor": "godtlevert", "uke": UKE, "regler_toml": "antall = ["})
    assert feil.value.status == 400


def _mock():
    from middagskos.ki.klient import MockKlient

    return MockKlient()


def test_velg_ki_kvote_og_buffer(cache, tmp_path, monkeypatch):
    monkeypatch.setenv("MIDDAGSKOS_BUFFER", str(tmp_path / "buffer"))
    tellere = Minnetellere()
    kropp = {"leverandor": "godtlevert", "uke": UKE, "onsker": "Vi liker laks og storfe.", "bruker": "test-bruker-1"}
    vakt = KvoteVakt(tellere, "10.0.0.1", gratis_per_uke=1, maks_per_ip=10, maks_per_dogn=100)
    res = tjenester.velg_ki(cache, kropp, vakt, _mock)
    assert res["modus"] == "ki"
    assert all(v["id"] != "GL-9" for v in res["valgt"])
    # Samme meny + samme ønsker = bufret svar, teller ikke mot kvoten.
    tjenester.velg_ki(cache, kropp, vakt, _mock)
    # Nye ønsker = nytt kall – kvoten (1) er brukt opp.
    with pytest.raises(tjenester.ApiFeil) as feil:
        tjenester.velg_ki(cache, dict(kropp, onsker="Mye pasta, takk."), vakt, _mock)
    assert feil.value.status == 429


def test_velg_ki_validerer_input(cache):
    vakt = KvoteVakt(Minnetellere(), gratis_per_uke=3, maks_per_ip=0, maks_per_dogn=0)
    for kropp, status in [({"leverandor": "godtlevert", "onsker": "", "bruker": "abcdefgh"}, 400),
                          ({"leverandor": "godtlevert", "onsker": "x" * 5000, "bruker": "abcdefgh"}, 413),
                          ({"leverandor": "godtlevert", "onsker": "laks", "bruker": "x"}, 400)]:
        with pytest.raises(tjenester.ApiFeil) as feil:
            tjenester.velg_ki(cache, kropp, vakt, _mock)
        assert feil.value.status == status


def test_kvote_ip_og_dogn():
    tellere = Minnetellere()
    idag = dt.date(2026, 11, 2)
    a = KvoteVakt(tellere, "1.2.3.4", gratis_per_uke=5, maks_per_ip=2, maks_per_dogn=3, idag=idag)
    a.registrer("bruker-a", UKE)
    a.registrer("bruker-b", UKE)
    with pytest.raises(KvoteOverskredet):  # samme IP, ny «bruker»
        a.sjekk("bruker-c", UKE)
    b = KvoteVakt(tellere, "5.6.7.8", gratis_per_uke=5, maks_per_ip=2, maks_per_dogn=3, idag=idag)
    b.registrer("bruker-d", UKE)
    with pytest.raises(KvoteOverskredet):  # globalt døgntak nådd (3)
        b.sjekk("bruker-e", UKE)
    assert a.gjenstaar("bruker-a", UKE) == 4


def test_ip_lagres_ikke_i_klartekst():
    tellere = Minnetellere()
    KvoteVakt(tellere, "1.2.3.4", gratis_per_uke=1).registrer("bruker-a", UKE)
    assert not any("1.2.3.4" in rad for (_, rad) in tellere._d)


def test_uloste_key_vault_referanser_fjernes(monkeypatch):
    monkeypatch.setenv("TYPESAFE_API_KEY", "@Microsoft.KeyVault(VaultName=x;SecretName=typesafe-api-key)")
    monkeypatch.setenv("MIDDAGSKOS_AZURE_NOKKEL", "")
    fjernet = konfig.rydd_uloste_kv_referanser()
    assert set(fjernet) == {"TYPESAFE_API_KEY", "MIDDAGSKOS_AZURE_NOKKEL"}


def test_oppdatering_publiserer_json(tmp_path, monkeypatch):
    from middagskos import bibliotek
    from middagskos_api import oppdatering

    monkeypatch.setenv("MIDDAGSKOS_BUFFER", str(tmp_path / "buffer"))
    monkeypatch.setattr(bibliotek, "oppdater", lambda db, **kw: (open(db, "wb").write(b"SQLite"), {"uker": [
        {"leverandor": "godtlevert", "uke": "2099-W01", "status": "ok", "retter": 1},
        {"leverandor": "hellofresh", "uke": "2099-W01", "status": "feil: 403"}]})[1])
    monkeypatch.setattr(bibliotek, "hent_meny", lambda lev, uke, **kw: {
        "leverandor": lev, "uke": uke, "retter": [RETTER[0].til_dict()]})
    lager = LokaltLager(tmp_path / "data")
    rapport = oppdatering.kjor(lager, antall_uker=1)
    assert rapport["publisert"] == ["godtlevert/2099-W01"]
    indeks = lager.les_json(INDEKS)
    assert indeks["leverandorer"]["godtlevert"]["standard"] == "2099-W01"
    assert lager.les_json(menynavn("godtlevert", "2099-W01"))["retter"][0]["id"] == "GL-1"
    assert (tmp_path / "data" / "db" / "middagskos.sqlite").read_bytes() == b"SQLite"
