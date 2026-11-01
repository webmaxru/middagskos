"""Utviklerpanelet: hva som sendes til beslutningsmodellen, hva som kommer tilbake og hvor mange tokens det kostet."""

import json
import re
from datetime import datetime

from playwright.sync_api import expect

from harness import (SUM_INN, SUM_UT, TEKST, TOLK_INN, TOLK_UT, VELG_INN, VELG_UT, apne_utvikler, ki_klikk, ki_svar,
                     mock_velg_ki, modellkall, norm)

LOGG = "#utvikler-logg"
RADTYPER = ["logg-klient", "logg-klient", "logg-sendt", "logg-svar", "logg-sendt", "logg-svar", "logg-total"]
FEIL_429 = ("Gratiskvoten på 3 KI-valg for 2026-W46 er brukt opp. Prøv igjen neste uke, eller bruk «Velg selv», "
            "som alltid er gratis.")


def radtyper(side):
    return side.eval_on_selector_all(f"{LOGG} .logg-rad", "(rader) => rader.map((r) => [...r.classList].find((c) => c !== 'logg-rad'))")


def tekster(side, klasse):
    return [norm(t) for t in side.locator(f"{LOGG} .logg-rad.{klasse} .logg-tekst").all_inner_texts()]


def tiler(side):
    return [norm(side.locator(f"#{i}").inner_text())
            for i in ("tok-siste-inn", "tok-siste-ut", "tok-sum-inn", "tok-sum-ut", "tok-sum")]


def les_json(rad):
    """Åpner «Vis JSON» på en loggrad og leser innholdet."""
    expect(rad.locator("pre.logg-json-innhold")).to_have_text("")  # fylles først når den åpnes
    rad.locator("details.logg-json > summary").click()
    pre = rad.locator("pre.logg-json-innhold")
    expect(pre).not_to_be_empty()
    return json.loads(pre.inner_text())


def sekunder(tekst):
    return float(re.search(r"(\d+,\d) s", tekst).group(1).replace(",", "."))


def test_panelet_apnes_og_lukkes_med_riktig_fokus_og_aria(side):
    lenke = side.locator("#utvikler-lenke")
    expect(lenke).to_have_attribute("aria-controls", "utvikler")
    expect(lenke).to_have_attribute("aria-expanded", "false")
    expect(side.locator("#utvikler")).to_be_hidden()
    lenke.click()
    expect(side.locator("#utvikler")).to_be_visible()
    expect(lenke).to_have_attribute("aria-expanded", "true")
    expect(side.locator("#utvikler-tittel")).to_be_focused()
    box = side.locator("#utvikler-tittel").bounding_box()
    assert 0 <= box["y"] < side.viewport_size["height"], box
    expect(side.locator(LOGG)).to_have_attribute("role", "log")
    expect(side.locator(f"{LOGG} .logg-tom")).to_be_visible()
    assert tiler(side) == ["0"] * 5
    side.keyboard.press("Escape")
    expect(side.locator("#utvikler")).to_be_hidden()
    expect(lenke).to_have_attribute("aria-expanded", "false")
    expect(lenke).to_be_focused()
    lenke.click()
    expect(side.locator("#utvikler")).to_be_visible()
    side.locator("#utvikler-lukk").click()
    expect(side.locator("#utvikler")).to_be_hidden()
    expect(lenke).to_be_focused()
    lenke.click()
    lenke.click()  # samme lenke lukker igjen
    expect(side.locator("#utvikler")).to_be_hidden()
    expect(lenke).to_have_attribute("aria-expanded", "false")


def test_escape_utenfor_panelet_lukker_ikke_noe(side):
    apne_utvikler(side)
    side.locator("#onsker").focus()
    side.keyboard.press("Escape")
    expect(side.locator("#utvikler")).to_be_visible()


def test_adressen_med_hash_apner_panelet_ved_innlasting(lag_side):
    side = lag_side(hash="utvikler")
    expect(side.locator("#utvikler")).to_be_visible()
    expect(side.locator("#utvikler-lenke")).to_have_attribute("aria-expanded", "true")
    expect(side.locator("#utvikler-tittel")).to_be_focused()


def test_hash_som_endres_etter_innlasting_apner_panelet(side):
    expect(side.locator("#utvikler")).to_be_hidden()
    side.evaluate("() => { location.hash = '#utvikler'; }")
    expect(side.locator("#utvikler")).to_be_visible()
    expect(side.locator("#utvikler-lenke")).to_have_attribute("aria-expanded", "true")


