"""Næringsberegning fra ingredienser via Matvaretabellen.

Matvaretabellen (https://www.matvaretabellen.no, Mattilsynet) er den offisielle norske
matvaretabellen. Hele tabellen er åpne data via API-et (``/api/nb/foods.json``) og kan
mellomlagres fritt; Mattilsynet ber om at Matvaretabellen oppgis som kilde.

Vi lagrer et kompakt uttrekk (næring per 100 g + gram per dl/stk) i
``middagskos/data/matvaretabellen.json`` slik at beregningen virker uten nett.
``middagskos matvaretabellen`` laster ned tabellen på nytt (oppdateres årlig om høsten).

Beregningen er bevisst enkel og forklarbar:

1. Ingrediensnavnet normaliseres og slås opp i en håndlaget synonymliste
   (``ALIAS``: «kyllinglårfilet» → «Kylling, lår …, uten skinn, rå»). Nøkkelord matcher
   hele ord, eller som begynnelse/slutt av sammensatte ord («basmatiris» → «ris»).
2. Mengden regnes om til gram (g, kg, ml, dl, l, ss, ts, stk, fedd, boks, pakke …), med
   matvarens egen vekt per dl/stk fra Matvaretabellen når den finnes.
3. Summen deles på antall porsjoner. ``dekning`` = andelen ingredienslinjer vi klarte å
   regne med. Under ``MIN_DEKNING`` lagres ingen beregnet verdi.

Resultatet merkes alltid ``kilde = "beregnet"`` – det er et anslag, ikke leverandørens tall.
"""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

API_URL = "https://www.matvaretabellen.no/api/nb/foods.json"
KILDE = "Matvaretabellen (Mattilsynet), matvaretabellen.no"
DATAFIL = Path(__file__).resolve().parent / "data" / "matvaretabellen.json"
MIN_DEKNING = 0.6        # minst 60 % av ingredienslinjene må være regnet med …
MIN_DEKNING_VEKT = 0.85  # … og minst 85 % av vekten vi kjenner (en manglende hovedingrediens stopper)

NAERINGSSTOFFER = {  # Matvaretabellens nutrientId → vårt navn (per 100 g)
    "Protein": "protein", "Fett": "fett", "Karbo": "karbohydrater", "Fiber": "fiber", "NaCl": "salt",
}

