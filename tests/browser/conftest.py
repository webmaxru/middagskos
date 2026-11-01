"""Felles fikstur for nettlesertestene: nettleser, lokalt nettsted og en side per test."""

import json
import sys

import pytest
from playwright.sync_api import expect, sync_playwright

from harness import PROFIL_NOKKEL, Nettsted


@pytest.fixture(scope="session")
def nettleser():
    with sync_playwright() as p:
        kwargs = {"channel": "msedge"} if sys.platform == "win32" else {}
        browser = p.chromium.launch(headless=True, **kwargs)
        yield browser
        browser.close()


@pytest.fixture
def nettsted(tmp_path, monkeypatch):
    """Ferskt nettsted per test: egen buffer, egne kvotetellere og eget forbruk."""
    monkeypatch.setenv("MIDDAGSKOS_BUFFER", str(tmp_path / "buffer"))
    with Nettsted(tmp_path) as n:
        yield n
        assert not n.serverfeil, n.serverfeil


def _fro(lagret) -> str:
    """Skript som legger et lagret filter i localStorage før sidens egne skript kjører – én gang per fane."""
    verdi = lagret if isinstance(lagret, str) else json.dumps(lagret)
    return ("(() => { try { if (sessionStorage.getItem('test-frodd')) return; sessionStorage.setItem('test-frodd', '1'); "
            f"localStorage.setItem({json.dumps(PROFIL_NOKKEL)}, {json.dumps(verdi)}); }} catch (_) {{}} }})();")


@pytest.fixture
def lag_side(nettsted, nettleser):
    """Fabrikk for sider. Etter testen må siden ikke ha gitt konsollfeil, CSP-brudd eller uventede HTTP-feil."""
    apnet = []

    def lag(*, bredde=1280, hoyde=800, farge="light", redusert="reduce", lagret=None, hash="", sok="", vent=True,
            tillat_status=(), skript=None):
        kontekst = nettleser.new_context(viewport={"width": bredde, "height": hoyde}, color_scheme=farge,
                                         reduced_motion=redusert, locale="nb-NO")
        kontekst.grant_permissions(["clipboard-read", "clipboard-write"], origin=nettsted.url)
        if skript:
            kontekst.add_init_script(skript)
        if lagret is not None:
            kontekst.add_init_script(_fro(lagret))
        side = kontekst.new_page()
        side.konsollfeil, side.httpfeil, side.tillat_status = [], [], set(tillat_status)

        def konsoll(melding):
            # Nettleseren melder selve HTTP-feilen som «Failed to load resource»; den fanges opp via response-hendelsen.
            if melding.type in ("error", "warning") and not melding.text.startswith("Failed to load resource"):
                side.konsollfeil.append(f"{melding.type}: {melding.text}")

        side.on("console", konsoll)
        side.on("pageerror", lambda feil: side.konsollfeil.append(f"pageerror: {feil}"))
        side.on("response", lambda svar: svar.status >= 400 and side.httpfeil.append((svar.status, svar.url)))
        apnet.append((kontekst, side))
        side.goto(f"{nettsted.url}/{sok}" + (f"#{hash}" if hash else ""))
        if vent:
            expect(side.locator("#knapp-ki")).to_be_enabled()
            expect(side.locator("#knapp-regler")).to_be_enabled()
        return side

    yield lag
    feil = []
    for kontekst, side in apnet:
        feil += side.konsollfeil
        feil += [f"HTTP {status} {url}" for status, url in side.httpfeil if status not in side.tillat_status]
        kontekst.close()
    assert not feil, feil


@pytest.fixture
def side(lag_side):
    return lag_side()
