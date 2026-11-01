"""KI-sporet: ett klikk fra tekst til forslag, filteret som lagres i nettleseren, kvote og feilmeldinger.

De fleste testene går gjennom den ekte serverkoden (``tjenester.velg_ki``) med en stub-modell. Svar som er vanskelige
å framkalle der (tomt filter, gammelt API, tjenestefeil) er ferdig JSON i samme form som serveren lager.
"""

import json
import re

import pytest
from playwright.sync_api import expect

from harness import (PROFIL_NOKKEL, STANDARD, SUM_INN, SUM_UT, TEKST, UKE, chips, finn_middager, gammel_profil, ki_klikk,
                     ki_svar, lagret, lagret_filter, mock_velg_ki, navn_pa_kort, norm, til_regler, tomt_filter)

TOMT = "Overrask oss med noe godt."
TOMT_MELDING = "Fant ingen faste valg å lagre i teksten – KI valgte likevel ut fra ordene dine."
KI_NOKLER = {"leverandor", "uke", "onsker", "bruker", "tolk", "porsjoner", "antall_retter", "unnga_tillegg"}
CHIPS_FRA_TEKST = ["4 personer · 3 middager", "Unngår pristillegg", "Ingen svin", "Liker pasta"]
BLOKKERT = ("Storage.prototype.getItem = function () { throw new DOMException('blokkert', 'SecurityError'); };"
            "Storage.prototype.setItem = function () { throw new DOMException('blokkert', 'SecurityError'); };")

@pytest.fixture
def lag_side(lag_side):
    """KI-testene velger det valgfrie KI-sporet eksplisitt, også for nye testnettlesere."""
    def lag(**valg):
        side = lag_side(**valg)
        if valg.get("vent", True):
            side.locator("#fane-ki").click()
        return side
    return lag


def rå_lagring(side):
    return side.evaluate("(k) => localStorage.getItem(k)", PROFIL_NOKKEL)


def er_foran(side, forst, sist) -> bool:
    return side.evaluate("([a, b]) => Boolean(document.querySelector(a).compareDocumentPosition(document.querySelector(b)) "
                         "& Node.DOCUMENT_POSITION_FOLLOWING)", [forst, sist])


def test_ett_klikk_gir_forslag_lagrer_filteret_og_fyller_ut_skjemaet(side, nettsted):
    ki_klikk(side)
    (post,) = nettsted.poster()
    kropp = post.kropp
    assert post.sti == "/api/velg-ki" and post.status == 200
    assert kropp == {"leverandor": "godtlevert", "uke": UKE, "onsker": TEKST, "bruker": kropp["bruker"], "tolk": True,
                     "porsjoner": 4, "antall_retter": 5, "unnga_tillegg": True}
    assert re.fullmatch(r"[A-Za-z0-9-]{8,64}", kropp["bruker"])
    ki = post.svar["info"]["ki"]
    assert "logg" not in ki
    assert (ki["input_tokens"], ki["output_tokens"], ki["gjenstaende_gratis"]) == (SUM_INN, SUM_UT, 2)
    assert post.svar["filter"]["tomt"] is False

    expect(side.locator("#resultat-tittel")).to_have_text("3 middager som passer")
    expect(side.locator("#resultat .ki-merke")).to_have_text("Valgt med KI-hjelp · Godtlevert")
    expect(side.locator("#resultat svg")).to_have_count(0)
    assert navn_pa_kort(side) == ["Pasta med biff", "Kyllinggryte", "Laks med ris"]
    assert chips(side, "#resultat .filter-info") == CHIPS_FRA_TEKST
    expect(side.locator("#resultat .filter-info .lagret-merknad")).to_have_text(
        "Filteret er lagret – neste gang trenger du ikke KI")
    expect(side.locator("#resultat .filter-info .advarsel")).to_have_count(0)
    expect(side.locator("#kvote")).to_have_text(re.compile(r"^2 av 3 gratis KI-valg igjen for uke 46, 2026\."))

    # Filteret (ikke teksten) ligger i nettleseren, og kortet med samme chips står øverst på siden.
    lagring = lagret(side)
    assert lagring == {"profil": {**STANDARD, "unnga_protein": ["svin"], "favoritter": ["pasta"], "antall_retter": 3},
                       "leverandor": "godtlevert"}
    assert lagring["profil"] == post.svar["filter"]["profil"]
    assert "Ingen svin, gjerne pasta" not in rå_lagring(side)
    expect(side.locator("#lagret-filter")).to_be_visible()
    expect(side.locator("#lagret-filter .lagret-melding")).to_contain_text("Neste gang trenger du ikke KI")
    assert chips(side, "#lagret-chips") == CHIPS_FRA_TEKST
    assert er_foran(side, "#lagret-filter", ".planlegger")
    assert side.locator("#lagret-filter").bounding_box()["y"] < side.locator(".planlegger").bounding_box()["y"]
    expect(side.locator("#lagret-chips .chip-unnga")).to_have_text(re.compile("Ingen svin"))
    expect(side.locator("#lagret-chips .chip-liker")).to_have_text(re.compile("Liker pasta"))
    expect(side.locator("#lagret-chips .chip-pris")).to_have_text(re.compile("Unngår pristillegg"))
    expect(side.locator("#lagre-erstatter")).to_be_visible()

    # Skjemaet under «Velg selv» er ferdig utfylt, og teksten står igjen.
    expect(side.locator("#onsker")).to_have_value(TEKST)
    til_regler(side)
    expect(side.locator("#unnga_protein-svin")).to_be_checked()
    expect(side.locator("#favoritter-pasta")).to_be_checked()
    expect(side.locator("#antall_retter")).to_have_value("3")
    expect(side.locator("#unnga_tillegg")).to_be_checked()
    expect(side.locator("#lagringsstatus")).to_contain_text("Filteret fra KI er lagret og fylt inn her")


