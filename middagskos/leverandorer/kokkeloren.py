"""Kokkeløren (kokkeloren.no) – fast ukemeny med tre middager, også solgt i MENY.

Funn (undersøkt 27.10.2026, se docs/LEVERANDORER.md):

* Nettstedet er en Next.js-app som henter innholdet fra Sanity (prosjekt
  ``4n8l0ce9``, datasett ``production``). Datasettet er offentlig lesbart, så
  vi kan spørre det direkte med GROQ via Sanitys API-CDN – ingen innlogging,
  ingen nøkkel.
* Dokumenttypen ``week`` har ``weekNumber``, ``year`` og en liste med
  referanser til ``recipe``. Hver uke har nøyaktig tre retter, og ukene legges
  ut flere uker i forveien (27.10.2026 lå uke 45–48 allerede ute).
* ``recipe`` har tittel, korttekst, tilberedningstid, bilde og ingredienser med
  mengde per kassestørrelse: ``amount`` (2 voksne), ``amount_4_2``
  (2 voksne + 2 små barn) og ``amount_4`` (4 voksne). Ingrediens og enhet er
  egne dokumenter (``ingredient``/``units``) som vi slår opp i samme spørring.
* Kokkeløren setter menyen selv – kunden velger ikke retter, og det finnes
  ingen pristillegg. Prisen er fast per uke (1049/1249/1449 kr på forsiden
  27.10.2026). Næringsinnhold og allergener finnes ikke i dataene.
* Ukenummeret er Kokkelørens eget: bestillingsfrist søndag kl. 23.59 uken før,
  levering fredag–tirsdag. «Uke 45» leveres altså fredag i ISO-uke 44 til
  tirsdag i ISO-uke 45. Vi bruker Kokkelørens ukenummer som ISO-uke direkte.
"""

from __future__ import annotations

import json
import urllib.parse

from middagskos.klassifisering import finn_protein, klassifiser, normaliser
from middagskos.leverandorer.base import Leverandor, Ukemeny
from middagskos.modell import Rett
from middagskos.uker import IsoUke

SANITY_PROSJEKT = "4n8l0ce9"
SANITY_DATASETT = "production"
SANITY_API_VERSJON = "v2023-05-03"
SANITY_URL = (
    f"https://{SANITY_PROSJEKT}.apicdn.sanity.io/{SANITY_API_VERSJON}"
    f"/data/query/{SANITY_DATASETT}"
)
BASIS_URL = "https://kokkeloren.no"

# Kassestørrelser i Kokkelørens data → antall porsjoner i Middagskos.
# «2 voksne + 2 små barn» (amount_4_2) regnes ikke som en egen størrelse her,
# men nevnes i merknadene.
KASSER = {2: "amount", 4: "amount_4"}
PRIS_PER_UKE = {"2 voksne": 1049, "2 voksne og 2 små barn": 1249, "4 voksne": 1449}

UKE_SPORRING = """
*[_type == "week" && year == $aar && weekNumber == $uke] | order(_updatedAt desc)[0]{
  _id, weekNumber, year, _updatedAt,
  "retter": recipe[]->{
    _id, title, "slug": slug.current, listDescription, preparationTime,
    difficultyLevel, isPreview, language,
    "bilde": image.asset->url,
    "ingredienser": ingredients[]{
      amount, amount_4, amount_4_2, optional, home, ca, comment,
      "navn": ingredient->title, "enhet": unit->title
    }
  }
}
""".strip()


def sanity_url(sporring: str, parametre: dict) -> str:
    """Bygger en GET-URL for en GROQ-spørring (parametre JSON-kodes som Sanity krever)."""
    felt = {"query": sporring}
    for navn, verdi in parametre.items():
        felt[f"${navn}"] = json.dumps(verdi)
    return f"{SANITY_URL}?{urllib.parse.urlencode(felt)}"


