"""Hele abonnementsløpet, klokke, sendefeil og samtidighet uten ekte mottakere."""

import copy
import datetime as dt
import json
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest

from middagskos.modell import Rett
from middagskos_api import epost, profil, tjenester
from middagskos_api.datalager import LokaltLager, Minnecache, menynavn
from middagskos_api.epostlager import Konflikt, Minnelager, Tabellager
from middagskos_api.epostsending import AzureEpost, Sendefeil


class Sender:
    def __init__(self):
        self.brev = []
        self.feil = None
        self.resultat = "Succeeded"
        self.for_send = None

    def send(self, melding, operasjon):
        if self.for_send:
            self.for_send()
        if self.feil:
            raise self.feil
        self.brev.append((copy.deepcopy(melding), operasjon))
        return {"id": operasjon, "status": self.resultat}

    def status(self, operasjon):
        if self.feil:
            raise self.feil
        return {"id": operasjon, "status": self.resultat}


@pytest.mark.parametrize("verdi, aktiv", [
    ("true", True), ("True", True), ("TRUE", True),
    ("false", False), ("False", False), ("", False), ("1", False),
])
def test_azure_aktiveringsverdi(monkeypatch, verdi, aktiv):
    monkeypatch.setenv("MIDDAGSKOS_EPOST_AKTIV", verdi)
    assert epost.innstillinger()["aktiv"] is aktiv


@pytest.mark.parametrize("endepunkt", [
    "https://sender.communication.azure.com",
    "https://middagskos-prod-kommunikasjon.europe.communication.azure.com",
    "https://sender.europe.communication.azure.com/",
])
def test_azure_regionale_endepunkter(endepunkt):
    sender = AzureEpost(endepunkt, "middager@epost.middagskos.no")
    assert sender.endepunkt == endepunkt.rstrip("/")
    sender.klient.close()


@pytest.mark.parametrize("endepunkt", [
    "http://sender.europe.communication.azure.com",
    "https://sender.europe.communication.azure.com.example.org",
    "https://sender.europe.communication.azure.com/path",
    "https://example.org",
    "https://user@sender.europe.communication.azure.com",
])
def test_azure_endepunkt_avviser_andre_verter(endepunkt):
    with pytest.raises(ValueError, match="ACS-endepunkt"):
        AzureEpost(endepunkt, "middager@epost.middagskos.no")


def test_lenker_peker_paa_standaradressen():
    t = epost.Epost(Minnelager(), Sender(), None)
    _, url = t._lenke({"id": "abon-1", "generasjon": 1}, "endre", 60)
    assert url.startswith("https://www.middagskos.no/#epost=endre.")


def test_lenkebasen_kan_overstyres(monkeypatch):
    monkeypatch.setenv("MIDDAGSKOS_EPOST_AKTIV", "true")
    monkeypatch.setenv("MIDDAGSKOS_EPOST_ENDPOINT", "https://sender.europe.communication.azure.com")
    monkeypatch.setenv("MIDDAGSKOS_EPOST_AVSENDER", "middager@epost.middagskos.no")
    monkeypatch.setenv("MIDDAGSKOS_LAGRING_KONTO", "testkonto")
    monkeypatch.setenv("MIDDAGSKOS_EPOST_NETTSTED", "https://velg.middagskos.no")
    monkeypatch.setattr(epost, "_standard", None)
    try:
        assert epost.standard(None).nettsted == "https://velg.middagskos.no"
    finally:
        epost._standard = None


def lenketoken(brev, formal):
    return re.search(r"#epost=" + formal + r"\.([A-Za-z0-9_-]{43})", brev["content"]["plainText"])[1]