# Nøkkelord (normalisert: små bokstaver, æøå → ae/o/a) → eksakt matvarenavn i Matvaretabellen.
# Alle navnene er kontrollert mot tabellen 27.10.2026. Lengste nøkkelord vinner.
ALIAS: dict[str, str] = {
    "kyllinglarfilet": "Kylling, lår (overlår og lårklubbe), uten skinn, rå",
    "kyllinglar": "Kylling, lår (overlår og lårklubbe), med skinn, rå",
    "kyllingkjottdeig": "Kjøttdeig, kylling, 8 % fett, rå",
    "kyllingfilet": "Kylling, filet, uten skinn, rå",
    "kyllingbryst": "Kylling, filet, uten skinn, rå",
    "kylling": "Kylling, filet, uten skinn, rå",
    "kalkun": "Kalkun, bryst, filet, uten skinn, rå",
    "svinekjottdeig": "Kjøttdeig, svin, 9 % fett, rå",
    "lammekjottdeig": "Kjøttdeig, lam, 14 % fett, rå",
    "karbonadedeig": "Karbonadedeig, storfe, 4,5 % fett, rå",
    "kjottdeig": "Kjøttdeig, storfe, 14 % fett, med salt og vann, rå",
    "hamburger": "Hamburger, rå",
    "biffstrimler": "Storfe, indrefilet, rå",
    "entrecote": "Storfe, entrecôte, rå",
    "indrefilet": "Storfe, indrefilet, rå",
    "ytrefilet": "Storfe, ytrefilet, rå",
    "flatbiff": "Storfe, flatbiff, rå",
    "svinefilet": "Svin, indrefilet, rå",
    "svinemorbrad": "Svin, indrefilet, rå",
    "nakkekotelett": "Svin, nakkekoteletter, rå",
    "kotelett": "Svin, nakkekoteletter, rå",
    "bacon": "Svin, bacon, flesk, stekt",
    "pancetta": "Svin, bacon, flesk, stekt",
    "skinke": "Kokt skinke",
    "svin": "Svin, indrefilet, rå",
    "morbrad": "Storfe, mørbrad, rå",
    "biff": "Storfe, mørbrad, rå",
    "storfe": "Storfe, mørbrad, rå",
    "okse": "Storfe, mørbrad, rå",
    "lam": "Lam, flatbiff, rå",
    "elg": "Elg, høyrygg, rå",
    "hjort": "Hjort, stek, rå",
    "reinsdyr": "Reinsdyr, stek, rå",
    "laks": "Laks, oppdrett, rå",
    "orret": "Ørret, oppdrett, rå",
    "torsk": "Torsk, filet, kokt",
    "sei": "Sei, rå",
    "hyse": "Hyse, kolje, rå",
    "reker": "Reker, kokt",
    "scampi": "Reker, rå",
    "blaskjell": "Blåskjell, rå",
    "tunfisk": "Tunfisk, makrellstørje, rå",
    "egg": "Egg, rå",
    "basmatiris": "Ris, polert, basmatiris, tørr",
    "jasminris": "Ris, polert, jasminris, tørr",
    "risnudler": "Risnudler, tørr",
    "risottoris": "Ris, arborio, risottoris, tørr",
    "ris": "Ris, polert, langkornet, tørr",
    "bulgur": "Bulgurgryn, tørr",
    "couscous": "Couscous, tørr",
    "eggnudler": "Eggnudler, tørr",
    "nudler": "Nudler, hvete, uten egg, tørr",
    "pasta": "Pasta, fullkorn, tørr",
    "spaghetti": "Pasta, fullkorn, tørr",
    "linguine": "Pasta, fullkorn, tørr",
    "penne": "Pasta, fullkorn, tørr",
    "tagliatelle": "Pasta, fullkorn, tørr",
    "fusilli": "Pasta, fullkorn, tørr",
    "rigatoni": "Pasta, fullkorn, tørr",
    "orzo": "Pasta, fullkorn, tørr",
    "lasagneplate": "Pasta, fullkorn, tørr",
    "tortellini": "Pasta, fersk med ost, ravioli, rå",
    "sotpotet": "Søtpotet, rå",
    "potet": "Potet, høstpotet, rå",
    "tortilla": "Tortilla, wraps/burrito, hvetemel",
    "hamburgerbrod": "Hamburgerbrød, fint, kjøpt",
    "burgerbrod": "Hamburgerbrød, fint, kjøpt",
    "pitabrod": "Pitabrød, fint, kjøpt",
    "pizzabunn": "Pizzabunn, uten fyll",
    "brod": "Loff, fint brød (0-25 %), kjøpt",
    "hvitlok": "Hvitløk, rå",
    "sjalottlok": "Sjalottløk, rå",
    "varlok": "Vårløk, rå",
    "purre": "Purreløk, rå",
    "lok": "Løk, gul, norsk, rå",
    "cherrytomat": "Cherrytomat, importert, rå",
    "hakkede tomater": "Tomat, hermetisk",
    "tomatpure": "Tomatpuré",
    "soltorkede tomater": "Tomater, soltørkede, innlagte i olje, avrent",
    "tomat": "Tomat, norsk, rå",
    "paprika": "Paprika, rød, rå",
    "agurk": "Agurk, norsk, rå",
    "gulrot": "Gulrot, norsk, rå",
    "brokkoli": "Brokkoli, norsk, rå",
    "blomkal": "Blomkål, norsk, rå",
    "squash": "Squash, zucchini, rå",
    "aubergine": "Aubergine, rå",
    "spinat": "Spinat, rå",
    "isbergsalat": "Isbergsalat, issalat, rå",
    "hjertesalat": "Hjertesalat, rå",
    "salat": "Hjertesalat, rå",
    "ruccola": "Ruccolasalat, rå",
    "sjampinjong": "Sjampinjong, champignon, rå",
    "sopp": "Sjampinjong, champignon, rå",
    "mais": "Mais, norsk, rå",
    "erter": "Erter, grønne, hermetisk, avrent",
    "kidneybonner": "Kidneybønner, røde, hermetisk",
    "gronne bonner": "Aspargesbønner, rå",
    "aspargesbonner": "Aspargesbønner, rå",
    "hvite bonner": "Hvite bønner, store, hermetisk",
    "naan": "Pitabrød, fint, kjøpt",
    "bonner": "Svarte bønner, hermetisk",
    "kikerter": "Kikerter, kokt",
    "linser": "Linser, røde, tørre",
    "edamame": "Edamamebønner, soyabønner, fryst",
    "rodkal": "Rødkål, rå",
    "rosenkal": "Rosenkål, norsk, rå",
    "pak choi": "Pak-choi, bok choy, kål, rå",
    "sellerirot": "Sellerirot, rå",
    "stangselleri": "Stangselleri, rå",
    "fennikel": "Fennikel, rå",
    "asparges": "Asparges, rå",
    "avokado": "Avokado, rå",
    "mango": "Mango, rå",
    "sitronsaft": "Sitronsaft, flaske",
    "sitron": "Sitron, rå",
    "lime": "Lime, rå",
    "eple": "Eple, uspesifisert, rå",
    "appelsin": "Appelsin, rå",
    "ingefaer": "Ingefærrot, rå",
    "chili": "Chili, rød, rå",
    "matflote": "Matfløte, 18 % fett",
    "kremflote": "Kremfløte, 37 % fett",
    "flote": "Matfløte, 18 % fett",
    "creme fraiche": "Crème fraîche, 35 % fett",
    "seterromme": "Seterrømme, 35 % fett",
    "romme": "Lettrømme, 18 % fett",
    "kokosmelk": "Kokosmelk, hermetisk",
    "melk": "Helmelk, uspesifisert",
    "yoghurt": "Yoghurt, naturell",
    "smor": "Smør",
    "kesam": "Kvarg, 1 % fett, Kesam",
    "kremost": "Kremost, naturell",
    "mascarpone": "Mascarpone, kremost",
    "mozzarella": "Mozzarella, norsk",
    "parmesan": "Parmesan, Parmigiano Reggiano, ost",
    "feta": "Feta, ost med geitmelk",
    "cheddar": "Cheddar, gulost",
    "halloumi": "Halloumi, ost",
    "blamuggost": "Norzola, blåmuggost",
    "chevre": "Chevre, geitost, naturell",
    "revet ost": "Norvegia, gulost",
    "ost": "Norvegia, gulost",
    "olivenolje": "Olivenolje",
    "rapsolje": "Rapsolje",
    "sesamolje": "Sesamolje",
    "olje": "Rapsolje",
    "majones": "Majones, ekte",
    "pesto": "Pesto, grønn, kjøpt",
    "soyasaus": "Soyasaus",
    "hoisin": "Hoisinsaus, hjemmelaget",
    "tacokrydder": "Tacokrydder, kjøpt",
    "tacosaus": "Tacosaus",
    "salsa": "Tomatsalsa",
    "ketchup": "Ketchup, tomatketchup",
    "sennep": "Sennep",
    "eddik": "Eddik, 7 %",
    "sukker": "Sukker, hvitt",
    "honning": "Honning",
    "hvetemel": "Hvetemel, siktet",
    "maisstivelse": "Maisstivelse",
    "maizena": "Maisstivelse",
    "buljong": "Kjøttbuljong, tilberedt",
    "kraft": "Kjøttbuljong, tilberedt",
    "salt": "Salt, bordsalt",
    "peanotter": "Peanøtter",
    "cashewnotter": "Cashewnøtter",
    "sesamfro": "Sesamfrø, med skall",
    "valnotter": "Valnøtter",
    "mandler": "Mandler",
    "tyttebaersyltetoy": "Tyttebærsyltetøy",
    "tyttebaer": "Tyttebær, rå",
    "poteter": "Potet, høstpotet, rå",
    "koriander": "Koriander, rå",
    "persille": "Persille, norsk, rå",
    "dill": "Dill, rå",
    "gresslok": "Gressløk, rå",
    "gronnkal": "Grønnkål, rå",
    "rodbete": "Rødbete, norsk, rå",
    "rodbeter": "Rødbete, norsk, rå",
    "gulbeter": "Rødbete, norsk, rå",
    "pastinakk": "Pastinakk, rå",
    "reddik": "Reddik, norsk, rå",
    "lyr": "Lyr, rå",
    "lysing": "Hyse, kolje, rå",
    "fiskekake": "Fiskekaker, kjøpt",
    "chilisaus": "Chilisaus, søt",
    "miso": "Miso, fermentert soyabønnepasta",
    "grana padano": "Grana padano, ost",
    "grande": "Norvegia, gulost",
    "oregano": "Oregano, tørket",
    "aioli": "Majones, ekte",
    "kokoskrem": "Kokosmelk, hermetisk",
    "piadina": "Tortilla, wraps/burrito, hvetemel",
    "salsiccia": "Kjøttdeig, svin, 9 % fett, rå",
    "pak choy": "Pak-choi, bok choy, kål, rå",
    "fiskegrateng": "Fiskegrateng, kjøpt",
    "fiskeboller": "Fiskeboller, kjøpt",
    "bolognese": "Pasta med kjøttsaus, bolognese, fryst, kjøpt",
    "bechamel": "Hvit saus, hjemmelaget",
    "hvit saus": "Hvit saus, hjemmelaget",
    "kjottkaker": "Kjøttkaker, kjøpt",
    "karbonader": "Karbonader, okse, rå",
    "chorizo": "Chorizo, pølse",
    "polse": "Grillpølse",
    "falafel": "Falafel, kikertboller, kjøpt",
    "vegetardeig": "Plantebasert burger, soyaprotein",
    "plantebasert": "Plantebasert burger, soyaprotein",
    "wokblanding": "Wokblanding, klassisk",
    "salatblanding": "Hjertesalat, rå",
    "strobrod": "Kavring, søt, sukkerkavring",
    "panering": "Kavring, søt, sukkerkavring",
}
# Når mengden er et volum, er «buljong» ferdig buljong – ellers (pakke/pose) konsentrat/pulver.
ALIAS_PULVER = {"buljong": "Buljongpulver"}

