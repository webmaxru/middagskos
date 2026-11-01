"""Regelmotor (modus «uten KI»): harde filtre, krav, kvoter og poeng.

Preferansene skrives i en TOML-fil (se ``eksempler/regler.toml``). Motoren er
deterministisk og forklarer hvert valg: hvorfor en rett ble valgt, hvorfor den ble
forkastet, og hvorfor gode kandidater likevel ikke kom med.

Byggesteinen er en *matcher* – en liten tabell som beskriver hvilke retter en regel
gjelder for, f.eks. ``{ protein = ["svin"] }`` eller
``{ stikkord = ["kjottdeig"], ikke_rettstype = ["karbonader", "burger"] }``.
Alle nøkler i en matcher må stemme (OG); innenfor en liste holder det med ett treff (ELLER).
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from middagskos.klassifisering import normaliser
from middagskos.modell import PROTEIN_VISNING, Rett

GYLDIGE_MATCHER_NOKLER = {
    "protein", "ikke_protein", "rettstype", "ikke_rettstype", "tilbehor", "ikke_tilbehor",
    "stikkord", "ikke_stikkord", "navn", "ikke_navn", "har_tillegg", "leverandor",
    # Kosthold (næring per porsjon og allergener):
    "kcal_over", "protein_under", "karbo_over", "fett_over", "allergen", "mangler_naering",
    "mangler_naeringsfelt", "mangler_allergener",
}

# Kostholdsfiltre i [kosthold]-seksjonen av regelfilen (se docs/REGLER.md).
KOSTHOLD_NOKLER = {"maks_kcal", "min_protein", "lavkarbo", "glutenfri", "laktosefri", "pescetariansk",
                   "godta_ukjent"}
LAVKARBO_STANDARD_G = 30.0  # «lavkarbo = true» → maks 30 g karbohydrater per porsjon
# Allergennavn slik leverandørene skriver dem (Godtlevert, HelloFresh). Sammenlignes uten store bokstaver.
GLUTEN_ALLERGENER = ["Gluten", "Hvete", "Rug", "Bygg", "Havre", "Spelt", "Spelthvete", "Khorasanhvete",
                     "Durumhvete", "Kamut"]
LAKTOSE_ALLERGENER = ["Melk", "Laktose"]
KJOTT_PROTEINER = ["storfe", "svin", "kylling", "lam", "vilt"]


class RegelFeil(ValueError):
    """Feil i regelfilen."""


def _liste(verdi) -> list:
    if verdi is None:
        return []
    return list(verdi) if isinstance(verdi, (list, tuple, set)) else [verdi]


@dataclass
class Matcher:
    kriterier: dict

    def __post_init__(self):
        ukjente = set(self.kriterier) - GYLDIGE_MATCHER_NOKLER - {"grunn", "poeng", "navn_regel"}
        if ukjente:
            raise RegelFeil(f"Ukjente nøkler i regel: {', '.join(sorted(ukjente))}")

    def treffer(self, rett: Rett, porsjoner: int) -> bool:
        k = self.kriterier
        if "protein" in k and rett.hovedprotein not in _liste(k["protein"]):
            return False
        if "ikke_protein" in k and rett.hovedprotein in _liste(k["ikke_protein"]):
            return False
        if "rettstype" in k and not set(rett.rettstyper) & set(_liste(k["rettstype"])):
            return False
        if "ikke_rettstype" in k and set(rett.rettstyper) & set(_liste(k["ikke_rettstype"])):
            return False
        if "tilbehor" in k and not set(rett.tilbehor) & set(_liste(k["tilbehor"])):
            return False
        if "ikke_tilbehor" in k and set(rett.tilbehor) & set(_liste(k["ikke_tilbehor"])):
            return False
        if "stikkord" in k and not set(rett.stikkord) & set(_liste(k["stikkord"])):
            return False
        if "ikke_stikkord" in k and set(rett.stikkord) & set(_liste(k["ikke_stikkord"])):
            return False
        if "leverandor" in k and rett.leverandor not in _liste(k["leverandor"]):
            return False
        tekst = normaliser(rett.fullt_navn)
        if "navn" in k and not any(normaliser(n).strip() in tekst for n in _liste(k["navn"])):
            return False
        if "ikke_navn" in k and any(normaliser(n).strip() in tekst for n in _liste(k["ikke_navn"])):
            return False
        n = rett.naering
        if "kcal_over" in k and not ("kcal" in n and n["kcal"] > float(k["kcal_over"])):
            return False
        if "protein_under" in k and not ("protein" in n and n["protein"] < float(k["protein_under"])):
            return False
        if "karbo_over" in k and not ("karbohydrater" in n and n["karbohydrater"] > float(k["karbo_over"])):
            return False
        if "fett_over" in k and not ("fett" in n and n["fett"] > float(k["fett_over"])):
            return False
        if "allergen" in k:
            onsket = {a.lower() for a in _liste(k["allergen"])}
            if not onsket & {a.lower() for a in rett.allergener}:
                return False
        if "mangler_naering" in k and bool(not n) != bool(k["mangler_naering"]):
            return False
        if "mangler_naeringsfelt" in k and not any(f not in n for f in _liste(k["mangler_naeringsfelt"])):
            return False
        if "mangler_allergener" in k and bool(not rett.allergener_kjent) != bool(k["mangler_allergener"]):
            return False
        if "har_tillegg" in k:
            tillegg = rett.tillegg_for(porsjoner) or 0
            if bool(tillegg > 0) != bool(k["har_tillegg"]):
                return False
        return True

    def beskriv(self) -> str:
        deler = []
        for nokkel, verdi in self.kriterier.items():
            if nokkel in ("grunn", "poeng", "navn_regel"):
                continue
            verdier = ", ".join(PROTEIN_VISNING.get(str(v), str(v)) for v in _liste(verdi))
            deler.append(f"{nokkel.replace('_', ' ')}: {verdier}")
        return "; ".join(deler)


@dataclass
class Krav:
    navn: str
    match: Matcher
    antall: int = 1
    reserve: list[Matcher] = field(default_factory=list)
    kun_som_reserve: Matcher | None = None


@dataclass
class Kvote:
    navn: str
    match: Matcher
    antall: int


@dataclass
class Poengregel:
    match: Matcher
    poeng: float
    grunn: str


@dataclass
class Forkastregel:
    match: Matcher
    grunn: str
    hvis: Matcher | None = None  # betingelse: bare når nok andre kandidater matcher «hvis»
    hvis_minst: int = 1


@dataclass
class Regelsett:
    porsjoner: int = 4
    antall: int = 5
    maks_tillegg_kr: float | None = 0.0
    ukjent_tillegg_godtas: bool = False
    krev_porsjonsstorrelse: bool = True
    forkast: list[Forkastregel] = field(default_factory=list)
    forkast_hvis: list[Forkastregel] = field(default_factory=list)
    krav: list[Krav] = field(default_factory=list)
    maks: list[Kvote] = field(default_factory=list)
    poeng: list[Poengregel] = field(default_factory=list)
    vurdering_vekt: float = 0.5
    samme_protein_straff: float = 1.0
    leverandor: str = "alle"  # «godtlevert», «hellofresh» … eller «alle» (det spiller ingen rolle)
    kosthold: dict = field(default_factory=dict)  # [kosthold] slik den står i regelfilen
    kilde: str = ""

    @classmethod
    def fra_fil(cls, sti: str | Path) -> "Regelsett":
        with open(sti, "rb") as f:
            data = tomllib.load(f)
        regelsett = cls.fra_dict(data)
        regelsett.kilde = str(sti)
        return regelsett

    @classmethod
    def fra_dict(cls, data: dict) -> "Regelsett":
        hus = data.get("husholdning", {})
        filt = data.get("filter", {})
        innst = data.get("innstillinger", {})

        def matcher(d, hvor):
            if not isinstance(d, dict):
                raise RegelFeil(f"Forventet en tabell i {hvor}, fikk {d!r}")
            return Matcher({k: v for k, v in d.items()})

        maks_tillegg = filt.get("maks_tillegg_kr", 0)
        regelsett = cls(
            porsjoner=int(hus.get("porsjoner", 4)),
            antall=int(hus.get("antall_retter", 5)),
            maks_tillegg_kr=None if maks_tillegg in (None, "", -1) else float(maks_tillegg),
            ukjent_tillegg_godtas=bool(filt.get("godta_ukjent_tillegg", False)),
            krev_porsjonsstorrelse=bool(filt.get("krev_porsjonsstorrelse", True)),
            vurdering_vekt=float(innst.get("vurdering_vekt", 0.5)),
            samme_protein_straff=float(innst.get("samme_protein_straff", 1.0)),
            leverandor=str(hus.get("leverandor", "alle")).lower(),
        )
        for i, r in enumerate(data.get("forkast", [])):
            regelsett.forkast.append(Forkastregel(matcher(_uten(r, "grunn"), f"forkast[{i}]"),
                                                  r.get("grunn", "forkastet av regel")))
        regelsett.kosthold = dict(data.get("kosthold") or {})
        regelsett.forkast.extend(kostholdsregler(regelsett.kosthold))
        for i, r in enumerate(data.get("forkast_hvis", [])):
            if "hvis" not in r or "match" not in r:
                raise RegelFeil(f"forkast_hvis[{i}] må ha både «match» og «hvis».")
            regelsett.forkast_hvis.append(Forkastregel(
                matcher(r["match"], f"forkast_hvis[{i}].match"), r.get("grunn", "forkastet av betinget regel"),
                hvis=matcher(r["hvis"], f"forkast_hvis[{i}].hvis"), hvis_minst=int(r.get("hvis_minst", 1)),
            ))
        for i, r in enumerate(data.get("krav", [])):
            if "match" not in r:
                raise RegelFeil(f"krav[{i}] mangler «match».")
            regelsett.krav.append(Krav(
                navn=r.get("navn", f"krav {i + 1}"),
                match=matcher(r["match"], f"krav[{i}].match"),
                antall=int(r.get("antall", 1)),
                reserve=[matcher(x, f"krav[{i}].reserve") for x in r.get("reserve", [])],
                kun_som_reserve=matcher(r["kun_som_reserve"], f"krav[{i}].kun_som_reserve")
                if r.get("kun_som_reserve") else None,
            ))
        for i, r in enumerate(data.get("maks", [])):
            regelsett.maks.append(Kvote(r.get("navn", f"maks {i + 1}"), matcher(r["match"], f"maks[{i}]"),
                                        int(r.get("antall", 1))))
        for i, r in enumerate(data.get("poeng", [])):
            regelsett.poeng.append(Poengregel(matcher(r["match"], f"poeng[{i}]"), float(r.get("poeng", 1)),
                                              r.get("grunn", "")))
        if regelsett.antall < 1:
            raise RegelFeil("antall_retter må være minst 1.")
        return regelsett


def kostholdsregler(kosthold: dict) -> list[Forkastregel]:
    """Gjør [kosthold] om til vanlige forkast-regler (harde filtre).

    Ukjent næring eller allergeninformasjon forkaster retten når et filter trenger den, med
    mindre ``godta_ukjent = true`` (da slipper retten gjennom, og forklaringen sier hvorfor).
    """
    ukjente = set(kosthold) - KOSTHOLD_NOKLER
    if ukjente:
        raise RegelFeil(f"Ukjente nøkler i [kosthold]: {', '.join(sorted(ukjente))}. "
                        f"Gyldige: {', '.join(sorted(KOSTHOLD_NOKLER))}.")
    godta_ukjent = bool(kosthold.get("godta_ukjent", False))
    regler: list[Forkastregel] = []

    def regel(kriterier: dict, grunn: str):
        regler.append(Forkastregel(Matcher(kriterier), grunn))

    def tall(nokkel):
        try:
            return float(kosthold[nokkel])
        except (TypeError, ValueError):
            raise RegelFeil(f"[kosthold] {nokkel} må være et tall, fikk {kosthold[nokkel]!r}") from None

    naeringsfelt = []
    if kosthold.get("maks_kcal") not in (None, False):
        grense = tall("maks_kcal")
        regel({"kcal_over": grense}, f"over {grense:g} kcal per porsjon (kosthold)")
        naeringsfelt.append("kcal")
    if kosthold.get("min_protein") not in (None, False):
        grense = tall("min_protein")
        regel({"protein_under": grense}, f"under {grense:g} g protein per porsjon (kosthold)")
        naeringsfelt.append("protein")
    lavkarbo = kosthold.get("lavkarbo")
    if lavkarbo not in (None, False):
        grense = LAVKARBO_STANDARD_G if lavkarbo is True else tall("lavkarbo")
        regel({"karbo_over": grense}, f"over {grense:g} g karbohydrater per porsjon (lavkarbo)")
        naeringsfelt.append("karbohydrater")
    if naeringsfelt and not godta_ukjent:
        regel({"mangler_naeringsfelt": naeringsfelt},
              f"næringsinnhold ({', '.join(naeringsfelt)}) er ukjent – kostholdsfilteret kan ikke sjekkes")
    trenger_allergener = False
    if kosthold.get("glutenfri"):
        regel({"allergen": GLUTEN_ALLERGENER}, "inneholder gluten (glutenfri)")
        trenger_allergener = True
    if kosthold.get("laktosefri"):
        regel({"allergen": LAKTOSE_ALLERGENER}, "inneholder melk/laktose (laktosefri)")
        trenger_allergener = True
    if trenger_allergener and not godta_ukjent:
        regel({"mangler_allergener": True}, "leverandøren har ikke oppgitt allergener for retten")
    if kosthold.get("pescetariansk"):
        regel({"protein": KJOTT_PROTEINER}, "inneholder kjøtt (pescetariansk)")
        if not godta_ukjent:
            regel({"protein": ["ukjent"]}, "usikkert hovedprotein – kan ikke bekrefte at retten er pescetariansk")
    return regler


def _uten(d: dict, *nokler) -> dict:
    return {k: v for k, v in d.items() if k not in nokler}


# --------------------------------------------------------------------------- resultat


@dataclass
class Vurdering:
    rett: Rett
    poeng: float = 0.0
    grunner: list[str] = field(default_factory=list)  # hvorfor valgt / poeng
    forkastet: list[str] = field(default_factory=list)  # hvorfor forkastet
    ikke_valgt: str = ""  # hvorfor en godkjent kandidat ikke kom med
    kun_reserve: str = ""
    ki_sannsynlighet: float | None = None


@dataclass
class Resultat:
    leverandor: str
    uke: str
    porsjoner: int
    valgt: list[Vurdering]
    forkastet: list[Vurdering]
    ikke_valgt: list[Vurdering]
    advarsler: list[str] = field(default_factory=list)
    modus: str = "regler"
    info: dict = field(default_factory=dict)


# --------------------------------------------------------------------------- motor


def harde_filtre(retter: list[Rett], regler: Regelsett) -> tuple[list[Vurdering], list[Vurdering]]:
    """Returnerer (godkjente, forkastede) etter tillegg, porsjoner og forkast-regler."""
    godkjente, forkastede = [], []
    p = regler.porsjoner
    for rett in retter:
        v = Vurdering(rett)
        if regler.krev_porsjonsstorrelse and rett.porsjoner and p not in rett.porsjoner:
            v.forkastet.append(f"finnes ikke for {p} personer")
        tillegg = rett.tillegg_for(p)
        if regler.maks_tillegg_kr is not None:
            if tillegg is None and not regler.ukjent_tillegg_godtas:
                v.forkastet.append(f"tillegg for {p} personer er ukjent")
            elif tillegg is not None and tillegg > regler.maks_tillegg_kr:
                v.forkastet.append(f"tillegg +{tillegg:g} kr for {p} personer")
        if "utsolgt" in rett.merknader:
            v.forkastet.append("utsolgt")
        for regel in regler.forkast:
            if regel.match.treffer(rett, p):
                v.forkastet.append(regel.grunn)
        (forkastede if v.forkastet else godkjente).append(v)
    return godkjente, forkastede


def _poeng(v: Vurdering, regler: Regelsett) -> None:
    rett = v.rett
    for regel in regler.poeng:
        if regel.match.treffer(rett, regler.porsjoner):
            v.poeng += regel.poeng
            tegn = "+" if regel.poeng >= 0 else ""
            v.grunner.append(f"{regel.grunn} ({tegn}{regel.poeng:g})")
    if regler.vurdering_vekt and rett.vurdering:
        bidrag = round(regler.vurdering_vekt * (float(rett.vurdering) - 4.0), 2)
        if bidrag:
            v.poeng += bidrag
            v.grunner.append(f"kundevurdering {float(rett.vurdering):.1f}/5 ({bidrag:+g})")


def velg(retter: list[Rett], regler: Regelsett, *, leverandor: str = "", uke: str = "",
         ekstern_poeng: dict[str, float] | None = None, ekstern_vekt: float = 10.0,
         modus: str = "regler") -> Resultat:
    """Velger ``regler.antall`` retter. ``ekstern_poeng`` (f.eks. KI-sannsynligheter) legges til."""
    p = regler.porsjoner
    godkjente, forkastede = harde_filtre(retter, regler)

    # Retter som bare er lov som reserve for et krav (f.eks. torsk når det ikke finnes laksefilet).
    reserve_kandidater: list[Vurdering] = []
    vanlige: list[Vurdering] = []
    for v in godkjente:
        krav = next((k for k in regler.krav if k.kun_som_reserve and k.kun_som_reserve.treffer(v.rett, p)), None)
        if krav:
            v.kun_reserve = krav.navn
            reserve_kandidater.append(v)
        else:
            vanlige.append(v)

    # Betingede forkastinger, f.eks. «dropp svin hvis det finnes minst 2 storfe-retter».
    for regel in regler.forkast_hvis:
        antall_alternativer = sum(1 for v in vanlige if regel.hvis.treffer(v.rett, p))
        if antall_alternativer >= regel.hvis_minst:
            beholdt = []
            for v in vanlige:
                if regel.match.treffer(v.rett, p):
                    v.forkastet.append(f"{regel.grunn} ({antall_alternativer} alternativer finnes)")
                    forkastede.append(v)
                else:
                    beholdt.append(v)
            vanlige = beholdt

    for v in vanlige + reserve_kandidater:
        _poeng(v, regler)
        if ekstern_poeng is not None:
            sannsynlighet = ekstern_poeng.get(v.rett.id)
            v.ki_sannsynlighet = sannsynlighet
            bidrag = round(ekstern_vekt * (sannsynlighet or 0.0), 2)
            v.poeng += bidrag
            if sannsynlighet is None:
                v.grunner.append("mangler KI-vurdering (0)")
            else:
                v.grunner.append(f"KI: {sannsynlighet:.0%} sannsynlig at den passer ønskene (+{bidrag:g})")

    valgt: list[Vurdering] = []
    advarsler: list[str] = []

    def bryter_kvote(v: Vurdering) -> str:
        for kvote in regler.maks:
            if kvote.match.treffer(v.rett, p):
                brukt = [x for x in valgt if kvote.match.treffer(x.rett, p)]
                if len(brukt) >= kvote.antall:
                    navn = ", ".join(x.rett.navn for x in brukt)
                    return f"{kvote.navn} (allerede valgt: {navn})"
        return ""

    def effektiv(v: Vurdering) -> float:
        like = sum(1 for x in valgt if x.rett.hovedprotein == v.rett.hovedprotein)
        return v.poeng - regler.samme_protein_straff * like

    def sorteringsnokkel(v: Vurdering):
        vurdering = (v.rett.vurdering or 0) if regler.vurdering_vekt else 0
        return (-effektiv(v), -vurdering, v.rett.navn, v.rett.id)

    def ledige(kandidater):
        return [v for v in kandidater if v not in valgt and len(valgt) < regler.antall]

    # 1) Krav (med reserver).
    for krav in regler.krav:
        for _ in range(krav.antall):
            if len(valgt) >= regler.antall:
                break
            oppfylt = sum(1 for x in valgt if krav.match.treffer(x.rett, p))
            if oppfylt >= krav.antall:
                break
            kandidater = [v for v in ledige(vanlige) if krav.match.treffer(v.rett, p) and not bryter_kvote(v)]
            if kandidater:
                beste = sorted(kandidater, key=sorteringsnokkel)[0]
                beste.grunner.insert(0, f"oppfyller kravet «{krav.navn}»")
                valgt.append(beste)
                continue
            funnet = False
            for nr, reserve in enumerate(krav.reserve, start=1):
                kandidater = [v for v in ledige(vanlige + reserve_kandidater)
                              if reserve.treffer(v.rett, p) and not bryter_kvote(v)]
                if kandidater:
                    beste = sorted(kandidater, key=sorteringsnokkel)[0]
                    beste.grunner.insert(0, f"reserve {nr} for kravet «{krav.navn}» ({reserve.beskriv()}), "
                                            f"fordi ingen godkjent rett oppfylte kravet denne uken")
                    valgt.append(beste)
                    advarsler.append(f"Kravet «{krav.navn}» kunne ikke oppfylles direkte – brukte reserve: "
                                     f"{beste.rett.navn}.")
                    funnet = True
                    break
            if not funnet:
                advarsler.append(f"Kravet «{krav.navn}» kunne ikke oppfylles denne uken (heller ikke med reserver).")
                break

    # 2) Fyll resten med høyest poeng, innenfor kvotene.
    while len(valgt) < regler.antall:
        kandidater = [v for v in ledige(vanlige) if not bryter_kvote(v)]
        if not kandidater:
            advarsler.append(f"Fant bare {len(valgt)} retter som oppfyller reglene.")
            break
        beste = sorted(kandidater, key=sorteringsnokkel)[0]
        if not beste.grunner:
            beste.grunner.append("godkjent av alle filtre")
        valgt.append(beste)

    # 3) Forklar hvorfor de andre ikke kom med.
    ikke_valgt = []
    for v in vanlige + reserve_kandidater:
        if v in valgt:
            continue
        if v.kun_reserve:
            v.ikke_valgt = f"bare lov som reserve for «{v.kun_reserve}»"
        else:
            v.ikke_valgt = bryter_kvote(v) or "lavere poeng enn de valgte"
        ikke_valgt.append(v)
    ikke_valgt.sort(key=lambda v: (-v.poeng, v.rett.navn))

    return Resultat(leverandor=leverandor, uke=uke, porsjoner=p, valgt=valgt, forkastet=forkastede,
                    ikke_valgt=ikke_valgt, advarsler=advarsler, modus=modus)


def valider_valg(valgte_ider: list[str], retter: list[Rett], regler: Regelsett) -> list[str]:
    """Sjekker at valgte ID-er finnes på menyen og består de harde filtrene. Returnerer feil."""
    feil = []
    etter_id = {r.id: r for r in retter}
    godkjente, forkastede = harde_filtre(retter, regler)
    forkastet_grunn = {v.rett.id: v.forkastet for v in forkastede}
    for id_ in valgte_ider:
        if id_ not in etter_id:
            feil.append(f"{id_}: finnes ikke på ukemenyen")
        elif id_ in forkastet_grunn:
            feil.append(f"{id_} ({etter_id[id_].navn}): {', '.join(forkastet_grunn[id_])}")
    return feil