def test_uten_avkrysning_lagres_ingenting_og_skjemaet_er_urort(side, nettsted):
    side.locator("#lagre-filter").uncheck()
    ki_klikk(side)
    (post,) = nettsted.poster()
    assert set(post.kropp) == KI_NOKLER
    assert not [navn for navn in post.kropp if "lagre" in navn]
    assert lagret(side) is None
    expect(side.locator("#lagret-filter")).to_be_hidden()
    expect(side.locator("#lagre-erstatter")).to_be_hidden()
    assert chips(side, "#resultat .filter-info") == CHIPS_FRA_TEKST
    expect(side.locator("#resultat .filter-info .lagret-merknad")).to_contain_text("Filteret er ikke lagret")
    expect(side.locator("#resultat-tittel")).to_have_text("3 middager som passer")
    til_regler(side)
    expect(side.locator("#unnga_protein-svin")).not_to_be_checked()
    expect(side.locator("#favoritter-pasta")).not_to_be_checked()
    expect(side.locator("#antall_retter")).to_have_value("5")
    expect(side.locator("#lagringsstatus")).not_to_contain_text("lagret og fylt inn")


def test_tomt_filter_beholder_lagret_filter_og_forklarer(lag_side, nettsted):
    gammelt = lagret_filter(unnga_protein=["storfe"], favoritter=["taco"], antall_retter=4)
    side = lag_side(lagret=gammelt)
    for i in range(2):  # også når avkrysningen står på og filteret allerede finnes
        før = rå_lagring(side)
        ki_klikk(side, f"{TOMT} Runde {i + 1}.")
        expect(side.locator("#resultat .filter-info .lagret-merknad")).to_have_text(
            f"{TOMT_MELDING} Filteret du har lagret fra før er beholdt.")
        assert nettsted.poster("/velg-ki")[-1].svar["filter"]["tomt"] is True
        assert rå_lagring(side) == før
        assert lagret(side) == gammelt
    expect(side.locator("#resultat .filter-info .chip")).to_have_count(0)
    expect(side.locator("#resultat-tittel")).to_have_text("4 middager som passer")  # antall fra det lagrede filteret
    expect(side.locator("#resultat .ki-merke")).to_be_visible()
    assert chips(side, "#lagret-chips") == ["4 personer · 4 middager", "Unngår pristillegg", "Ingen storfe", "Liker taco"]