# Ingredienser som regnes som «funnet» med null næring (vann, bakepapir, pepper som krydder).
NULL_NAERING = ("vann", "bakepapir", "isbiter", "pepper", "kvernet pepper", "svart pepper")

# Stekefett uten mengde («olje 0 ss») – se ``beregn``.
STEKEFETT = {"olje", "rapsolje", "olivenolje", "smor", "smor eller olje", "olje eller smor", "noytral olje"}

# Gram per enhet når mengden er oppgitt i volum/skjeer og matvaren ikke har egen dl-vekt.
ENHET_GRAM = {
    "g": 1, "gr": 1, "gram": 1, "kg": 1000, "ml": 1, "cl": 10, "dl": 100, "l": 1000, "liter": 1000,
    "ss": 15, "spiseskje": 15, "ts": 5, "teskje": 5, "krm": 1, "klype": 0.5,
}
VOLUM_ML = {"ml": 1, "cl": 10, "dl": 100, "l": 1000, "liter": 1000, "ss": 15, "spiseskje": 15, "ts": 5,
            "teskje": 5, "krm": 1}
STYKK = {"stk", "stykk", "fedd", "boks", "pakke", "pk", "pose", "beger", "bunt", "never", "neve", "skive",
         "skiver", "glass", "flaske", "porsjon", "porsjoner"}
