# Ukentlig oppdatering og database

`middagskos oppdater` henter kommende uker fra matkassene og inneværende ukes middagstips fra Oda, og lagrer dem i en lokal
SQLite-database (standard `~/.cache/middagskos/middagskos.sqlite`, eller `MIDDAGSKOS_DATABASE`).
Kommandoen er idempotent: samme uke kan lagres mange ganger uten duplikater.

```bash
middagskos oppdater                     # matkasser: neste salgsuke + 2; Oda: inneværende uke
middagskos oppdater --fra-uke 2026-W40 --antall-uker 8 -l godtlevert
middagskos velg --fra-database ~/.cache/middagskos/middagskos.sqlite -u 2026-W45 -r eksempler/regler.toml
```

Oda følger ikke matkassenes bestillingsfrist. Etter tirsdag kan neste salgsuke ligge to uker frem,
mens Oda fortsatt bare viser inneværende ukes tips. Standardoppdateringen henter derfor Oda én gang
for den faktiske ISO-uken. Et eksplisitt `--fra-uke` beholder det valgte intervallet; uker Oda ikke
tilbyr, rapporteres som tomme. Nettsiden merker standardvalget for Oda som «siste tips».

I produksjon publiserer Azure-tidsutløseren menyene onsdag 05:00 UTC. For manuell publisering brukes
Actions-arbeidsflyten **Oppdater menyer nå**, som kaller `POST /api/oppdater` med funksjonsnøkkel.
Se [AZURE.md, 3.8](AZURE.md#38-første-deploy-og-første-oppdatering) for rekkefølgen etter første deploy.

## Historikk (engangsimport)

```bash
middagskos oppdater --historikk                         # alle uker hvert API gir, så langt tilbake det går
middagskos oppdater --historikk -l godtlevert --maks-uker 20   # i porsjoner: 20 nye uker per kjøring
middagskos oppdater --historikk --maks-detaljkall -1    # HelloFresh: hent detaljer for alle oppskrifter
middagskos dekning                                      # uker, retter og næringsdekning per leverandør
```

- Hvor langt tilbake: `tidligste_uke` per adapter – Godtlevert 2024-W01, HelloFresh 2024-W40.
  Oda har bare inneværende uke.
- Uker som allerede ligger i databasen hoppes over **uten nettkall**, så importen kan avbrytes og
  fortsettes. Tomme historiske uker huskes (`uke.status = 'tom'`). `--tving` henter på nytt.
- Høflighet: minst 2 sekunder mellom kall til samme vert, svar bufres på disk (meny per uke,
  HelloFresh-oppskrifter per oppskrift uten utløp).
- HelloFresh-menysvaret har næring, men tomme ingredienslister. Ingredienser, mengder og allergener
  krever ett kall per oppskrift (`/gw/recipes/recipes/<id>`). Standard tak: 60 nye detaljkall per
  kjøring (`--maks-detaljkall`), slik at den ukentlige jobben holder seg kort; resten tas neste gang.
- Næring som mangler hos leverandøren (Oda) beregnes fra ingrediensmengdene via
  Matvaretabellen og merkes «beregnet» (`--uten-beregning` slår det av). Leverandørens tall
  overskrives aldri.

## Tabeller

| Tabell | Innhold |
|---|---|
| `leverandor` | id (godtlevert, hellofresh, oda) og visningsnavn |
| `uke` | leverandør + ISO-uke, antall retter, når den ble hentet, `status` (ok/tom) |
| `rett` | én rad per rett: navn, protein, tilbehør, rettstyper, lenke, bilde, vurdering, `allergener_kjent` |
| `meny` | hvilke retter som var på menyen hvilken uke, med tillegg per porsjonsstørrelse |
| `ingrediens` | unike ingrediensnavn |
| `rett_ingrediens` | rett ↔ ingrediens med `mengde`, `enhet` og `porsjoner` (mengden gjelder hele oppskriften for så mange porsjoner) |
| `naeringsinnhold` | per porsjon: kcal, protein, fett, karbohydrater, fiber, salt; `kilde` («fra leverandør»/«beregnet»), `dekning` |
| `allergen` | allergener per rett (bare det leverandøren oppgir, ikke «kan inneholde spor av») |

Rett-ID-ene er leverandørens egne oppskrifts-ID-er med prefiks (`GL-133865`, `HF-6a95a1ea…`,
`ODA-4696`) og er stabile på tvers av kjøringer. Eldre databasefiler får nye kolonner
automatisk.

## Fjernede leverandører

Kokkeløren er fjernet: fast meny, kunden velger ikke selv (se [LEVERANDORER.md](LEVERANDORER.md)).
Oppdateringsjobben i API-et tar leverandører som ikke lenger finnes i `LEVERANDORER` ut av
`indeks.json` ved neste kjøring, også når ingen nye uker publiseres (rapporten har feltet
`fjernet_fra_indeks`). Gamle menyfiler i blob-lageret (`meny/kokkeloren/…`) og gamle rader i en
eksisterende lokal database (`leverandor`, `uke`, `rett`, `meny` …) slettes **ikke**: lageret har ingen
slettefunksjon, API-et avviser ukjente leverandører, og `velg`/`meny` leser bare de registrerte.
`middagskos dekning` viser de gamle radene med leverandør-ID-en til databasefilen lages på nytt eller
ryddes for hånd.

## Beregnet næring (Matvaretabellen)

`middagskos/matvaretabellen.py` + `middagskos/data/matvaretabellen.json` (kompakt uttrekk av
[Matvaretabellen](https://www.matvaretabellen.no/api/), Mattilsynet – åpne data, oppgi som kilde).
`middagskos matvaretabellen` laster ned en ny versjon (tabellen oppdateres årlig om høsten).

Slik regnes det: ingrediensnavn → matvare via en håndlaget synonymliste (≈200 nøkkelord), mengde →
gram (g, dl, ss, ts, stk, fedd, boks, pakke …, med matvarens egen vekt per dl/stk der den finnes),
sum delt på antall porsjoner. «Olje 0 ss» (stekefett hjemmefra) regnes som 1 ss per 2 porsjoner.
En verdi lagres bare når minst 60 % av ingredienslinjene og 85 % av den kjente vekten ble funnet.

**Nøyaktighet**, målt mot Godtleverts egne tall for uke 45 2026 (de har både mengder og næring):
beregning godkjent for 129 av 150 retter; median avvik i kcal 12 % (median skjevhet −3 %), 64 % av
rettene innenfor ±20 %. Beregnede tall er derfor anslag – godt nok til å sortere bort de tyngste
rettene, ikke til nøyaktig kaloritelling.

## Cron

```cron
# Hver onsdag kl. 07:15 (etter at Godtleverts frist tirsdag kveld har passert)
15 7 * * 3  cd /sti/til/middagskos && python3 -m middagskos oppdater >> oppdater.log 2>&1
```

## GitHub Actions (eksempel)

Arbeidsflyter i `.github/workflows/` forvaltes av drifts-oppsettet. Et minimalt eksempel:

```yaml
name: Ukentlig menyoppdatering
on:
  schedule:
    - cron: "15 6 * * 3"   # onsdag 06:15 UTC
  workflow_dispatch:
jobs:
  oppdater:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: "3.12" }
      - run: python -m middagskos oppdater --database data/middagskos.sqlite --antall-uker 3
      - uses: actions/upload-artifact@v4
        with: { name: middagskos-database, path: data/middagskos.sqlite }
```

Merk: Hent bare det dere trenger. Historikk langt bakover (begge API-ene ga data tilbake til 2024) bør
hentes én gang, ikke hver uke.