def test_tomt_filter_uten_lagret_filter_lagrer_ingenting(side, nettsted):
    ki_klikk(side, TOMT)
    expect(side.locator("#resultat .filter-info .lagret-merknad")).to_have_text(TOMT_MELDING)
    assert lagret(side) is None
    expect(side.locator("#lagret-filter")).to_be_hidden()
    expect(side.locator("#antall_retter")).to_have_value("5")


def test_lagret_filter_vises_ved_neste_besok_uten_ki_og_uten_postkall(side, nettsted):
    ki_klikk(side)
    forbruk, kall = nettsted.modell.kall, len(nettsted.kall)
    side.reload()
    expect(side.locator("#knapp-ki")).to_be_enabled()
    expect(side.locator("#fane-regler")).to_have_attribute("aria-selected", "true")
    side.locator("#fane-ki").click()
    expect(side.locator("#lagret-filter")).to_be_visible()
    assert chips(side, "#lagret-chips") == CHIPS_FRA_TEKST
    expect(side.locator("#lagringsstatus")).to_have_text("Lagrede valg er hentet fra denne nettleseren.")
    expect(side.locator("#onsker")).to_have_value("")
    expect(side.locator("#lagre-erstatter")).to_be_visible()
    til_regler(side)
    expect(side.locator("#unnga_protein-svin")).to_be_checked()
    expect(side.locator("#antall_retter")).to_have_value("3")
    assert not [k for k in nettsted.kall[kall:] if k.metode == "POST"]
    assert nettsted.modell.kall == forbruk


def test_bruk_lagret_filter_kjorer_regelvalget_uten_ki(lag_side, nettsted):
    lagring = lagret_filter(unnga_protein=["svin"], favoritter=["pasta"], antall_retter=3)
    side = lag_side(lagret=lagring)
    expect(side.locator("#lagret-filter")).to_be_visible()
    side.locator("#bruk-lagret").click()
    expect(side.locator("#fane-regler")).to_have_attribute("aria-selected", "true")
    expect(side.locator("#resultat")).to_be_visible()
    (post,) = nettsted.poster()
    assert post.sti == "/api/velg"
    assert post.kropp == {"leverandor": "godtlevert", "uke": UKE, "profil": lagring["profil"]}
    assert not nettsted.poster("/velg-ki") and nettsted.modell.kall == 0
    names = navn_pa_kort(side)
    assert len(names) == 3 and "Svinekotelett" not in names and "Pasta med biff" in names
    expect(side.locator("#resultat .overlinje")).to_have_text("Valgt etter filteret ditt · Godtlevert")
    expect(side.locator("#resultat .ki-merke")).to_have_count(0)

def test_lagret_snartilgang_gjenoppretter_leverandoren(lag_side, nettsted):
    side = lag_side(lagret=lagret_filter("godtlevert", unnga_protein=["svin"], antall_retter=3))
    side.select_option("#leverandor", "hellofresh")
    expect(side.locator("#bruk-lagret")).to_be_enabled()
    side.locator("#bruk-lagret").click()
    expect(side.locator("#resultat")).to_be_visible()
    expect(side.locator("#leverandor")).to_have_value("godtlevert")
    assert nettsted.poster()[-1].kropp["leverandor"] == "godtlevert"
    assert nettsted.poster()[-1].kropp["profil"]["unnga_protein"] == ["svin"]
    assert nettsted.modell.kall == 0


