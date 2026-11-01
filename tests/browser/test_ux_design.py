"""Design som må holde: første skjerm, ingen sidelengs rulling og tekstkontrast i lyst og mørkt tema.

Kontrasten måles på det nettleseren faktisk tegner (se ``kontrast.py``): hver synlig tekst mot alle bakgrunnene bak
seg, også hvert fargestopp i gradienter. Sett ``MIDDAGSKOS_TEST_BILDE`` til en mappe for å få skjermbilder av
første skjerm og dialogene, til manuell vurdering.
"""

import os
from pathlib import Path

import pytest
from playwright.sync_api import expect

from harness import apne_utvikler, finn_middager, ki_klikk, ki_svar, lagret_filter, mock_velg_ki, modellkall, til_regler
from kontrast import beskriv, mal

RIKT_FILTER = lagret_filter(
    "godtlevert", porsjoner=4, antall_retter=5, kosthold="pescetariansk", unnga_protein=["svin", "lam"],
    favoritter=["pasta", "taco"], unnga_tilbehor=["couscous"], fisk_min=2, pasta_maks=2, maks_kcal=700,
    min_protein=30, glutenfri=True, laktosefri=True)
TYPISK_FILTER = lagret_filter("godtlevert", antall_retter=3, unnga_protein=["svin"], favoritter=["pasta"])
FORMATER = [(1280, 800), (390, 844)]
KORTE_MOBILER = [(375, 667), (360, 640)]
BREDDER = [320, 344, 390, 1280]
TEMAER = ["light", "dark"]

FORSIDE = ["nav a", ".logo", "h1", ".markor", ".ingress", ".felthjelp", ".avkrysning", ".fane-tittel", ".fane-under",
           ".utvikler-lenke", ".skrivelabel", ".ki-info", ".ki-merknad", ".ideer-tittel", ".ideebrikke", ".tekstlenke",
           ".tegn", "#knapp-ki", "#kvote", ".eksempelkort .etikett", ".eksempelkort h3", ".eksempelkort p",
           ".veiledningssteg li", ".bunn"]
LAGRET = [".lagret-hode h2", ".lagret-melding", ".chip-info", ".chip-unnga", ".chip-liker", ".chip-pris",
          "#bruk-lagret", "#slett"]
UTVIKLER_TOMT = ["#utvikler h2", ".utvikler-ingress", ".utvikler-merknad", ".logg-tom", "#utvikler-tokens dt",
                 "#utvikler-tokens dd", "#utvikler-kopier", "#utvikler-tom", "#utvikler-lukk"]
MANUELL = ["label", ".panelintro", ".valggruppe legend", ".valgbrikker label", ".felthjelp", ".utvidet summary",
           ".merknad", "select", "input", "#knapp-regler", "#lagre", "#lagringsstatus"]
RESULTAT = [".overlinje", "#resultat-tittel", ".rettmeta", ".rettkort h3 a", ".hvorfor li", ".resultatdetaljer summary"]
KI_RESULTAT = [".ki-merke", ".filter-info h3", ".chip-info", ".chip-unnga", ".chip-liker", ".chip-pris",
               ".lagret-merknad", *LAGRET, "#utvikler-tokens dd"]
LOGG = [".logg-tid", ".logg-tekst", ".logg-merke", ".logg-tokens", ".logg-json summary", ".logg-json-innhold"]


def bilde(side, navn):
    mappe = os.environ.get("MIDDAGSKOS_TEST_BILDE")
    if mappe:
        Path(mappe).mkdir(parents=True, exist_ok=True)
        side.screenshot(path=str(Path(mappe) / f"{navn}.png"))


def synlig_andel(side, velger):
    """Hvor stor del av elementet som ligger innenfor den første skjermen (0–1), og boksen i sidekoordinater."""
    boks = side.locator(velger).bounding_box()
    hoyde = side.viewport_size["height"]
    synlig = max(0.0, min(boks["y"] + boks["height"], hoyde) - max(boks["y"], 0.0))
    return synlig / boks["height"], boks


def ingen_overlapp(side, velger):
    """Midtpunktet i elementet treffer elementet selv, så ingenting ligger oppå det."""
    return side.evaluate(
        "(v) => { const e = document.querySelector(v); const r = e.getBoundingClientRect();"
        " const t = document.elementFromPoint(r.left + r.width / 2, Math.min(r.top + r.height / 2, innerHeight - 1));"
        " return !!t && e.contains(t); }", velger)