@pytest.fixture
def tjeneste(tmp_path):
    tid = [dt.datetime(2026, 11, 2, 8, 0, tzinfo=epost.OSLO)]
    lager = LokaltLager(tmp_path)
    for lev, uke in (("godtlevert", "2026-W46"), ("hellofresh", "2026-W46"), ("oda", "2026-W45")):
        retter = [Rett(leverandor=lev, uke=uke, id=str(i), navn=navn, hovedprotein=protein,
                       tillegg={4: 0}, porsjoner=[4], lenke=f"https://eksempel.no/rett/{i}")
                  for i, (navn, protein) in enumerate([("Kyllinggryte", "kylling"), ("Laks med ris", "laks"),
                                                       ("Svinekotelett", "svin")])]
        lager.skriv_json(menynavn(lev, uke), {"uke": uke, "publisert": tid[0].isoformat(),
                                            "retter": [r.til_dict() for r in retter]})
    t = epost.Epost(Minnelager(), Sender(), Minnecache(lager), klokke=lambda: tid[0])
    t.tid = tid
    return t


def pameld(t, adresse="test@example.com", **valg):
    return t.be_om_lenke({"epost": adresse, "samtykke": True, "leverandor": "godtlevert",
                         "profil": {"unnga_protein": ["svin"], **valg}}, "192.0.2.1")


def bekreft(t, adresse="test@example.com", **valg):
    pameld(t, adresse, **valg)
    token = lenketoken(t.sender.brev[-1][0], "bekreft")
    return t.administrer({"handling": "bekreft", "token": token})


def handling(t, konto, navn, **ekstra):
    return t.administrer({"token": konto["token"], "revisjon": konto["revisjon"], "handling": navn, **ekstra})


def test_samtykke_bekreftelse_og_mandag(tjeneste):
    t = tjeneste
    pameld(t)
    token = lenketoken(t.sender.brev[0][0], "bekreft")
    assert t.vis(token, "bekreft")["status"] == "venter"
    assert t.kjor()["sendt"] == 0
    konto = t.administrer({"handling": "bekreft", "token": token})
    assert konto["status"] == "aktiv"
    assert konto["profil"]["unnga_protein"] == ["svin"]
    assert t.kjor()["sendt"] == 1
    assert t.kjor()["sendt"] == 0
    brev = t.sender.brev[-1][0]
    assert "uke 46" in brev["content"]["subject"]
    assert "Svinekotelett" not in brev["content"]["plainText"]
    assert "Kyllinggryte" in brev["content"]["plainText"]
    assert "ikke en bestilling" in brev["content"]["plainText"]
    assert len(brev["recipients"]["to"]) == 1
    assert "sporings" not in brev["content"]["html"]
    assert not any("melding" in rad for _, rad, _ in t.lager.alle("utboks"))


def test_testbrev_utenfor_mandag_bevarer_abonnement_og_ukebrev(tjeneste):
    t = tjeneste
    bekreft(t)
    t.tid[0] += dt.timedelta(days=1)
    for_ = list(t.lager.alle("abonnement"))
    testid = "593b284e-1111-4444-8888-0123456789ab"
    svar = t.testbrev("test@example.com", testid)
    assert svar["status"] == "sendt"
    assert len(t.sender.brev) == 2
    brev = t.sender.brev[-1][0]
    assert brev["content"]["subject"] == "Test – Middagskos: dine middager for uke 46"
    assert "Kyllinggryte" in brev["content"]["plainText"]
    assert "Svinekotelett" not in brev["content"]["plainText"]
    assert t.testbrev("test@example.com", testid) == svar
    assert len(t.sender.brev) == 2
    assert list(t.lager.alle("abonnement")) == for_
    assert not any(k.startswith("uke-") for k, _, _ in t.lager.alle("utboks"))
    t.tid[0] -= dt.timedelta(days=1)
    assert t.kjor()["sendt"] == 1


def test_testbrev_krever_bekreftelse_og_testid(tjeneste):
    t = tjeneste
    pameld(t)
    testid = "593b284e-1111-4444-8888-0123456789ab"
    with pytest.raises(tjenester.ApiFeil, match="bekreftet"):
        t.testbrev("test@example.com", testid)
    with pytest.raises(tjenester.ApiFeil, match="test-ID"):
        t.testbrev("test@example.com", None)
    assert len(t.sender.brev) == 1


