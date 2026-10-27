"""Godtlevert (godtlevert.no) – henter ukemenyen fra Cheffelos GraphQL-API.

Funn (undersøkt 27.10.2026, se docs/API.md):

* Nettstedet er en Next.js-app som bruker RTK Query mot
  ``https://graph.cheffelo.com/graphql`` (Apollo, «persisted queries» via GET,
  med POST som reserve). Spørringene vi bruker krever ingen innlogging.
* ``pickAndMix(companyId, productTypeId, week, year, language)`` gir ukens
  Velg&Vrak-retter. Dette er nøyaktig de rettene den offentlige /menyen viser
  («Alle 150»), og innloggede «Min matkasse» bygger lista fra samme spørring
  (sortert etter personlige anbefalinger – ikke filtrert).
* Tillegg (pristillegg) ligger per porsjonsstørrelse: ``product.variations[]``
  der ``name`` slutter på ``_<porsjoner>`` → ``flexiblePriceV2.finalPrice`` i kr.
  Feltene ``finalPrice`` og attributtet ``price`` på variasjonen er 0 og
  villedende.
* ``recipesByIds`` gir ingredienslister for alle ukens retter i ett kall.
"""

from __future__ import annotations

import re
import unicodedata

from middagskos.klassifisering import klassifiser
from middagskos.leverandorer.base import Leverandor, Ukemeny
from middagskos.modell import Rett
from middagskos.uker import IsoUke

GRAPHQL_URL = "https://graph.cheffelo.com/graphql"
# Fra Godtleverts egne JavaScript-filer (konstanter i appen).
COMPANY_ID = "09ECD4F0-AE58-4539-8E8F-9275B1859A19"
PRODUKTTYPE_VELG_OG_VRAK = "cac333ea-ec15-4eea-9d8d-2b9ef60ec0c1"
SPRAAK = "no"
BASIS_URL = "https://www.godtlevert.no"
# Økes når spørringene får nye felt, så gamle bufrede svar (uten feltene) ikke brukes.
# v2 (27.10.2026): fett, fiber og salt per porsjon + ingrediensmengder.
BUFFERVERSJON = "v2"

# En slank versjon av appens egen pickAndMix-spørring: bare feltene vi bruker.
MENY_SPORRING = """
query pickAndMix($companyId: ID!, $productTypeId: ID!, $week: Int!, $year: Int!, $language: String!) {
  pickAndMix(week: $week, year: $year, companyId: $companyId, productTypeId: $productTypeId, language: $language) {
    week
    year
    productId
    recipes: recipeData {
      recipeId
      mainRecipeId
      recipeName
      recipeNameHeadline
      recipeNameSubheadline
      cookingTimeMin
      cookingTimeMax
      mainIngredient
      averageRating
      numberOfRatings
      images { isFeatured urls { size url } }
      taxonomies { taxonomyId name type }
      portions { size energyKcal nutritionFacts { recipeNutritionPerPortion { protein carbs fat carbsFiber salt } } }
    }
    product {
      productId
      name
      variations(week: $week, year: $year, sendFrontend: true) {
        variationId
        name
        sku
        flexiblePriceV2(week: $week, year: $year) { finalPrice regularPrice }
        attributes { name value }
      }
    }
  }
}
""".strip()

INGREDIENS_SPORRING = """
query recipesByIds($recipeIds: [Int]!, $language: String) {
  recipesByIds(recipeIds: $recipeIds, language: $language) {
    recipeId
    instructions { portions { size allergies { name showAllergy hasTraceOf } ingredientSections { ingredients { name amount ingredientAmountType isBasis } } } }
  }
}
""".strip()


def slug(tekst: str) -> str:
    """Lager URL-slug slik Godtlevert gjør: «Laks med røkt chili» → «laks-med-rokt-chili»."""
    tekst = tekst.lower().replace("æ", "ae").replace("ø", "o").replace("å", "a")
    tekst = unicodedata.normalize("NFKD", tekst).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", tekst).strip("-")


