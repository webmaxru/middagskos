"""Påmelding og administrasjon med den ekte e-postlogikken og lokal brevkasse."""

import re

from playwright.sync_api import expect


def apne_pamelding(side):
    side.locator("#epost > summary").click()
    side.locator("#epost-adresse").fill("test@example.com")
    side.locator("#epost-samtykke").check()
    side.locator("#epost-send").click()
    expect(side.locator("#epost-status")).to_contain_text("Sjekk innboksen")


def apne_brev(side, nettsted, formal):
    url = re.search(r"https?://\S+/#epost=" + formal + r"\.[A-Za-z0-9_-]+",
                    nettsted.brev[-1]["content"]["plainText"])[0]
    side.goto(url)
    expect(side.locator("#epost-konto-handlinger")).to_be_visible()
    assert "#epost=" not in side.url
    return url


def test_pamelding_krever_samtykke_og_bekreftelse(side, nettsted):
    side.locator("#unnga_protein-svin").check()
    side.locator("#epost > summary").click()
    expect(side.locator("#epost-valg")).to_contain_text("Ingen svin")
    side.locator("#epost-adresse").fill("test@example.com")
    side.locator("#epost-send").click()
    assert not nettsted.brev
    side.locator("#epost-samtykke").check()
    side.locator("#epost-send").click()
    expect(side.locator("#epost-status")).to_contain_text("Sjekk innboksen")
    assert nettsted.epost.kjor()["sendt"] == 0
    apne_brev(side, nettsted, "bekreft")
    expect(side.locator("#epost-konto-valg")).to_contain_text("Svin")
    assert nettsted.epost.kjor()["sendt"] == 0
    side.locator("#epost-bekreft").click()
    expect(side.locator("#epost-konto-status")).to_contain_text("Påmeldt")
    assert nettsted.epost.kjor()["sendt"] == 1
    assert all("token" not in k.sporring for k in nettsted.kall)
    lagring = side.evaluate("JSON.stringify({...localStorage}) + JSON.stringify({...sessionStorage})")
    assert "test@example.com" not in lagring
    assert "epost=endre" not in lagring


def test_endring_pause_start_og_avmelding(side, nettsted):
    apne_pamelding(side)
    apne_brev(side, nettsted, "bekreft")
    side.locator("#epost-bekreft").click()
    expect(side.locator("#epost-konto-status")).to_contain_text("Påmeldt")
    side.locator("#epost-rediger").click()
    expect(side.locator("#epost-rediger-handling")).to_be_visible()
    side.locator("#unnga_protein-svin").check()
    side.locator("#epost-lagre").click()
    expect(side.locator("#epost-konto-valg")).to_contain_text("Svin")
    side.locator("#epost-pause-uker").select_option("0")
    side.locator("#epost-pause").click()
    expect(side.locator("#epost-konto-status")).to_contain_text("satt på pause")
    assert nettsted.epost.kjor()["sendt"] == 0
    side.locator("#epost-start").click()
    expect(side.locator("#epost-konto-status")).to_contain_text("Påmeldt")
    assert nettsted.epost.kjor()["sendt"] == 1
    apne_brev(side, nettsted, "stopp")
    expect(side.locator("#epost-konto-status")).to_contain_text("Trykk")
    assert list(nettsted.epost.lager.alle("abonnement"))
    side.locator("#epost-stopp").click()
    expect(side.locator("#epost-konto-status")).to_contain_text("meldt av")
    assert not list(nettsted.epost.lager.alle("abonnement"))


def test_gjenoppretting_og_feil(side, nettsted):
    side.locator("#epost > summary").click()
    side.locator("#epost-hent-lenke > summary").click()
    side.locator("#epost-lenke-adresse").fill("ukjent@example.com")
    side.locator("#epost-lenkeskjema button").click()
    expect(side.locator("#epost-lenke-status")).to_contain_text("Sjekk innboksen")
    assert not nettsted.brev
    side.route("**/api/epost/pameld", lambda r: r.fulfill(status=503, json={"feil": "E-posttjenesten er forsinket."}))
    side.tillat_status.add(503)
    side.locator("#epost-adresse").fill("test@example.com")
    side.locator("#epost-samtykke").check()
    side.locator("#epost-send").click()
    expect(side.locator("#epost-status")).to_have_attribute("role", "alert")
    expect(side.locator("#epost-status")).to_contain_text("forsinket")
    expect(side.locator("#epost-send")).to_be_enabled()


def test_epost_av_og_ugyldig_lenke(nettsted, lag_side):
    nettsted.epost_aktiv = False
    side = lag_side(hash="epost=ugyldig")
    expect(side.locator("#epost")).to_be_hidden()
    expect(side.locator("#epost-konto-status")).to_contain_text("ikke gyldig")


def test_lenke_i_ny_nettleser_og_utlopt_lenke(side, nettsted, lag_side):
    apne_pamelding(side)
    url = re.search(r"https?://\S+/#epost=bekreft\.[A-Za-z0-9_-]+",
                    nettsted.brev[-1]["content"]["plainText"])[0]
    ny = lag_side(hash=url.split("#", 1)[1])
    expect(ny.locator("#epost-bekreft")).to_be_visible()
    assert "#epost=" not in ny.url
    assert nettsted.epost.kjor()["sendt"] == 0
    ny.locator("#epost-bekreft").click()
    expect(ny.locator("#epost-konto-status")).to_contain_text("Påmeldt")
    for nokkel, data, versjon in nettsted.epost.lager.alle("lenke"):
        nettsted.epost.lager.skriv("lenke", nokkel, {**data, "utloper": 1}, versjon)
    ny.tillat_status.add(403)
    ny.goto(url)
    expect(ny.locator("#epost-konto-status")).to_contain_text("utløpt")
    expect(ny.locator("#epost-konto-handlinger")).to_be_hidden()


def test_mobil_og_morkt_tema(lag_side, nettsted):
    side = lag_side(bredde=360, hoyde=800, farge="dark")
    apne_pamelding(side)
    apne_brev(side, nettsted, "bekreft")
    side.locator("#epost-bekreft").click()
    expect(side.locator("#epost-konto-status")).to_contain_text("Påmeldt")
    assert side.evaluate("document.documentElement.scrollWidth <= innerWidth")
    for id_ in ("epost-rediger", "epost-pause", "epost-stopp"):
        assert side.locator(f"#{id_}").bounding_box()["height"] >= 44