def test_panelet_forklarer_hva_som_vises_og_at_svaret_ikke_strommes(side):
    apne_utvikler(side)
    expect(side.locator("#utvikler .utvikler-ingress")).to_contain_text("sender vi JSON til beslutningsmodellen")
    expect(side.locator("#utvikler .utvikler-merknad")).to_contain_text("kan ikke strømme svar")
    expect(side.locator("#utvikler .utvikler-merknad")).to_contain_text("Tidspunktene er målt i nettleseren")
    expect(side.locator("#utvikler .utvikler-merknad")).to_contain_text("sendes aldri til nettleseren")


def test_ett_klikk_viser_foresporsel_svar_modellkall_og_tokens(side, nettsted):
    apne_utvikler(side)
    ki_klikk(side)
    expect(side.locator(f"{LOGG} .logg-total")).to_be_visible()
    (post,) = nettsted.poster()
    assert post.kropp["logg"] is True
    assert len(post.svar["info"]["ki"]["logg"]) == 2
    assert radtyper(side) == RADTYPER
    expect(side.locator(f"{LOGG} .logg-tom")).to_have_count(0)
    rader = side.locator(f"{LOGG} .logg-rad")

    # Det klienten sendte, med brukeren maskert, og tidspunkt fra nettleserens klokke.
    assert norm(rader.nth(0).locator(".logg-tekst").inner_text()) == "→ POST /velg-ki"
    kropp = les_json(rader.nth(0))
    assert kropp["bruker"].endswith("…") and len(kropp["bruker"]) == 9
    assert post.kropp["bruker"].startswith(kropp["bruker"][:-1]) and post.kropp["bruker"] != kropp["bruker"][:-1]
    assert kropp == {**post.kropp, "bruker": kropp["bruker"]}
    for rad in (rader.nth(0), rader.nth(2), rader.nth(6)):
        tid = rad.locator("time.logg-tid")
        assert re.fullmatch(r"\d{2}:\d{2}:\d{2}\.\d{3}", tid.inner_text())
        assert datetime.fromisoformat(tid.get_attribute("datetime").replace("Z", "+00:00"))

    # Det serveren svarte, uten modellloggen som får egne linjer.
    assert re.fullmatch(r"← Svar fra serveren etter \d+,\d s · HTTP 200", norm(rader.nth(1).locator(".logg-tekst").inner_text()))
    svar = les_json(rader.nth(1))
    assert svar["modus"] == "ki" and svar["filter"]["tomt"] is False
    assert svar["info"]["ki"]["logg"] == "2 innslag – vist som egne linjer i loggen"
    assert (svar["info"]["ki"]["input_tokens"], svar["info"]["ki"]["output_tokens"]) == (SUM_INN, SUM_UT)

    # Modellkallene, ett og ett: forespørsel og svar med JSON begge veier.
    sendt, svarte = side.locator(f"{LOGG} .logg-sendt"), side.locator(f"{LOGG} .logg-svar")
    assert [norm(t) for t in sendt.locator(".logg-tekst").all_inner_texts()][0] == "→ Forespørsel til modellen · Tolker ønskene dine"
    assert re.fullmatch(r"→ Forespørsel til modellen · Vurderer \d+ retter", norm(sendt.nth(1).locator(".logg-tekst").inner_text()))
    assert [norm(t) for t in svarte.locator(".logg-tekst").all_inner_texts()] == [
        "← Svar fra modellen · nettlesertest-1 · 0,25 s", "← Svar fra modellen · nettlesertest-1 · 0,41 s"]
    assert [norm(t) for t in sendt.locator(".logg-tokens").all_inner_texts()] == [
        f"inn {TOLK_INN:,}".replace(",", " "), f"inn {VELG_INN:,}".replace(",", " ")]
    assert [norm(t) for t in svarte.locator(".logg-tokens").all_inner_texts()] == ["inn 1 830 · ut 213", "inn 2 400 · ut 60"]
    for i, (rad_sendt, rad_svar) in enumerate(zip(sendt.all(), svarte.all())):
        merke = ["tolk", "velg"][i]
        assert [norm(t) for t in rad_sendt.locator(".logg-merke").all_text_contents()] == [merke]
        assert [norm(t) for t in rad_svar.locator(".logg-merke").all_text_contents()] == [merke]
    foresporsel, svar_modell = les_json(sendt.nth(0)), les_json(svarte.nth(0))
    assert set(foresporsel) == {"model", "state", "questions"} and foresporsel["questions"]
    assert TEKST in json.dumps(foresporsel["state"], ensure_ascii=False)
    assert set(svar_modell) == {"model", "answers", "usage"}
    assert svar_modell["usage"] == {"input_tokens": TOLK_INN, "output_tokens": TOLK_UT}
    assert set(les_json(sendt.nth(1))) == {"model", "state", "questions"}
    assert les_json(svarte.nth(1))["usage"] == {"input_tokens": VELG_INN, "output_tokens": VELG_UT}
    modelltekst = " ".join(side.locator(f"{LOGG} .logg-sendt pre, {LOGG} .logg-svar pre").all_inner_texts())
    assert not re.search(r"https?://|api[-_ ]?key|authorization|bearer", modelltekst, re.I)

    # Summen, og tokenflisene med norsk tallformat.
    assert norm(rader.nth(6).locator(".logg-tekst").inner_text()) == (
        "Totalt for dette valget · 2 modellkall · 4 503 tokens. Forslagene ligger i middagslisten.")
    assert norm(rader.nth(6).locator(".logg-tokens").inner_text()) == "inn 4 230 · ut 273"
    assert tiler(side) == ["4 230", "273", "4 230", "273", "4 503"]
    # Forslagene vises fortsatt under panelet.
    expect(side.locator("#resultat-tittel")).to_have_text("3 middager som passer")
    expect(side.locator("#utvikler")).to_be_visible()


