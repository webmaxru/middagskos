"""KI-modus: harde filtre → én forespørsel til beslutningsmodellen → valg i koden."""

from __future__ import annotations

import copy
import sys
from dataclasses import dataclass

from middagskos.ki.klient import Beslutningsklient, KIFeil, pris_per_million
from middagskos.ki.kvote import Kvoteteller
from middagskos.ki.sporing import buffernavn, klientnavn, loggpost
from middagskos.modell import PROTEIN_VISNING, Rett
from middagskos.nett import Hurtigbuffer
from middagskos.regler import Kvote, Matcher, Regelsett, Resultat, harde_filtre, valider_valg, velg

INSTRUKS = (
    "Du hjelper en norsk husholdning å velge middager fra ukens matkassemeny. "
    "Vurder hver rett opp mot husholdningens ønsker. Svar ja (sant) hvis retten passer godt, "
    "nei (usant) hvis den bryter med et ønske eller passer dårlig."
)


def standard_regler(porsjoner: int = 4, antall: int = 5, maks_tillegg_kr: float | None = 0.0) -> Regelsett:
    """Minimumsregler når brukeren bare har skrevet fritekst: variasjon og ingen tillegg."""
    r = Regelsett(porsjoner=porsjoner, antall=antall, maks_tillegg_kr=maks_tillegg_kr)
    for navn, match in [("maks én pasta", {"rettstype": ["pasta"]}), ("maks én burger", {"rettstype": ["burger"]}),
                        ("maks én taco", {"rettstype": ["taco"]}), ("maks én svinerett", {"protein": ["svin"]})]:
        r.maks.append(Kvote(navn, Matcher(match), 1))
    return r


def _sporsmalstekst(rett: Rett, porsjoner: int) -> str:
    deler = [rett.fullt_navn, f"hovedprotein: {PROTEIN_VISNING.get(rett.hovedprotein, rett.hovedprotein)}"]
    if rett.tilbehor:
        deler.append("tilbehør: " + ", ".join(rett.tilbehor))
    if rett.rettstyper:
        deler.append("type: " + ", ".join(rett.rettstyper))
    stikkord = [s for s in rett.stikkord if s in ("kjottdeig", "laksefilet", "ferdiglaget", "inneholder_svin")]
    if stikkord:
        deler.append("merket: " + ", ".join(s.replace("_", " ").replace("kjottdeig", "kjøttdeig") for s in stikkord))
    return "Passer denne middagen husholdningens ønsker? " + " | ".join(deler)


def bygg_foresporsel(kandidater: list[Rett], onsker: str, porsjoner: int) -> tuple[dict, dict, dict]:
    """Returnerer (state, questions, navn→rett-id). Korte spørsmålsnavn sparer tokens."""
    tilstand = {"instruks": INSTRUKS, "husholdningens_onsker": onsker.strip()}
    sporsmal, navn_til_id = {}, {}
    for nr, rett in enumerate(kandidater, start=1):
        navn = f"r{nr}"
        navn_til_id[navn] = rett.id
        sporsmal[navn] = {"type": "noul", "instructions": _sporsmalstekst(rett, porsjoner)}
    return tilstand, sporsmal, navn_til_id


@dataclass
class KIForbruk:
    modell: str
    input_tokens: int
    output_tokens: int
    kostnad_usd: float
    fra_buffer: bool
    antall_sporsmal: int
    varighet_s: float = 0.0


