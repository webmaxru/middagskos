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


def test_administrasjonsruter_kan_registreres_og_krever_nokkel():
    from azure.functions import AuthLevel, HttpMethod
    from function_app import app

    funksjoner = app.get_functions()
    for navn, rute in (("admin_oppdater", "oppdater"), ("admin_epost", "epost-kjor")):
        funksjon = next(f for f in funksjoner if f.get_function_name() == navn)
        utloser = funksjon.get_trigger().get_dict_repr()
        assert utloser["route"] == rute
        assert utloser["authLevel"] == AuthLevel.FUNCTION
        assert utloser["methods"] == [HttpMethod.POST]
    admin = next(f for f in funksjoner if f.get_function_name() == "admin_abonnement")
    utloser = admin.get_trigger().get_dict_repr()
    assert utloser["route"] == "abonnement-admin"
    assert utloser["authLevel"] == AuthLevel.FUNCTION
    assert utloser["methods"] == [HttpMethod.GET]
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

def test_nettsideprofil_ignorerer_leverandorens_rekkefolge_og_kundevurdering(lager):
    a = _rett("a", "A kyllinggryte", "kylling", vurdering=1)
    b = _rett("b", "B kyllinggryte", "kylling", vurdering=5)
    for retter in ([a, b], [b, a]):
        lager.skriv_json(menynavn("godtlevert", UKE),
                         {"leverandor": "godtlevert", "uke": UKE, "retter": [r.til_dict() for r in retter]})
        res = tjenester.velg_regler(Minnecache(lager), {
            "leverandor": "godtlevert", "uke": UKE, "profil": {"antall_retter": 1}})
        assert res["valgt"][0]["id"] == "GL-a"
        assert not any("kundevurdering" in grunn for grunn in res["valgt"][0]["hvorfor_valgt"])