def test_tokensummer_vokser_per_klikk_og_nullstilles_av_tom(side, nettsted):
    apne_utvikler(side)
    ki_klikk(side)
    expect(side.locator(f"{LOGG} .logg-total")).to_have_count(1)
    ki_klikk(side, TEKST + " Takk!")
    expect(side.locator(f"{LOGG} .logg-total")).to_have_count(2)
    assert tiler(side) == ["4 230", "273", "8 460", "546", "9 006"]
    assert radtyper(side) == RADTYPER * 2
    side.locator("#utvikler-tom").click()
    expect(side.locator(f"{LOGG} .logg-rad")).to_have_count(0)
    expect(side.locator(f"{LOGG} .logg-tom")).to_be_visible()
    assert tiler(side) == ["0"] * 5
    ki_klikk(side, TEKST + " Og en gang til.")
    expect(side.locator(f"{LOGG} .logg-total")).to_have_count(1)
    assert tiler(side) == ["4 230", "273", "4 230", "273", "4 503"]


def test_samme_tekst_to_ganger_leses_fra_buffer_uten_nye_tokens_eller_kvote(side, nettsted):
    apne_utvikler(side)
    ki_klikk(side)
    expect(side.locator(f"{LOGG} .logg-total")).to_have_count(1)
    expect(side.locator("#kvote")).to_have_text(re.compile(r"^2 av 3 gratis"))
    ki_klikk(side)
    expect(side.locator(f"{LOGG} .logg-total")).to_have_count(2)
    ki = nettsted.poster("/velg-ki")[-1].svar["info"]["ki"]
    assert ki["fra_buffer"] is True and (ki["input_tokens"], ki["output_tokens"]) == (0, 0)
    siste = side.locator(f"{LOGG} .logg-sendt").nth(2)
    assert [norm(t) for t in siste.locator(".logg-merke").all_text_contents()] == ["tolk", "fra buffer – ingen nye tokens"]
    assert tiler(side) == ["0", "0", "4 230", "273", "4 503"]
    expect(side.locator("#kvote")).to_have_text(re.compile(r"^2 av 3 gratis"))
    assert nettsted.modell.kall == 2


def test_levende_ventelinje_teller_mens_modellen_jobber(side, nettsted):
    nettsted.modell.forsinkelse = 0.7
    apne_utvikler(side)
    side.locator("#onsker").fill(TEKST)
    side.locator("#knapp-ki").click()
    vent = side.locator(f"{LOGG} .logg-vent .logg-tekst")
    expect(vent).to_have_text(re.compile(r"^Venter på beslutningsmodellen … \d+,\d s$"))
    forste = sekunder(vent.inner_text())
    side.wait_for_timeout(450)
    senere = sekunder(vent.inner_text())
    assert senere >= forste + 0.3, (forste, senere)
    assert side.locator(f"{LOGG} .logg-vent").get_attribute("aria-hidden") == "true"
    expect(side.locator(f"{LOGG} .logg-total")).to_be_visible()
    expect(side.locator(f"{LOGG} .logg-vent")).to_have_count(0)
    ferdig = tekster(side, "logg-klient")[1]
    assert re.fullmatch(r"← Svar fra serveren etter \d+,\d s · HTTP 200", ferdig)
    assert sekunder(ferdig) >= 1.3  # to modellkall på 0,7 s hver


