"""Oversikten bruker SWA-identitet og viser bare serverautoriserte data."""

import pytest
from playwright.sync_api import expect


def apne(nettleser, nettsted, *, bruker=None, bredde=1280, status=200, data=None):
    kontekst = nettleser.new_context(viewport={"width": bredde, "height": 900}, locale="nb-NO")
    side = kontekst.new_page()
    side.route("**/.auth/me", lambda r: r.fulfill(json={"clientPrincipal": bruker}))
    side.route("**/api/admin/abonnement?*", lambda r: r.fulfill(status=status, json=data or {
        "antall": 1, "telling": {"aktiv": 1, "venter": 0, "pause": 0}, "treff": 1,
        "side": 1, "sidestorrelse": 50, "hentet": 1793696400,
        "abonnementer": [{
            "epost": "test@example.com", "status": "aktiv", "leverandor": "godtlevert",
            "oppsummering": ["Ingen svin"], "profil": {"unnga_protein": ["svin"]},
            "samtykke": "mandagsbrev-v1", "opprettet": 1793696400, "bekreftet": 1793696400,
            "utloper": 0, "pause_til": 0,
            "leveranser": [{"opprettet": 1793696400, "status": "sendt", "operasjon": "test-operasjon"}]
        }]
    }))
    side.goto(nettsted.url + "/admin.html")
    return kontekst, side


def test_admin_innlogging(nettleser, nettsted):
    kontekst, side = apne(nettleser, nettsted)
    try:
        expect(side.get_by_role("link", name="Logg inn med GitHub")).to_be_visible()
        expect(side.locator("#oversikt")).to_be_hidden()
        assert side.get_by_role("link", name="Logg inn med GitHub").get_attribute("href").startswith("/.auth/login/github")
    finally:
        kontekst.close()


@pytest.mark.parametrize("bredde", [390, 1280])
def test_admin_detaljer_og_sok(nettleser, nettsted, bredde):
    kontekst, side = apne(nettleser, nettsted, bruker={"identityProvider": "github", "userDetails": "webmaxru"},
                         bredde=bredde)
    try:
        expect(side.locator("#melding")).to_have_text("Oversikten er oppdatert.")
        expect(side.locator("#identitet")).to_contain_text("webmaxru")
        side.locator("#abonnementer > details > summary").click()
        expect(side.get_by_text("mandagsbrev-v1", exact=True)).to_be_visible()
        expect(side.get_by_text("test-operasjon", exact=True)).to_be_visible()
        side.get_by_text("Alle lagrede matvalg", exact=True).click()
        expect(side.locator("pre")).to_contain_text("unnga_protein")
        side.locator("#sok").fill("test@example.com")
        with side.expect_request(lambda r: "/api/admin/abonnement?" in r.url and "sok=test" in r.url):
            side.get_by_role("button", name="Søk", exact=True).click()
        expect(side.locator("#melding")).to_have_text("Oversikten er oppdatert.")
        assert side.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    finally:
        kontekst.close()


def test_admin_avviser_annen_bruker(nettleser, nettsted):
    kontekst, side = apne(nettleser, nettsted, bruker={"identityProvider": "github", "userDetails": "annen"}, status=403)
    try:
        expect(side.get_by_role("alert")).to_contain_text("ikke administratortilgang")
        expect(side.locator("#oversikt")).to_be_hidden()
        expect(side.get_by_role("link", name="Logg ut", exact=True)).to_be_visible()
        expect(side.get_by_text("test@example.com", exact=True)).to_have_count(0)
    finally:
        kontekst.close()


def test_admin_tom_liste_og_feil(nettleser, nettsted):
    kontekst, side = apne(nettleser, nettsted, bruker={"identityProvider": "github", "userDetails": "webmaxru"},
        data={"antall": 0, "telling": {"aktiv": 0, "venter": 0, "pause": 0}, "treff": 0,
              "side": 1, "sidestorrelse": 50, "hentet": 1793696400, "abonnementer": []})
    try:
        expect(side.get_by_text("Ingen abonnementer passer søket.")).to_be_visible()
        expect(side.locator("#neste")).to_be_disabled()
        side.route("**/api/admin/abonnement?*", lambda r: r.fulfill(status=503, json={"feil": "Forsinket"}))
        side.get_by_role("button", name="Oppdater", exact=True).click()
        expect(side.get_by_role("alert")).to_contain_text("Kunne ikke hente abonnementer")
        expect(side.get_by_role("button", name="Oppdater", exact=True)).to_be_enabled()
        expect(side.locator("#telling")).to_be_empty()
    finally:
        kontekst.close()