class Kokkeloren(Leverandor):
    navn = "kokkeloren"
    visningsnavn = "Kokkeløren"
    # Undersøkt 27.10.2026: Sanity-datasettet har uker fra 2025-W50 (48 uker totalt).
    tidligste_uke = "2025-W50"

    def hent_raa(self, uke: IsoUke) -> dict:
        url = sanity_url(UKE_SPORRING, {"aar": uke.aar, "uke": uke.uke})
        return self.bufret(uke, "meny", lambda: self.klient.hent_json(url))

    def tolk(self, raa: dict, uke: IsoUke) -> Ukemeny:
        ukedata = (raa or {}).get("result") or {}
        merknader = [
            "Fast meny: Kokkeløren velger tre middager per uke, kunden velger ikke selv.",
            "Fast ukepris uten tillegg: "
            + ", ".join(f"{k} {v} kr" for k, v in PRIS_PER_UKE.items())
            + " (forsiden 27.10.2026).",
            "Levering fredag–tirsdag; bestillingsfrist søndag kl. 23.59 uken før.",
        ]
        if not ukedata:
            merknader.append(f"Kokkeløren har ikke publisert menyen for {uke} ennå.")
            return Ukemeny(self.navn, uke, [], kilde=SANITY_URL, merknader=merknader)
        retter = [
            self._til_rett(o, uke)
            for o in ukedata.get("retter") or []
            if o and not o.get("isPreview")
        ]
        return Ukemeny(self.navn, uke, retter, kilde=SANITY_URL, merknader=merknader)

    def _til_rett(self, o: dict, uke: IsoUke) -> Rett:
        ingredienser, hjemme = [], []
        for ing in o.get("ingredienser") or []:
            navn = (ing.get("navn") or "").strip()
            if not navn:
                continue
            # «home» = noe kunden har hjemme selv (olje, salt …) – ikke i kassen.
            (hjemme if ing.get("home") else ingredienser).append(navn)
        merknader = []
        if hjemme:
            merknader.append("har du hjemme: " + ", ".join(hjemme))
        slug = o.get("slug") or ""
        tid = o.get("preparationTime")
        rett = Rett(
            leverandor=self.navn,
            id=f"KL-{o['_id'][:8]}",
            navn=(o.get("title") or "").strip(),
            undertittel="",
            uke=str(uke),
            ingredienser=ingredienser + hjemme,
            tillegg={0: 0.0},
            tillegg_merknad="fast ukepris – ingen tillegg per rett",
            porsjoner=sorted(KASSER),
            lenke=f"{BASIS_URL}/recipes/{slug}" if slug else BASIS_URL,
            bilde=o.get("bilde") or "",
            tid_min=int(tid) if isinstance(tid, (int, float)) else None,
            merknader=merknader,
        )
        for ing in o.get("ingredienser") or []:
            navn = (ing.get("navn") or "").strip()
            mengde = ing.get("amount_4") if ing.get("amount_4") is not None else ing.get("amount")
            if navn and isinstance(mengde, (int, float)):
                rett.ingrediens_mengder.append({
                    "navn": navn, "mengde": float(mengde), "enhet": (ing.get("enhet") or "").strip(),
                    "porsjoner": 4 if ing.get("amount_4") is not None else 2, "basis": bool(ing.get("home")),
                })
        beskrivelse = (o.get("listDescription") or "").strip()
        klassifiser(rett)
        if rett.hovedprotein == "ukjent" and beskrivelse:
            # Navnet («Peking Chicken») sier ikke alltid proteinet på norsk – prøv kortteksten.
            kopi = Rett(leverandor=self.navn, id=rett.id, navn=beskrivelse)
            klassifiser(kopi)
            if kopi.hovedprotein != "ukjent":
                rett.hovedprotein = kopi.hovedprotein
                rett.protein_forklaring = f"kortteksten: {kopi.protein_forklaring}"
        if rett.hovedprotein in ("annen_fisk", "annen_sjomat"):
            # Navn som «Fish Stew»/«Fiskegryte» sier bare «fisk»; ingredienslisten sier ofte hvilken.
            treff = finn_protein(normaliser(" , ".join(ingredienser)))
            if treff and treff[0] not in ("annen_fisk", "annen_sjomat"):
                rett.hovedprotein = treff[0]
                rett.protein_forklaring = f"generelt fiskeord i navnet; ingredienslisten nevner «{treff[1]}»"
        return rett
