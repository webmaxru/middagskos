"""Utdataformater: tekst (terminal), markdown, JSON og en selvstendig HTML-side."""

from __future__ import annotations

import html
import json

from middagskos import NAVN, SLAGORD
from middagskos.modell import PROTEIN_VISNING
from middagskos.partnerlenker import MERKING, OPPLYSNING, Partnerlenker
from middagskos.regler import Resultat, Vurdering
from middagskos.uker import IsoUke

LEVERANDOR_NAVN = {"godtlevert": "Godtlevert", "hellofresh": "HelloFresh"}


def _uke_tekst(uke: str) -> str:
    try:
        return IsoUke.fra_tekst(uke).beskrivelse()
    except ValueError:
        return uke


def _tillegg_tekst(v: Vurdering, porsjoner: int) -> str:
    t = v.rett.tillegg_for(porsjoner)
    if t is None:
        return "tillegg ukjent"
    return "uten tillegg" if t == 0 else f"tillegg +{t:g} kr"


def _egenskaper(v: Vurdering) -> str:
    r = v.rett
    deler = [PROTEIN_VISNING.get(r.hovedprotein, r.hovedprotein)]
    if r.tilbehor:
        deler.append(", ".join(r.tilbehor))
    return " · ".join(deler)


def tekst(res: Resultat, partner: Partnerlenker | None = None, *, vis_forkastet: int = 15) -> str:
    partner = partner or Partnerlenker()
    linjer = []
    modus = "med KI" if res.modus == "ki" else "uten KI (regler)"
    linjer.append(f"{NAVN} – {LEVERANDOR_NAVN.get(res.leverandor, res.leverandor)}, {_uke_tekst(res.uke)}")
    linjer.append(f"Modus: {modus} · {res.porsjoner} personer")
    linjer.append("")
    linjer.append("UKENS VALG")
    for nr, v in enumerate(res.valgt, start=1):
        linjer.append(f"{nr}. {v.rett.navn}")
        linjer.append(f"   {_egenskaper(v)} · {_tillegg_tekst(v, res.porsjoner)}")
        linjer.append(f"   Hvorfor valgt: {'; '.join(v.grunner)}")
        if v.rett.merknader:
            linjer.append(f"   Merk: {'; '.join(v.rett.merknader)}")
        lenke, annonse = partner.lenke(res.leverandor, v.rett.lenke)
        if lenke:
            linjer.append(f"   {lenke}" + (f"  ({MERKING})" if annonse else ""))
    if res.advarsler:
        linjer.append("")
        linjer.append("ADVARSLER")
        linjer.extend(f"- {a}" for a in res.advarsler)
    if res.ikke_valgt:
        linjer.append("")
        linjer.append("GODKJENT, MEN IKKE VALGT (beste først)")
        for v in res.ikke_valgt[:8]:
            linjer.append(f"- {v.rett.navn} ({v.poeng:.1f} p): {v.ikke_valgt}")
    if res.forkastet and vis_forkastet:
        linjer.append("")
        linjer.append(f"FORKASTET ({len(res.forkastet)} retter, viser {min(vis_forkastet, len(res.forkastet))})")
        for v in sorted(res.forkastet, key=lambda v: v.rett.navn)[:vis_forkastet]:
            linjer.append(f"- {v.rett.navn}: {'; '.join(v.forkastet)}")
    ki = res.info.get("ki")
    if ki:
        linjer.append("")
        if ki.get("fra_buffer"):
            linjer.append(f"KI: svar hentet fra buffer (ingen ny kostnad), modell {ki['modell']}")
        else:
            linjer.append(f"KI: {ki['modell']}, {ki['antall_sporsmal']} retter vurdert, "
                          f"{ki['input_tokens']} input-tokens, ca. {ki['kostnad_usd']:.5f} USD")
    if partner.aktiv:
        linjer.append("")
        linjer.append(OPPLYSNING)
    return "\n".join(linjer)