# Vekt per stykk som brukes før Matvaretabellens egen «stk»-vekt (som for noen matvarer er
# en skive/bit, ikke hele grønnsaken). Nøkkelord som i ALIAS.
STK_GRAM_MATVARE = {
    "pizzabunn": 150, "tortilla": 40, "piadina": 60, "hamburgerbrod": 60, "burgerbrod": 60, "pitabrod": 70,
    "tomat": 100, "tomater": 100, "paprika": 150, "appelsin": 200, "gulrotter": 80, "poteter": 100, "lok": 100, "hjertesalat": 150, "isbergsalat": 400, "pak choi": 150,
    "pak choy": 150, "rodbete": 100, "rodbeter": 100, "gulbeter": 100, "pastinakk": 100, "gulrot": 80,
    "agurk": 300, "squash": 250, "aubergine": 250, "brokkoli": 300, "blomkal": 600, "avokado": 150,
    "sitron": 100, "lime": 60, "eple": 150, "egg": 55, "potet": 100, "sotpotet": 300, "chili": 15,
    "vårløk": 15, "varlok": 15, "grana padano": 30, "mozzarella": 125, "halloumi": 200, "feta": 150,
}
# Standardvekter (gram) når Matvaretabellen ikke har «stk» for matvaren.
STYKK_GRAM = {"fedd": 5, "boks": 400, "bunt": 30, "never": 30, "neve": 30, "skive": 20, "skiver": 20,
              "glass": 350, "flaske": 250}
