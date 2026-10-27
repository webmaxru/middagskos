"""HelloFresh Norge (hellofresh.no) – henter ukemenyen fra HelloFresh sitt gateway-API.

Funn (undersøkt 27.10.2026, se docs/API.md):

* Nettappen henter menyer fra ``https://www.hellofresh.no/gw/menus-service/menus``
  med parameterne ``country=NO``, ``locale=nb-NO`` og ``week=2026-W45``.
* API-et krever et «Bearer»-token, men et anonymt token (gyldig ca. 30 dager)
  ligger i sidens ``__NEXT_DATA__`` under ``props.pageProps.ssrPayload.serverAuth``.
  Vi henter derfor /menus én gang for å få tokenet og bufrer det.
* Svaret har flere «produkter»; ``classic-box`` er middagsmenyen. Retter med
  ``index`` ≥ 1000 i ``classic-box`` er proteinvarianter («Tilpass protein») og
  tilleggsprodukter vises ikke som egne retter på /menus – vi tar dem ikke med som
  standard.
* ``chargeSetting != null`` betyr tillegg; ``amount`` er i øre (3995 = 39,95 kr).
* Ingredienser er tomme før oppskriften publiseres (ca. uken før levering), så
  klassifiseringen bygger da kun på navn og undertittel.
* Reserve: hvis API-et svikter, leses ``ssrPayload.courses`` fra /menus-siden.
"""

from __future__ import annotations

import json
import re
import time

from middagskos.klassifisering import klassifiser
from middagskos.leverandorer.base import Leverandor, Ukemeny
from middagskos.modell import Rett
from middagskos.uker import IsoUke

MENY_SIDE = "https://www.hellofresh.no/menus"
MENY_API = "https://www.hellofresh.no/gw/menus-service/menus"
# Oppskriftsdetaljer (ingredienser med mengder per antall porsjoner, allergener).
# Undersøkt 27.10.2026: svarer for publiserte oppskrifter, også fra gamle uker.
OPPSKRIFT_API = "https://www.hellofresh.no/gw/recipes/recipes/{id}"
LAND = "NO"
SPRAAK = "nb-NO"
HOVEDPRODUKT = "classic-box"
VARIANT_GRENSE = 1000  # index ≥ dette er varianter/tillegg, ikke egne retter

NAERING_NAVN = {
    "Kalorier": "kcal", "Fett": "fett", "Karbohydrater": "karbohydrater", "Fiber": "fiber",
    "Protein": "protein", "Salt": "salt", "Natrium": "_natrium_mg",
}

NEXT_DATA = re.compile(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)


def les_next_data(html: str) -> dict:
    m = NEXT_DATA.search(html)
    if not m:
        raise RuntimeError("Fant ikke __NEXT_DATA__ på HelloFresh-siden.")
    return json.loads(m.group(1))


def tolk_oppskrift(rett: Rett, data: dict) -> None:
    """Fyller ingredienser, mengder og allergener fra et oppskriftssvar (``OPPSKRIFT_API``)."""
    ingredienser = {i.get("id"): i for i in data.get("ingredients") or [] if i.get("id")}
    if not ingredienser:
        return
    utbytte = [y for y in data.get("yields") or [] if y.get("yields")]
    if utbytte:
        valgt = min(utbytte, key=lambda y: abs(int(y["yields"]) - 4))
        mengder = []
        for linje in valgt.get("ingredients") or []:
            ing = ingredienser.get(linje.get("id"))
            if not ing or linje.get("amount") is None:
                continue
            mengder.append({"navn": ing.get("name", ""), "mengde": float(linje["amount"]),
                            "enhet": linje.get("unit") or "", "porsjoner": int(valgt["yields"]),
                            "basis": not ing.get("shipped", True)})
        rett.ingrediens_mengder = mengder
    navn = [i.get("name", "") for i in data.get("ingredients") or [] if i.get("name")]
    if navn and not rett.ingredienser:
        rett.ingredienser = navn
        rett.merknader = [m for m in rett.merknader if not m.startswith("ingredienser ikke publisert")
                          and not m.startswith("oppskriftslenken virker først")]
    allergener = data.get("allergens")
    if isinstance(allergener, list):
        rett.allergener = sorted({a.get("name", "") for a in allergener if isinstance(a, dict) and a.get("name")
                                  and not a.get("triggersTracesOf")
                                  and not str(a.get("type", "")).startswith("traces")})
        rett.allergener_kjent = True


