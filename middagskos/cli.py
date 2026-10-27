"""Kommandolinje for Middagskos.

Eksempler:
    middagskos uker
    middagskos meny --leverandor godtlevert --uke 2026-W45
    middagskos velg --leverandor godtlevert --uke 2026-W45 --regler eksempler/regler.toml
    middagskos ki --leverandor godtlevert --uke 2026-W45 --prompt eksempler/prompt.txt --regler eksempler/regler.toml
    middagskos oppdater --antall-uker 3
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from middagskos import NAVN, SLAGORD, __version__
from middagskos.klassifisering import normaliser
from middagskos.leverandorer import LEVERANDORER, hent_leverandor
from middagskos.leverandorer.base import Ukemeny
from middagskos.modell import PROTEIN_VISNING
from middagskos.nett import HoefligKlient, Hurtigbuffer, NettFeil, standard_bufferkatalog
from middagskos.partnerlenker import Partnerlenker
from middagskos.regler import RegelFeil, Regelsett, velg
from middagskos.uker import IsoUke, godtlevert_frist, neste_salgsuke
from middagskos.utdata import FORMATER


UKEDAGER = ["mandag", "tirsdag", "onsdag", "torsdag", "fredag", "lørdag", "søndag"]
ALLE = "alle"


def _leverandorer(args, regler: Regelsett | None = None) -> list[str]:
    """«alle» (standard) gir alle registrerte leverandører – nye adaptere dukker opp automatisk."""
    valg = args.leverandor or (regler.leverandor if regler else None) or ALLE
    return sorted(LEVERANDORER) if valg == ALLE else [valg]


def _buffer(args) -> Hurtigbuffer:
    return Hurtigbuffer(Path(args.buffer) if args.buffer else standard_bufferkatalog(), args.ttl)


def _uke(args) -> IsoUke:
    return IsoUke.fra_tekst(args.uke) if args.uke else neste_salgsuke()


def _meny(args, leverandor: str | None = None) -> Ukemeny:
    uke = _uke(args)
    args = argparse.Namespace(**{**vars(args), "leverandor": leverandor or args.leverandor})
    if getattr(args, "fra_database", None):
        from middagskos.database import koble_til, retter_for_uke

        retter = retter_for_uke(koble_til(args.fra_database), args.leverandor, str(uke))
        if not retter:
            raise SystemExit(f"Fant ikke {args.leverandor} {uke} i databasen. Kjør «{NAVN.lower()} oppdater» først.")
        meny = Ukemeny(args.leverandor, uke, retter, kilde=args.fra_database)
    else:
        lev = hent_leverandor(args.leverandor, buffer=_buffer(args), klient=HoefligKlient(frakoblet=args.frakoblet))
        meny = lev.ukemeny(uke)
    if getattr(args, "synlig_liste", None):
        meny = begrens_til_synlig_liste(meny, Path(args.synlig_liste).read_text(encoding="utf-8"))
    return meny


def begrens_til_synlig_liste(meny: Ukemeny, tekst: str, logg=sys.stderr) -> Ukemeny:
    """Behold bare rettene som står i en innlimt liste (f.eks. kopiert fra «Min matkasse»).

    Linjer som «4personer Elgburger med rørte tyttebær …» eller «• Elgburger …» godtas.
    """
    navn = []
    for linje in re.split(r"[\n•]+", tekst):
        linje = re.sub(r"^\s*(?:[-*]|\d+[.)])?\s*(?:\d+\s*personer)?\s*", "", linje, flags=re.I).strip()
        if len(linje) >= 4:
            navn.append(linje)
    beholdt, uten_treff = [], []
    for n in navn:
        mal = normaliser(n).strip()
        treff = [r for r in meny.retter if normaliser(r.fullt_navn).strip().startswith(mal[:40])]
        if treff:
            beholdt.extend(t for t in treff if t not in beholdt)
        else:
            uten_treff.append(n)
    if uten_treff and logg:
        print("Fant ikke disse i ukemenyen: " + "; ".join(uten_treff), file=logg)
    return Ukemeny(meny.leverandor, meny.uke, beholdt, meny.kilde, meny.merknader + ["begrenset til innlimt liste"])


def kommando_uker(args) -> int:
    uke = neste_salgsuke()
    print(f"Neste uke som kan bestilles hos Godtlevert: {uke.beskrivelse()}")
    for i in range(3):
        u = uke.pluss(i)
        frist = godtlevert_frist(u)
        print(f"  {u}: levering {u.mandag():%d.%m}–{u.sondag():%d.%m}, "
              f"bestillingsfrist {UKEDAGER[frist.weekday()]} {frist:%d.%m} kl. {frist:%H:%M}")
    print("HelloFresh selger normalt samme uke; fristen kan avvike – sjekk «Mine leveranser».")
    return 0


def menyer(args, regler: Regelsett | None = None, logg=None) -> list[Ukemeny]:
    """Henter ukemenyene for valgt(e) leverandør(er).

    Med «alle» hoppes en leverandør som feiler eller har tom meny over, med en advarsel –
    én leverandør som er nede skal ikke stoppe hele kjøringen. Med én bestemt leverandør
    blir feilen stående (brukeren ba om akkurat den).
    """
    logg = logg or sys.stderr
    navneliste = _leverandorer(args, regler)
    if len(navneliste) == 1 and (args.leverandor or (regler.leverandor if regler else ALLE)) != ALLE:
        return [_meny(args, navneliste[0])]
    resultat = []
    for navn in navneliste:
        visning = LEVERANDORER[navn].visningsnavn
        try:
            meny = _meny(args, navn)
        except (Exception, SystemExit) as feil:  # noqa: BLE001 – alt som stopper én leverandør
            print(f"Advarsel: hopper over {visning} – klarte ikke å hente menyen ({feil}).", file=logg)
            continue
        if not [r for r in meny.retter if r.navn]:
            print(f"Advarsel: hopper over {visning} – menyen for {meny.uke} er tom eller ikke publisert ennå.",
                  file=logg)
            continue
        resultat.append(meny)
    if not resultat:
        raise SystemExit("Fant ingen leverandør med meny for denne uken.")
    return resultat


def kommando_meny(args) -> int:
    for meny in menyer(args):
        _vis_meny(args, meny)
    return 0


def _vis_meny(args, meny: Ukemeny) -> int:
    p = args.porsjoner or 4
    if args.format == "json":
        import json

        print(json.dumps({"leverandor": meny.leverandor, "uke": str(meny.uke),
                          "retter": [r.til_dict() for r in meny.retter]}, ensure_ascii=False, indent=2))
        return 0
    print(f"{LEVERANDORER[meny.leverandor].visningsnavn} – {meny.uke.beskrivelse()} – {len(meny.retter)} retter")
    for m in meny.merknader:
        print(f"Merk: {m}")
    for r in sorted(meny.retter, key=lambda r: (r.hovedprotein, r.navn)):
        tillegg = r.tillegg_for(p)
        t = "?" if tillegg is None else ("" if tillegg == 0 else f" +{tillegg:g} kr")
        print(f"- [{PROTEIN_VISNING.get(r.hovedprotein, r.hovedprotein):>14}] {r.navn}{t}")
    return 0


def samlet_anbefaling(resultater: list) -> str:
    """Hvilken leverandør passer best denne uken? Flest fulle valg, færrest advarsler, høyest poengsum."""
    if len(resultater) < 2:
        return ""
    def nokkel(res):
        return (len(res.valgt), -len(res.advarsler), sum(v.poeng for v in res.valgt))
    beste = max(resultater, key=nokkel)
    navn = LEVERANDORER[beste.leverandor].visningsnavn
    detaljer = ", ".join(f"{LEVERANDORER[r.leverandor].visningsnavn}: {len(r.valgt)} retter, "
                         f"{sum(v.poeng for v in r.valgt):.1f} poeng, {len(r.advarsler)} advarsler" for r in resultater)
    return (f"SAMLET ANBEFALING: {navn} passer best med reglene deres denne uken ({detaljer}). "
            "Rettene kan ikke blandes på tvers av leverandører i én kasse.")


def _skriv_resultater(args, resultater: list) -> None:
    partner = Partnerlenker.last(args.innstillinger)
    if args.format == "json":
        import json

        from middagskos.utdata import som_dict

        data = [som_dict(r, partner) for r in resultater]
        print(json.dumps(data[0] if len(data) == 1 else {"per_leverandor": data,
                         "samlet_anbefaling": samlet_anbefaling(resultater)}, ensure_ascii=False, indent=2))
        return
    deler = [FORMATER[args.format](r, partner) for r in resultater]
    anbefaling = samlet_anbefaling(resultater)
    if args.format == "html" and len(deler) > 1:
        print(deler[0].replace("</main>", f"<p><strong>{anbefaling}</strong></p></main>"))
        for d in deler[1:]:
            print(d)
        return
    print(("\n\n" + "=" * 70 + "\n\n").join(deler))
    if anbefaling:
        print("\n" + anbefaling)


def kommando_velg(args) -> int:
    regler = Regelsett.fra_fil(args.regler)
    if args.porsjoner:
        regler.porsjoner = args.porsjoner
    resultater = []
    for meny in menyer(args, regler):
        res = velg(meny.retter, regler, leverandor=meny.leverandor, uke=str(meny.uke))
        res.advarsler = meny.merknader + liten_meny_advarsel(meny, regler.antall) + res.advarsler
        resultater.append(res)
    _skriv_resultater(args, resultater)
    # Med flere leverandører holder det at minst én ga et fullt forslag.
    return 0 if any(len(r.valgt) == regler.antall for r in resultater) else 2


def liten_meny_advarsel(meny: Ukemeny, antall: int) -> list[str]:
    """Kokkeløren har 3 faste retter, Oda 4 tips – si fra når menyen er mindre enn ønsket antall."""
    n = len([r for r in meny.retter if r.navn])
    if n >= antall:
        return []
    return [f"{LEVERANDORER[meny.leverandor].visningsnavn} har bare {n} retter denne uken – du ønsket "
            f"{antall}. Viser de som består reglene."]


def kommando_ki(args) -> int:
    from middagskos.ki import KIFeil, klient_fra_miljo, ki_velg
    from middagskos.ki.kvote import Kvoteteller, KvoteOverskredet
    from middagskos.ki.velger import standard_regler

    onsker = Path(args.prompt).read_text(encoding="utf-8") if args.prompt else args.tekst
    if not onsker:
        raise SystemExit("Oppgi ønskene med --prompt FIL eller --tekst «…».")
    regler = Regelsett.fra_fil(args.regler) if args.regler else standard_regler(args.porsjoner or 4)
    if args.porsjoner:
        regler.porsjoner = args.porsjoner
    buffer = _buffer(args)
    kvote = Kvoteteller(Path(buffer.katalog) / "ki-kvoter.json") if not args.uten_kvote else None
    resultater = []
    try:
        klient = klient_fra_miljo(args.ki_leverandor)
        for meny in menyer(args, regler):
            resultater.append(ki_velg(meny.retter, onsker, klient, regler=regler, leverandor=meny.leverandor,
                                      uke=str(meny.uke), buffer=buffer, kvote=kvote, bruker=args.bruker,
                                      kombiner_regelpoeng=args.kombiner))
    except (KIFeil, KvoteOverskredet) as feil:
        print(f"KI-modus feilet: {feil}", file=sys.stderr)
        return 3
    _skriv_resultater(args, resultater)
    return 0


def kommando_oppdater(args) -> int:
    from middagskos.database import oppdater

    rapport = oppdater(args.database, leverandorer=args.leverandor or None, fra_uke=args.fra_uke,
                       antall_uker=args.antall_uker, bufferkatalog=args.buffer, historikk=args.historikk,
                       til_uke=args.til_uke, maks_uker=args.maks_uker,
                       maks_detaljkall=None if args.maks_detaljkall < 0 else args.maks_detaljkall,
                       beregn_naering=not args.uten_beregning, tving=args.tving)
    feil = [u for u in rapport["uker"] if u["status"].startswith("feil")]
    ok = [u for u in rapport["uker"] if u["status"] == "ok"]
    print(f"Database: {rapport['database']} – {len(ok)} uker lagret, {len(feil)} feil, "
          f"{rapport['nettkall']} nettkall.")
    return 1 if feil else 0


def kommando_dekning(args) -> int:
    from middagskos.database import dekning, koble_til

    tall = dekning(koble_til(args.database))
    if args.format == "json":
        import json

        print(json.dumps(tall, ensure_ascii=False, indent=2))
        return 0
    for lev, t in tall.items():
        r = t["retter"] or 1
        print(f"{LEVERANDORER[lev].visningsnavn if lev in LEVERANDORER else lev}: {t['uker']} uker "
              f"({t['forste_uke']}–{t['siste_uke']}), {t['retter']} unike retter")
        print(f"  næring fra leverandør {t['naering_fra_leverandor']} ({t['naering_fra_leverandor'] / r:.0%}), "
              f"beregnet {t['naering_beregnet']} ({t['naering_beregnet'] / r:.0%}), "
              f"mangler {t['uten_naering']} ({t['uten_naering'] / r:.0%}); "
              f"allergener kjent {t['allergener_kjent']} ({t['allergener_kjent'] / r:.0%})")
    return 0


def kommando_matvaretabellen(args) -> int:
    from middagskos.matvaretabellen import last_ned

    sti = last_ned()
    print(f"Lastet ned Matvaretabellen til {sti}. Kilde: Matvaretabellen (Mattilsynet), matvaretabellen.no.")
    return 0


def kommando_tom_buffer(args) -> int:
    print(f"Slettet {_buffer(args).tom(args.leverandor)} bufrede filer.")
    return 0


def lag_parser() -> argparse.ArgumentParser:
    felles = argparse.ArgumentParser(add_help=False)
    felles.add_argument("--buffer", help="katalog for bufrede svar (standard: ~/.cache/middagskos)")
    felles.add_argument("--ttl", type=float, default=12.0, help="levetid for buffer i timer (standard 12)")
    felles.add_argument("--frakoblet", action="store_true", help="ikke bruk nettet – bare buffer")
    felles.add_argument("--innstillinger", help="TOML-fil med f.eks. [partnerlenker]")

    meny = argparse.ArgumentParser(add_help=False)
    meny.add_argument("-l", "--leverandor", choices=sorted(LEVERANDORER) + [ALLE],
                      help="min leverandør, eller «alle» = det spiller ingen rolle (standard: fra regelfilen, ellers alle)")
    meny.add_argument("-u", "--uke", help="ISO-uke, f.eks. 2026-W45 (standard: neste uke som kan bestilles)")
    meny.add_argument("-p", "--porsjoner", type=int, help="antall personer (overstyrer regelfilen)")
    meny.add_argument("--synlig-liste", help="fil med rettene du faktisk ser – én per linje")
    meny.add_argument("--fra-database", metavar="FIL", help="les uken fra SQLite-databasen i stedet for nettet")

    parser = argparse.ArgumentParser(prog="middagskos", description=f"{NAVN} – {SLAGORD}")
    parser.add_argument("--versjon", action="version", version=f"{NAVN} {__version__}")
    under = parser.add_subparsers(dest="kommando", required=True, metavar="KOMMANDO")

    p = under.add_parser("uker", help="vis hvilken uke som kan bestilles og fristene")
    p.set_defaults(funksjon=kommando_uker)

    p = under.add_parser("meny", parents=[felles, meny], help="vis ukemenyen")
    p.add_argument("-f", "--format", choices=["tekst", "json"], default="tekst")
    p.set_defaults(funksjon=kommando_meny)

    p = under.add_parser("velg", parents=[felles, meny], help="velg ukens retter med regler (uten KI)")
    p.add_argument("-r", "--regler", required=True, help="regelfil (TOML), se eksempler/regler.toml")
    p.add_argument("-f", "--format", choices=sorted(FORMATER), default="tekst")
    p.set_defaults(funksjon=kommando_velg)

    p = under.add_parser("ki", parents=[felles, meny], help="velg ukens retter ut fra ønsker i fritekst (KI)")
    p.add_argument("--prompt", help="fil med ønskene i fritekst")
    p.add_argument("--tekst", help="ønskene direkte på kommandolinjen")
    p.add_argument("-r", "--regler", help="regelfil for harde filtre og kvoter (valgfri)")
    p.add_argument("--ki-leverandor", choices=["typesafe", "azure", "mock"],
                   help="overstyr MIDDAGSKOS_KI_LEVERANDOR")
    p.add_argument("--bruker", default="lokal", help="bruker-ID for gratiskvoten")
    p.add_argument("--uten-kvote", action="store_true", help="ikke tell mot gratiskvoten (lokal bruk)")
    p.add_argument("--kombiner", action="store_true", help="legg regelfilens poeng til KI-vurderingen")
    p.add_argument("-f", "--format", choices=sorted(FORMATER), default="tekst")
    p.set_defaults(funksjon=kommando_ki)

    p = under.add_parser("oppdater", parents=[felles], help="hent kommende uker til den lokale databasen")
    p.add_argument("--database", help="SQLite-fil (standard: ~/.cache/middagskos/middagskos.sqlite)")
    p.add_argument("-l", "--leverandor", action="append", choices=sorted(LEVERANDORER))
    p.add_argument("--fra-uke", help="første uke (standard: neste uke som kan bestilles)")
    p.add_argument("--antall-uker", type=int, default=3, help="antall kommende uker (standard 3)")
    p.add_argument("--historikk", action="store_true",
                   help="hent også tidligere uker, så langt tilbake som hver leverandørs API gir data")
    p.add_argument("--til-uke", help="siste historiske uke (standard: uken før neste salgsuke)")
    p.add_argument("--maks-uker", type=int, help="maks antall nye historiske uker per leverandør i denne kjøringen")
    p.add_argument("--maks-detaljkall", type=int, default=60,
                   help="maks ekstra kall for oppskriftsdetaljer per leverandør (−1 = ingen grense, standard 60)")
    p.add_argument("--uten-beregning", action="store_true", help="ikke beregn næring via Matvaretabellen")
    p.add_argument("--tving", action="store_true", help="hent historiske uker på nytt selv om de finnes")
    p.set_defaults(funksjon=kommando_oppdater)

    p = under.add_parser("dekning", help="vis hvor mange uker og hvor mye næringsdata databasen har")
    p.add_argument("--database", help="SQLite-fil (standard: ~/.cache/middagskos/middagskos.sqlite)")
    p.add_argument("-f", "--format", choices=["tekst", "json"], default="tekst")
    p.set_defaults(funksjon=kommando_dekning)

    p = under.add_parser("matvaretabellen", help="last ned Matvaretabellen på nytt (oppdateres årlig)")
    p.set_defaults(funksjon=kommando_matvaretabellen)

    p = under.add_parser("tom-buffer", parents=[felles], help="slett bufrede svar")
    p.add_argument("-l", "--leverandor", choices=sorted(LEVERANDORER))
    p.set_defaults(funksjon=kommando_tom_buffer)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = lag_parser().parse_args(argv)
    try:
        return args.funksjon(args)
    except (RegelFeil, ValueError) as feil:
        print(f"Feil: {feil}", file=sys.stderr)
        return 1
    except NettFeil as feil:
        print(f"Nettfeil: {feil}", file=sys.stderr)
        return 4
