"""Felles utstyr for nettlesertestene.

Nettsiden (``web/``) serveres lokalt med samme sikkerhetshoder som i produksjon. ``/api/*`` kjører de ekte
funksjonene i ``middagskos_api.tjenester`` mot en lokal meny og en stub-``Modell`` som svarer deterministisk på både
tolkingen av teksten og vurderingen av hver rett. Ingenting går ut på nettet, og ingen nøkler er i bruk.
"""

from __future__ import annotations

import json
import datetime as dt
import re
import sys
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[2]
for _sti in (ROOT, ROOT / "api"):
    if str(_sti) not in sys.path:
        sys.path.insert(0, str(_sti))

from middagskos.ki.klient import Svar  # noqa: E402
from middagskos.modell import Rett  # noqa: E402
from middagskos_api import epost, profil, tjenester  # noqa: E402
from middagskos_api.datalager import INDEKS, LokaltLager, Minnecache, menynavn  # noqa: E402
from middagskos_api.epostlager import Minnelager  # noqa: E402
from middagskos_api.kvote import KvoteVakt, Minnetellere  # noqa: E402
from playwright.sync_api import expect  # noqa: E402

UKE = "2026-W46"
PROFIL_NOKKEL = "middagskos-profil-v1"
GRATIS_PER_UKE = 3
TILLEGG_KR = 69
TILLATT_FRASE = "Lagre som filter jeg kan bruke uten KI"
STANDARD = profil.skjema()["standard"]
HODER = json.loads((ROOT / "web" / "staticwebapp.config.json").read_text("utf-8"))["globalHeaders"]

LEVERANDORER = [("godtlevert", "Godtlevert", [2, 4]), ("hellofresh", "HelloFresh", [2, 4]), ("oda", "Oda", [4])]
# navn, hovedprotein, rettstype, tillegg i kr. Alle har ulik protein og type, så variasjonsregler aldri kutter noe.
RETTER = [
    ("Pasta med biff", "storfe", "pasta", 0),
    ("Kyllinggryte", "kylling", "gryte", 0),
    ("Laks med ris", "laks", "wok", 0),
    ("Vegetartaco", "vegetar", "taco", 0),
    ("Svinekotelett", "svin", "kotelett", 0),
    ("Lammefilet med tillegg", "lam", "biff", TILLEGG_KR),
]
POENG = {"Pasta med biff": 0.95, "Kyllinggryte": 0.8, "Laks med ris": 0.7, "Vegetartaco": 0.6,
         "Svinekotelett": 0.4, "Lammefilet med tillegg": 0.5}
TOLK_JA = ("based on: Svin", "maximum): Pasta", "dinners: 3")
# Teksten som får stub-modellen til å tolke «ingen svin, gjerne pasta, tre middager».
TEKST = "Tre middager. Ingen svin, gjerne pasta."
# Tilsvarende forbruk per vellykket KI-valg: tolkingen og vurderingen av rettene.
TOLK_INN, TOLK_UT, VELG_INN, VELG_UT = 1830, 213, 2400, 60
SUM_INN, SUM_UT = TOLK_INN + VELG_INN, TOLK_UT + VELG_UT


class Modell:
    """Stub for beslutningsmodellen. Svarer på både tolkingen (``p0, p1 …``) og vurderingen av rettene (``r1 …``)."""

    navn = "nettlesertest"
    modell = "nettlesertest-1"

    def __init__(self, innstillinger):
        self.innstillinger = innstillinger

    def vurder(self, tilstand, sporsmal):
        if self.innstillinger.forsinkelse:
            time.sleep(self.innstillinger.forsinkelse)
        self.innstillinger.kall += 1
        if "household_text" in tilstand:
            svar = {navn: 0.99 if data["instructions"].endswith(TOLK_JA) else 0.01 for navn, data in sporsmal.items()}
            return Svar(svar, self.modell, input_tokens=TOLK_INN, output_tokens=TOLK_UT, varighet_s=0.25)
        svar = {navn: next((p for rett, p in POENG.items() if rett in data["instructions"]), 0.3)
                for navn, data in sporsmal.items()}
        return Svar(svar, self.modell, input_tokens=VELG_INN, output_tokens=VELG_UT, varighet_s=0.41)