def ki_velg(retter: list[Rett], onsker: str, klient: Beslutningsklient, *, regler: Regelsett | None = None,
            leverandor: str = "", uke: str = "", buffer: Hurtigbuffer | None = None,
            kvote: Kvoteteller | None = None, bruker: str = "lokal", kombiner_regelpoeng: bool = False,
            logg=sys.stderr, sporing: list | None = None) -> Resultat:
    """Velger retter med KI. Kaster ``KIFeil`` ved feil og ``KvoteOverskredet`` når kvoten er brukt opp.

    ``sporing`` er en liste som får ett innslag per modellkall (forespørsel, svar og tokens)."""
    if not onsker or not onsker.strip():
        raise KIFeil("Ønskene (prompten) er tomme.")
    regler = regler or standard_regler()
    godkjente, _ = harde_filtre(retter, regler)
    kandidater = [v.rett for v in godkjente]
    if not kandidater:
        raise KIFeil("Ingen retter igjen etter de harde filtrene – ingenting å vurdere.")

    tilstand, sporsmal, navn_til_id = bygg_foresporsel(kandidater, onsker, regler.porsjoner)
    navn_i_buffer = buffernavn(klient, tilstand, sporsmal)
    tittel = f"Vurderer {len(sporsmal)} retter"

    lagret = buffer.les(leverandor or "ukjent", uke or "ukjent", navn_i_buffer, ignorer_ttl=True) if buffer else None
    if lagret is not None:
        sannsynligheter = lagret["sannsynligheter"]
        forbruk = KIForbruk(lagret["modell"], 0, 0, 0.0, True, len(sporsmal))
        if sporing is not None:
            sporing.append(loggpost("velg", tittel, klient, tilstand, sporsmal, lagret=lagret))
    else:
        if kvote is not None:
            kvote.sjekk(bruker, uke or "ukjent")
        svar = klient.vurder(tilstand, sporsmal)
        if sporing is not None:
            sporing.append(loggpost("velg", tittel, klient, tilstand, sporsmal, svar=svar))
        sannsynligheter = svar.sannsynligheter
        kostnad = svar.input_tokens / 1_000_000 * pris_per_million()
        forbruk = KIForbruk(svar.modell, svar.input_tokens, svar.output_tokens, kostnad, False,
                            len(sporsmal), svar.varighet_s)
        if buffer is not None:
            buffer.skriv(leverandor or "ukjent", uke or "ukjent", navn_i_buffer,
                         {"sannsynligheter": sannsynligheter, "modell": svar.modell,
                          "input_tokens": svar.input_tokens, "output_tokens": svar.output_tokens},
                         kilde=klientnavn(klient))
        if kvote is not None:
            kvote.registrer(bruker, uke or "ukjent")
        if logg is not None:
            print(f"[KI] {klientnavn(klient)}/{svar.modell}: {svar.input_tokens} input-tokens, "
                  f"{svar.output_tokens} output-tokens, ca. {kostnad:.6f} USD, {svar.varighet_s:.1f} s",
                  file=logg)

    # --- Validering av modellens svar: bare kjente spørsmål teller.
    advarsler = []
    ukjente = sorted(set(sannsynligheter) - set(navn_til_id))
    if ukjente:
        advarsler.append(f"Modellen svarte på {len(ukjente)} spørsmål vi ikke stilte – ignorert.")
    mangler = sorted(set(navn_til_id) - set(sannsynligheter))
    if mangler:
        advarsler.append(f"Modellen ga ikke svar for {len(mangler)} retter – de får 0.")
    ekstern = {navn_til_id[n]: max(0.0, min(1.0, float(p))) for n, p in sannsynligheter.items() if n in navn_til_id}

    brukte_regler = copy.deepcopy(regler)
    if not kombiner_regelpoeng:
        brukte_regler.poeng = []
        brukte_regler.vurdering_vekt = 0.0
    resultat = velg(retter, brukte_regler, leverandor=leverandor, uke=uke, ekstern_poeng=ekstern,
                    ekstern_vekt=10.0, modus="ki")

    # --- Siste sikkerhetsnett: alle valg må finnes på menyen og bestå de harde filtrene.
    feil = valider_valg([v.rett.id for v in resultat.valgt], retter, regler)
    if feil:
        raise KIFeil("Ugyldige valg etter KI (skal ikke skje): " + "; ".join(feil))

    resultat.advarsler = advarsler + resultat.advarsler
    resultat.info["ki"] = forbruk.__dict__
    if kvote is not None:
        resultat.info["ki"]["gjenstaende_gratis"] = kvote.gjenstaar(bruker, uke or "ukjent")
    return resultat