@pytest.mark.parametrize(("bredde", "hoyde"), [*FORMATER, *KORTE_MOBILER])
def test_ferskt_besok_har_hele_tekstfeltet_i_forste_skjerm(lag_side, bredde, hoyde):
    side = lag_side(bredde=bredde, hoyde=hoyde)
    andel, boks = synlig_andel(side, "#onsker")
    assert andel == 1, f"#onsker går fra {boks['y']:.0f} til {boks['y'] + boks['height']:.0f} px, skjermen er {hoyde} px"
    assert ingen_overlapp(side, "#onsker")
    bilde(side, f"forste-skjerm-ferskt-{bredde}")


@pytest.mark.parametrize(("bredde", "hoyde"), [
    (1280, 800),
    pytest.param(390, 844, marks=pytest.mark.xfail(strict=False, reason="kravet sier «helst» også knappen; på mobil ligger "
                                                  "innstillingene mellom tekstfeltet og knappen (se meldingen)")),
])
def test_ki_knappen_er_helst_ogsa_i_forste_skjerm(lag_side, bredde, hoyde):
    side = lag_side(bredde=bredde, hoyde=hoyde)
    andel, boks = synlig_andel(side, "#knapp-ki")
    assert andel == 1, f"#knapp-ki går ned til {boks['y'] + boks['height']:.0f} px, skjermen er {hoyde} px"
    assert ingen_overlapp(side, "#knapp-ki")


@pytest.mark.parametrize(("bredde", "hoyde"), FORMATER)
def test_med_lagret_filter_er_minst_80_prosent_av_tekstfeltet_i_forste_skjerm(lag_side, bredde, hoyde):
    side = lag_side(bredde=bredde, hoyde=hoyde, lagret=TYPISK_FILTER)
    expect(side.locator("#lagret-filter")).to_be_visible()
    expect(side.locator("#lagret-chips .chip")).not_to_have_count(0)
    andel, boks = synlig_andel(side, "#onsker")
    assert andel >= 0.8, (f"bare {andel:.0%} av #onsker er synlig (y {boks['y']:.0f}–{boks['y'] + boks['height']:.0f} "
                          f"av {hoyde} px); det lagrede kortet er {side.locator('#lagret-filter').bounding_box()['height']:.0f} px høyt")
    bilde(side, f"forste-skjerm-lagret-{bredde}")


@pytest.mark.parametrize(("bredde", "hoyde"), FORMATER)
def test_selv_et_stort_lagret_filter_lar_tekstfeltet_starte_i_forste_skjerm(lag_side, bredde, hoyde):
    side = lag_side(bredde=bredde, hoyde=hoyde, lagret=RIKT_FILTER)
    expect(side.locator("#lagret-chips .chip")).to_have_count(14)
    _, boks = synlig_andel(side, "#onsker")
    assert boks["y"] < hoyde, f"tekstfeltet starter først på {boks['y']:.0f} px, skjermen er {hoyde} px"
    bilde(side, f"forste-skjerm-stort-filter-{bredde}")


def rull_sideveis_feil(side):
    return side.evaluate(
        """() => {
          const bredde = document.documentElement.clientWidth;
          const rot = document.documentElement.scrollWidth, kropp = document.body.scrollWidth;
          if (rot <= bredde && kropp <= bredde) return null;
          // Det som ligger i en egen rullbar beholder (som brikkene i det lagrede filteret) gir ikke sidelengs rulling.
          const klippet = (e) => { for (let p = e.parentElement; p && p !== document.body; p = p.parentElement) {
            if (getComputedStyle(p).overflowX !== 'visible' && p.getBoundingClientRect().right <= bredde + 0.5) return true; }
            return false; };
          const ut = [...document.querySelectorAll('body *')].filter((e) => e.getBoundingClientRect().right > bredde + 0.5 && !klippet(e))
            .slice(0, 6).map((e) => e.localName + (e.id ? '#' + e.id : '') + '.' + [...e.classList].join('.') + ' ' + Math.round(e.getBoundingClientRect().right));
          return { bredde, rot, kropp, ut };
        }""")


