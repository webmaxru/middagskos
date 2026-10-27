"""Tekstbasert klassifisering av retter: protein, tilbehør, rettstype og stikkord.

Leverandørene bruker ulike felt, så vi utleder egenskapene fra rettens navn,
undertittel og (når de finnes) ingrediensliste. Reglene er enkle nøkkelord
som er lette å lese og utvide. Hver beslutning får en kort forklaring, slik at
utdata kan si *hvorfor* en rett regnes som f.eks. storfe.
"""

from __future__ import annotations

import re
import unicodedata

from middagskos.modell import Rett

# Nøkkelord per protein. Hvilket protein som «vinner» avgjøres av hvor tidlig i navnet
# ordet står (hovedingrediensen nevnes som regel først: «Fiskeboller … toppet med reker»).
PROTEIN_NOKKELORD: list[tuple[str, list[str]]] = [
    ("laks", ["laks", "laksefilet"]),
    ("torsk", ["torsk", "skrei", "bacalao", "klippfisk"]),
    ("blaaskjell", ["blåskjell", "blaskjell"]),
    ("reker", ["reke", "reker", "scampi", "kongereke", "kongereker"]),
    ("annen_fisk", ["sei", "hyse", "lysing", "ørret", "kveite", "steinbit", "makrell", "tunfisk",
                    "fiskekake", "fiskekaker", "fiskeburger", "fiskegrateng", "fiskebolle", "fiskeboller",
                    "fish", "lyr", "lyrfilet", "seifilet", "hysefilet", "tempurasei", "uer", "rødspette",
                    "pangasius"]),
    ("annen_sjomat", ["kamskjell", "blekksprut", "krabbe", "hummer", "skalldyr"]),
    ("vilt", ["elg", "hjort", "villhjort", "reinsdyr", "rådyr", "vilt", "villsvin"]),
    ("lam", ["lam", "lammekjøtt", "lammeskank", "fårikål"]),
    ("kylling", ["kylling", "chicken", "kalkun", "and", "andebryst", "anderagu", "andelår", "fjærfe", "høne"]),
    ("storfe", ["storfe", "okse", "biff", "entrecote", "ytrefilet", "indrefilet", "flankstek",
                "biffstrimler", "storfestrimler", "hakkebiff", "hakkebøf", "roastbeef", "brisket",
                "oksekjøtt", "angus", "birria"]),
    ("svin", ["svin", "svine", "bacon", "pølse", "pølser", "skinke", "salsiccia", "chorizo",
              "pepperoni", "pulled pork", "ribbe", "koteletter", "kotelett", "nakkekoteletter",
              "flesk", "spekeskinke", "prosciutto", "carnitas", "pancetta", "guanciale", "nduja"]),
    ("vegetar", ["vegetar", "vegetarbiter", "vegansk", "tofu", "halloumi", "falafel", "falafler",
                 "linser", "kikerter", "bønneburger", "quorn", "soyabiter", "paneer"]),
]

# Generelle ord som bare brukes hvis ingen mer spesifikke treff finnes
# («Hjemmelaget fiskesuppe med laks» er laks, ikke «annen fisk»).
PROTEIN_GENERELLE: list[tuple[str, list[str]]] = [
    ("annen_fisk", ["fisk", "fiskesuppe", "fiskegryte"]),
]

# Kjøttdeig uten dyreslag: vi antar storfe, men sier det tydelig i forklaringen.
KJOTTDEIG_UTEN_DYRESLAG = ["kjøttdeig", "kjøttboller", "frikadeller", "sloppy joe", "kjøttsaus"]

# Leverandørenes egne kategorier (Godtlevert: mainIngredient).
LEVERANDOR_KATEGORI = {
    "storfe": "storfe", "svin": "svin", "fugl": "kylling", "kylling": "kylling",
    "vilt": "vilt", "lam": "lam", "vegetar": "vegetar", "fisk": "annen_fisk",
    "skalldyr": "annen_sjomat",
}