class Godtlevert(Leverandor):
    navn = "godtlevert"
    visningsnavn = "Godtlevert"
    # Undersøkt 27.10.2026: pickAndMix svarer også for gamle uker (testet 2023-W40, 2024-W02).
    tidligste_uke = "2024-W01"

    def _graphql(self, sporring: str, variabler: dict) -> dict:
        svar = self.klient.post_json(
            GRAPHQL_URL,
            {"query": sporring, "variables": variabler},
            headere={"apollographql-client-name": "middagskos", "apollo-require-preflight": "true"},
        )
        if svar.get("errors"):
            meldinger = "; ".join(str(e.get("message")) for e in svar["errors"])
            raise RuntimeError(f"Godtlevert-API svarte med feil: {meldinger}")
        return svar["data"]

    def hent_raa(self, uke: IsoUke) -> dict:
        meny = self.bufret(uke, f"meny-{BUFFERVERSJON}", lambda: self._graphql(MENY_SPORRING, {
            "companyId": COMPANY_ID, "productTypeId": PRODUKTTYPE_VELG_OG_VRAK,
            "week": uke.uke, "year": uke.aar, "language": SPRAAK,
        }))
        oppskrift_ider = sorted({
            r["recipeId"] for p in meny.get("pickAndMix") or [] for r in (p.get("recipes") or [])
        })
        ingredienser = {"recipesByIds": []}
        if oppskrift_ider:
            ingredienser = self.bufret(uke, f"ingredienser-{BUFFERVERSJON}", lambda: self._graphql(
                INGREDIENS_SPORRING, {"recipeIds": oppskrift_ider, "language": SPRAAK}
            ))
        return {"meny": meny, "ingredienser": ingredienser}

    def tolk(self, raa: dict, uke: IsoUke) -> Ukemeny:
        ingredienser, allergener, mengder = {}, {}, {}
        for oppskrift in (raa.get("ingredienser") or {}).get("recipesByIds") or []:
            navn, allergi = [], []
            porsjoner = (oppskrift.get("instructions") or {}).get("portions") or []
            mengder[oppskrift["recipeId"]] = self._mengder(porsjoner)
            for porsjon in porsjoner:
                for a in porsjon.get("allergies") or []:
                    if a.get("showAllergy") and not a.get("hasTraceOf") and a.get("name") not in allergi:
                        allergi.append(a["name"])
                for seksjon in porsjon.get("ingredientSections") or []:
                    for ingrediens in seksjon.get("ingredients") or []:
                        n = (ingrediens.get("name") or "").strip()
                        if n and n.lower() not in (x.lower() for x in navn):
                            navn.append(n)
            ingredienser[oppskrift["recipeId"]] = navn
            allergener[oppskrift["recipeId"]] = allergi

        retter = []
        for produkt in (raa.get("meny") or {}).get("pickAndMix") or []:
            oppskrifter = produkt.get("recipes") or []
            if not oppskrifter:
                continue  # samme regel som appen: produkter uten oppskrift vises ikke
            o = oppskrifter[0]
            rett = self._til_rett(produkt, o, ingredienser.get(o["recipeId"], []), uke)
            if o["recipeId"] in allergener:
                rett.allergener = allergener[o["recipeId"]]
                rett.allergener_kjent = True
            rett.ingrediens_mengder = mengder.get(o["recipeId"], [])
            retter.append(rett)
        return Ukemeny(self.navn, uke, retter, kilde=GRAPHQL_URL)

    @staticmethod
    def _mengder(porsjoner: list[dict]) -> list[dict]:
        """Ingrediensmengder for porsjonsstørrelsen nærmest 4 (``amount`` + ``ingredientAmountType``)."""
        def storrelse(p):
            try:
                return int(p.get("size") or 0)
            except (TypeError, ValueError):
                return 0
        kandidater = [p for p in porsjoner if storrelse(p) > 0]
        if not kandidater:
            return []
        valgt = min(kandidater, key=lambda p: abs(storrelse(p) - 4))
        ut = []
        for seksjon in valgt.get("ingredientSections") or []:
            for ing in seksjon.get("ingredients") or []:
                navn = (ing.get("name") or "").strip()
                if not navn or ing.get("amount") is None:
                    continue
                try:
                    mengde = float(str(ing["amount"]).replace(",", "."))
                except ValueError:
                    continue
                ut.append({"navn": navn, "mengde": mengde, "enhet": (ing.get("ingredientAmountType") or "").strip(),
                           "porsjoner": storrelse(valgt), "basis": bool(ing.get("isBasis"))})
        return ut

    def _til_rett(self, produkt: dict, o: dict, ingredienser: list[str], uke: IsoUke) -> Rett:
        tillegg: dict[int, float] = {}
        porsjoner: set[int] = set()
        for variasjon in (produkt.get("product") or {}).get("variations") or []:
            m = re.search(r"_(\d+)$", variasjon.get("name") or "")
            attributter = {a["name"]: a["value"] for a in variasjon.get("attributes") or []}
            storrelse = int(m.group(1)) if m else int(attributter.get("Portions", 0) or 0)
            if not storrelse:
                continue
            porsjoner.add(storrelse)
            pris = (variasjon.get("flexiblePriceV2") or {}).get("finalPrice")
            if pris is not None:
                tillegg[storrelse] = float(pris)
        for p in o.get("portions") or []:
            try:
                porsjoner.add(int(p["size"]))
            except (TypeError, ValueError, KeyError):
                pass

        naering = {}
        porsjonsdata = sorted(o.get("portions") or [], key=lambda p: abs(int(p.get("size") or 0) - 4))
        if porsjonsdata:  # næring per porsjon (vi bruker 4-personersvarianten når den finnes)
            p0 = porsjonsdata[0]
            if p0.get("energyKcal"):
                naering["kcal"] = float(p0["energyKcal"])
            per = ((p0.get("nutritionFacts") or {}).get("recipeNutritionPerPortion") or {})
            if per.get("protein") is not None:
                naering["protein"] = float(per["protein"])
            for felt, navn in (("carbs", "karbohydrater"), ("fat", "fett"), ("carbsFiber", "fiber"),
                               ("salt", "salt")):
                if per.get(felt) is not None:
                    naering[navn] = float(per[felt])

        bilde = ""
        for b in [o.get("images")] if isinstance(o.get("images"), dict) else (o.get("images") or []):
            urls = {u["size"]: u["url"] for u in (b or {}).get("urls") or []}
            bilde = urls.get("large") or urls.get("medium") or next(iter(urls.values()), "")
            if bilde:
                break

        tid = None
        try:
            tid = int(o.get("cookingTimeMax") or o.get("cookingTimeMin"))
        except (TypeError, ValueError):
            pass

        rett = Rett(
            leverandor=self.navn,
            id=f"GL-{o['recipeId']}",
            # Hele navnet slik det står på menyen og i handlekurven.
            navn=(o.get("recipeName") or o.get("recipeNameHeadline") or "").strip(),
            uke=str(uke),
            leverandor_kategori=o.get("mainIngredient") or "",
            leverandor_stikkord=[t["name"] for t in o.get("taxonomies") or [] if t.get("name")],
            ingredienser=ingredienser,
            tillegg=tillegg,
            tillegg_merknad="kr for hele retten per porsjonsstørrelse (flexiblePriceV2.finalPrice)",
            porsjoner=sorted(porsjoner),
            lenke=f"{BASIS_URL}/oppskrift/{o['recipeId']}/{slug(o.get('recipeName') or '')}",
            bilde=bilde,
            vurdering=o.get("averageRating"),
            antall_vurderinger=o.get("numberOfRatings"),
            tid_min=tid,
            naering=naering,
            naering_kilde="fra leverandør" if naering else "",
        )
        klassifiser(rett)
        return rett