PAKKE_GRAM = {  # typiske pakningsstørrelser i matkasser
    "mozzarella": 125, "ruccola": 65, "salat": 100, "spinat": 100, "revet ost": 150, "ost": 150,
    "feta": 150, "romme": 180, "creme fraiche": 180, "flote": 250, "kokosmelk": 400, "tomat": 400,
    "bonner": 400, "kikerter": 400, "mais": 150, "bacon": 140, "tortilla": 320, "tacosaus": 230,
    "tomatsaus": 400, "pesto": 90, "nudler": 250, "pasta": 400, "ris": 300, "kesam": 250,
    # Små poser/pakker med smakstilsetninger (typisk 15–40 g i matkasser):
    "soyasaus": 30, "sennep": 30, "eddik": 15, "honning": 20, "sesamfro": 10, "peanotter": 30,
    "majones": 40, "aioli": 40, "kokoskrem": 200, "hoisin": 40, "chilisaus": 40, "miso": 20,
    "buljong": 10, "grana padano": 40, "grande": 40, "sesamolje": 15, "tyttebaer": 50,
    "kremost": 125, "creme fraiche": 180, "tacokrydder": 25, "krydder": 5, "oregano": 3,
    "naan": 260,
}


def normaliser(tekst: str) -> str:
    tekst = (tekst or "").lower().replace("æ", "ae").replace("ø", "o").replace("å", "a")
    tekst = unicodedata.normalize("NFKD", tekst).encode("ascii", "ignore").decode()
    tekst = re.sub(r"\([^)]*\)", " ", tekst)  # «(kan sløyfes)» o.l.
    return re.sub(r"[^a-z0-9%]+", " ", tekst).strip()


@dataclass
class Matvare:
    id: str
    navn: str
    per_100g: dict[str, float]
    kcal_100g: float
    gram_per_dl: float | None = None
    gram_per_stk: float | None = None


@dataclass
class Linje:
    navn: str
    mengde: float
    enhet: str
    gram: float | None = None
    matvare: str | None = None
    grunn: str = ""


@dataclass
class Beregning:
    naering: dict[str, float]
    dekning: float
    linjer: list[Linje] = field(default_factory=list)

    # Andel av kjent vekt (linjer i g/kg/ml …) som ble funnet; None hvis ingen vekt er kjent.
    dekning_vekt: float | None = None

    @property
    def godkjent(self) -> bool:
        if not self.naering or self.dekning < MIN_DEKNING:
            return False
        return self.dekning_vekt is None or self.dekning_vekt >= MIN_DEKNING_VEKT


def kompakt_fra_api(data: dict) -> dict:
    """Gjør Matvaretabellens fulle foods.json (≈14 MB) om til vårt kompakte format."""
    ut = []
    for f in data.get("foods") or []:
        per = {}
        for c in f.get("constituents") or []:
            navn = NAERINGSSTOFFER.get(c.get("nutrientId"))
            if navn and c.get("quantity") is not None:
                per[navn] = float(c["quantity"])
        porsjoner = {p.get("portionUnit"): p.get("quantity") for p in f.get("portions") or [] if p.get("unit") == "g"}
        ut.append({
            "id": f.get("foodId"), "navn": f.get("foodName"),
            "kcal": (f.get("calories") or {}).get("quantity"), **per,
            "g_dl": porsjoner.get("dl"), "g_stk": porsjoner.get("stk"),
        })
    return {"kilde": KILDE, "url": API_URL, "matvarer": ut}