def _tidspunkter(side):
    return side.eval_on_selector_all(f"{LOGG} .logg-sendt time, {LOGG} .logg-svar time, {LOGG} .logg-total time",
                                     "(t) => t.map((x) => Date.parse(x.dateTime))")


def test_modellkallene_leses_inn_ett_og_ett_med_mindre_bevegelse_er_avslatt(lag_side, nettsted):
    side = lag_side(redusert="no-preference")
    apne_utvikler(side)
    ki_klikk(side)
    expect(side.locator(f"{LOGG} .logg-total")).to_be_visible()
    tider = _tidspunkter(side)
    assert len(tider) == 5
    avstander = [b - a for a, b in zip(tider, tider[1:])]
    assert min(avstander) >= 100, avstander
    assert max(avstander) < 600, avstander


def test_redusert_bevegelse_viser_hele_loggen_med_en_gang(side, nettsted):
    apne_utvikler(side)
    ki_klikk(side)
    expect(side.locator(f"{LOGG} .logg-total")).to_be_visible()
    tider = _tidspunkter(side)
    assert len(tider) == 5 and max(tider) - min(tider) < 100, tider


def test_logg_bes_bare_om_naar_panelet_er_apent(side, nettsted):
    kropper = mock_velg_ki(side, lambda k: ki_svar(nettsted, k, logg=[modellkall("tolk", "Tolker ønskene dine", 10, 2)],
                                                   inn=10, ut=2))
    ki_klikk(side)
    apne_utvikler(side)
    ki_klikk(side, TEKST + " To.")
    side.locator("#utvikler-lukk").click()
    ki_klikk(side, TEKST + " Tre.")
    assert ["logg" in k for k in kropper] == [False, True, False]
    assert kropper[1]["logg"] is True
    expect(side.locator(f"{LOGG} .logg-total")).to_have_count(1)  # kun klikket med åpent panel er logget


def test_svar_fra_eldre_api_uten_modellogg_vises_uten_a_feile(side, nettsted):
    mock_velg_ki(side, lambda k: ki_svar(nettsted, k))
    apne_utvikler(side)
    ki_klikk(side)
    expect(side.locator(f"{LOGG} .logg-total")).to_be_visible()
    assert radtyper(side) == ["logg-klient", "logg-klient", "logg-klient", "logg-total"]
    assert tekster(side, "logg-klient")[2] == "Svaret inneholder ingen modellogg. Er API-et oppdatert?"
    assert tekster(side, "logg-total")[0].startswith("Totalt for dette valget · 0 modellkall · 4 503 tokens")
    assert tiler(side) == ["4 230", "273", "4 230", "273", "4 503"]


def test_feil_fra_tjenesten_logges_med_status_og_json(lag_side, nettsted):
    side = lag_side(tillat_status={429})
    mock_velg_ki(side, {"feil": FEIL_429}, status=429)
    apne_utvikler(side)
    side.locator("#onsker").fill(TEKST)
    side.locator("#knapp-ki").click()
    feil = side.locator(f"{LOGG} .logg-feil")
    expect(feil).to_have_count(1)
    assert re.fullmatch(r"✗ Feil etter \d+,\d s · HTTP 429: " + re.escape(FEIL_429), norm(feil.locator(".logg-tekst").inner_text()))
    assert les_json(feil) == {"feil": FEIL_429}
    assert radtyper(side) == ["logg-klient", "logg-feil"]
    assert tiler(side) == ["0"] * 5
    expect(side.locator("#melding")).to_contain_text("Gratiskvoten på 3 KI-valg")
    expect(side.locator("#resultat")).to_be_hidden()


def test_nettverksfeil_logges_uten_status(lag_side, nettsted):
    side = lag_side()
    mock_velg_ki(side, avbryt=True)
    apne_utvikler(side)
    side.locator("#onsker").fill(TEKST)
    side.locator("#knapp-ki").click()
    feil = side.locator(f"{LOGG} .logg-feil .logg-tekst")
    expect(feil).to_have_text(re.compile(r"^✗ Feil etter \d+,\d s: Fikk ikke kontakt\. Sjekk nettforbindelsen og prøv igjen\.$"))
    assert "HTTP" not in feil.inner_text()


