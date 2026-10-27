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


def kommando_meny(args) -> int:
    for navn in _leverandorer(args):
        _vis_meny(args, _meny(args, navn))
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
    for navn in _leverandorer(args, regler):
        meny = _meny(args, navn)
        res = velg(meny.retter, regler, leverandor=meny.leverandor, uke=str(meny.uke))
        res.advarsler = meny.merknader + res.advarsler
        resultater.append(res)
    _skriv_resultater(args, resultater)
    return 0 if all(len(r.valgt) == regler.antall for r in resultater) else 2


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
        for navn in _leverandorer(args, regler):
            meny = _meny(args, navn)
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
                       antall_uker=args.antall_uker, bufferkatalog=args.buffer)
    feil = [u for u in rapport["uker"] if u["status"].startswith("feil")]
    print(f"Database: {rapport['database']} – {len(rapport['uker']) - len(feil)} uker ok, {len(feil)} feil, "
          f"{rapport['nettkall']} nettkall.")
    return 1 if feil else 0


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
    p.add_argument("--antall-uker", type=int, default=3)
    p.set_defaults(funksjon=kommando_oppdater)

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