def markdown(res: Resultat, partner: Partnerlenker | None = None) -> str:
    partner = partner or Partnerlenker()
    linjer = [f"## {LEVERANDOR_NAVN.get(res.leverandor, res.leverandor)} – {_uke_tekst(res.uke)}", "",
              f"Modus: {'med KI' if res.modus == 'ki' else 'uten KI (regler)'} · {res.porsjoner} personer", ""]
    for nr, v in enumerate(res.valgt, start=1):
        lenke, annonse = partner.lenke(res.leverandor, v.rett.lenke)
        navn = f"[{v.rett.navn}]({lenke})" if lenke else v.rett.navn
        linjer.append(f"{nr}. **{navn}**{' *(' + MERKING + ')*' if annonse else ''}  ")
        linjer.append(f"   {_egenskaper(v)} · {_tillegg_tekst(v, res.porsjoner)}  ")
        linjer.append(f"   *Hvorfor valgt:* {'; '.join(v.grunner)}")
    if res.advarsler:
        linjer += ["", "**Advarsler:**"] + [f"- {a}" for a in res.advarsler]
    if res.ikke_valgt:
        linjer += ["", "<details><summary>Godkjent, men ikke valgt</summary>", ""]
        linjer += [f"- {v.rett.navn} ({v.poeng:.1f} p): {v.ikke_valgt}" for v in res.ikke_valgt[:15]]
        linjer += ["", "</details>"]
    if res.forkastet:
        linjer += ["", f"<details><summary>Forkastet ({len(res.forkastet)})</summary>", ""]
        linjer += [f"- {v.rett.navn}: {'; '.join(v.forkastet)}" for v in sorted(res.forkastet, key=lambda v: v.rett.navn)]
        linjer += ["", "</details>"]
    if partner.aktiv:
        linjer += ["", f"*{OPPLYSNING}*"]
    return "\n".join(linjer)


def som_dict(res: Resultat, partner: Partnerlenker | None = None) -> dict:
    partner = partner or Partnerlenker()

    def vurdering(v: Vurdering, felt: str) -> dict:
        lenke, annonse = partner.lenke(res.leverandor, v.rett.lenke)
        d = {
            "id": v.rett.id, "navn": v.rett.navn, "hovedprotein": v.rett.hovedprotein,
            "tilbehor": v.rett.tilbehor, "rettstyper": v.rett.rettstyper, "stikkord": v.rett.stikkord,
            "tillegg_kr": v.rett.tillegg_for(res.porsjoner), "lenke": lenke, "annonselenke": annonse,
            "bilde": v.rett.bilde, "poeng": round(v.poeng, 2), "naering": v.rett.naering,
            "allergener": v.rett.allergener,
        }
        if felt == "valgt":
            d["hvorfor_valgt"] = v.grunner
            d["ki_sannsynlighet"] = v.ki_sannsynlighet
        elif felt == "forkastet":
            d["hvorfor_forkastet"] = v.forkastet
        else:
            d["hvorfor_ikke_valgt"] = v.ikke_valgt
        return d

    return {
        "leverandor": res.leverandor, "uke": res.uke, "porsjoner": res.porsjoner, "modus": res.modus,
        "valgt": [vurdering(v, "valgt") for v in res.valgt],
        "ikke_valgt": [vurdering(v, "ikke_valgt") for v in res.ikke_valgt],
        "forkastet": [vurdering(v, "forkastet") for v in res.forkastet],
        "advarsler": res.advarsler, "info": res.info,
        "opplysning_annonselenker": OPPLYSNING if partner.aktiv else None,
    }


def som_json(res: Resultat, partner: Partnerlenker | None = None) -> str:
    return json.dumps(som_dict(res, partner), ensure_ascii=False, indent=2)