TILBEHOR_NOKKELORD: list[tuple[str, list[str]]] = [
    ("potet", ["potet", "poteter", "potetmos", "potetstappe", "potetstaver", "pommes", "frites",
               "båtpoteter", "hasselback", "rösti", "potetgull", "småpoteter", "ovnspoteter",
               "potetsalat", "potetbåter", "mandelpoteter", "kokte poteter", "rosmarinpoteter"]),
    ("søtpotet", ["søtpotet", "batat"]),
    ("ris", ["ris", "jasminris", "basmatiris", "basmati", "risotto", "sushiris", "fullkornsris",
             "villris", "svart ris", "kokosris", "ingefærris", "risnudler"]),
    ("ratatouille", ["ratatouille"]),
    ("pasta", ["pasta", "spaghetti", "spagetti", "linguine", "penne", "tagliatelle", "fusilli",
               "rigatoni", "tortelloni", "tortellini", "ravioli", "lasagne", "orzo", "gnocchi",
               "farfalle", "pappardelle", "makaroni", "conchiglie", "fettuccine", "mafaldine"]),
    ("nudler", ["nudler", "udon", "ramen", "soba", "eggnudler"]),
    ("bulgur", ["bulgur"]),
    ("couscous", ["couscous", "kuskus"]),
    ("quinoa", ["quinoa"]),
    ("brød", ["brød", "bagett", "baguette", "bagetter", "focaccia", "naan", "pita", "ciabatta",
              "hamburgerbrød", "briochebrød", "brioche", "lefse", "flatbrød", "rundstykke"]),
    ("tortilla", ["tortilla", "tortillas", "wrap", "taco", "tacolefser", "lefser", "quesadilla"]),
    ("puré", ["puré", "pure", "mos"]),
    ("rotgrønnsaker", ["rotgrønnsaker", "rotfrukter", "pastinakk", "sellerirot", "kålrot"]),
]

RETTSTYPE_NOKKELORD: list[tuple[str, list[str]]] = [
    ("pasta", TILBEHOR_NOKKELORD[4][1]),
    ("lasagne", ["lasagne"]),
    ("bolognese", ["bolognese"]),
    ("burger", ["burger", "hamburger"]),
    ("taco", ["taco", "tacos", "burrito", "fajita", "fajitas", "quesadilla", "nachos", "enchilada"]),
    ("karbonader", ["karbonade", "karbonader", "kjøttkake", "kjøttkaker", "hakkebiff", "hakkebøf",
                    "pannebiff", "biffer", "kjøttboller", "frikadeller", "medisterkaker",
                    "kebabbiffer", "fiskekaker", "laksekaker"]),
    ("suppe", ["suppe", "chowder", "bisque"]),
    ("gryte", ["gryte", "stuing", "curry", "karri", "chili con carne", "dahl", "tikka masala", "gulasj"]),
    ("wok", ["wok", "wokket", "wokkede", "stir-fry"]),
    ("wrap", ["wrap"]),
    ("pizza", ["pizza", "flatbread"]),
    ("bowl", ["bowl", "poke"]),
    ("grateng", ["grateng", "gratinert", "ovnsform", "pastaform"]),
]

# Panering i navnet (inkl. schnitzel og tempura) …
PANERING = ["panert", "panering", "panko", "sprøpanert", "kokospanert", "sesampanert", "schnitzel",
            "tempura", "griljert"]
# … men i ingredienslisten teller bare ord som betyr panering, ikke «panko» alene
# (brukes ofte som topping eller bindemiddel i kjøttboller).
PANERING_INGREDIENS = ["panert", "panering", "paneringsmel", "griljermel"]
KJOTTDEIG = ["kjøttdeig", "karbonadedeig", "kjottdeig", "bolognese", "hakkebiff", "hakkebøf",
             "karbonade", "karbonader", "kjøttkake", "kjøttkaker", "kjøttboller", "frikadeller",
             "pannebiff", "kjøttsaus"]
FERDIGLAGET = ["ferdiglaget", "ferdig laget", "nesten ferdig"]


# Korte nøkkelord som likevel kan stå først/sist i sammensatte ord («elgburger», «hjortekarbonader»).
KORTE_PREFIKS = {"elg"}