def test_http_testbrev(tjeneste, monkeypatch):
    from azure.functions import HttpRequest
    import function_app

    bekreft(tjeneste)
    monkeypatch.setattr(function_app, "_cache", tjeneste.cache)
    monkeypatch.setattr(epost, "standard", lambda cache: tjeneste)
    kropp = {"testadresse": "test@example.com", "testid": "593b284e-1111-4444-8888-0123456789ab"}
    req = HttpRequest("POST", "https://eksempel/api/epost-kjor",
                      body=json.dumps(kropp).encode())
    svar = function_app.admin_epost(req)
    assert svar.status_code == 200
    assert json.loads(svar.get_body())["status"] == "sendt"


def test_adminoversikt_viser_matvalg_men_ikke_lenker_eller_innhold(tjeneste):
    t = tjeneste
    konto = bekreft(t)
    t.kjor()
    data = t.oversikt()
    assert data["antall"] == 1
    assert data["telling"] == {"aktiv": 1, "venter": 0, "pause": 0}
    abon = data["abonnementer"][0]
    assert abon["epost"] == "test@example.com"
    assert abon["profil"]["unnga_protein"] == ["svin"]
    assert abon["samtykke"] == epost.SAMTYKKE
    assert abon["bekreftet"] > 0
    assert len(abon["leveranser"]) == 2
    tekst = json.dumps(data)
    for privat in (konto["token"], "generasjon", "revisjon", "melding", "plainText"):
        assert privat not in tekst
    assert t.oversikt(sok="TEST@EXAMPLE")["treff"] == 1
    assert t.oversikt(sok="ukjent")["treff"] == 0
    handling(t, konto, "pause", uker=2)
    assert t.oversikt(status="aktiv")["treff"] == 0
    assert t.oversikt(status="pause")["treff"] == 1
    t.tid[0] += dt.timedelta(days=15)
    assert t.oversikt(status="aktiv")["treff"] == 1


def test_adminoversikt_sideinndeling_og_sletting(tjeneste):
    t = tjeneste
    konto = bekreft(t)
    abon, _ = t.lager.hent("abonnement", epost._hash("test@example.com"))
    for i in range(55):
        ny = {**abon, "id": str(i), "epost": f"{i}@example.com", "generasjon": str(i)}
        t.lager.skriv("abonnement", str(i), ny)
    assert len(t.oversikt()["abonnementer"]) == 50
    assert len(t.oversikt(side=2)["abonnementer"]) == 6
    assert not t.oversikt(side=3)["abonnementer"]
    handling(t, konto, "stopp")
    assert t.oversikt()["antall"] == 55


@pytest.mark.parametrize("valg", [{"status": "slettet"}, {"side": 0}, {"side": True}, {"sok": "x" * 255}])
def test_adminoversikt_validerer_filter(tjeneste, valg):
    with pytest.raises(tjenester.ApiFeil):
        tjeneste.oversikt(**valg)


def test_http_adminoversikt(tjeneste, monkeypatch):
    from azure.functions import HttpRequest
    import function_app

    bekreft(tjeneste)
    monkeypatch.setattr(function_app, "_cache", tjeneste.cache)
    monkeypatch.setattr(epost, "standard", lambda cache: tjeneste)
    req = HttpRequest("GET", "https://eksempel/api/abonnement-admin", body=b"", params={"side": "1"})
    svar = function_app.admin_abonnement(req)
    assert svar.status_code == 200
    assert svar.headers["Cache-Control"] == "no-store"
    assert json.loads(svar.get_body())["antall"] == 1
    req = HttpRequest("GET", "https://eksempel/api/abonnement-admin", body=b"", params={"side": "ugyldig"})
    assert function_app.admin_abonnement(req).status_code == 400