@pytest.mark.parametrize("grense, unnga", [(0, True), (50, False)])
def test_gammel_profil_med_kronegrense_blir_til_avkrysning(lag_side, nettsted, grense, unnga):
    side = lag_side(lagret=gammel_profil(grense, unnga_protein=["svin"]))
    expect(side.locator("#lagret-filter")).to_be_visible()
    assert chips(side, "#lagret-chips") == ["4 personer · 5 middager", "Unngår pristillegg" if unnga else "Pristillegg er greit",
                                            "Ingen svin"]
    assert side.locator("#unnga_tillegg").is_checked() is unnga
    side.locator("#bruk-lagret").click()
    expect(side.locator("#resultat")).to_be_visible()
    profil = nettsted.poster()[-1].kropp["profil"]
    assert profil["unnga_tillegg"] is unnga and "maks_tillegg_kr" not in profil
    assert profil["unnga_protein"] == ["svin"]
    names = navn_pa_kort(side)
    assert ("Lammefilet med tillegg" in names) is (not unnga)
    assert len(names) == (4 if unnga else 5)


def test_lagret_leverandor_som_ikke_finnes_lenger_gir_forste_leverandor(lag_side, nettsted):
    side = lag_side(lagret={**lagret_filter(unnga_protein=["svin"]), "leverandor": "kokkeloren"})
    expect(side.locator("#lagret-filter")).to_be_visible()
    expect(side.locator("#leverandor")).to_have_value("godtlevert")
    expect(side.locator("#menystatus")).to_contain_text("6 retter")
    assert "kokkel" not in side.locator("body").inner_text().lower()


def test_lagret_leverandor_og_personer_som_ikke_passer_menyen_tilpasses(lag_side, nettsted):
    side = lag_side(lagret=lagret_filter("oda", porsjoner=2))
    expect(side.locator("#leverandor")).to_have_value("oda")
    expect(side.locator("#porsjoner")).to_have_value("4")
    expect(side.locator("#melding")).to_contain_text("Denne menyen finnes for 4 personer")


def test_skadet_lagring_ignoreres_og_kan_erstattes(lag_side, nettsted):
    side = lag_side(lagret="{dette er ikke json")
    expect(side.locator("#lagret-filter")).to_be_hidden()
    expect(side.locator("#lagringsstatus")).to_contain_text("kunne ikke leses")
    expect(side.locator("#antall_retter")).to_have_value("5")
    til_regler(side)
    side.locator("#unnga_protein-svin").check()
    side.locator("#lagre").click()
    expect(side.locator("#lagret-filter")).to_be_visible()
    assert lagret(side)["profil"]["unnga_protein"] == ["svin"]
    assert chips(side, "#lagret-chips")[-1] == "Ingen svin"


def test_lagre_erstatter_vises_bare_naar_et_filter_finnes_og_avkrysningen_er_pa(side, lag_side):
    expect(side.locator("#lagre-erstatter")).to_be_hidden()
    side.locator("#lagre-filter").uncheck()
    expect(side.locator("#lagre-erstatter")).to_be_hidden()
    side = lag_side(lagret=lagret_filter(unnga_protein=["svin"]))
    expect(side.locator("#lagre-erstatter")).to_be_visible()
    expect(side.locator("#lagre-erstatter")).to_have_text("Erstatter filteret du har lagret.")
    side.locator("#lagre-filter").uncheck()
    expect(side.locator("#lagre-erstatter")).to_be_hidden()
    side.locator("#lagre-filter").check()
    expect(side.locator("#lagre-erstatter")).to_be_visible()


def test_lagre_i_regelsporet_oppdaterer_kortet(side, nettsted):
    til_regler(side)
    side.locator("#unnga_protein-svin").check()
    side.locator("#favoritter-taco").check()
    side.select_option("#antall_retter", "4")
    side.locator("#unnga_tillegg").uncheck()
    side.locator("#lagre").click()
    expect(side.locator("#lagringsstatus")).to_have_text(
        "Filteret er lagret i denne nettleseren. Neste gang vises det øverst på siden.")
    expect(side.locator("#lagret-filter")).to_be_visible()
    assert chips(side, "#lagret-chips") == ["4 personer · 4 middager", "Pristillegg er greit", "Ingen svin", "Liker taco"]
    lagring = lagret(side)
    assert lagring["leverandor"] == "godtlevert" and lagring["profil"]["unnga_tillegg"] is False
    assert not nettsted.poster()
    side.locator("#favoritter-taco").uncheck()
    expect(side.locator("#lagringsstatus")).to_contain_text("Valgene er endret")
    assert "Liker taco" in chips(side, "#lagret-chips")  # kortet viser det som er lagret, ikke det som redigeres