def _lag_handler(nettsted: "Nettsted"):
    class Handler(SimpleHTTPRequestHandler):
        extensions_map = {**SimpleHTTPRequestHandler.extensions_map, ".js": "text/javascript; charset=utf-8",
                          ".css": "text/css; charset=utf-8", ".html": "text/html; charset=utf-8"}

        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(ROOT / "web"), **kwargs)

        def log_message(self, *_):
            pass

        def end_headers(self):
            for navn, verdi in HODER.items():
                self.send_header(navn, verdi)
            self.send_header("Cache-Control", "no-store")
            super().end_headers()

        def _send(self, status, kropp: bytes, type_):
            self.send_response(status)
            self.send_header("Content-Type", type_)
            self.send_header("Content-Length", str(len(kropp)))
            self.end_headers()
            self.wfile.write(kropp)

        def do_GET(self):
            sti = urlsplit(self.path)
            if sti.path == "/config.js":
                return self._send(200, b'window.MIDDAGSKOS_API = "/api";', "text/javascript; charset=utf-8")
            if sti.path == "/favicon.ico":
                return self._send(204, b"", "image/x-icon")
            if sti.path.startswith("/api/"):
                return self._api("GET", sti)
            return super().do_GET()

        def do_POST(self):
            self._api("POST", urlsplit(self.path))

        def _api(self, metode, sti):
            n = nettsted
            kropp = None
            if metode == "POST":
                kropp = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
            kall = SimpleNamespace(metode=metode, sti=sti.path, sporring=sti.query, kropp=kropp, status=None, svar=None)
            n.kall.append(kall)
            sporring = {k: v[0] for k, v in parse_qs(sti.query).items()}
            sti_ = sti.path.removeprefix("/api/")
            status = 200
            try:
                if metode == "GET" and sti_ == "innstillinger":
                    svar = {**profil.skjema(), "epost": {"aktiv": n.epost_aktiv}}
                elif metode == "GET" and sti_ == "uker":
                    svar = tjenester.uker(n.cache)
                elif metode == "GET" and sti_.startswith("meny/"):
                    _, lev, uke = sti_.split("/")
                    svar = tjenester.meny(n.cache, lev, uke)
                elif metode == "GET" and sti_ == "kvote":
                    svar = tjenester.kvote_status(n.cache, n.vakt, sporring.get("bruker", ""),
                                                  sporring.get("leverandor"), sporring.get("uke"))
                elif metode == "POST" and sti_ == "velg":
                    svar = tjenester.velg_regler(n.cache, kropp)
                elif metode == "POST" and sti_ == "velg-ki":
                    svar = tjenester.velg_ki(n.cache, kropp, n.vakt, lambda: Modell(n.modell))
                elif metode == "POST" and sti_ in ("epost/pameld", "epost/lenke"):
                    svar = n.epost.be_om_lenke(kropp, "192.0.2.1", gjenopprett=sti_.endswith("/lenke"))
                elif metode == "POST" and sti_ == "epost/vis":
                    svar = n.epost.vis(kropp.get("token"), kropp.get("formal", "endre"))
                elif metode == "POST" and sti_ == "epost/administrer":
                    svar = n.epost.administrer(kropp)
                else:
                    status, svar = 404, {"feil": f"Ukjent endepunkt {sti.path}"}
            except tjenester.ApiFeil as feil:
                status, svar = feil.status, {"feil": feil.melding}
            except Exception as feil:  # noqa: BLE001 - uventede serverfeil skal få testen til å feile
                n.serverfeil.append(f"{type(feil).__name__}: {feil}")
                status, svar = 500, {"feil": f"Intern feil: {feil}"}
            kall.status, kall.svar = status, svar
            self._send(status, json.dumps(svar, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    return Handler


class Nettsted:
    """Nettsiden og API-et på en lokal port, med oversikt over hva nettleseren spurte om."""

    def __init__(self, katalog: Path):
        menyer = katalog / "menyer"
        menyer.mkdir()
        lager = LokaltLager(menyer)
        oppforinger = {}
        for lev, navn, porsjoner in LEVERANDORER:
            retter = [Rett(leverandor=lev, id=f"{lev}-{i}", navn=rett, uke=UKE, hovedprotein=protein,
                           rettstyper=[type_], porsjoner=porsjoner, tillegg={p: kr for p in porsjoner},
                           lenke=f"https://eksempel.no/{lev}/oppskrifter/{i}")
                      for i, (rett, protein, type_, kr) in enumerate(RETTER)]
            lager.skriv_json(menynavn(lev, UKE), {"retter": [r.til_dict() for r in retter], "uke": UKE,
                                                "publisert": "2026-11-02T07:00:00+00:00"})
            oppforinger[lev] = {"navn": navn, "standard": UKE, "uker": {UKE: {}}}
        lager.skriv_json(INDEKS, {"leverandorer": oppforinger, "oppdatert": "2026-11-01T00:00:00Z"})
        self.cache = Minnecache(lager)
        self.vakt = KvoteVakt(Minnetellere(), gratis_per_uke=GRATIS_PER_UKE, maks_per_ip=0, maks_per_dogn=0)
        self.modell = SimpleNamespace(forsinkelse=0.0, kall=0)
        self.kall: list[SimpleNamespace] = []
        self.serverfeil: list[str] = []
        self._server = ThreadingHTTPServer(("127.0.0.1", 0), _lag_handler(self))
        self.url = f"http://127.0.0.1:{self._server.server_port}"
        self.brev = []
        self.epost_aktiv = True
        self.epost = epost.Epost(Minnelager(), SimpleNamespace(send=self._send_brev), self.cache,
                                nettsted=self.url,
                                klokke=lambda: dt.datetime(2026, 11, 2, 8, tzinfo=epost.OSLO))
        self._traad = threading.Thread(target=self._server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)

    def _send_brev(self, melding, operasjon):
        self.brev.append(melding)
        return {"id": operasjon, "status": "Succeeded"}

    def __enter__(self):
        self._traad.start()
        return self

    def __exit__(self, *_):
        self._server.shutdown()
        self._server.server_close()
        self._traad.join()

    def poster(self, slutt: str = "") -> list[SimpleNamespace]:
        return [k for k in self.kall if k.metode == "POST" and k.sti.endswith(slutt)]

    def bruker(self) -> str:
        return self.poster("/velg-ki")[0].kropp["bruker"]


def lagret_filter(leverandor: str = "godtlevert", **endringer) -> dict:
    """Innholdet i localStorage etter en vellykket lagring: ``{profil, leverandor}``."""
    return {"profil": {**STANDARD, **endringer}, "leverandor": leverandor}


def gammel_profil(grense_kr, **endringer) -> dict:
    """En profil lagret før «unnga_tillegg» fantes: kronegrensen ``maks_tillegg_kr`` i stedet for avkrysningen."""
    profil_ = {k: v for k, v in STANDARD.items() if k != "unnga_tillegg"}
    return {"profil": {**profil_, **endringer, "maks_tillegg_kr": grense_kr}, "leverandor": "godtlevert"}


def modellkall(trinn, tittel, inn, ut, varighet=0.25, fra_buffer=False, modell="nettlesertest-1") -> dict:
    """Et innslag i ``info.ki.logg``, i samme form som serveren lager det."""
    sporsmal = {"p0": {"type": "noul", "instructions": "Is the following preference explicitly requested? Test"}}
    tilstand = {"task": "Tolk teksten", "household_text": TEKST} if trinn == "tolk" else {"husholdningens_onsker": TEKST}
    return {"trinn": trinn, "tittel": tittel, "modell": modell, "fra_buffer": fra_buffer, "varighet_s": varighet,
            "input_tokens": inn, "output_tokens": ut,
            "foresporsel": {"model": modell, "state": tilstand, "questions": sporsmal},
            "svar": {"model": modell, "answers": {"p0": {"type": "noul", "noul": 0.99}},
                     "usage": {"input_tokens": inn, "output_tokens": ut}}}


def ki_svar(nettsted: Nettsted, kropp: dict, *, filter_=None, logg=None, inn=SUM_INN, ut=SUM_UT, gjenstaar=2,
            fra_buffer=False) -> dict:
    """Et ferdig svar fra ``POST /velg-ki`` bygget på ekte regelvalg. ``logg=None`` gir et svar uten modelllogg."""
    grunn = {"porsjoner": kropp["porsjoner"], "antall_retter": kropp["antall_retter"],
             "unnga_tillegg": kropp["unnga_tillegg"]}
    svar = tjenester.velg_regler(nettsted.cache, {"leverandor": kropp["leverandor"], "uke": kropp["uke"],
                                                  "profil": {**STANDARD, **grunn}})
    svar["modus"] = "ki"
    ki = {"modell": "nettlesertest-1", "input_tokens": inn, "output_tokens": ut, "kostnad_usd": 0.0,
          "fra_buffer": fra_buffer, "antall_sporsmal": 6, "varighet_s": 0.66, "gjenstaende_gratis": gjenstaar}
    if logg is not None:
        ki["logg"] = logg
    svar["info"] = {**svar.get("info", {}), "ki": ki}
    if filter_ is not None:
        svar["filter"] = filter_
    return svar


def tomt_filter(*advarsler) -> dict:
    return {"profil": dict(STANDARD), "oppsummering": [], "advarsler": list(advarsler), "tomt": True}


def mock_velg_ki(side, svar=None, *, status=200, avbryt=False) -> list:
    """Svarer ``POST /api/velg-ki`` med ferdig JSON (eller en funksjon av kroppen). Returnerer kroppene som kom."""
    kropper = []

    def behandle(rute):
        kropp = rute.request.post_data_json
        kropper.append(kropp)
        if avbryt:
            return rute.abort("failed")
        rute.fulfill(status=status, json=svar(kropp) if callable(svar) else svar)

    side.route("**/api/velg-ki", behandle)
    return kropper


def norm(tekst: str) -> str:
    """Én mellomrom mellom ordene, og vanlige mellomrom i stedet for hardt mellomrom i tall («4 230»)."""
    return " ".join(str(tekst).replace("\u00a0", " ").replace("\u202f", " ").split())


def tall(tekst: str) -> int:
    return int(re.sub(r"\D", "", tekst))


def lagret(side):
    """Det som ligger i localStorage under profilnøkkelen, som Python-objekt (eller ``None``)."""
    rå = side.evaluate("(k) => localStorage.getItem(k)", PROFIL_NOKKEL)
    return None if rå is None else json.loads(rå)


def navn_pa_kort(side, rot="#resultat") -> list[str]:
    return [norm(t) for t in side.locator(f"{rot} .rettkort h3").all_inner_texts()]


def chips(side, rot: str) -> list[str]:
    """Teksten i chipsene under ``rot``, uten det dekorative emoji-ikonet."""
    return side.eval_on_selector_all(
        f"{rot} .chip",
        "(liste) => liste.map((li) => [...li.childNodes]"
        ".filter((n) => !(n.nodeType === 1 && n.classList.contains('chip-ikon')))"
        ".map((n) => n.textContent).join('').trim())",
    )


def til_regler(side):
    side.locator("#fane-regler").click()
    expect(side.locator("#panel-regler")).to_be_visible()
    for id_ in ("favoritt-valg", "tilbehor-valg"):
        if not side.locator(f"#{id_}").get_attribute("open") == "":
            side.locator(f"#{id_} > summary").click()


def finn_middager(side):
    side.locator("#knapp-regler").click()
    expect(side.locator("#resultat")).to_be_visible()


def ki_klikk(side, tekst: str = TEKST):
    """Skriver teksten, trykker «Velg middager med KI» og venter på forslagene."""
    side.locator("#fane-ki").click()
    side.locator("#onsker").fill(tekst)
    side.locator("#knapp-ki").click()
    expect(side.locator("#resultat")).to_be_visible()


def apne_utvikler(side):
    side.locator("#fane-ki").click()
    side.locator("#utvikler-lenke").click()
    expect(side.locator("#utvikler")).to_be_visible()