class HelloFresh(Leverandor):
    navn = "hellofresh"
    visningsnavn = "HelloFresh"
    # Undersøkt 27.10.2026: menyAPI-et svarer med full meny og næring tilbake til 2024-W40
    # (eldre uker er ikke testet systematisk).
    tidligste_uke = "2024-W40"

    def berik(self, retter: list[Rett], maks_kall: int | None = None) -> int:
        """Henter oppskriftsdetaljer (ingredienser, mengder, allergener) én oppskrift om gangen.

        Menysvaret har tomme ingredienslister, så dette er eneste kilde til mengder og
        allergener. Svarene bufres per oppskrift (uten utløp – en publisert oppskrift endres
        sjelden). ``maks_kall`` begrenser antall nye nettkall per kjøring.
        """
        kall = 0
        for rett in retter:
            if rett.leverandor != self.navn or not rett.id.startswith("HF-") or rett.ingrediens_mengder:
                continue
            oppskrift_id = rett.id[3:]
            data = self.buffer.les(self.navn, "oppskrifter", oppskrift_id, ignorer_ttl=True)
            if data is None:
                if maks_kall is not None and kall >= maks_kall:
                    continue
                kall += 1
                try:
                    data = self.klient.hent_json(
                        OPPSKRIFT_API.format(id=oppskrift_id) + f"?country={LAND}&locale={SPRAAK}",
                        headere={"Authorization": f"Bearer {self._token()}"})
                except Exception:  # ikke publisert ennå (404) eller nettfeil – prøv igjen neste gang
                    continue
                if data.get("ingredients"):
                    self.buffer.skriv(self.navn, "oppskrifter", oppskrift_id, data, kilde=self.visningsnavn)
            tolk_oppskrift(rett, data)
        return kall

    def _token(self) -> str:
        """Anonymt token fra /menus-siden (bufres; fornyes når det nærmer seg utløp)."""
        lagret = self.buffer.les(self.navn, "felles", "token", ignorer_ttl=True)
        if lagret and lagret.get("utloper", 0) > time.time() + 3600:
            return lagret["access_token"]
        html = self.klient.hent(MENY_SIDE, headere={"Accept": "text/html"}).decode("utf-8")
        auth = les_next_data(html)["props"]["pageProps"]["ssrPayload"]["serverAuth"]
        utloper = int(auth.get("issued_at", time.time())) + int(auth.get("expires_in", 0))
        self.buffer.skriv(self.navn, "felles", "token",
                          {"access_token": auth["access_token"], "utloper": utloper})
        return auth["access_token"]

    def _hent_api(self, uke: IsoUke) -> dict:
        url = f"{MENY_API}?country={LAND}&locale={SPRAAK}&week={uke}"
        return self.klient.hent_json(url, headere={"Authorization": f"Bearer {self._token()}"})

    def _hent_side(self, uke: IsoUke) -> dict:
        html = self.klient.hent(f"{MENY_SIDE}?week={uke}", headere={"Accept": "text/html"}).decode("utf-8")
        payload = les_next_data(html)["props"]["pageProps"]["ssrPayload"]
        if payload.get("activeWeek") and payload["activeWeek"] != str(uke):
            raise RuntimeError(f"HelloFresh-siden viste {payload['activeWeek']}, ikke {uke}.")
        return {"items": [{"product": HOVEDPRODUKT, "week": str(uke), "courses": payload.get("courses") or []}],
                "kilde": "__NEXT_DATA__"}

    def hent_raa(self, uke: IsoUke) -> dict:
        def hent():
            try:
                return self._hent_api(uke)
            except Exception as feil:  # reserve: les siden
                data = self._hent_side(uke)
                data["api_feil"] = str(feil)[:200]
                return data
        return self.bufret(uke, "meny", hent)

    def tolk(self, raa: dict, uke: IsoUke, *, ta_med_varianter: bool = False) -> Ukemeny:
        merknader = []
        if raa.get("kilde") == "__NEXT_DATA__":
            merknader.append("Menyen er lest fra nettsiden (reserve), ikke fra API-et.")
        hoved = next((i for i in raa.get("items") or [] if i.get("product") == HOVEDPRODUKT), None)
        if hoved is None:
            return Ukemeny(self.navn, uke, [], kilde=MENY_API, merknader=["Fant ingen middagsmeny."])
        if hoved.get("week") and hoved["week"] != str(uke):
            merknader.append(f"API-et returnerte {hoved['week']} i stedet for {uke}.")
        retter = []
        indeks_til_id = {}
        for kurs in hoved.get("courses") or []:
            indeks = kurs.get("index", 0)
            er_variant = indeks >= VARIANT_GRENSE
            if er_variant and not ta_med_varianter:
                continue
            if kurs.get("isHidden"):
                continue
            rett = self._til_rett(kurs, uke)
            if er_variant:
                rett.merknader.append("proteinvariant av en annen rett")
            indeks_til_id[indeks] = rett.id
            retter.append(rett)
        return Ukemeny(self.navn, uke, retter, kilde=MENY_API, merknader=merknader)

    def _til_rett(self, kurs: dict, uke: IsoUke) -> Rett:
        o = kurs.get("recipe") or {}
        tillegg: dict[int, float] = {0: 0.0}
        merknad = ""
        ladning = kurs.get("chargeSetting")
        if ladning:
            belop = (ladning.get("amount") or 0) / 100.0
            tillegg = {0: belop}
            merknad = f"oppgitt av HelloFresh som «{ladning.get('strategy')}» (amount i øre)"
            for fleks in ladning.get("flexibleAmounts") or []:
                try:
                    tillegg[int(fleks.get("servings") or fleks.get("size"))] = (fleks.get("amount") or 0) / 100.0
                except (TypeError, ValueError):
                    pass
        tid = None
        m = re.search(r"PT(?:(\d+)H)?(?:(\d+)M)?", o.get("totalTime") or o.get("prepTime") or "")
        if m and (m.group(1) or m.group(2)):
            tid = int(m.group(1) or 0) * 60 + int(m.group(2) or 0)
        ingredienser = [i.get("name", "") for i in o.get("ingredients") or [] if i.get("name")]
        allergener = sorted({a.get("name", "") for i in o.get("ingredients") or []
                             for a in i.get("allergens") or [] if isinstance(a, dict) and a.get("name")})
        naering, beregnet_salt = {}, False
        for n in o.get("nutrition") or []:
            navn = NAERING_NAVN.get((n.get("name") or "").strip())
            if navn and n.get("amount") is not None:
                naering[navn] = float(n["amount"])
        if "salt" not in naering and "_natrium_mg" in naering:
            naering["salt"] = round(naering["_natrium_mg"] * 2.5 / 1000, 2)  # salt = natrium × 2,5
            beregnet_salt = True
        naering.pop("_natrium_mg", None)
        porsjoner = sorted({int(y["yields"]) for y in o.get("yields") or [] if y.get("yields")})
        rett = Rett(
            leverandor=self.navn,
            id=f"HF-{o.get('id', kurs.get('index'))}",
            navn=(o.get("name") or "").strip(),
            undertittel=(o.get("headline") or "").strip(),
            uke=str(uke),
            leverandor_stikkord=[t.get("name", "") for t in o.get("tags") or [] if t.get("name")],
            ingredienser=ingredienser,
            tillegg=tillegg,
            tillegg_merknad=merknad,
            porsjoner=porsjoner,
            lenke=o.get("websiteUrl") or "",
            bilde=o.get("imageLink") or "",
            vurdering=o.get("averageRating") or None,
            antall_vurderinger=o.get("ratingsCount"),
            tid_min=tid,
            naering=naering,
            naering_kilde=("fra leverandør" + (" (salt beregnet fra natrium)" if beregnet_salt else "")) if naering else "",
            allergener=allergener,
            allergener_kjent=bool(ingredienser),
        )
        if kurs.get("isSoldOut"):
            rett.merknader.append("utsolgt")
        if not ingredienser:
            rett.merknader.append("ingredienser ikke publisert ennå – klassifisert ut fra navnet")
            # Observert 27.10.2026: oppskriftssider for kommende uker gir 404 til de publiseres.
            rett.merknader.append("oppskriftslenken virker først når oppskriften er publisert")
        klassifiser(rett)
        return rett