def normaliser(tekst: str) -> str:
    tekst = unicodedata.normalize("NFC", tekst or "").lower()
    return re.sub(r"[^\wæøåé\- ]+", " ", tekst)


def _ord_treff(tekst: str, nokkelord: str) -> bool:
    """Treff på hele ord eller som starten/slutten av et sammensatt ord.

    Norske sammensetninger («laksefilet», «storfekjøttdeig», «svinenakke») gjør at vi
    godtar treff som prefiks eller suffiks i et ord, men ikke midt inne i et annet ord
    for svært korte nøkkelord (f.eks. «ris» skal ikke treffe «pris»).
    """
    if " " in nokkelord:
        return nokkelord in tekst
    for ord_ in tekst.split():
        if ord_ == nokkelord:
            return True
        if len(nokkelord) >= 6 and nokkelord in ord_:
            return True
        if (len(nokkelord) >= 4 or nokkelord in KORTE_PREFIKS) and (
            ord_.startswith(nokkelord) or ord_.endswith(nokkelord)
        ):
            return True
        if len(nokkelord) < 4 and ord_.endswith(nokkelord) and nokkelord in ("ris",) and ord_ not in (
            "pris", "kris", "paris", "iris", "tamaris"
        ):
            return True
    return False


def finn(tekst: str, ordliste: list[str]) -> str | None:
    for nokkelord in ordliste:
        if _ord_treff(tekst, nokkelord):
            return nokkelord
    return None


def _posisjon(tekst: str, nokkelord: str) -> tuple[int, int] | None:
    """(ordnummer, tegnposisjon i ordet) for første treff, ellers ``None``.

    Tegnposisjonen avgjør når ett sammensatt ord treffer flere proteiner: i
    «svinebiff» er dyret forleddet («svine-»), så svin vinner over «biff».
    """
    if " " in nokkelord:
        i = tekst.find(nokkelord)
        return None if i < 0 else (len(tekst[:i].split()), 0)
    for posisjon, ord_ in enumerate(tekst.split()):
        if _ord_treff(ord_, nokkelord):
            return posisjon, max(ord_.find(nokkelord), 0)
    return None


def _tidligste(tekst: str, tabell: list[tuple[str, list[str]]]) -> tuple[str, str] | None:
    beste = None
    for protein, ordliste in tabell:
        for nokkelord in ordliste:
            posisjon = _posisjon(tekst, nokkelord)
            if posisjon is not None and (beste is None or posisjon < beste[0]):
                beste = (posisjon, protein, nokkelord)
    return (beste[1], beste[2]) if beste else None


def finn_protein(tekst: str) -> tuple[str, str] | None:
    """Proteinet som nevnes tidligst i teksten; generelle ord («fisk») kun som reserve."""
    return _tidligste(tekst, PROTEIN_NOKKELORD) or _tidligste(tekst, PROTEIN_GENERELLE)