def test_slett_filter_krever_bekreftelse_og_nullstiller_skjemaet(lag_side, nettsted):
    side = lag_side(lagret=lagret_filter(unnga_protein=["svin"], favoritter=["pasta"], antall_retter=3))
    expect(side.locator("#lagret-filter")).to_be_visible()
    dialoger = []
    side.once("dialog", lambda d: (dialoger.append(d.message), d.dismiss()))
    side.locator("#slett").click()
    assert len(dialoger) == 1 and "Slette det lagrede filteret" in dialoger[0]
    expect(side.locator("#lagret-filter")).to_be_visible()
    assert lagret(side) is not None

    side.once("dialog", lambda d: d.accept())
    side.locator("#slett").click()
    expect(side.locator("#lagret-filter")).to_be_hidden()
    assert rå_lagring(side) is None
    til_regler(side)
    expect(side.locator("#unnga_protein-svin")).not_to_be_checked()
    expect(side.locator("#favoritter-pasta")).not_to_be_checked()
    expect(side.locator("#antall_retter")).to_have_value("5")
    expect(side.locator("#unnga_tillegg")).to_be_checked()
    expect(side.locator("#lagringsstatus")).to_have_text("Filteret er slettet. Du bruker standardvalgene.")
    expect(side.locator("#melding")).to_have_text("Det lagrede filteret er slettet fra denne nettleseren.")
    expect(side.locator("#lagre-erstatter")).to_be_hidden()
    assert not nettsted.poster()


def test_blokkert_lagring_gir_forslag_men_sier_fra_om_at_filteret_ikke_huskes(lag_side, nettsted):
    side = lag_side(skript=BLOKKERT)
    expect(side.locator("#lagringsstatus")).to_contain_text("Lagring er blokkert")
    ki_klikk(side)
    expect(side.locator("#resultat-tittel")).to_have_text("3 middager som passer")
    expect(side.locator("#resultat .filter-info .lagret-merknad")).to_contain_text("Nettleseren tillater ikke lagring")
    expect(side.locator("#lagret-filter")).to_be_hidden()
    til_regler(side)
    side.locator("#lagre").click()
    expect(side.locator("#melding")).to_contain_text("Nettleseren tillater ikke lagring")
    expect(side.locator("#melding")).to_have_class(re.compile(r"\bfeil\b"))
    expect(side.locator("#lagret-filter")).to_be_hidden()


def test_tom_tekst_stoppes_uten_kall_og_flytter_fokus_til_tekstfeltet(side, nettsted):
    for tekst in ("", "   \n  "):
        side.locator("#onsker").fill(tekst)
        side.locator("#knapp-ki").click()
        expect(side.locator("#melding")).to_have_text("Skriv noen ord om hva dere liker, eller lån et eksempel under.")
        expect(side.locator("#melding")).to_have_class(re.compile(r"\bfeil\b"))
        expect(side.locator("#onsker")).to_be_focused()
        side.locator("#knapp-ki").focus()
    assert not nettsted.poster()
    expect(side.locator("#resultat")).to_be_hidden()


def test_kroppen_folger_valgene_over_fanene_og_teksten_trimmes(side, nettsted):
    kropper = mock_velg_ki(side, lambda k: ki_svar(nettsted, k, filter_=tomt_filter()))
    side.select_option("#leverandor", "hellofresh")
    expect(side.locator("#menystatus")).to_contain_text("6 retter")
    side.select_option("#porsjoner", "2")
    side.select_option("#antall_retter", "4")
    side.locator("#unnga_tillegg").uncheck()
    ki_klikk(side, f"  {TOMT} \n")
    assert kropper == [{"leverandor": "hellofresh", "uke": UKE, "onsker": TOMT, "bruker": kropper[0]["bruker"],
                        "tolk": True, "porsjoner": 2, "antall_retter": 4, "unnga_tillegg": False}]
    expect(side.locator("#resultat .ki-merke")).to_have_text("Valgt med KI-hjelp · HelloFresh")
    expect(side.locator("#resultat-tittel")).to_have_text("4 middager som passer")
    # Brukeren får samme id på nytt ved neste klikk, så kvoten følger nettleseren.
    ki_klikk(side, TOMT + " Igjen.")
    assert kropper[1]["bruker"] == kropper[0]["bruker"]