@pytest.mark.parametrize("adresse", ["x", "x\r\nBcc: other@example.com", "x@@example.com", ".x@example.com",
                                   "x..y@example.com", "x@-example.com", "x@ex ample.com", ["x"]])
def test_adresse_valideres(tjeneste, adresse):
    with pytest.raises(tjenester.ApiFeil, match="e-postadresse"):
        pameld(tjeneste, adresse)
    assert not tjeneste.sender.brev


@pytest.mark.parametrize("endring", [{"samtykke": False}, {"samtykke": "true"}, {"profil": {"fisk_min": 99}},
                                    {"leverandor": "ukjent"}, {"profil": None}])
def test_samtykke_og_profil_er_pakrevd(tjeneste, endring):
    with pytest.raises(tjenester.ApiFeil) as feil:
        tjeneste.be_om_lenke({"epost": "a@example.com", "samtykke": True, "leverandor": "godtlevert",
                             "profil": {}, **endring}, "192.0.2.1")
    assert feil.value.status == 400
    assert not tjeneste.sender.brev


def test_fornyet_pamelding_endrer_ikke_bekreftede_valg(tjeneste):
    t = tjeneste
    konto = bekreft(t)
    t.tid[0] += dt.timedelta(hours=1)
    pameld(t, favoritter=["pasta"], unnga_protein=[])
    assert t.vis(konto["token"])["profil"]["unnga_protein"] == ["svin"]
    assert "#epost=endre." in t.sender.brev[-1][0]["content"]["plainText"]
    assert "#epost=bekreft." not in t.sender.brev[-1][0]["content"]["plainText"]


def test_gjenoppretting_lekker_ikke_adresser(tjeneste):
    t = tjeneste
    assert t.be_om_lenke({"epost": "ukjent@example.com"}, "ip", gjenopprett=True) == epost.KVITTERING
    assert not t.sender.brev
    assert pameld(t) == epost.KVITTERING
    with pytest.raises(tjenester.ApiFeil) as feil:
        pameld(t)
    assert feil.value.status == 429


def test_tokenformal_utlop_og_replay(tjeneste):
    t = tjeneste
    konto = bekreft(t)
    bekreft_token = lenketoken(t.sender.brev[0][0], "bekreft")
    for token in ("x", konto["token"][:-1] + "!", 1, None):
        with pytest.raises(tjenester.ApiFeil) as feil:
            t.vis(token)
        assert feil.value.status == 403
    with pytest.raises(tjenester.ApiFeil):
        t.vis(bekreft_token)
    with pytest.raises(tjenester.ApiFeil):
        t.administrer({"token": bekreft_token, "handling": "lagre", "profil": {}})
    t.tid[0] += dt.timedelta(days=3)
    with pytest.raises(tjenester.ApiFeil):
        t.administrer({"token": bekreft_token, "handling": "bekreft"})
    assert t.vis(konto["token"])["status"] == "aktiv"
    t.tid[0] += dt.timedelta(days=90)
    with pytest.raises(tjenester.ApiFeil):
        t.vis(konto["token"])


def test_pause_gjenoppta_endre_og_slette(tjeneste):
    t = tjeneste
    konto = bekreft(t)
    paused = handling(t, konto, "pause", uker=2)
    assert paused["status"] == "pause"
    assert t.kjor()["sendt"] == 0
    with pytest.raises(tjenester.ApiFeil) as feil:
        handling(t, konto, "start")
    assert feil.value.status == 409
    ny = handling(t, {**paused, "token": konto["token"]}, "lagre", profil={"favoritter": ["pasta"]},
                  leverandor="oda")
    assert ny["status"] == "pause"
    assert ny["leverandor"] == "oda"
    ny = handling(t, {**ny, "token": konto["token"]}, "start")
    assert t.kjor()["sendt"] == 1
    assert "uke 45" in t.sender.brev[-1][0]["content"]["subject"]
    stopp = lenketoken(t.sender.brev[-1][0], "stopp")
    assert t.vis(stopp, "stopp") == {"status": "kan_avmeldes"}
    with pytest.raises(tjenester.ApiFeil):
        t.vis(stopp)
    assert t.administrer({"handling": "stopp", "token": stopp})["status"] == "slettet"
    for gruppe in ("abonnement", "lenke", "utboks"):
        assert list(t.lager.alle(gruppe)) == []
    with pytest.raises(tjenester.ApiFeil):
        t.vis(konto["token"])


