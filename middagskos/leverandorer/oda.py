"""Oda (oda.com) – «Ukens middagstips»: oppskrifter der alle varene kjøpes med ett klikk.

Oda er en nettbutikk, ikke en matkasse med abonnement. Men hver uke setter Oda
sammen noen få middagstips (fire stykker 27.10.2026) på oppskriftsforsiden, og
alle ingrediensene kan legges i handlekurven med ett trykk. For Middagskos
oppfører det seg som en liten, gratis «matkasse uten abonnement».

Funn (undersøkt 27.10.2026, se docs/LEVERANDORER.md):

* Utvalget står som HTML på https://oda.com/no/recipes/ under overskriften
  «Ukens middagstips» (lenker på formen ``/no/recipes/<id>-<slug>/``). Det
  finnes ikke noe eget API-kall for utvalget, så vi leser lenkene fra HTML.
* Hver oppskrift finnes som JSON uten innlogging på
  ``https://oda.com/api/v1/recipes/<id>/``: tittel, ingredienser koblet til
  Odas varer (med pris), «portion_price» (kr per porsjon), tid, tagger og bilde.
  Næringsinnhold og allergener står ikke i svaret.
* Oda viser bare inneværende ukes tips – eldre og kommende uker kan ikke hentes.
* robots.txt ber roboter sende en User-Agent med «bot», programnavn og
  kontaktinfo, og å vente ved 429/5xx. Vi gjør begge deler og henter maks
  fem sider per oppdatering.
"""

from __future__ import annotations

import datetime as dt
import re

from middagskos.klassifisering import klassifiser
from middagskos.leverandorer.base import Leverandor, Ukemeny
from middagskos.modell import Rett
from middagskos.nett import kontaktinfo
from middagskos.uker import IsoUke

BASIS_URL = "https://oda.com"
FORSIDE_URL = f"{BASIS_URL}/no/recipes/"
OPPSKRIFT_API = f"{BASIS_URL}/api/v1/recipes/{{id}}/"
OVERSKRIFT = "Ukens middagstips"
# Odas robots.txt krever «bot» i User-Agent, et programnavn og kontaktinfo.
ODA_USER_AGENT = (
    "middagskos-bot/0.1 (hobbyprosjekt med apen kildekode; henter Ukens middagstips "
    f"en gang i uka; kontakt: {kontaktinfo()})"
)
MAKS_OPPSKRIFTER = 12
PORSJONER = (2, 3, 4, 5, 6)


def finn_ukens_tips(html: str) -> list[int]:
    """Oppskrifts-ID-ene under «Ukens middagstips» på oppskriftsforsiden, i rekkefølge."""
    start = html.find(f">{OVERSKRIFT}<")
    if start < 0:
        return []
    slutt = html.find("<h2", start + len(OVERSKRIFT))
    utdrag = html[start: slutt if slutt > 0 else len(html)]
    ider: list[int] = []
    for treff in re.finditer(r'href="/no/recipes/(\d+)-', utdrag):
        id_ = int(treff.group(1))
        if id_ not in ider:
            ider.append(id_)
    return ider[:MAKS_OPPSKRIFTER]


def slank_oppskrift(o: dict) -> dict:
    """Beholder bare feltene vi bruker (API-svaret har fulle varedata og blir stort)."""
    return {
        "id": o.get("id"),
        "title": o.get("title"),
        "lead": o.get("lead"),
        "provider_name": o.get("provider_name"),
        "front_url": o.get("front_url"),
        "feature_image_url": o.get("feature_image_url"),
        "cooking_duration_iso8601": o.get("cooking_duration_iso8601"),
        "total_duration_iso8601": o.get("total_duration_iso8601"),
        "default_num_portions": o.get("default_num_portions"),
        "min_num_portions": o.get("min_num_portions"),
        "max_num_portions": o.get("max_num_portions"),
        "portion_price": o.get("portion_price"),
        "like_count": o.get("like_count"),
        "tags": [{"title": t.get("title")} for t in o.get("tags") or []],
        "ingredients": [
            {
                "title": (i.get("ingredient") or {}).get("title"),
                "is_basic": bool(i.get("is_basic")),
                "product": (i.get("product") or {}).get("full_name"),
                "gross_price": (i.get("product") or {}).get("gross_price"),
            }
            for i in o.get("ingredients") or []
        ],
        # Mengder for hele oppskriften (default_num_portions), slik de vises på oppskriftssiden.
        "mengder": [
            {"navn": d.get("title"), "mengde": d.get("display_quantity"), "enhet": d.get("display_unit")}
            for d in o.get("ingredients_display_list") or [] if d.get("title")
        ],
    }


def minutter(iso: str | None) -> int | None:
    """«P0DT00H20M00S» → 20."""
    if not iso:
        return None
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso)
    if not m:
        return None
    dager, timer, min_, _ = (int(x or 0) for x in m.groups())
    total = dager * 1440 + timer * 60 + min_
    return total or None