def test_et_klikk_under_arbeid_sender_ikke_to_ganger(side, nettsted):
    nettsted.modell.forsinkelse = 0.4
    side.locator("#onsker").fill(TEKST)
    side.evaluate("() => { const b = document.getElementById('knapp-ki'); b.click(); b.click(); }")
    expect(side.locator("#arbeidsstatus")).to_be_visible()
    expect(side.locator("#knapp-ki")).to_be_disabled()
    expect(side.locator("#onsker")).to_be_disabled()  # hele arbeidsfeltet er låst mens modellen jobber
    expect(side.locator("#resultat")).to_be_visible()
    expect(side.locator("#arbeidsstatus")).to_be_hidden()
    expect(side.locator("#knapp-ki")).to_be_enabled()
    assert len(nettsted.poster("/velg-ki")) == 1


def test_gratiskvoten_tar_slutt_og_velg_selv_virker_fortsatt(lag_side, nettsted):
    side = lag_side(tillat_status={429})
    for i in range(3):
        ki_klikk(side, f"{TEKST} Runde {i + 1}.")
        expect(side.locator("#kvote")).to_have_text(re.compile(rf"^{2 - i} av 3 gratis KI-valg igjen"))
    tekst = f"{TEKST} Runde 4."
    side.locator("#onsker").fill(tekst)
    side.locator("#knapp-ki").click()
    expect(side.locator("#melding")).to_contain_text("Gratiskvoten på 3 KI-valg for 2026-W46 er brukt opp.")
    assert norm(side.locator("#melding").inner_text()).count("Velg selv") == 1
    expect(side.locator("#melding")).to_have_class(re.compile(r"\bfeil\b"))
    expect(side.locator("#onsker")).to_have_value(tekst)
    expect(side.locator("#resultat")).to_be_hidden()
    expect(side.locator("#knapp-ki")).to_be_enabled()
    expect(side.locator("#knapp-ki")).to_be_focused()
    expect(side.locator("#kvote")).to_have_text(re.compile(r"^0 av 3 gratis KI-valg igjen"))
    assert [k.status for k in nettsted.poster("/velg-ki")] == [200, 200, 200, 429]
    til_regler(side)
    finn_middager(side)
    assert nettsted.poster()[-1].status == 200
    # Skjemaet er fylt ut fra filteret som de vellykkede klikkene lagret.
    names = navn_pa_kort(side)
    assert len(names) == 3 and "Svinekotelett" not in names
    expect(side.locator("#lagret-filter")).to_be_visible()


@pytest.mark.parametrize("variant", ["tjenestefeil", "ingen_kontakt"])
def test_feil_gir_hint_om_velg_selv_og_beholder_teksten(lag_side, nettsted, variant):
    side = lag_side(tillat_status={502})
    if variant == "tjenestefeil":
        mock_velg_ki(side, {"feil": "KI-modus feilet: Modellen svarte ikke."}, status=502)
        forventet = "KI-modus feilet: Modellen svarte ikke."
    else:
        mock_velg_ki(side, avbryt=True)
        forventet = "Fikk ikke kontakt. Sjekk nettforbindelsen og prøv igjen."
    side.locator("#onsker").fill(TEKST)
    side.locator("#knapp-ki").click()
    expect(side.locator("#melding")).to_have_text(f"{forventet} «Velg selv» er alltid gratis.")
    expect(side.locator("#melding")).to_have_class(re.compile(r"\bfeil\b"))
    expect(side.locator("#melding")).to_have_attribute("role", "alert")
    expect(side.locator("#onsker")).to_have_value(TEKST)
    expect(side.locator("#resultat")).to_be_hidden()
    expect(side.locator("#arbeidsstatus")).to_be_hidden()
    expect(side.locator("#knapp-ki")).to_be_enabled()
    expect(side.locator("#knapp-ki")).to_be_focused()
    assert lagret(side) is None
    til_regler(side)
    finn_middager(side)
    assert len(navn_pa_kort(side)) == 5