def test_pause_utloper_automatisk_og_rebekreftelse_gjenopptar_ikke(tjeneste):
    t = tjeneste
    konto = bekreft(t)
    handling(t, konto, "pause", uker=2)
    token = lenketoken(t.sender.brev[0][0], "bekreft")
    assert t.administrer({"handling": "bekreft", "token": token})["status"] == "pause"
    t.tid[0] += dt.timedelta(weeks=2)
    assert t.vis(konto["token"])["status"] == "aktiv"


@pytest.mark.parametrize("utc,mandag", [
    ("2026-03-30T05:59:00+00:00", False), ("2026-03-30T06:00:00+00:00", True),
    ("2026-10-26T06:59:00+00:00", False), ("2026-10-26T07:00:00+00:00", True),
    ("2026-11-02T20:00:00+00:00", False), ("2026-11-03T08:00:00+00:00", False),
    ("2026-12-28T07:00:00+00:00", True), ("2027-01-04T07:00:00+00:00", True),
])
def test_norsk_tid_sommertid_og_arsskifte(tjeneste, utc, mandag):
    tjeneste.tid[0] = dt.datetime.fromisoformat(utc)
    assert tjeneste.kjor()["utenfor_mandag"] is not mandag


def test_tomme_utvalg_og_gamle_eller_manglende_menyer(tjeneste):
    t = tjeneste
    bekreft(t, glutenfri=True)
    assert t.kjor()["sendt"] == 1
    assert "Ingen retter passer" in t.sender.brev[-1][0]["content"]["plainText"]
    t.tid[0] += dt.timedelta(weeks=1)
    assert t.kjor()["sendt"] == 0
    assert t.kjor()["feil"] == 1
    assert len(t.sender.brev) == 2


def test_ukemenyen_ma_vaere_fersk(tjeneste):
    t = tjeneste
    konto = bekreft(t)
    abon = t.lager.hent("abonnement", epost._hash(konto["epost"]))[0]
    with pytest.raises(tjenester.ApiFeil, match="gammel"):
        t._mandagsinnhold(abon, t.tid[0] + dt.timedelta(days=6, hours=1))


def test_rategrenser_er_atomiske(tjeneste):
    t = tjeneste
    def forsok(_):
        try:
            t._grense("test", 4, 60)
            return True
        except tjenester.ApiFeil:
            return False
    with ThreadPoolExecutor(max_workers=8) as pool:
        assert sum(pool.map(forsok, range(20))) == 4
    assert t.lager.hent("grense", "test")[0]["antall"] == 4


def test_samtidig_arbeider_sender_ikke_to_ganger(tjeneste):
    t = tjeneste
    konto = bekreft(t)
    abon = t.lager.hent("abonnement", epost._hash(konto["epost"]))[0]
    nokkel = t._utboks(abon, epost._innhold("Test", ["Test"]))
    laast = threading.Event()
    slipp = threading.Event()
    def for_send():
        laast.set()
        slipp.wait(5)
    t.sender.for_send = for_send
    with ThreadPoolExecutor(max_workers=2) as pool:
        forste = pool.submit(t._send, nokkel)
        assert laast.wait(5)
        assert t._send(nokkel) is False
        slipp.set()
        assert forste.result()
    assert len(t.sender.brev) == 2