def test_kopier_som_json_legger_hele_sesjonen_pa_utklippstavlen(side, nettsted):
    apne_utvikler(side)
    ki_klikk(side)
    expect(side.locator(f"{LOGG} .logg-total")).to_be_visible()
    side.locator("#utvikler-kopier").click()
    expect(side.locator("#utvikler-kopier")).to_have_text("Kopiert ✓")
    expect(side.locator("#utvikler [role=status]")).to_have_text("Loggen er kopiert som JSON.")
    eksport = json.loads(side.evaluate("navigator.clipboard.readText()"))
    assert set(eksport) == {"eksportert", "tokens", "kall"}
    assert datetime.fromisoformat(eksport["eksportert"].replace("Z", "+00:00"))
    assert eksport["tokens"] == {"siste": {"inn": SUM_INN, "ut": SUM_UT}, "totalt": {"inn": SUM_INN, "ut": SUM_UT}}
    (kall,) = eksport["kall"]
    assert kall["foresporsel"]["metode"] == "POST" and kall["foresporsel"]["sti"] == "/velg-ki"
    assert kall["foresporsel"]["kropp"]["bruker"].endswith("…") and kall["foresporsel"]["kropp"]["logg"] is True
    assert kall["status"] == 200 and kall["varighet_s"] > 0
    assert kall["svar"]["modus"] == "ki"
    assert [m["trinn"] for m in kall["modellkall"]] == ["tolk", "velg"]
    assert set(kall["modellkall"][0]["foresporsel"]) == {"model", "state", "questions"}
    assert kall["modellkall"][1]["svar"]["usage"] == {"input_tokens": VELG_INN, "output_tokens": VELG_UT}
    expect(side.locator("#utvikler-kopier")).to_have_text("Kopier som JSON", timeout=4000)


def test_kopiering_uten_utklippstavle_markerer_loggen_og_sier_fra(lag_side, nettsted):
    side = lag_side(skript=(
        "Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText: () => Promise.reject(new Error('nei')) } });"
        "document.execCommand = () => false;"))
    apne_utvikler(side)
    ki_klikk(side)
    expect(side.locator(f"{LOGG} .logg-total")).to_be_visible()
    side.locator("#utvikler-kopier").click()
    expect(side.locator(f"{LOGG} .logg-feil .logg-tekst")).to_have_text(
        "Kunne ikke kopiere automatisk. Loggen er markert; kopier den med Ctrl+C.")
    expect(side.locator("#utvikler [role=status]")).to_contain_text("Kunne ikke kopiere automatisk")
    assert "Totalt for dette valget" in side.evaluate("getSelection().toString()")
    expect(side.locator("#utvikler-kopier")).to_have_text("Kopier som JSON")


def test_veldig_stor_json_avkortes_i_visningen_men_ikke_i_kopien(side, nettsted):
    stor = modellkall("velg", "Vurderer 6 retter", 3000, 80)
    stor["foresporsel"]["state"]["stor"] = "x" * 250_000
    mock_velg_ki(side, lambda k: ki_svar(nettsted, k, logg=[stor], inn=3000, ut=80))
    apne_utvikler(side)
    ki_klikk(side)
    expect(side.locator(f"{LOGG} .logg-total")).to_be_visible()
    rad = side.locator(f"{LOGG} .logg-sendt")
    rad.locator("details.logg-json > summary").click()
    pre = rad.locator("pre.logg-json-innhold")
    expect(pre).to_contain_text("… avkortet")
    assert 200_000 <= len(pre.inner_text()) < 200_400
    assert "Kopier som JSON" in pre.inner_text()
    side.locator("#utvikler-kopier").click()
    expect(side.locator("#utvikler-kopier")).to_have_text("Kopiert ✓")
    kopi = side.evaluate("navigator.clipboard.readText()")
    assert len(kopi) > 250_000 and kopi.count("x" * 1000) >= 250


def test_modelltekst_settes_inn_som_tekst_og_ikke_som_html(side, nettsted):
    ond = modellkall("tolk", "<img src=x onerror=alert(1)>", 5, 1, modell="<b>modell</b>")
    mock_velg_ki(side, lambda k: ki_svar(nettsted, k, logg=[ond], inn=5, ut=1))
    apne_utvikler(side)
    ki_klikk(side)
    expect(side.locator(f"{LOGG} .logg-total")).to_be_visible()
    assert side.locator(f"{LOGG} img, {LOGG} b").count() == 0
    assert "<img src=x onerror=alert(1)>" in side.locator(f"{LOGG} .logg-sendt .logg-tekst").inner_text()
    assert "<b>modell</b>" in side.locator(f"{LOGG} .logg-svar .logg-tekst").inner_text()