def klassifiser(rett: Rett) -> Rett:
    """Fyller ut hovedprotein, tilbehør, rettstyper og stikkord på en rett (på stedet)."""
    navnetekst = normaliser(f"{rett.navn} {rett.undertittel}")
    ingredienstekst = normaliser(" , ".join(rett.ingredienser))
    alt = f"{navnetekst} {ingredienstekst}"

    # --- Hovedprotein: navnet først, så ingredienser, så leverandørens kategori.
    protein = finn_protein(navnetekst)
    if protein:
        rett.hovedprotein, ord_ = protein
        rett.protein_forklaring = f"navnet nevner «{ord_}»"
    else:
        kategori = LEVERANDOR_KATEGORI.get(normaliser(rett.leverandor_kategori).strip())
        protein = finn_protein(ingredienstekst)
        if kategori and kategori not in ("annen_fisk", "annen_sjomat"):
            rett.hovedprotein = kategori
            rett.protein_forklaring = f"leverandørens kategori «{rett.leverandor_kategori}»"
        elif protein:
            rett.hovedprotein, ord_ = protein
            rett.protein_forklaring = f"ingredienslisten inneholder «{ord_}»"
        elif kategori:
            rett.hovedprotein = kategori
            rett.protein_forklaring = f"leverandørens kategori «{rett.leverandor_kategori}»"
        elif "vegetar" in [normaliser(s).strip() for s in rett.leverandor_stikkord]:
            rett.hovedprotein = "vegetar"
            rett.protein_forklaring = "leverandøren merker retten som vegetar"
    if rett.hovedprotein == "ukjent":
        ord_ = finn(navnetekst, KJOTTDEIG_UTEN_DYRESLAG)
        if ord_:
            rett.hovedprotein = "storfe"
            rett.protein_forklaring = f"«{ord_}» uten oppgitt dyreslag – antatt storfe (ikke sikkert)"
            rett.merknader.append("dyreslag i kjøttdeigen er ikke oppgitt")
    # Leverandøren sier vegetar, men vi fant ikke noe kjøtt i navnet → stol på leverandøren.
    if rett.hovedprotein == "ukjent" and normaliser(rett.leverandor_kategori).strip() == "vegetar":
        rett.hovedprotein = "vegetar"

    # --- Tilbehør (fra navn og ingredienser).
    tilbehor = []
    for navn, ordliste in TILBEHOR_NOKKELORD:
        if finn(alt, ordliste):
            tilbehor.append(navn)
    if "søtpotet" in tilbehor and "potet" in tilbehor and not finn(
        alt.replace("søtpoteter", " ").replace("søtpotet", " "), TILBEHOR_NOKKELORD[0][1]
    ):
        tilbehor.remove("potet")  # «søtpotet» skal ikke telle som vanlig potet
    rett.tilbehor = tilbehor

    # --- Rettstyper (kun fra navnet – ingredienser gir for mange falske treff).
    rett.rettstyper = [navn for navn, ordliste in RETTSTYPE_NOKKELORD if finn(navnetekst, ordliste)]
    if "lasagne" in rett.rettstyper or "bolognese" in rett.rettstyper:
        if "pasta" not in rett.rettstyper:
            rett.rettstyper.insert(0, "pasta")

    # --- Stikkord.
    stikkord = set(rett.stikkord)
    if finn(navnetekst, PANERING) or finn(ingredienstekst, PANERING_INGREDIENS):
        stikkord.add("panert")
    if finn(alt, KJOTTDEIG) or (finn(navnetekst, ["burger", "taco"]) and "kjøttdeig" in ingredienstekst):
        stikkord.add("kjottdeig")
    if "burger" in rett.rettstyper and rett.hovedprotein in ("storfe", "svin", "vilt", "lam"):
        # Kjøttburgere er laget av kjøttdeig selv om ordet ikke står i navnet.
        stikkord.add("kjottdeig")
    if (rett.hovedprotein == "laks" and _er_laksefilet(navnetekst, ingredienstekst)
            and not {"suppe", "karbonader"} & set(rett.rettstyper)):
        stikkord.add("laksefilet")
    if finn(navnetekst, FERDIGLAGET):
        stikkord.add("ferdiglaget")
    if rett.hovedprotein != "svin" and finn(ingredienstekst, ["inneholder svin", "svin"]):
        stikkord.add("inneholder_svin")
        if "inneholder svin" not in "; ".join(rett.merknader):
            rett.merknader.append("en ingrediens inneholder svin")
    rett.stikkord = sorted(stikkord)
    return rett


def _er_laksefilet(navnetekst: str, ingredienstekst: str) -> bool:
    if "laksefilet" in ingredienstekst or "laksefilet" in navnetekst:
        return True
    if ingredienstekst.strip():
        # Har vi ingredienser uten «laksefilet», er det trolig laksekaker, suppe o.l.
        return False
    # Uten ingrediensliste (HelloFresh før oppskriften publiseres): bruk navnet.
    return not finn(navnetekst, ["laksekake", "laksekaker", "suppe", "røkelaks", "burger", "kaker",
                                 "laksepudding", "gravlaks", "pasta"])