@pytest.mark.parametrize("profil", [
    {"porsjoner": True}, {"porsjoner": 4.2}, {"antall_retter": 100000},
    {"maks_kcal": float("nan")}, {"kosthold": []}, {"favoritter": ["ukjent"]},
    {"glutenfri": "false"}, {"fisk_min": 3, "antall_retter": 2},
    {"kosthold": "vegetar", "fisk_min": 1}, {"versjon": 2}, {"hemmelig_regel": True},
    {"unnga_tillegg": "false"}, {"unnga_tillegg": 0}, {"unnga_tillegg": None},
    {"maks_tillegg_kr": 0}, {"maks_tillegg_kr": 50},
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


def test_unnga_tillegg_i_skjema_regler_og_oppsummering():
    from middagskos_api import profil

    skjema = profil.skjema()
    assert skjema["standard"]["unnga_tillegg"] is True
    assert "maks_tillegg_kr" not in skjema["tall"] and "maks_tillegg_kr" not in skjema["standard"]
    assert profil.til_regler({})["filter"] == {"maks_tillegg_kr": 0, "godta_ukjent_tillegg": False}
    assert profil.til_regler({"unnga_tillegg": False})["filter"] == {"maks_tillegg_kr": -1,
                                                                    "godta_ukjent_tillegg": True}
    assert profil.oppsummer(profil.valider({}))[1] == "Unngår retter med pristillegg"
    assert profil.oppsummer(profil.valider({"unnga_tillegg": False}))[1] == "Pristillegg er greit"


@pytest.mark.parametrize("unnga", [True, False])
def test_unnga_tillegg_styrer_om_pristilleggsretter_kan_velges(cache, unnga):
    res = tjenester.velg_regler(cache, {"leverandor": "godtlevert",
                                       "profil": {"unnga_tillegg": unnga, "antall_retter": 7}})
    forkastet = {r["id"] for r in res["forkastet"]}
    vurdert = {r["id"] for r in res["valgt"] + res["ikke_valgt"]}
    assert ("GL-9" in forkastet) is unnga
    assert ("GL-9" in vurdert) is (not unnga)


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
    assert resultat["tomt"] is False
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


UNNGA_TILLEGG = "avoid dishes with a surcharge or extra cost."
TILLEGG_GREIT = "extra cost has no limit."


class Svarer:
    """Svarer 0.99 på tolkespørsmål som slutter på en av ``ja`` og 0.01 ellers; husker spørsmålene."""

    def __init__(self, *ja, utenfor=0.01):
        self.ja, self.utenfor, self.sporsmal = ja, utenfor, {}

    def vurder(self, tilstand, sporsmal):
        from middagskos.ki.klient import Svar

        self.sporsmal = sporsmal
        verdier = {n: 0.99 if s["instructions"].endswith(self.ja) else 0.01 for n, s in sporsmal.items()}
        verdier["utenfor"] = self.utenfor
        return Svar(verdier, "test")


def test_tolk_stiller_tilleggssporsmal_bare_nar_teksten_nevner_tillegg():
    from middagskos_api import profil

    def tillegg_sporsmal(onsker):
        modell = Svarer()
        profil.tolk(onsker, modell, profil.STANDARD)
        return [n for n, s in modell.sporsmal.items() if n != "utenfor" and "surcharge" in s["instructions"]]

    assert tillegg_sporsmal("Ingen svin. Gjerne pasta.") == []
    for tekst in ("Vi vil ikke betale tillegg.", "Extra cost is fine.", "Ekstra kostnad går bra.", "Ingen pristillegg."):
        assert len(tillegg_sporsmal(tekst)) == 2, tekst


@pytest.mark.parametrize("utgangspunkt,ja,forventet,oppsummering", [
    (True, TILLEGG_GREIT, False, "Pristillegg er greit"),
    (False, UNNGA_TILLEGG, True, "Unngår retter med pristillegg"),
])
def test_tolk_tillegg_kan_slas_av_og_pa_av_teksten(utgangspunkt, ja, forventet, oppsummering):
    from middagskos_api import profil

    resultat = profil.tolk("Tillegg bestemmer vi selv.", Svarer(ja),
                           dict(profil.STANDARD, unnga_tillegg=utgangspunkt))
    assert resultat["profil"]["unnga_tillegg"] is forventet
    assert oppsummering in resultat["oppsummering"]
    assert resultat["regler"]["filter"]["maks_tillegg_kr"] == (0 if forventet else -1)
    assert resultat["tomt"] is False


def test_tolk_tillegg_med_to_sikre_svar_beholder_grunnvalget_og_advarer():
    from middagskos_api import profil

    resultat = profil.tolk("Tillegg er greit, men vi vil unngå tillegg.", Svarer(UNNGA_TILLEGG, TILLEGG_GREIT),
                           dict(profil.STANDARD, unnga_tillegg=False))
    assert resultat["profil"]["unnga_tillegg"] is False
    assert any("Flere mulige tolkninger av «Pristillegg»" in a for a in resultat["advarsler"])
    assert resultat["tomt"] is True


def test_tolk_grense_i_kroner_for_tillegg_stottes_ikke():
    from middagskos_api import profil

    modell = Svarer(utenfor=0.99)
    resultat = profil.tolk("Maks 50 kr i tillegg per rett.", modell, profil.STANDARD)
    assert "kroner" in modell.sporsmal["utenfor"]["instructions"]
    assert not any("maximum surcharge" in s["instructions"] for s in modell.sporsmal.values())
    assert resultat["profil"]["unnga_tillegg"] is True
    assert any("ikke sikkert kan lagres som faste valg" in a for a in resultat["advarsler"])


def test_tolk_tomt_betyr_ingen_sikre_innstillinger():
    from middagskos_api import profil

    tomt = profil.tolk("Vi vil ha noe godt.", Svarer(), profil.STANDARD)
    assert tomt["tomt"] is True
    assert tomt["profil"] == profil.valider({})
    assert any("Fant ingen sikre innstillinger" in a for a in tomt["advarsler"])
    assert profil.tolk("Ingen svin.", Svarer("based on: Svin"), profil.STANDARD)["tomt"] is False


def test_tolk_gjenbruker_bufret_tolking_og_bufrer_ikke_ufullstendige_svar(tmp_path):
    from middagskos.ki.klient import KIFeil
    from middagskos.nett import Hurtigbuffer
    from middagskos_api import profil

    args = {"buffer": Hurtigbuffer(tmp_path), "leverandor": "godtlevert", "uke": UKE}
    klient = TolkKlient()
    forste = profil.tolk("Tre middager. Ingen svin.", klient, profil.STANDARD, **args)
    andre = profil.tolk("Tre middager. Ingen svin.", klient, profil.STANDARD, **args)
    assert klient.kall == 1
    assert (forste["ki"]["fra_buffer"], andre["ki"]["fra_buffer"]) == (False, True)
    assert (forste["ki"]["input_tokens"], andre["ki"]["input_tokens"]) == (100, 0)
    assert andre["profil"] == forste["profil"]
    ufullstendig = TolkKlient(ufullstendig=True)
    for _ in range(2):
        with pytest.raises(KIFeil):
            profil.tolk("Pasta.", ufullstendig, profil.STANDARD, **args)
    assert ufullstendig.kall == 2


def test_velg_regler_med_kosthold(cache):
    toml = '[husholdning]\nantall_retter = 5\n[kosthold]\nmaks_kcal = 1\n'
    res = tjenester.velg_regler(cache, {"leverandor": "godtlevert", "uke": UKE, "regler_toml": toml})
    assert res["valgt"] == []  # ingen retter under 1 kcal (eller uten kjent næring)


def test_alle_tre_leverandorer_kjennes(cache):
    for lev in ("godtlevert", "hellofresh", "oda"):
        assert tjenester._leverandor(lev) == lev
    with pytest.raises(tjenester.ApiFeil) as feil:
        tjenester._leverandor("kokkeloren")
    assert feil.value.status == 400
    assert "kokkeloren" not in feil.value.melding.split("Gyldige:")[1]


def test_uker_tar_ikke_med_leverandorer_uten_adapter(lager):
    indeks = lager.les_json(INDEKS)
    indeks["leverandorer"]["kokkeloren"] = {"navn": "Kokkeløren", "uker": {UKE: {}}, "standard": UKE}
    lager.skriv_json(INDEKS, indeks)
    cache = Minnecache(lager)
    assert set(tjenester.uker(cache)["leverandorer"]) == {"godtlevert"}
    assert tjenester.uker(cache)["leverandorer"]["godtlevert"]["standard"] == UKE
    assert "kokkeloren" in cache.les_json(INDEKS)["leverandorer"]  # den delte indeksen endres ikke
    assert tjenester.uker(Minnecache(LokaltLager(lager.mappe / "tom")))["leverandorer"] == {}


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


@pytest.fixture
def buffer(tmp_path, monkeypatch):
    monkeypatch.setenv("MIDDAGSKOS_BUFFER", str(tmp_path / "buffer"))
    return tmp_path / "buffer"


class KombiKlient:
    """Stub for hele KI-flyten: svarer på tolkingen («household_text») og på vurderingen av rettene."""

    navn = "stub"
    modell = "stub-decision"

    def __init__(self, *, ja=("based on: Svin", "dinners: 3"), tolk_feil="", ufullstendig=False, velg_feil=False):
        self.kall = []
        self.ja, self.tolk_feil, self.ufullstendig, self.velg_feil = ja, tolk_feil, ufullstendig, velg_feil

    def vurder(self, tilstand, sporsmal):
        from middagskos.ki.klient import KIFeil, Svar

        if "household_text" in tilstand:
            self.kall.append("tolk")
            if self.tolk_feil:
                raise KIFeil(self.tolk_feil)
            verdier = {n: 0.99 if s["instructions"].endswith(self.ja) else 0.01 for n, s in sporsmal.items()}
            verdier["utenfor"] = 0.01
            if self.ufullstendig:
                del verdier["utenfor"]
            return Svar(verdier, self.modell, 100, 10, 0.25,
                        foresporsel={"model": self.modell, "state": tilstand, "questions": sporsmal})
        self.kall.append("velg")
        if self.velg_feil:
            raise KIFeil("Modellen er utilgjengelig.")
        verdier = {n: 0.9 if "laks" in s["instructions"].lower() else 0.1 for n, s in sporsmal.items()}
        return Svar(verdier, self.modell, 1000, 100, 0.5)  # uten foresporsel: sporet bygger den selv


KI_NOKLER = {"modell", "input_tokens", "output_tokens", "kostnad_usd", "fra_buffer", "antall_sporsmal",
             "varighet_s", "gjenstaende_gratis"}
BRUKER = "kombi-bruker-1"


def _kombi(**ekstra):
    return {"leverandor": "godtlevert", "uke": UKE, "bruker": BRUKER, "tolk": True,
            "onsker": "Tre middager. Ingen svin. Vi elsker laks.", **ekstra}


def _vakt(gratis=3):
    return KvoteVakt(Minnetellere(), gratis_per_uke=gratis, maks_per_ip=0, maks_per_dogn=0)


def test_velg_ki_med_tolking_gir_valg_filter_og_en_kvoteenhet(cache, buffer):
    from middagskos.ki.klient import pris_per_million
    from middagskos_api import profil

    klient, vakt = KombiKlient(), _vakt()
    res = tjenester.velg_ki(cache, _kombi(), vakt, lambda: klient)
    assert klient.kall == ["tolk", "velg"]
    assert res["modus"] == "ki"
    valgte = [v["id"] for v in res["valgt"]]
    assert len(valgte) == 3 and "GL-1" in valgte
    assert not {"GL-6", "GL-9"} & set(valgte)  # svin og pristillegg er harde filtre
    assert set(res["filter"]) == {"profil", "oppsummering", "advarsler", "tomt"}
    assert res["filter"]["profil"] == {**profil.STANDARD, "antall_retter": 3, "unnga_protein": ["svin"]}
    assert "Unngår retter med pristillegg" in res["filter"]["oppsummering"]
    assert res["filter"]["tomt"] is False
    ki = res["info"]["ki"]
    assert set(ki) == KI_NOKLER
    assert (ki["input_tokens"], ki["output_tokens"], ki["fra_buffer"]) == (1100, 110, False)
    assert ki["varighet_s"] == pytest.approx(0.75)
    assert ki["modell"] == "stub-decision"
    assert ki["kostnad_usd"] == pytest.approx(1100 / 1_000_000 * pris_per_million())
    assert ki["gjenstaende_gratis"] == 2 == vakt.gjenstaar(BRUKER, UKE)  # bare én enhet for begge kallene
    json.dumps(res, ensure_ascii=False)

    igjen = tjenester.velg_ki(cache, _kombi(), vakt, lambda: klient)
    assert klient.kall == ["tolk", "velg"]  # samme klikk én gang til: ingen modellkall
    assert [v["id"] for v in igjen["valgt"]] == valgte
    assert igjen["filter"] == res["filter"]
    assert (igjen["info"]["ki"]["fra_buffer"], igjen["info"]["ki"]["input_tokens"]) == (True, 0)
    assert igjen["info"]["ki"]["gjenstaende_gratis"] == 2


def test_velg_ki_med_tolking_sjekker_kvoten_for_ekte_modellkall(cache, buffer):
    klient, vakt = KombiKlient(), _vakt(1)
    tjenester.velg_ki(cache, _kombi(), vakt, lambda: klient)
    assert vakt.gjenstaar(BRUKER, UKE) == 0
    igjen = tjenester.velg_ki(cache, _kombi(), vakt, lambda: klient)  # bufret: koster ingenting
    assert igjen["info"]["ki"]["fra_buffer"] is True
    with pytest.raises(tjenester.ApiFeil) as feil:
        tjenester.velg_ki(cache, _kombi(onsker="Fire middager. Ingen svin."), vakt, lambda: klient)
    assert feil.value.status == 429
    assert "«Velg selv»" in feil.value.melding and "regelmodus" not in feil.value.melding
    assert klient.kall == ["tolk", "velg"]  # kvoten er brukt opp, så ingen nye modellkall


def test_velg_ki_med_tolking_bufret_tolking_og_nytt_valg_koster_en_enhet(cache, buffer):
    klient, vakt = KombiKlient(), _vakt()
    tjenester.velg_ki(cache, _kombi(), vakt, lambda: klient)
    res = tjenester.velg_ki(cache, _kombi(unnga_tillegg=False, logg=True), vakt, lambda: klient)
    assert klient.kall == ["tolk", "velg", "velg"]  # samme tekst: tolkingen er bufret, valget er nytt
    ki = res["info"]["ki"]
    assert [post["fra_buffer"] for post in ki["logg"]] == [True, False]
    assert (ki["fra_buffer"], ki["input_tokens"], ki["output_tokens"]) == (False, 1000, 100)
    assert vakt.gjenstaar(BRUKER, UKE) == 1


@pytest.mark.parametrize("unnga", [True, False])
def test_velg_ki_med_tolking_bruker_filteret_som_harde_regler(cache, buffer, unnga):
    res = tjenester.velg_ki(cache, _kombi(unnga_tillegg=unnga, logg=True), _vakt(), lambda: KombiKlient())
    spurt = json.dumps(res["info"]["ki"]["logg"][-1]["foresporsel"]["questions"], ensure_ascii=False)
    assert ("Entrecôte" in spurt) is (not unnga)  # pristilleggsretten blir bare vurdert når tillegg er greit
    assert "Indrefilet av svin" not in spurt  # «Ingen svin» i teksten er et hardt filter
    assert res["filter"]["profil"]["unnga_tillegg"] is unnga


@pytest.mark.parametrize("feil,tokens,trinn", [
    ({"ufullstendig": True}, 1100, ["tolk", "velg"]),
    ({"tolk_feil": "Tolkemodellen er nede."}, 1000, ["velg"]),
])
def test_velg_ki_med_tolking_faller_tilbake_til_grunnvalg(cache, buffer, feil, tokens, trinn):
    from middagskos_api import profil

    klient, vakt = KombiKlient(**feil), _vakt()
    res = tjenester.velg_ki(cache, _kombi(porsjoner=2, antall_retter=4, unnga_tillegg=False, logg=True), vakt,
                            lambda: klient)
    assert res["modus"] == "ki" and res["porsjoner"] == 2 and len(res["valgt"]) == 4
    assert res["filter"]["tomt"] is True
    assert res["filter"]["advarsler"] == [
        "Vi klarte ikke å gjøre teksten om til et vanlig filter denne gangen, så ingenting kan lagres. "
        "KI valgte likevel ut fra ordene dine."]
    assert res["filter"]["profil"] == {**profil.STANDARD, "porsjoner": 2, "antall_retter": 4, "unnga_tillegg": False}
    assert res["filter"]["oppsummering"] == profil.oppsummer(res["filter"]["profil"])
    assert res["info"]["ki"]["input_tokens"] == tokens
    assert [post["trinn"] for post in res["info"]["ki"]["logg"]] == trinn
    assert vakt.gjenstaar(BRUKER, UKE) == 2  # én enhet, selv om tolkingen mislyktes


@pytest.mark.parametrize("nevnt,brukt", [(6, 4), (2, 2)])
def test_velg_ki_med_tolking_beholder_porsjoner_menyen_ikke_har_retter_for(cache, buffer, nevnt, brukt):
    klient = KombiKlient(ja=(f"people: {nevnt}",))
    res = tjenester.velg_ki(cache, _kombi(onsker=f"Vi er {nevnt} personer."), _vakt(), lambda: klient)
    assert res["porsjoner"] == brukt and res["filter"]["profil"]["porsjoner"] == brukt
    advarsler = [a for a in res["filter"]["advarsler"] if "personer" in a]
    if nevnt != brukt:
        assert advarsler == [f"Teksten nevner {nevnt} personer, men denne menyen har ikke retter for det. "
                             f"Vi beholdt {brukt} personer."]
        assert res["filter"]["tomt"] is True  # ingenting nytt igjen å lagre
    else:
        assert advarsler == [] and res["filter"]["tomt"] is False


def test_velg_ki_med_tolking_uten_retter_igjen_gir_tomt_utvalg_og_teller_tolkingen(cache, buffer):
    nei_til_alt = tuple(f"based on: {navn}" for navn in ("Svin", "Storfe", "Kylling", "Fisk og sjømat",
                                                         "Vegetarretter"))
    klient, vakt = KombiKlient(ja=nei_til_alt), _vakt()
    kropp = _kombi(onsker="Ingen svin, storfe, kylling, fisk eller vegetar.", logg=True)
    res = tjenester.velg_ki(cache, kropp, vakt, lambda: klient)
    assert klient.kall == ["tolk"]  # uten kandidater er det ingenting å spørre modellen om
    assert res["modus"] == "ki" and res["valgt"] == [] and len(res["forkastet"]) == len(RETTER)
    assert res["advarsler"][0].startswith("Ingen retter på denne menyen passer filteret")
    assert len(res["filter"]["profil"]["unnga_protein"]) == 5 and res["filter"]["tomt"] is False
    ki = res["info"]["ki"]
    assert (ki["modell"], ki["input_tokens"], ki["antall_sporsmal"], ki["gjenstaende_gratis"]) == (
        "stub-decision", 100, 0, 2)  # tolkingen var et ekte modellkall og teller som ett valg
    assert [post["trinn"] for post in ki["logg"]] == ["tolk"]
    igjen = tjenester.velg_ki(cache, kropp, vakt, lambda: klient)  # samme tekst igjen er bufret og gratis
    assert klient.kall == ["tolk"] and igjen["info"]["ki"]["gjenstaende_gratis"] == 2


def test_velg_ki_med_tolking_koster_ingenting_naar_valget_feiler(cache, buffer):
    klient, vakt = KombiKlient(velg_feil=True), _vakt()
    with pytest.raises(tjenester.ApiFeil) as feil:
        tjenester.velg_ki(cache, _kombi(), vakt, lambda: klient)
    assert feil.value.status == 502 and "KI-modus feilet" in feil.value.melding
    assert vakt.gjenstaar(BRUKER, UKE) == 3


def test_velg_ki_med_tolking_logg_viser_begge_modellkall_uten_hemmeligheter(cache, buffer):
    klient, kropp = KombiKlient(), _kombi(logg=True)
    res = tjenester.velg_ki(cache, kropp, _vakt(), lambda: klient)
    logg = res["info"]["ki"]["logg"]
    assert [post["trinn"] for post in logg] == ["tolk", "velg"]
    tolk, velg = logg
    assert tolk["tittel"] == "Tolker ønskene dine"
    assert velg["tittel"] == f"Vurderer {len(velg['foresporsel']['questions'])} retter"
    for post in logg:
        assert set(post) == {"trinn", "tittel", "modell", "fra_buffer", "varighet_s", "input_tokens",
                             "output_tokens", "foresporsel", "svar"}
        assert set(post["foresporsel"]) == {"model", "state", "questions"}
        assert post["foresporsel"]["model"] == post["svar"]["model"] == post["modell"] == "stub-decision"
        assert set(post["svar"]) == {"model", "answers", "usage"}
        assert set(post["svar"]["answers"]) == set(post["foresporsel"]["questions"])
        assert all(a["type"] == "noul" and 0 <= a["noul"] <= 1 for a in post["svar"]["answers"].values())
        assert post["svar"]["usage"] == {"input_tokens": post["input_tokens"],
                                         "output_tokens": post["output_tokens"]}
    assert tolk["foresporsel"]["state"]["household_text"] == kropp["onsker"]
    assert velg["foresporsel"]["state"]["husholdningens_onsker"] == kropp["onsker"]
    assert [(p["fra_buffer"], p["input_tokens"], p["output_tokens"], p["varighet_s"]) for p in logg] == [
        (False, 100, 10, 0.25), (False, 1000, 100, 0.5)]
    serialisert = json.dumps(logg, ensure_ascii=False)
    for hemmelig in ("http", "Authorization", "api-key", "Bearer", "bruker", BRUKER):
        assert hemmelig not in serialisert

    igjen = tjenester.velg_ki(cache, kropp, _vakt(), lambda: klient)
    logg2 = igjen["info"]["ki"]["logg"]
    assert all(p["fra_buffer"] and p["input_tokens"] == p["output_tokens"] == 0 for p in logg2)
    assert [p["foresporsel"] for p in logg2] == [p["foresporsel"] for p in logg]
    assert [p["svar"]["answers"] for p in logg2] == [p["svar"]["answers"] for p in logg]
    assert klient.kall == ["tolk", "velg"]
    assert "logg" not in tjenester.velg_ki(cache, _kombi(logg=False), _vakt(), lambda: klient)["info"]["ki"]


@pytest.mark.parametrize("endring", [
    {"profil": {}}, {"regler": {}}, {"regler_toml": "[husholdning]\nantall_retter = 2\n"},
    {"tolk": "ja"}, {"tolk": 1}, {"logg": "true"}, {"unnga_tillegg": "true"}, {"unnga_tillegg": 1},
    {"antall_retter": 0}, {"antall_retter": 8}, {"antall_retter": True}, {"antall_retter": "3"},
    {"antall_retter": 2.5}, {"porsjoner": 0}, {"porsjoner": 7}, {"porsjoner": "4"},
])
def test_velg_ki_med_tolking_validerer_nye_felt_for_modellkall(cache, buffer, endring):
    klient = KombiKlient()
    with pytest.raises(tjenester.ApiFeil) as feil:
        tjenester.velg_ki(cache, _kombi(**endring), _vakt(), lambda: klient)
    assert feil.value.status == 400
    assert klient.kall == []


def test_velg_ki_uten_tolk_er_uendret_og_stotter_logg_og_grunnvalg(cache, buffer):
    kropp = {"leverandor": "godtlevert", "uke": UKE, "onsker": "Vi liker laks og storfe.", "bruker": BRUKER}
    klient, vakt = KombiKlient(), _vakt()
    res = tjenester.velg_ki(cache, kropp, vakt, lambda: klient)
    assert klient.kall == ["velg"]
    assert res["modus"] == "ki" and "filter" not in res
    assert set(res["info"]["ki"]) == KI_NOKLER  # ingen «logg» uten ønske om det
    assert res["info"]["ki"]["gjenstaende_gratis"] == 2
    tjenester.velg_ki(cache, dict(kropp, tolk=False), vakt, lambda: klient)
    assert klient.kall == ["velg"]  # «tolk: false» er det samme som å utelate feltet; svaret er bufret
    for unnga in (True, False):
        res = tjenester.velg_ki(cache, dict(kropp, onsker=f"Gryter og suppe {unnga}", antall_retter=2,
                                            unnga_tillegg=unnga, logg=True), vakt, lambda: klient)
        assert len(res["valgt"]) == 2
        assert [post["trinn"] for post in res["info"]["ki"]["logg"]] == ["velg"]
        spurt = json.dumps(res["info"]["ki"]["logg"][0]["foresporsel"]["questions"], ensure_ascii=False)
        assert ("Entrecôte" in spurt) is (not unnga)
    for endring in ({"antall_retter": 9}, {"unnga_tillegg": "nei"}, {"logg": 1}, {"tolk": "false"}):
        with pytest.raises(tjenester.ApiFeil) as feil:
            tjenester.velg_ki(cache, dict(kropp, **endring), vakt, lambda: klient)
        assert feil.value.status == 400


def test_velg_ki_med_tolking_virker_med_mockklienten(cache, buffer):
    res = tjenester.velg_ki(cache, _kombi(onsker="Vi liker laks.", logg=True), _vakt(), _mock)
    assert res["modus"] == "ki" and res["valgt"]
    assert [post["trinn"] for post in res["info"]["ki"]["logg"]] == ["tolk", "velg"]
    assert res["info"]["ki"]["input_tokens"] > 0 and res["info"]["ki"]["modell"] == "mock-1"
    json.dumps(res, ensure_ascii=False)


def test_kvote_ip_og_dogn():
    tellere = Minnetellere()
    idag = dt.date(2026, 11, 2)
    a = KvoteVakt(tellere, "1.2.3.4", gratis_per_uke=5, maks_per_ip=2, maks_per_dogn=3, idag=idag)
    a.registrer("bruker-a", UKE)
    a.registrer("bruker-b", UKE)
    with pytest.raises(KvoteOverskredet) as ip_feil:  # samme IP, ny «bruker»
        a.sjekk("bruker-c", UKE)
    b = KvoteVakt(tellere, "5.6.7.8", gratis_per_uke=5, maks_per_ip=2, maks_per_dogn=3, idag=idag)
    b.registrer("bruker-d", UKE)
    with pytest.raises(KvoteOverskredet) as dogn_feil:  # globalt døgntak nådd (3)
        b.sjekk("bruker-e", UKE)
    assert a.gjenstaar("bruker-a", UKE) == 4
    uke_vakt = KvoteVakt(Minnetellere(), gratis_per_uke=1, maks_per_ip=0, maks_per_dogn=0)
    uke_vakt.registrer("bruker-f", UKE)
    with pytest.raises(KvoteOverskredet) as uke_feil:
        uke_vakt.sjekk("bruker-f", UKE)
    for feil in (ip_feil, dogn_feil, uke_feil):  # «Velg selv» er alltid gratis og navngis slik
        assert "«Velg selv»" in str(feil.value) and "regelmodus" not in str(feil.value)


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
