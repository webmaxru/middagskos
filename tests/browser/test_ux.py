"""Nettsiden slik den ser ut og oppfører seg uten KI: førsteinntrykk, faner, «Velg selv», eksempler og leverandører."""

import re

import pytest
from playwright.sync_api import expect

from harness import ROOT, TILLATT_FRASE, TILLEGG_KR, finn_middager, navn_pa_kort, norm, til_regler

KJENTE_RETTER = ["Pasta med biff", "Kyllinggryte", "Laks med ris", "Vegetartaco", "Svinekotelett"]


def test_filtre_er_standard_og_sekundaert_innhold_er_lukket(side, nettsted):
    expect(side.locator("#fane-regler")).to_have_attribute("aria-selected", "true")
    expect(side.locator("#fane-ki")).to_have_attribute("aria-selected", "false")
    expect(side.locator("#panel-regler")).to_be_visible()
    expect(side.locator("#panel-ki")).to_be_hidden()
    expect(side.locator(".primaer:visible")).to_have_count(1)
    expect(side.locator("#knapp-regler")).to_be_visible()
    expect(side.locator("#eksempler")).to_be_hidden()
    expect(side.locator(".hjelpegrid")).to_be_hidden()
    assert not nettsted.poster() and nettsted.modell.kall == 0
    assert not [k for k in nettsted.kall if k.sti == "/api/kvote"]
    assert side.locator(".gnist, .valg-ikon, .innledning-dekor").count() == 0


def test_standardvalg_er_trygge(side):
    expect(side.locator("#lagre-filter")).to_be_checked()
    expect(side.locator("#unnga_tillegg")).to_be_checked()
    expect(side.locator("#lagre-erstatter")).to_be_hidden()
    expect(side.locator("#lagret-filter")).to_be_hidden()
    expect(side.locator("#utvikler")).to_be_hidden()
    expect(side.locator("#utvikler-lenke")).to_have_attribute("aria-expanded", "false")
    expect(side.locator("#porsjoner")).to_have_value("4")
    expect(side.locator("#antall_retter")).to_have_value("5")
    expect(side.locator("#onsker")).to_be_enabled()  # fieldset-et rundt er ikke låst lenger
    expect(side.locator("#onsker")).to_have_value("")
    expect(side.locator("#tegn")).to_have_text("0 / 2000 tegn")


def test_ingen_hero_ingen_kokkeloren_og_bare_den_tillatte_uten_ki_frasen(side, nettsted):
    assert side.locator(".hero, .hero-kort, .leverandorstripe, .trygghet, .profilbar").count() == 0
    for fil in ("index.html", "app.js", "eksempler.js"):
        assert "kokkel" not in (ROOT / "web" / fil).read_text("utf-8").lower(), fil
    html = side.evaluate("document.documentElement.outerHTML")
    assert "kokkel" not in html.lower()
    assert TILLATT_FRASE in html
    assert not re.search(r"uten\s+KI", html.replace(TILLATT_FRASE, ""), re.I)
    til_regler(side)
    finn_middager(side)
    html = side.evaluate("document.documentElement.outerHTML")
    assert "kokkel" not in html.lower()
    assert not re.search(r"uten\s+KI", html.replace(TILLATT_FRASE, ""), re.I)


def test_leverandorlista_er_godtlevert_hellofresh_og_oda(side, nettsted):
    assert side.locator("#leverandor option").all_inner_texts() == ["Godtlevert", "HelloFresh", "Oda"]
    assert side.evaluate("document.getElementById('leverandor').value") == "godtlevert"


def test_faner_kan_styres_med_tastaturet(side):
    ki, regler = side.locator("#fane-ki"), side.locator("#fane-regler")
    expect(regler).to_have_attribute("tabindex", "0")
    expect(ki).to_have_attribute("tabindex", "-1")
    regler.click()
    side.keyboard.press("ArrowRight")
    expect(ki).to_be_focused()
    expect(ki).to_have_attribute("aria-selected", "true")
    ki.focus()
    side.keyboard.press("ArrowRight")
    expect(regler).to_be_focused()
    expect(regler).to_have_attribute("aria-selected", "true")
    expect(regler).to_have_attribute("tabindex", "0")
    expect(ki).to_have_attribute("tabindex", "-1")
    expect(side.locator("#panel-regler")).to_be_visible()
    expect(side.locator("#panel-ki")).to_be_hidden()
    side.keyboard.press("ArrowRight")  # runder rundt
    expect(ki).to_be_focused()
    side.keyboard.press("End")
    expect(ki).to_be_focused()
    side.keyboard.press("Home")
    expect(regler).to_be_focused()
    side.keyboard.press("ArrowLeft")
    expect(ki).to_be_focused()
    expect(side.locator("#panel-ki")).to_be_visible()
    ki.click()
    expect(side.locator("#panel-ki")).to_be_visible()
    expect(side.locator("#panel-regler")).to_be_hidden()
    assert side.evaluate("document.getElementById('fane-ki').getAttribute('aria-controls')") == "panel-ki"