class Matvaretabell:
    def __init__(self, data: dict):
        self.kilde = data.get("kilde", KILDE)
        self.etter_navn: dict[str, Matvare] = {}
        for m in data.get("matvarer") or []:
            if not m.get("navn") or m.get("kcal") is None:
                continue
            self.etter_navn[m["navn"]] = Matvare(
                id=str(m.get("id")), navn=m["navn"], kcal_100g=float(m["kcal"]),
                per_100g={k: float(m.get(k) or 0.0) for k in NAERINGSSTOFFER.values()},
                gram_per_dl=m.get("g_dl"), gram_per_stk=m.get("g_stk"),
            )
        # Lengste nøkkelord først, så «kyllinglarfilet» vinner over «kylling».
        self._alias = sorted(((k, v) for k, v in ALIAS.items() if v in self.etter_navn),
                             key=lambda kv: -len(kv[0]))

    @classmethod
    def last(cls, sti: str | Path | None = None) -> "Matvaretabell":
        with open(sti or DATAFIL, encoding="utf-8") as f:
            return cls(json.load(f))

    def finn(self, ingrediens: str) -> Matvare | None:
        tekst = normaliser(ingrediens)
        ord_ = tekst.split()
        for nokkel, matvarenavn in self._alias:
            if " " in nokkel:
                treff = nokkel in tekst
            else:
                treff = any(o == nokkel or (len(nokkel) >= 3 and o.endswith(nokkel))
                            or (len(nokkel) >= 4 and o.startswith(nokkel)) for o in ord_)
            if treff:
                return self.etter_navn[matvarenavn]
        return None

    def til_gram(self, ingrediens: str, mengde: float, enhet: str, matvare: Matvare | None) -> tuple[float | None, str]:
        e = normaliser(enhet).replace(" ", "")
        e = {"gram": "g", "stykk": "stk", "stk.": "stk", "pakker": "pakke", "bokser": "boks"}.get(e, e)
        if e in VOLUM_ML:
            ml = mengde * VOLUM_ML[e]
            if matvare and matvare.gram_per_dl:
                return ml * matvare.gram_per_dl / 100.0, ""
            return mengde * ENHET_GRAM[e], ""
        if e in ENHET_GRAM:
            return mengde * ENHET_GRAM[e], ""
        if e in STYKK or e == "":
            tekst = normaliser(ingrediens)
            m = re.search(r"(\d+(?:[.,]\d+)?)\s*(g|gr|gram|kg|ml|dl)\b", tekst)
            if m and e in ("pakke", "pk", "pose", "beger", "boks", "glass", "flaske"):
                vekt = float(m.group(1).replace(",", ".")) * {"kg": 1000, "dl": 100}.get(m.group(2), 1)
                return mengde * vekt, ""
            if e in ("stk", ""):
                ord_ = tekst.split()
                for nokkel, vekt in sorted(STK_GRAM_MATVARE.items(), key=lambda kv: -len(kv[0])):
                    if nokkel in tekst if " " in nokkel else any(o == nokkel or o.endswith(nokkel) for o in ord_):
                        return mengde * vekt, ""
                if matvare and matvare.gram_per_stk:
                    return mengde * matvare.gram_per_stk, ""
            if e in STYKK_GRAM:
                return mengde * STYKK_GRAM[e], ""
            if e in ("pakke", "pk", "pose", "beger"):
                for nokkel, vekt in sorted(PAKKE_GRAM.items(), key=lambda kv: -len(kv[0])):
                    if nokkel in tekst:
                        return mengde * vekt, "antatt pakningsstørrelse"
            return None, f"ukjent vekt for «{enhet or 'stk'}»"
        return None, f"ukjent enhet «{enhet}»"

    def beregn(self, mengder: list[dict]) -> Beregning:
        """Næring per porsjon fra ``[{"navn","mengde","enhet","porsjoner"}]``."""
        totalt = {k: 0.0 for k in ("kcal", *NAERINGSSTOFFER.values())}
        linjer, regnet, telt = [], 0, 0
        vekt_funnet, vekt_ukjent_matvare = 0.0, 0.0
        porsjoner = None
        for m in mengder:
            navn, mengde = str(m.get("navn") or ""), m.get("mengde")
            if not navn or mengde is None:
                continue
            mengde = float(mengde)
            porsjoner = porsjoner or int(m.get("porsjoner") or 0) or None
            linje = Linje(navn, mengde, str(m.get("enhet") or ""))
            linjer.append(linje)
            if mengde <= 0:
                # «olje 0 ss» = stekefett du har hjemme. Leverandørenes egne tall ser ut til å
                # regne det med, så vi antar 1 ss per 2 porsjoner (kontrollert mot Godtlevert).
                if normaliser(navn) in STEKEFETT and porsjoner:
                    mengde, linje.enhet = porsjoner / 2.0, "ss"
                    linje.grunn = "antatt stekefett: 1 ss per 2 porsjoner"
                else:
                    linje.grunn = "mengde 0 (valgfritt)"
                    continue
            telt += 1
            tekst = normaliser(navn)
            if any(tekst == n or tekst.startswith(n + " ") for n in NULL_NAERING):
                linje.grunn, linje.gram = "ingen næring", 0.0
                regnet += 1
                continue
            matvare = self.finn(navn)
            e = normaliser(linje.enhet).replace(" ", "")
            if matvare and e not in VOLUM_ML:
                for nokkel, pulver in ALIAS_PULVER.items():
                    if self.etter_navn.get(ALIAS.get(nokkel, "")) is matvare and pulver in self.etter_navn:
                        matvare = self.etter_navn[pulver]
            if not matvare:
                linje.grunn = "ikke funnet i Matvaretabellen"
                gram, _ = self.til_gram(navn, mengde, linje.enhet, None)
                if gram is not None and e in ENHET_GRAM:
                    vekt_ukjent_matvare += gram
                continue
            gram, grunn = self.til_gram(navn, mengde, linje.enhet, matvare)
            linje.matvare, linje.grunn = matvare.navn, grunn or linje.grunn
            if gram is None:
                continue
            linje.gram = gram
            vekt_funnet += gram
            regnet += 1
            totalt["kcal"] += matvare.kcal_100g * gram / 100.0
            for k, v in matvare.per_100g.items():
                totalt[k] += v * gram / 100.0
        dekning = regnet / telt if telt else 0.0
        kjent = vekt_funnet + vekt_ukjent_matvare
        dekning_vekt = round(vekt_funnet / kjent, 2) if kjent else None
        if not porsjoner or not regnet:
            return Beregning({}, dekning, linjer, dekning_vekt)
        naering = {k: round(v / porsjoner, 1 if k != "salt" else 2) for k, v in totalt.items()}
        return Beregning(naering, round(dekning, 2), linjer, dekning_vekt)


