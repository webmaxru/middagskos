"""Nettlesertester mot ekte profillogikk og lokale meny-/KI-erstatninger."""

import functools
import json
import os
import sys
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "api"))

from middagskos.ki.klient import Svar
from middagskos.modell import Rett
from middagskos_api import profil, tjenester
from middagskos_api.datalager import INDEKS, LokaltLager, Minnecache, menynavn
from middagskos_api.kvote import KvoteVakt, Minnetellere

UKE = "2026-W46"


class Modell:
    def vurder(self, tilstand, sporsmal):
        svar = {}
        for navn, data in sporsmal.items():
            instruks = data["instructions"]
            svar[navn] = 0.99 if instruks.endswith(("based on: Svin", "maximum): Pasta", "dinners: 3")) else 0.01
        return Svar(svar, "nettlesertest", input_tokens=100)


@pytest.fixture(scope="module")
def nettsted(tmp_path_factory):
    lager = LokaltLager(tmp_path_factory.mktemp("menyer"))
    leverandorer = {}
    for lev, navn in [("godtlevert", "Godtlevert"), ("hellofresh", "HelloFresh"),
                      ("kokkeloren", "Kokkeløren"), ("oda", "Oda")]:
        porsjoner = [4] if lev == "oda" else [2, 4]
        retter = [
            Rett(leverandor=lev, id=f"{lev}-{i}", navn=navn_rett, uke=UKE, hovedprotein=protein,
                 rettstyper=[type_], porsjoner=porsjoner, tillegg={4: 0, 2: 0})
            for i, (navn_rett, protein, type_) in enumerate([
                ("Pasta med biff", "storfe", "pasta"), ("Kyllinggryte", "kylling", "gryte"),
                ("Laks med ris", "laks", "wok"), ("Vegetartaco", "vegetar", "taco"),
                ("Svinekotelett", "svin", "gryte"),
            ])
        ]
        lager.skriv_json(menynavn(lev, UKE), {"retter": [r.til_dict() for r in retter], "uke": UKE})
        leverandorer[lev] = {"navn": navn, "standard": UKE, "uker": {UKE: {}}}
    lager.skriv_json(INDEKS, {"leverandorer": leverandorer, "oppdatert": "2026-11-01T00:00:00Z"})
    cache = Minnecache(lager)
    tellere = Minnetellere()
    poster = []

    class Handler(SimpleHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def json(self, data, status=200):
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            self.wfile.write(json.dumps(data).encode())

        def do_GET(self):
            if self.path.startswith("/config.js"):
                self.send_response(200)
                self.send_header("Content-Type", "application/javascript")
                self.end_headers()
                self.wfile.write(b'window.MIDDAGSKOS_API = "/api";')
                return
            if self.path == "/api/innstillinger":
                return self.json(profil.skjema())
            if self.path == "/api/uker":
                return self.json(tjenester.uker(cache))
            if self.path.startswith("/api/meny/"):
                _, _, _, lev, uke = self.path.split("/")
                return self.json(tjenester.meny(cache, lev, uke))
            if self.path.startswith("/api/kvote?"):
                return self.json({"uke": UKE, "gjenstaar": 3, "gratis_per_uke": 3})
            return super().do_GET()

        def do_POST(self):
            data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            poster.append((self.path, data))
            try:
                if self.path == "/api/tolk-onsker":
                    resultat = tjenester.tolk_onsker(cache, data, KvoteVakt(tellere), Modell)
                else:
                    resultat = tjenester.velg_regler(cache, data)
                return self.json(resultat)
            except tjenester.ApiFeil as feil:
                return self.json({"feil": feil.melding}, feil.status)

    server = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Handler, directory=str(ROOT / "web")))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}", poster
    server.shutdown()
    server.server_close()
    thread.join()


@pytest.fixture(scope="module")
def nettleser():
    with sync_playwright() as p:
        kwargs = {"channel": "msedge"} if sys.platform == "win32" else {}
        browser = p.chromium.launch(headless=True, **kwargs)
        yield browser
        browser.close()