@pytest.mark.parametrize("status", [0, 408, 500])
def test_usikre_sendinger_gjentas_aldri_blindt(tjeneste, status):
    t = tjeneste
    bekreft(t)
    t.sender.feil = Sendefeil(status)
    assert t.kjor()["feil"] == 1
    t.sender.feil = None
    t.tid[0] += dt.timedelta(minutes=10)
    assert t.kjor()["sendt"] == 0
    assert len(t.sender.brev) == 1
    assert any(rad["status"] == "sendt" for key, rad, _ in t.lager.alle("utboks") if key.startswith("uke-"))


def test_429_utsetter_og_bruker_oppdaterte_matvalg(tjeneste):
    t = tjeneste
    konto = bekreft(t)
    t.sender.feil = Sendefeil(429, 1200)
    assert t.kjor()["sendt"] == 0
    handling(t, konto, "lagre", leverandor="godtlevert", profil={"kosthold": "vegetar"})
    t.sender.feil = None
    t.tid[0] += dt.timedelta(minutes=10)
    assert t.kjor()["sendt"] == 0
    t.tid[0] += dt.timedelta(minutes=10)
    assert t.kjor()["sendt"] == 1
    assert "Ingen retter passer" in t.sender.brev[-1][0]["content"]["plainText"]
    assert t.kjor()["sendt"] == 0


def test_kostnadstak_og_opprydding(tjeneste):
    t = tjeneste
    t.grenser = (20, 1, 100)
    bekreft(t)
    assert t.kjor()["sendt"] == 0
    t.tid[0] += dt.timedelta(hours=1)
    assert t.kjor()["sendt"] == 1
    t.tid[0] += dt.timedelta(days=100)
    t.rydd()
    assert list(t.lager.alle("lenke"))  # Avmelding gjelder lenger enn administrasjonslenken.
    assert not list(t.lager.alle("utboks"))
    assert not list(t.lager.alle("grense"))
    assert list(t.lager.alle("abonnement"))


def test_uavklarte_operasjoner_blokkerer_ikke_bekreftelser(tjeneste):
    t = tjeneste
    konto = bekreft(t)
    abon = t.lager.hent("abonnement", epost._hash(konto["epost"]))[0]
    for i in range(20):
        nokkel = t._utboks(abon, epost._innhold("Test", ["Test"]), f"uavklart-{i}")
        data, v = t.lager.hent("utboks", nokkel)
        t.lager.skriv("utboks", nokkel, {**data, "status": "ukjent"}, v)
    t.tid[0] += dt.timedelta(minutes=1)
    ny = t._utboks(abon, epost._innhold("Ny lenke", ["Bekreftelse"]), "ny")
    t.tid[0] += dt.timedelta(minutes=10)
    t.sender.resultat = "Running"
    t.kjor()
    assert t.lager.hent("utboks", ny)[0]["status"] == "klar"
    t.tid[0] += dt.timedelta(minutes=10)
    assert t.kjor()["sendt"] == 1
    assert t.lager.hent("utboks", ny)[0]["status"] == "godtatt"
    assert sum(b["content"]["subject"] == "Ny lenke" for b, _ in t.sender.brev) == 1


def test_ubekreftede_adresser_slettes(tjeneste):
    t = tjeneste
    pameld(t)
    t.tid[0] += dt.timedelta(hours=49)
    t.rydd()
    for gruppe in ("abonnement", "lenke", "utboks"):
        assert not list(t.lager.alle(gruppe))


def test_html_escapes_og_https_lenker(tjeneste):
    innhold = epost._innhold("<script>", ['<img src=x onerror="x">'], [('A&B', 'https://a.test/?x="')])
    assert "<script>" not in innhold["html"]
    assert "&lt;img" in innhold["html"]
    assert "&quot;" in innhold["html"]