class Oda(Leverandor):
    navn = "oda"
    visningsnavn = "Oda"

    def _hent(self, url: str, json_svar: bool):
        headere = {"User-Agent": ODA_USER_AGENT}
        if json_svar:
            return self.klient.hent_json(url, headere=headere)
        headere["Accept"] = "text/html"
        return self.klient.hent(url, headere=headere).decode("utf-8", "replace")

    def hent_raa(self, uke: IsoUke) -> dict:
        idag = IsoUke.fra_dato(dt.date.today())
        if uke not in (idag, idag.pluss(1)):
            # Oda har bare inneværende ukes tips. Vi lar dem gjelde for denne og neste uke
            # (planlegging), men later ikke som de gjelder for eldre eller senere uker.
            return {"hentet_uke": str(idag), "utenfor": True, "oppskrifter": []}

        def hent() -> dict:
            ider = finn_ukens_tips(self._hent(FORSIDE_URL, json_svar=False))
            oppskrifter = [
                slank_oppskrift(self._hent(OPPSKRIFT_API.format(id=i), json_svar=True))
                for i in ider
            ]
            return {
                "hentet": dt.date.today().isoformat(),
                "hentet_uke": str(IsoUke.fra_dato(dt.date.today())),
                "oppskrift_ider": ider,
                "oppskrifter": oppskrifter,
            }

        # «-v2»: bufferen har også ingrediensmengder (27.10.2026).
        return self.bufret(uke, "ukens_tips-v2", hent)

    def tolk(self, raa: dict, uke: IsoUke) -> Ukemeny:
        merknader = [
            "Ikke en matkasse: Oda selger varene til hver oppskrift med ett klikk, uten abonnement.",
            "Oda viser bare inneværende ukes tips; eldre og kommende uker finnes ikke.",
        ]
        hentet_uke = raa.get("hentet_uke")
        if raa.get("utenfor"):
            merknader.append(f"Ingen tips for {uke}: Oda har bare tipsene for uke {hentet_uke}.")
        elif hentet_uke and hentet_uke != str(uke):
            merknader.append(
                f"Tipsene ble hentet {raa.get('hentet')} (uke {hentet_uke}), ikke for {uke}. "
                "Oppskriftene kan likevel kjøpes når som helst."
            )
        retter = [self._til_rett(o, uke) for o in raa.get("oppskrifter") or [] if o.get("id")]
        return Ukemeny(self.navn, uke, retter, kilde=FORSIDE_URL, merknader=merknader)

    def _til_rett(self, o: dict, uke: IsoUke) -> Rett:
        if any("ingredient" in i for i in o.get("ingredients") or []):
            o = slank_oppskrift(o)  # rått API-svar (f.eks. i tester) → samme form som bufferen
        ingredienser = [i["title"] for i in o.get("ingredients") or [] if i.get("title")]
        porsjoner_oppskrift = int(o.get("default_num_portions") or 4)
        mengder = []
        for m in o.get("mengder") or []:
            try:
                mengder.append({"navn": m["navn"], "mengde": float(m["mengde"]), "enhet": m.get("enhet") or "",
                                "porsjoner": porsjoner_oppskrift})
            except (TypeError, ValueError, KeyError):
                pass
        basis = [i["title"] for i in o.get("ingredients") or [] if i.get("title") and i.get("is_basic")]
        merknader = []
        if o.get("provider_name"):
            merknader.append(f"oppskrift fra {o['provider_name']}")
        if basis:
            merknader.append("basisvarer (har du kanskje hjemme): " + ", ".join(basis))
        try:
            porsjonspris = float(o.get("portion_price"))
        except (TypeError, ValueError):
            porsjonspris = None
        if porsjonspris:
            merknader.append(f"ca. {porsjonspris:.0f} kr per porsjon i varer hos Oda")
        lav = int(o.get("min_num_portions") or 1)
        hoy = int(o.get("max_num_portions") or 99)
        rett = Rett(
            leverandor=self.navn,
            id=f"ODA-{o['id']}",
            navn=(o.get("title") or "").strip(),
            uke=str(uke),
            leverandor_stikkord=[t["title"] for t in o.get("tags") or [] if t.get("title")],
            ingredienser=ingredienser,
            tillegg={0: 0.0},
            tillegg_merknad=(
                "ingen matkasse og ingen tillegg – du betaler varene"
                + (f" (ca. {porsjonspris:.2f} kr per porsjon)" if porsjonspris else "")
            ),
            porsjoner=[p for p in PORSJONER if lav <= p <= hoy],
            lenke=o.get("front_url") or FORSIDE_URL,
            bilde=o.get("feature_image_url") or "",
            antall_vurderinger=None,
            tid_min=minutter(o.get("cooking_duration_iso8601") or o.get("total_duration_iso8601")),
            merknader=merknader,
            ingrediens_mengder=mengder,
        )
        klassifiser(rett)
        return rett