def test_ideebrikker_fyller_tekstfeltet_og_teller_tegn(side, nettsted):
    side.locator("#fane-ki").click()
    side.locator(".tekstideer > summary").click()
    brikker = side.locator("#ideer button.ideebrikke")
    assert 3 <= brikker.count() <= 4
    for i in range(brikker.count()):
        expect(brikker.nth(i)).to_have_attribute("type", "button")
    navn = brikker.first.inner_text()
    eksempler = side.evaluate("window.MIDDAGSKOS_EKSEMPLER")
    tekst = next(e[2] for e in eksempler if e[1] == navn)
    brikker.first.click()
    expect(side.locator("#onsker")).to_have_value(tekst)
    expect(side.locator("#onsker")).to_be_focused()
    expect(side.locator("#tegn")).to_have_text(f"{len(tekst)} / 2000 tegn")
    side.locator("#onsker").fill("Hei")
    expect(side.locator("#tegn")).to_have_text("3 / 2000 tegn")
    assert not nettsted.poster()


def test_eksemplene_er_24_og_kronegrensene_er_skrevet_om(side, nettsted):
    side.locator("#inspirasjon > summary").click()
    kort = side.locator("#eksempler article.eksempelkort")
    expect(kort).to_have_count(24)
    kategorier = side.evaluate("[...new Set(window.MIDDAGSKOS_EKSEMPLER.map((e) => e[0]))]")
    assert len(kategorier) == 6
    assert side.locator("#eksempel-filter option").all_inner_texts() == ["Alle 24 eksempler", *kategorier]
    for kategori in kategorier:
        assert side.locator(f'#eksempler article[data-kategori="{kategori}"]').count() == 4, kategori
    alle = [(e[0], e[1], e[2]) for e in side.evaluate("window.MIDDAGSKOS_EKSEMPLER")]
    assert len(alle) == 24
    pris = [tekst for kategori, _, tekst in alle if kategori == "Tillegg og budsjett"]
    assert len(pris) == 4
    for kategori, navn, tekst in alle:
        assert not re.search(r"\bmaks\s+\d+\s*(kr|kroner)\b|\b\d+\s*(kr|kroner)\b", tekst, re.I), (navn, tekst)
    assert sum("pristillegg" in tekst.lower() for tekst in pris) >= 2
    side.select_option("#eksempel-filter", "Fisk og grønt")
    synlige = side.locator("#eksempler article.eksempelkort:visible")
    expect(synlige).to_have_count(4)
    assert "Grønn middagsuke" in synlige.locator("h3").all_inner_texts()
    side.select_option("#eksempel-filter", "alle")
    expect(side.locator("#eksempler article.eksempelkort:visible")).to_have_count(24)
    assert not nettsted.poster()


@pytest.mark.parametrize("fra_regler", [False, True])
def test_bruk_fyller_tekstfeltet_og_bytter_til_ki_uten_a_sende_noe(side, nettsted, fra_regler):
    if fra_regler:
        til_regler(side)
    tekst = next(e[2] for e in side.evaluate("window.MIDDAGSKOS_EKSEMPLER") if e[1] == "Grønn middagsuke")
    side.locator("#inspirasjon > summary").click()
    side.get_by_role("button", name="Bruk eksempel: Grønn middagsuke").click()
    expect(side.locator("#onsker")).to_have_value(tekst)
    expect(side.locator("#fane-ki")).to_have_attribute("aria-selected", "true")
    expect(side.locator("#panel-ki")).to_be_visible()
    expect(side.locator("#onsker")).to_be_focused()
    expect(side.locator("#melding")).to_contain_text("ingenting sendes før du trykker")
    box = side.locator("#onsker").bounding_box()
    assert 0 <= box["y"] and box["y"] + box["height"] <= side.viewport_size["height"], box
    assert not nettsted.poster()