_standard: Matvaretabell | None = None


def standard_tabell() -> Matvaretabell | None:
    """Tabellen som følger med pakken (None hvis datafila mangler)."""
    global _standard
    if _standard is None and DATAFIL.exists():
        _standard = Matvaretabell.last()
    return _standard


def beregn_for_rett(rett, tabell: Matvaretabell | None = None) -> Beregning | None:
    """Fyller ``rett.naering`` med beregnet næring hvis leverandøren ikke oppga den.

    Returnerer beregningen (også når den ikke ble godkjent), eller None hvis det ikke var
    noe å beregne. Leverandørens egne tall overskrives aldri.
    """
    if rett.naering or not rett.ingrediens_mengder:
        return None
    tabell = tabell or standard_tabell()
    if tabell is None:
        return None
    b = tabell.beregn(rett.ingrediens_mengder)
    if b.godkjent:
        rett.naering = b.naering
        rett.naering_kilde = "beregnet"
        rett.naering_dekning = b.dekning
    return b


def last_ned(klient=None, sti: str | Path | None = None) -> Path:
    """Laster ned hele Matvaretabellen og skriver det kompakte uttrekket."""
    from middagskos.nett import HoefligKlient

    klient = klient or HoefligKlient(tidsavbrudd=120)
    data = kompakt_fra_api(klient.hent_json(API_URL))
    sti = Path(sti or DATAFIL)
    sti.parent.mkdir(parents=True, exist_ok=True)
    sti.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return sti