@pytest.fixture
def side(nettsted, nettleser):
    context = nettleser.new_context(viewport={"width": 1280, "height": 960})
    page = context.new_page()
    feil = []
    page.on("pageerror", lambda e: feil.append(str(e)))
    page.goto(nettsted[0])
    expect(page.locator("#knapp-regler"), page.locator("#melding").inner_text()).to_be_enabled()
    yield page
    assert not feil, feil
    context.close()


def test_tolk_kontroller_lagre_last_og_velg_uten_ki(side, nettsted):
    poster = nettsted[1]
    start = len(poster)
    side.locator("#fane-ki").click()
    side.locator("#onsker").fill("Tre middager. Ingen svin, gjerne pasta.")
    side.locator("#knapp-tolk").click()
    expect(side.locator("#tolking")).to_be_visible()
    expect(side.locator("#bruk-tolking")).to_be_disabled()
    assert side.evaluate("localStorage.getItem('middagskos-profil-v1')") is None
    side.locator("#tolk-bekreft").check()
    side.locator("#bruk-tolking").click()
    expect(side.locator("#panel-regler")).to_be_visible()
    expect(side.locator("#unnga_protein-svin")).to_be_checked()
    expect(side.locator("#favoritter-pasta")).to_be_checked()
    expect(side.locator("#antall_retter")).to_have_value("3")
    side.locator("#lagre").click()
    lagret = side.evaluate("JSON.parse(localStorage.getItem('middagskos-profil-v1'))")
    assert "onsker" not in lagret and "regler" not in lagret
    side.reload()
    expect(side.locator("#knapp-regler")).to_be_enabled()
    expect(side.locator("#unnga_protein-svin")).to_be_checked()
    expect(side.locator("#antall_retter")).to_have_value("3")
    with side.expect_response(lambda r: r.url.endswith("/api/velg")) as svar:
        side.locator("#knapp-regler").click()
    assert svar.value.json()["leverandor"] == "godtlevert"
    expect(side.locator(".rettkort")).to_have_count(3)
    assert [p[0] for p in poster[start:]] == ["/api/tolk-onsker", "/api/velg"]
    assert "Svinekotelett" not in side.locator(".retter").inner_text()
    side.on("dialog", lambda d: d.accept())
    side.locator("#slett").click()
    assert side.evaluate("localStorage.getItem('middagskos-profil-v1')") is None
    expect(side.locator("#unnga_protein-svin")).not_to_be_checked()


def test_eksempler_mobil_tastatur_og_fire_leverandorer(side, nettsted):
    start = len(nettsted[1])
    expect(side.locator(".eksempelkort")).to_have_count(24)
    side.locator("#eksempel-filter").select_option("Fisk og grønt")
    expect(side.locator(".eksempelkort:visible")).to_have_count(4)
    side.get_by_role("button", name="Bruk eksempel: Grønn middagsuke").click()
    expect(side.locator("#onsker")).to_have_value("Bare vegetarretter, takk. Fem middager for to personer, gjerne supper, gryter og taco. Ingen pristillegg.")
    assert len(nettsted[1]) == start  # inspirasjon sender ingen forespørsel til KI
    side.locator("#fane-ki").focus()
    side.keyboard.press("ArrowLeft")
    expect(side.locator("#fane-regler")).to_be_focused()
    for lev in ("godtlevert", "hellofresh", "kokkeloren", "oda"):
        side.locator("#leverandor").select_option(lev)
        expect(side.locator("#knapp-regler")).to_be_enabled()
        with side.expect_response(lambda r: r.url.endswith("/api/velg")) as svar:
            side.locator("#knapp-regler").click()
        assert svar.value.json()["leverandor"] == lev
        expect(side.locator(".rettkort")).to_have_count(5)
    expect(side.locator("#leverandorinfo")).to_contain_text("ikke en matkasse")
    side.set_viewport_size({"width": 390, "height": 844})
    assert side.evaluate("document.documentElement.scrollWidth <= innerWidth")
    for d in side.locator(".hjelpegrid details").all():
        d.locator("summary").click()
    assert side.evaluate("document.documentElement.scrollWidth <= innerWidth")
    if os.environ.get("MIDDAGSKOS_TEST_BILDE"):
        side.evaluate("window.scrollTo({top:0,behavior:'instant'})")
        side.screenshot(path=os.environ["MIDDAGSKOS_TEST_BILDE"])