def test_velg_selv_bruker_regler_uten_ki(side, nettsted):
    til_regler(side)
    finn_middager(side)
    (post,) = nettsted.poster()
    assert post.sti == "/api/velg"
    assert set(post.kropp) == {"leverandor", "uke", "profil"}
    assert post.kropp["profil"]["unnga_tillegg"] is True
    assert "maks_tillegg_kr" not in post.kropp["profil"]
    assert post.kropp["profil"]["antall_retter"] == 5
    assert sorted(navn_pa_kort(side)) == sorted(KJENTE_RETTER)
    expect(side.locator("#resultat .overlinje")).to_have_text("Valgt etter filteret ditt · Godtlevert")
    expect(side.locator("#resultat .ki-merke")).to_have_count(0)
    expect(side.locator("#resultat-tittel")).to_have_text("5 middager som passer")
    expect(side.locator("#resultat-tittel")).to_be_focused()
    assert not nettsted.poster("/velg-ki")
    expect(side.locator("#resultat .rettmeta").first).to_contain_text("Ingen pristillegg")


def test_pristillegg_av_og_paa_paa_regelsporet(side, nettsted):
    til_regler(side)
    side.select_option("#antall_retter", "6")
    side.locator("#unnga_tillegg").uncheck()
    finn_middager(side)
    assert nettsted.poster()[-1].kropp["profil"]["unnga_tillegg"] is False
    assert "Lammefilet med tillegg" in navn_pa_kort(side)
    assert len(navn_pa_kort(side)) == 6
    expect(side.locator("#resultat")).to_contain_text(f"+{TILLEGG_KR} kr per rett")
    side.locator("#unnga_tillegg").check()
    expect(side.locator("#resultat")).to_be_hidden()
    finn_middager(side)
    assert nettsted.poster()[-1].kropp["profil"]["unnga_tillegg"] is True
    assert "Lammefilet med tillegg" not in navn_pa_kort(side)
    assert len(navn_pa_kort(side)) == 5
    detaljer = side.locator("#resultat details.resultatdetaljer")
    expect(detaljer).to_contain_text("Hvorfor ble 1 andre retter valgt bort?")
    detaljer.locator("summary").click()
    expect(detaljer).to_contain_text("Lammefilet med tillegg")


@pytest.mark.parametrize("leverandor, navn", [("godtlevert", "Godtlevert"), ("hellofresh", "HelloFresh"), ("oda", "Oda")])
def test_hver_leverandor_gir_forslag(side, nettsted, leverandor, navn):
    til_regler(side)
    if leverandor != "oda":
        side.select_option("#porsjoner", "2")
    side.select_option("#leverandor", leverandor)
    expect(side.locator("#menystatus")).to_contain_text("6 retter")
    expect(side.locator("#knapp-regler")).to_be_enabled()
    if leverandor == "oda":
        assert side.evaluate("[...document.getElementById('porsjoner').options].filter(o => !o.disabled).map(o => o.value)") == ["4"]
        expect(side.locator("#leverandorinfo")).to_contain_text("ikke en matkasse")
    else:
        expect(side.locator("#porsjoner")).to_have_value("2")
    finn_middager(side)
    assert len(navn_pa_kort(side)) == 5
    expect(side.locator("#resultat .overlinje")).to_have_text(f"Valgt etter filteret ditt · {navn}")
    assert nettsted.poster()[-1].kropp["leverandor"] == leverandor


def test_porsjoner_settes_om_naar_leverandoren_ikke_har_valget(side, nettsted):
    til_regler(side)
    side.select_option("#porsjoner", "2")
    side.select_option("#leverandor", "oda")
    expect(side.locator("#porsjoner")).to_have_value("4")
    expect(side.locator("#melding")).to_contain_text("Denne menyen finnes for 4 personer")


def test_klientvalidering_stopper_umulige_fiskekrav(side, nettsted):
    til_regler(side)
    side.locator("details.utvidet summary").click()
    side.locator("#fisk_min").fill("7")
    side.locator("#knapp-regler").click()
    expect(side.locator("#melding")).to_have_text(re.compile("flere fiskemiddager enn middager totalt"))
    expect(side.locator("#melding")).to_have_class(re.compile(r"\bfeil\b"))
    assert not nettsted.poster()


def test_matvalgene_har_vanlig_avkrysning_og_tilgjengelig_navn(side):
    til_regler(side)
    for gruppe in ("unnga_protein", "favoritter", "unnga_tilbehor"):
        etiketter = side.locator(f"#{gruppe} > label")
        assert etiketter.count() >= 5, gruppe
        assert side.locator(f"#{gruppe} > label > input[type=checkbox]").count() == etiketter.count()
        assert all(etikett.inner_text().strip() for etikett in etiketter.all())
    side.get_by_label("Svin", exact=False).first.check()
    assert side.evaluate("[...document.querySelectorAll('#unnga_protein input:checked')].map((i) => i.value)") == ["svin"]
    assert norm(side.locator("#unnga_protein label", has_text="Svin").inner_text()).endswith("Svin")