def test_rest_adapter_sender_id_uten_sporing_eller_automatisk_retry():
    a = AzureEpost("https://eksempel.communication.azure.com", "middager@eksempel.no")
    kall = []
    def send(req):
        kall.append(req)
        return SimpleNamespace(status_code=202, json=lambda: {"status": "Running"})
    a.klient.send_request = send
    op = "8f20a943-9282-4cca-b116-31bac6dfc7ec"
    a.send({"content": {"subject": "Test"}}, op)
    assert kall[0].headers["Operation-Id"] == op
    assert json.loads(kall[0].content)["userEngagementTrackingDisabled"] is True
    a.status(op)
    assert kall[1].method == "GET"
    assert op in kall[1].url
    a.klient.send_request = lambda req: SimpleNamespace(status_code=429, headers={"Retry-After": "1200"})
    with pytest.raises(Sendefeil) as feil:
        a.send({}, op)
    assert feil.value.vent == 1200
    assert feil.value.status == 429


def test_tabell_adapter_beskytter_etag_og_serialiserer():
    from azure.core import MatchConditions
    from azure.core.exceptions import ResourceExistsError, ResourceModifiedError, ResourceNotFoundError
    from azure.data.tables import TableEntity, UpdateMode

    rad = TableEntity({"data": json.dumps({"navn": "Blåskjell"})})
    rad._metadata = {"etag": "versjon-1"}
    kall = []
    t = Tabellager.__new__(Tabellager)
    t.tabell = SimpleNamespace(
        get_entity=lambda *args: rad, create_entity=lambda r: kall.append(r),
        update_entity=lambda *args, **kwargs: kall.append(kwargs),
        delete_entity=lambda *args, **kwargs: kall.append(kwargs),
        query_entities=lambda *args, **kwargs: [TableEntity({"RowKey": "a", **rad})],
    )
    assert t.hent("g", "a") == ({"navn": "Blåskjell"}, "versjon-1")
    t.skriv("g", "a", {"profil": {"glutenfri": True}})
    assert json.loads(kall[-1]["data"])["profil"]["glutenfri"]
    t.skriv("g", "a", {}, "versjon-1")
    assert kall[-1] == {"mode": UpdateMode.REPLACE, "etag": "versjon-1",
                        "match_condition": MatchConditions.IfNotModified}
    t.slett("g", "a", "versjon-1")
    assert kall[-1]["etag"] == "versjon-1"
    for error, metode in ((ResourceExistsError, "create_entity"), (ResourceModifiedError, "update_entity")):
        def avvis(*args, **kwargs):
            raise error("Konflikt")
        setattr(t.tabell, metode, avvis)
        with pytest.raises(Konflikt):
            t.skriv("g", "a", {}, None if metode == "create_entity" else "versjon-1")
    t.tabell.get_entity = lambda *args: (_ for _ in ()).throw(ResourceNotFoundError())
    assert t.hent("g", "a") is None


def test_http_lag_og_sikker_deaktivering(tjeneste, monkeypatch):
    from azure.functions import HttpRequest
    import function_app

    monkeypatch.setattr(function_app, "_cache", tjeneste.cache)
    monkeypatch.setenv("MIDDAGSKOS_EPOST_AKTIV", "false")
    req = HttpRequest("POST", "https://eksempel/api/epost/pameld", body=b"{}",
                      route_params={"handling": "pameld"})
    assert function_app.epost_api(req).status_code == 503
    monkeypatch.setattr(epost, "standard", lambda cache: tjeneste)
    req = HttpRequest("POST", "https://eksempel/api/epost/vis", body=b'{"token":"ugyldig"}',
                      route_params={"handling": "vis"})
    assert function_app.epost_api(req).status_code == 403
    assert function_app.epost_api(req).headers["Cache-Control"] == "no-store"
    req = HttpRequest("POST", "https://eksempel/api/epost/vis", body=b"x" * 12001,
                      route_params={"handling": "vis"})
    assert function_app.epost_api(req).status_code == 413
    req = HttpRequest("GET", "https://eksempel/api/innstillinger", body=b"")
    assert json.loads(function_app.innstillinger(req).get_body())["epost"]["aktiv"] is False