def uten_sideveis_rulling(side, tilstand):
    feil = []
    for bredde in BREDDER:
        side.set_viewport_size({"width": bredde, "height": 800})
        side.evaluate("() => new Promise((ok) => requestAnimationFrame(() => requestAnimationFrame(ok)))")
        funn = rull_sideveis_feil(side)
        if funn:
            feil.append(f"{tilstand} ved {bredde} px: {funn}")
    return feil


def test_ingen_sidelengs_rulling_ved_320_344_390_og_1280_px(lag_side):
    side = lag_side(lagret=RIKT_FILTER)
    feil = uten_sideveis_rulling(side, "forside med stort lagret filter")

    # Alle utvidbare deler åpnet: eksempler, veiledning, avanserte valg og tilleggsinformasjon.
    til_regler(side)
    side.evaluate("() => document.querySelectorAll('details').forEach((d) => { d.open = true; })")
    feil += uten_sideveis_rulling(side, "«Velg selv» med alt åpnet")
    finn_middager(side)
    side.evaluate("() => document.querySelectorAll('details').forEach((d) => { d.open = true; })")
    feil += uten_sideveis_rulling(side, "resultat fra reglene med alt åpnet")

    # Utviklerpanelet med lang JSON i begge retninger.
    side.locator("#fane-ki").click()
    apne_utvikler(side)
    ki_klikk(side, "Tre middager. Ingen svin, gjerne pasta. " + "Veldig lang ønsketekst uten mellomrom: " + "x" * 160)
    expect(side.locator("#utvikler-logg .logg-total")).to_have_count(1)
    for sammendrag in side.locator("#utvikler-logg .logg-json > summary").all():
        sammendrag.click()
    expect(side.locator("#utvikler-logg .logg-json-innhold").first).to_be_visible()
    side.evaluate("() => document.querySelectorAll('details').forEach((d) => { d.open = true; })")
    feil += uten_sideveis_rulling(side, "KI-resultat med utviklerpanelet og all JSON åpnet")
    assert not feil, "\n".join(feil)


def test_ingen_sidelengs_rulling_med_feilmeldinger(lag_side):
    side = lag_side(tillat_status=(429,))
    mock_velg_ki(side, {"feil": "Gratiskvoten på 3 KI-valg for 2026-W46 er brukt opp. Prøv igjen neste uke, "
                                "eller bruk «Velg selv», som alltid er gratis. " + "Detaljer: " + "y" * 200}, status=429)
    apne_utvikler(side)
    side.locator("#onsker").fill("Noe godt")
    side.locator("#knapp-ki").click()
    expect(side.locator("#melding")).to_be_visible()
    expect(side.locator("#utvikler-logg .logg-feil")).to_have_count(1)
    feil = uten_sideveis_rulling(side, "feilmelding med utviklerpanelet")
    assert not feil, "\n".join(feil)


def kontroller(side, tilstand, tema, nokkel, samling):
    """Måler alle synlige tekster og legger funnene i ``samling``; testen feiler først etter alle tilstandene."""
    m = mal(side, nokkel)
    if m["tema"] != tema:
        samling.append(f"[{tilstand}] siden har tema {m['tema']!r}, ventet {tema!r}")
    mangler = [velger for velger, antall in m["dekning"].items() if not antall]
    if mangler:
        samling.append(f"[{tilstand}] ingen synlig tekst ble målt for {mangler}: tilstanden er feil, eller klassen mangler")
    if m["feil"]:
        samling.append(f"[{tilstand}] {tema}: {len(m['feil'])} av {m['antall']} tekster under 4,5:1\n{beskriv(m)}")
    return m


def lag_tema_side(lag_side, tema, **valg):
    side = lag_side(farge=tema, **valg)
    assert side.evaluate("() => document.documentElement.dataset.theme") == tema
    return side


@pytest.mark.parametrize("tema", TEMAER)
def test_kontrast_forside_og_tomt_utviklerpanel(lag_side, tema):
    side = lag_tema_side(lag_side, tema)
    expect(side.locator("#kvote")).to_contain_text("gratis")
    samling = []
    kontroller(side, "forside", tema, FORSIDE, samling)
    apne_utvikler(side)
    kontroller(side, "tomt utviklerpanel", tema, UTVIKLER_TOMT, samling)
    bilde(side, f"utviklerpanel-tomt-{tema}")
    assert not samling, "\n".join(samling)