def test_sidens_overskrifter_og_landemerker(side):
    expect(side.locator("h1")).to_have_count(1)
    expect(side.locator("h1")).to_contain_text(re.compile("middag", re.I))
    assert side.locator("nav a").count() == 1
    assert all(href.startswith("#") for href in side.eval_on_selector_all("nav a", "(a) => a.map((x) => x.getAttribute('href'))"))
    assert side.evaluate("document.documentElement.lang") == "nb"
    expect(side.locator("main")).to_have_count(1)
    expect(side.locator("header nav")).to_have_attribute("aria-label", re.compile("."))
    assert "utvikler" in side.locator("#utvikler-lenke").inner_text()


def test_filterendring_skjuler_gammelt_resultat_og_viser_gjeldende_valg(side, nettsted):
    finn_middager(side)
    side.locator("#unnga_protein-svin").check()
    expect(side.locator("#resultat")).to_be_hidden()
    expect(side.locator("#tomtilstand")).to_be_visible()
    expect(side.locator("#aktive-valg")).to_contain_text("Ingen svin")
    expect(side.locator("#filterstatus")).to_contain_text("nye forslag")
    finn_middager(side)
    assert "Svinekotelett" not in navn_pa_kort(side)
    side.locator(".resultatfiltre > summary").click()
    expect(side.locator(".resultatfiltre")).to_contain_text("Ingen svin")
    assert nettsted.modell.kall == 0


def test_skjulte_filtergrupper_viser_antall_valg_og_nullstilling_beholder_lagring(side):
    til_regler(side)
    side.locator("#favoritter-taco").check()
    side.locator("#unnga_tilbehor-ris").check()
    side.locator("#lagre").click()
    side.locator("#favoritt-valg > summary").click()
    side.locator("#tilbehor-valg > summary").click()
    expect(side.locator("#antall-favoritter")).to_have_text("(1 valgt)")
    expect(side.locator("#antall-tilbehor")).to_have_text("(1 valgt)")
    side.locator(".utvidet > summary").click()
    side.locator("#fisk_min").fill("7")
    side.locator("#knapp-regler").click()
    expect(side.locator("#melding")).to_be_visible()
    side.locator("#nullstill").click()
    expect(side.locator("#melding")).to_be_hidden()
    expect(side.locator("#antall-favoritter")).to_have_text("")
    expect(side.locator("#fisk_min")).to_have_value("0")
    expect(side.locator("#lagret-filter")).to_be_visible()
    expect(side.locator("#lagringsstatus")).to_contain_text("ikke endret")


def test_ingen_treff_losner_ikke_pa_grensene(side, nettsted):
    side.select_option("#kosthold", "vegetar")
    side.locator("#unnga_tillegg").check()
    side.locator(".utvidet > summary").click()
    side.locator("#min_protein").fill("200")
    finn_middager(side)
    expect(side.locator(".rettkort")).to_have_count(0)
    expect(side.locator("#resultat")).to_contain_text("Behold nødvendige allergikrav")
    assert nettsted.poster()[-1].kropp["profil"]["min_protein"] == 200


def test_andre_godkjente_retter_er_tilgjengelige_uten_a_losne_matfiltrene(side, nettsted):
    side.select_option("#antall_retter", "2")
    side.locator("#unnga_protein-svin").check()
    side.locator("#favoritt-valg > summary").click()
    side.locator("#favoritter-pasta").check()
    finn_middager(side)
    assert all("(+4)" not in t for t in side.locator(".hvorfor").all_inner_texts())
    expect(side.locator("#alternativer")).not_to_have_attribute("open", "")
    side.get_by_role("button", name=re.compile("Se andre retter")).click()
    expect(side.locator("#alternativer")).to_have_attribute("open", "")
    expect(side.locator("#alternativer > summary")).to_be_focused()
    alternativer = side.locator(".alternativliste a").all_inner_texts()
    assert len(alternativer) == 2
    assert "Svinekotelett" not in alternativer and "Lammefilet med tillegg" not in alternativer
    assert all(link.get_attribute("rel") == "noopener" for link in side.locator(".alternativliste a").all())
    side.locator(".poengdetaljer > summary").click()
    expect(side.locator(".poengdetaljer")).to_contain_text("(+4)")
    assert len(nettsted.poster()) == 1