HTML_MAL = """<!doctype html>
<html lang="nb">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{tittel}</title>
<style>
  :root {{ --bakgrunn: #fbf7f1; --kort: #fff; --tekst: #2b2620; --dempet: #6d6358; --aksent: #b4532a; }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; font-family: system-ui, -apple-system, "Segoe UI", sans-serif; background: var(--bakgrunn);
         color: var(--tekst); line-height: 1.5; }}
  header, main, footer {{ max-width: 960px; margin: 0 auto; padding: 1rem 1.25rem; }}
  h1 {{ margin: .5rem 0 0; font-size: 1.8rem; }}
  .slagord {{ color: var(--dempet); margin: .25rem 0 0; }}
  .retter {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 1rem; padding: 0;
            list-style: none; }}
  .rett {{ background: var(--kort); border-radius: 14px; overflow: hidden; box-shadow: 0 1px 4px rgba(0,0,0,.08); }}
  .rett img {{ width: 100%; aspect-ratio: 4 / 3; object-fit: cover; display: block; background: #eee; }}
  .rett div {{ padding: .75rem 1rem 1rem; }}
  .rett h3 {{ margin: 0 0 .35rem; font-size: 1.05rem; }}
  .meta {{ color: var(--dempet); font-size: .9rem; margin: 0 0 .5rem; }}
  .grunn {{ font-size: .9rem; margin: 0 0 .5rem; }}
  a {{ color: var(--aksent); }}
  a:focus-visible {{ outline: 3px solid var(--aksent); outline-offset: 2px; }}
  .merking {{ font-size: .8rem; color: var(--dempet); }}
  details {{ background: var(--kort); border-radius: 10px; padding: .75rem 1rem; margin: 1rem 0; }}
  footer {{ color: var(--dempet); font-size: .85rem; }}
</style>
</head>
<body>
<header>
  <h1>{navn}</h1>
  <p class="slagord">{slagord}</p>
</header>
<main>
  <h2>{undertittel}</h2>
  <p class="meta">{modus}</p>
  {advarsler}
  <ol class="retter">
{kort}
  </ol>
  {ikke_valgt}
  {forkastet}
</main>
<footer>
  {opplysning}
  <p>Laget med {navn}. Menydata fra leverandørens nettsted; sjekk alltid pris og innhold før du bestiller.</p>
</footer>
</body>
</html>
"""


def som_html(res: Resultat, partner: Partnerlenker | None = None) -> str:
    partner = partner or Partnerlenker()
    e = html.escape
    kort = []
    for v in res.valgt:
        lenke, annonse = partner.lenke(res.leverandor, v.rett.lenke)
        lenke_html = ""
        if lenke:
            lenke_html = (f'<a href="{e(lenke)}" rel="{"sponsored noopener" if annonse else "noopener"}">'
                          f"Se retten hos {e(LEVERANDOR_NAVN.get(res.leverandor, res.leverandor))}</a>")
            if annonse:
                lenke_html += f' <span class="merking">({MERKING})</span>'
        bilde = f'<img src="{e(v.rett.bilde)}" alt="" loading="lazy">' if v.rett.bilde else ""
        kort.append(
            f'    <li class="rett">{bilde}<div><h3>{e(v.rett.navn)}</h3>'
            f'<p class="meta">{e(_egenskaper(v))} · {e(_tillegg_tekst(v, res.porsjoner))}</p>'
            f'<p class="grunn"><strong>Hvorfor valgt:</strong> {e("; ".join(v.grunner))}</p>{lenke_html}</div></li>'
        )
    advarsler = ""
    if res.advarsler:
        advarsler = "<ul>" + "".join(f"<li>{e(a)}</li>" for a in res.advarsler) + "</ul>"
    ikke_valgt = ""
    if res.ikke_valgt:
        ikke_valgt = ("<details><summary>Godkjent, men ikke valgt</summary><ul>" + "".join(
            f"<li>{e(v.rett.navn)} – {e(v.ikke_valgt)}</li>" for v in res.ikke_valgt[:20]) + "</ul></details>")
    forkastet = ""
    if res.forkastet:
        forkastet = (f"<details><summary>Forkastet ({len(res.forkastet)})</summary><ul>" + "".join(
            f"<li>{e(v.rett.navn)} – {e('; '.join(v.forkastet))}</li>"
            for v in sorted(res.forkastet, key=lambda v: v.rett.navn)) + "</ul></details>")
    undertittel = f"{LEVERANDOR_NAVN.get(res.leverandor, res.leverandor)} – {_uke_tekst(res.uke)}"
    return HTML_MAL.format(
        tittel=e(f"{NAVN}: {undertittel}"), navn=e(NAVN), slagord=e(SLAGORD), undertittel=e(undertittel),
        modus=e(f"{'Valgt med KI' if res.modus == 'ki' else 'Valgt med regler (uten KI)'} · {res.porsjoner} personer"),
        advarsler=advarsler, kort="\n".join(kort), ikke_valgt=ikke_valgt, forkastet=forkastet,
        opplysning=f"<p>{e(OPPLYSNING)}</p>" if partner.aktiv else "",
    )


FORMATER = {"tekst": tekst, "markdown": markdown, "json": som_json, "html": som_html}