@pytest.mark.parametrize("tema", TEMAER)
def test_kontrast_lagret_filter_og_velg_selv(lag_side, tema):
    side = lag_tema_side(lag_side, tema, lagret=RIKT_FILTER)
    expect(side.locator("#lagret-chips .chip")).to_have_count(14)
    samling = []
    kontroller(side, "forside med lagret filter", tema, [*FORSIDE, *LAGRET], samling)
    bilde(side, f"forside-lagret-{tema}")
    til_regler(side)
    side.locator(".utvidet > summary").click()
    side.locator("#lagre").click()
    expect(side.locator("#lagringsstatus")).to_contain_text("lagret")
    kontroller(side, "Velg selv med avansert åpnet", tema, MANUELL, samling)
    bilde(side, f"velg-selv-{tema}")
    side.once("dialog", lambda dialog: dialog.accept())
    side.locator("#slett").click()
    expect(side.locator("#lagret-filter")).to_be_hidden()
    finn_middager(side)
    side.locator(".resultatdetaljer > summary").first.click()
    kontroller(side, "resultat fra reglene", tema, RESULTAT, samling)
    assert not samling, "\n".join(samling)


@pytest.mark.parametrize("tema", TEMAER)
def test_kontrast_ki_resultat_og_utviklerlogg(lag_side, tema):
    side = lag_tema_side(lag_side, tema)
    apne_utvikler(side)
    ki_klikk(side)
    expect(side.locator("#utvikler-logg .logg-total")).to_have_count(1)
    for sammendrag in side.locator("#utvikler-logg .logg-json > summary").all():
        sammendrag.click()
    side.locator(".resultatdetaljer > summary").first.click()
    samling = []
    kontroller(side, "KI-resultat og logg", tema, [*RESULTAT, *KI_RESULTAT, *LOGG, *UTVIKLER_TOMT[:2]], samling)
    bilde(side, f"ki-resultat-{tema}")
    assert not samling, "\n".join(samling)


@pytest.mark.parametrize("tema", TEMAER)
def test_kontrast_advarsler_og_feilmeldinger(lag_side, nettsted, tema):
    side = lag_tema_side(lag_side, tema, tillat_status=(429,))
    kropper = mock_velg_ki(side, lambda kropp: {
        **ki_svar(nettsted, kropp, filter_={
            "profil": {**lagret_filter()["profil"], "unnga_protein": ["svin"]}, "oppsummering": ["Ingen svin"],
            "advarsler": ["Teksten har ønsker som ikke sikkert kan lagres som faste valg."], "tomt": False},
            logg=[modellkall("tolk", "Tolker ønskene dine", 1830, 213)]),
        "advarsler": ["Bare 3 av 5 ønskede middager passet."]})
    apne_utvikler(side)
    ki_klikk(side)
    assert kropper
    samling = []
    kontroller(side, "advarsler", tema, [".advarsel", ".filter-info h3", ".chip-unnga"], samling)

    side.unroute("**/api/velg-ki")
    mock_velg_ki(side, {"feil": "Gratiskvoten på 3 KI-valg for 2026-W46 er brukt opp. Prøv igjen neste uke, eller bruk "
                                "«Velg selv», som alltid er gratis."}, status=429)
    side.locator("#onsker").fill("Noe helt annet")
    side.locator("#knapp-ki").click()
    expect(side.locator("#melding")).to_be_visible()
    expect(side.locator("#utvikler-logg .logg-feil")).to_have_count(1)
    kontroller(side, "feilmelding", tema, ["#melding", ".logg-feil .logg-tekst"], samling)
    bilde(side, f"feilmelding-{tema}")
    assert not samling, "\n".join(samling)


def test_scouttheme_i_adressen_velger_temaet_uansett_nettleserinnstilling(lag_side):
    side = lag_side(farge="light", sok="?scoutTheme=dark")
    assert side.evaluate("() => document.documentElement.dataset.theme") == "dark"
    expect(side.locator("#kvote")).to_contain_text("gratis")
    samling = []
    kontroller(side, "forside med ?scoutTheme=dark", "dark", FORSIDE[:12], samling)
    assert not samling, "\n".join(samling)