@pytest.mark.parametrize("bredde, hoyde", [(1280, 800), (390, 844)])
def test_feilmeldingen_er_i_synsfeltet_ogsa_nar_knappen_ligger_langt_nede(lag_side, bredde, hoyde):
    side = lag_side(bredde=bredde, hoyde=hoyde, tillat_status={502})
    mock_velg_ki(side, {"feil": "KI-modus feilet: Modellen svarte ikke."}, status=502)
    side.locator("#onsker").fill(TEKST)
    side.locator("#knapp-ki").click()
    expect(side.locator("#melding")).to_contain_text("KI-modus feilet")
    box = side.locator("#melding").bounding_box()
    assert 0 <= box["y"] and box["y"] + box["height"] <= hoyde, box
    expect(side.locator("#knapp-ki")).to_be_focused()


def test_eldre_api_uten_filter_og_logg_gir_fortsatt_forslag(side, nettsted):
    kropper = mock_velg_ki(side, lambda k: ki_svar(nettsted, k))
    ki_klikk(side)
    assert len(kropper) == 1
    expect(side.locator("#resultat .ki-merke")).to_have_text("Valgt med KI-hjelp · Godtlevert")
    expect(side.locator("#resultat .filter-info")).to_have_count(0)
    assert len(navn_pa_kort(side)) == 5
    assert lagret(side) is None
    expect(side.locator("#lagret-filter")).to_be_hidden()


def test_advarsler_fra_tjeneren_vises_en_gang_hver(side, nettsted):
    filter_ = {**tomt_filter("Ønsket om pasta er usikkert tolket."), "tomt": False,
               "profil": {**STANDARD, "favoritter": ["pasta"]}, "oppsummering": ["Liker pasta"]}

    def svar(kropp):
        data = ki_svar(nettsted, kropp, filter_=filter_)
        data["advarsler"] = ["Ønsket om pasta er usikkert tolket.", "Menyen mangler fiskeretter denne uken."]
        return data

    mock_velg_ki(side, svar)
    ki_klikk(side)
    assert side.locator("#resultat .advarsel").all_inner_texts() == [
        "Ønsket om pasta er usikkert tolket.", "Menyen mangler fiskeretter denne uken."]
    expect(side.locator("#resultat .filter-info .advarsel")).to_have_count(1)


def test_filter_som_ikke_kan_leses_lagres_ikke_men_vises_som_tekst(side, nettsted):
    filter_ = {"profil": {**STANDARD, "ukjent_felt": 1}, "oppsummering": ["Ingen svin", "Gjerne pasta"], "advarsler": [],
               "tomt": False}
    mock_velg_ki(side, lambda k: ki_svar(nettsted, k, filter_=filter_))
    ki_klikk(side)
    assert chips(side, "#resultat .filter-info") == ["Ingen svin", "Gjerne pasta"]
    expect(side.locator("#resultat .filter-info .lagret-merknad")).to_contain_text("kunne ikke leses her")
    assert lagret(side) is None
    expect(side.locator("#lagret-filter")).to_be_hidden()


def test_nytt_filter_fra_ki_erstatter_det_gamle(lag_side, nettsted):
    side = lag_side(lagret=lagret_filter(unnga_protein=["storfe"], favoritter=["taco"]))
    expect(side.locator("#lagre-erstatter")).to_be_visible()
    ki_klikk(side)
    assert chips(side, "#lagret-chips") == CHIPS_FRA_TEKST
    lagring = lagret(side)
    assert lagring["profil"]["unnga_protein"] == ["svin"] and lagring["profil"]["favoritter"] == ["pasta"]
    assert "storfe" not in json.dumps(lagring) and "taco" not in json.dumps(lagring)