@pytest.mark.parametrize("tema", ["light", "dark"])
def test_hjelpetekst_har_lesbar_kontrast(side, nettsted, tema):
    side.goto(nettsted[0] + "/?scoutTheme=" + tema)
    expect(side.locator("html")).to_have_attribute("data-theme", tema)
    kontrast = side.evaluate(r"""() => {
      const rgb = color => color.match(/[\d.]+/g).map(Number);
      const luminance = color => color.map(v => {
        const s = v / 255;
        return s <= .04045 ? s / 12.92 : ((s + .055) / 1.055) ** 2.4;
      }).reduce((sum, v, i) => sum + v * [.2126, .7152, .0722][i], 0);
      return ["nav a", ".ingress", ".trygghet", ".profilbar p"].map(selector => {
        const el = document.querySelector(selector);
        const layers = [];
        for (let node = el; node; node = node.parentElement) {
          layers.unshift(rgb(getComputedStyle(node).backgroundColor));
        }
        let bg = [255, 255, 255];
        for (const layer of layers) {
          const alpha = layer[3] ?? 1;
          bg = bg.map((v, i) => layer[i] * alpha + v * (1 - alpha));
        }
        const a = luminance(rgb(getComputedStyle(el).color));
        const b = luminance(bg);
        return {selector, ratio: (Math.max(a, b) + .05) / (Math.min(a, b) + .05)};
      });
    }""")
    assert all(k["ratio"] >= 4.5 for k in kontrast), kontrast


def test_ingen_treff_feil_og_blokkert_lagring(side):
    side.locator(".utvidet summary").click()
    side.locator("#glutenfri").check()
    side.locator("#knapp-regler").click()
    expect(side.locator("#resultat")).to_contain_text("Ingen retter passer")
    side.locator("#fisk_min").fill("7")
    side.locator("#knapp-regler").click()
    expect(side.locator("#melding")).to_contain_text("flere fiskemiddager")
    side.locator("#fisk_min").fill("0")
    side.evaluate("() => { Storage.prototype.setItem = () => { throw new Error('blocked'); }; }")
    side.locator("#lagre").click()
    expect(side.locator("#melding")).to_contain_text("tillater ikke lagring")
    side.locator("#fane-ki").click()
    side.locator("#onsker").fill("Liker pasta.")
    side.route("**/api/tolk-onsker", lambda r: r.fulfill(status=429, content_type="application/json",
                                                       body='{"feil":"Gratiskvoten er brukt opp."}'))
    side.locator("#knapp-tolk").click()
    expect(side.locator("#melding")).to_contain_text("Gratiskvoten er brukt opp")
    expect(side.locator("#tolking")).not_to_be_visible()
    side.locator("#fane-regler").click()
    expect(side.locator("#knapp-regler")).to_be_enabled()


def test_skadet_lagret_profil_kan_slettes(side):
    side.evaluate("localStorage.setItem('middagskos-profil-v1', 'ikke json')")
    side.reload()
    expect(side.locator("#knapp-regler")).to_be_enabled()
    expect(side.locator("#lagringsstatus")).to_contain_text("kunne ikke leses")
    expect(side.locator("#slett")).to_be_enabled()
    side.on("dialog", lambda d: d.accept())
    side.locator("#slett").click()
    assert side.evaluate("localStorage.getItem('middagskos-profil-v1')") is None
