# Middagskos 🍲

*Kos deg med middagen – vi tar oss av velgingen.*

Middagskos hjelper norske husholdninger å velge ukens middager fra matkassene til
**Godtlevert** og **HelloFresh**, og fra Odas «Ukens middagstips». Du forteller hva dere liker – ved å
krysse av, med vanlige ord eller i en regelfil – og Middagskos foreslår fem retter for neste uke, med en forklaring på hvorfor hver
rett ble valgt og hvorfor de andre ble valgt bort.

Prosjektet ble til hjemme hos en familie som brukte for mye tid hver søndag på å bla gjennom 150
retter, sjekke pristillegg for riktig porsjonsstørrelse og huske hvem som ikke spiser hva. Nå gjør
Middagskos grovarbeidet, og den som lager maten har fortsatt siste ord.

**Prøv nettsiden:** https://middagskos.no – ✨ **Beskriv hva dere liker** (bruker KI, Microsoft-Decision-1)
eller **Velg selv** (kryss av, alltid gratis).

**Veien videre:** [Roadmap – Middagskos for hele Norge](ROADMAP.md) beskriver prioriterte forbedringer,
nye funksjoner og hvordan tjenesten skal bli nyttig for norske matkassehusholdninger i stor skala.

## For deg som bare vil finne middag

På nettsiden trenger du ingen konto eller tekniske forkunnskaper, og planleggeren ligger på første
skjermbilde:

1. Velg matkasse, menyuke, personer og antall middager. **Unngå retter med pristillegg** er på fra start.
2. Velg hvordan du vil finne middager:
   - **✨ Beskriv hva dere liker** (valgt fra start): skriv med vanlige ord og trykk
     **Velg middager med KI**. Dette valget bruker KI: teksten sendes til en beslutningsmodell.
     Under **Eksempler** kan du låne en av **24 eksempeltekster**.
   - **Velg selv**: kryss av for det som passer og trykk **Finn middager**. Her brukes ingen KI, og det
     er alltid gratis.
3. La **Lagre som filter jeg kan bruke uten KI** stå på, så gjør samme klikk teksten om til et vanlig
   filter. Nettleseren lagrer filteret (aldri teksten) og viser det øverst som **Ditt lagrede filter**.
   Neste gang trenger du ikke KI: bruk **Finn middager med filteret**. **Slett filter** fjerner det igjen.

Ett klikk på KI-knappen bruker høyst ett av de gratis KI-valgene i uka, og nøyaktig samme klikk på nytt
er gratis. Nettsiden har nøytrale standardvalg, ikke familiens eksempelregler. Den innebygde
veiledningen forklarer alle valg, lagring og begrensninger. Se også
[full brukerveiledning](docs/BRUKERVEILEDNING.md). Bare filteret lagres, og bare i denne nettleseren.
Middagskos bestiller ikke for deg. Lenken øverst på siden, **Utvikler? Interessert i hvordan vi bruker
beslutningsmodellen?**, viser JSON-en som sendes til og fra modellen, med antall tokens.

## Dette kan Middagskos

- **Henter ukemenyen direkte fra leverandørenes egne API-er** (ikke skjermskraping):
  Godtlevert via Cheffelos GraphQL-API og HelloFresh via deres meny-API. Se [docs/API.md](docs/API.md).
- **Viser riktig pristillegg for din porsjonsstørrelse.** Hos Godtlevert er tillegget forskjellig for
  2, 3, 4, 5 og 6 personer (lasagnen i uke 45 kostet +39 kr for 2 personer og +79 kr for 4). På nettsiden
  velger avkrysningen **Unngå retter med pristillegg** (på fra start) bort retter med tillegg.
- **Høflig mot nettstedene:** svar bufres på disk (standard 12 timer), minst 2 sekunder mellom kall,
  tydelig User-Agent og få, rolige nye forsøk.
- **To måter å velge på:**
  - **Regelmotor (gratis, standard):** en regelmotor som leser preferansene fra nettsidens **Velg selv**
    eller en TOML-fil i kommandolinjen – harde
    filtre, krav (f.eks. «én rett med laksefilet, ellers torsk/blåskjell/reker»), kvoter
    («maks én pasta») og poeng. Helt deterministisk og forklarbar, og uten modellkall.
  - **Med KI:** skriv ønskene med vanlige ord. På nettsiden gjør tjenesten samtidig teksten om til et
    vanlig filter (som nettleseren kan lagre, slik at du slipper KI neste gang). En *beslutningsmodell*
    vurderer hver rett som er igjen etter de harde filtrene, og koden velger fem med variasjonsreglene.
    Modellen kan bare svare på retter vi har sendt inn, så den kan ikke finne på retter – og alle valg
    sjekkes mot ukemenyen og filtrene til slutt. Se [docs/KI.md](docs/KI.md).
- **Innsyn for utviklere:** en liten lenke øverst på nettsiden åpner en logg over JSON-en som sendes til
  og fra beslutningsmodellen, med antall tokens (input og output) per kall og til sammen. Nøkler og
  adresser vises ikke. Azure Functions kan ikke strømme, så kallene vises når serveren har svart.
- **Lyst og fargerikt design** uten hero-seksjon, i lyst og mørkt tema.
- **Min leverandør eller «det spiller ingen rolle» i kommandolinjen:** velg én leverandør, eller `alle` for å få de
  beste fem *per leverandør* pluss en samlet anbefaling om hvilken kasse som passer best den uka.
- **Tre leverandører:** Godtlevert (~150 retter/uke), HelloFresh (~30–60) og Oda (4 middagstips).
  Kokkeløren er tatt ut: kassen har en fast meny med tre retter, så det er ingenting å velge mellom.
  Små menyer håndteres: Middagskos velger det som passer og sier fra. Med `alle`
  hoppes en leverandør som er nede over med en advarsel. Se [docs/LEVERANDORER.md](docs/LEVERANDORER.md).
- **Næring per porsjon** (kcal, protein, fett, karbohydrater, fiber, salt) og allergener – fra
  leverandøren der den finnes, ellers *beregnet* fra ingrediensene via
  [Matvaretabellen](https://www.matvaretabellen.no) (Mattilsynet) og merket «beregnet».
- **Kostholdsfiltre** med én linje: `[kosthold]` med `maks_kcal`, `min_protein`, `lavkarbo`,
  `glutenfri`, `laktosefri` og `pescetariansk`. Se [docs/REGLER.md](docs/REGLER.md).
- **Lokal database (SQLite)** med menyhistorikk tilbake til 2024 (`middagskos oppdater --historikk`),
  og en ukentlig `oppdater` som passer for cron, GitHub Actions eller Azure-tidsutløseren.
  `middagskos dekning` viser hvor mye data som finnes. Se [docs/OPPDATERING.md](docs/OPPDATERING.md).
- **Utdata** som tekst, Markdown, JSON eller en selvstendig HTML-side.

## Kom i gang

Krever Python 3.11 eller nyere. Ingen andre avhengigheter.

```bash
git clone https://github.com/webmaxru/middagskos.git   # privat repo foreløpig
cd middagskos
python3 -m pip install -e .          # gir kommandoen «middagskos»
# eller uten installasjon: python3 -m middagskos …

middagskos uker                       # hvilken uke kan bestilles, og når er fristen?
middagskos meny -l godtlevert         # hele ukemenyen med tillegg for 4 personer
middagskos velg -r eksempler/regler.toml                 # fem forslag per leverandør + samlet anbefaling
middagskos oppdater --historikk       # bygg databasen med alle uker API-ene gir (tar tid – høflig tempo)
middagskos velg -l godtlevert -u 2026-W45 -r eksempler/regler.toml -f html > uke45.html
```

### Med KI

KI-modus kjører på tjenestens egen modellkonto – brukerne trenger ingen nøkkel. Den som drifter
Middagskos setter miljøvariabler på serveren:

```bash
export MIDDAGSKOS_KI_LEVERANDOR=typesafe      # eller azure, eller mock (for testing)
export TYPESAFE_API_KEY=…                     # aldri i repoet!
middagskos ki -l godtlevert --prompt eksempler/prompt.txt -r eksempler/regler.toml
```

Hver bruker har en liten gratiskvote (standard 3 KI-valg per uke, `MIDDAGSKOS_KI_GRATIS_PER_UKE`).
Samme ønsker mot samme meny hentes fra bufferen og koster ingenting. På nettsiden bruker ett klikk på
**Velg middager med KI** høyst ett KI-valg, selv om tjenesten både gjør teksten om til et filter og
vurderer rettene.

### Når du ser en annen liste enn Middagskos

Innlogget hos Godtlevert sorteres de samme 150 rettene etter dine personlige anbefalinger, så
det du ser øverst kan være helt andre retter enn det Middagskos foreslår. Vil du bare velge blant
retter du selv har sett, kan du lime inn lista di:

```bash
middagskos velg -l godtlevert -r eksempler/regler.toml --synlig-liste min-liste.txt
```

Linjer som «4personer Elgburger med rørte tyttebær …» godtas. Se [docs/UKEMENY.md](docs/UKEMENY.md).

## Regelfilen

Eksempelet i [`eksempler/regler.toml`](eksempler/regler.toml) er de ekte reglene til familien som
startet prosjektet:

- ingen retter med pristillegg for 4 personer, ingen vegetarretter
- én rett med laksefilet (ingen annen fisk) – finnes ikke laksefilet, går torsk, blåskjell eller reker
- reker er alltid lov
- tilbehør: alle typer potet, ris og ratatouille foretrekkes; ikke panering, bulgur eller couscous
- pasta, burger og taco prioriteres (maks én av hver), én pasta hver uke
- kjøttdeig bare i karbonader/kjøttkaker/biffer og burgere (unntak: lasagne og bolognese)
- maks én svinerett, og ingen svin hvis det finnes gode storfe-retter; storfe prioriteres

Alle nøkler er forklart i [docs/REGLER.md](docs/REGLER.md).

## Eksempel: uke 45 (2.–8. november 2026)

Kjørt mot ekte data 27.10.2026 (`eksempler/utdata/` har full utskrift, også KI-kjøringer):

**Godtlevert, med regelmotoren:**

1. Laks med ovnsbakte poteter og blomkål, urteyoghurt og løksalat med persille – *kravet om laksefilet*
2. Kremet pasta linguine med biffstrimler og karamellisert paprika – *ukens pasta, storfe*
3. Elgburger med rørte tyttebær og bløtstekt løk, steinsoppmajones og potetstaver – *burger*
4. Kremet biffgryte med sopp, grønnsaker og jasminris – *storfe, ris*
5. Chicken fajitas med rømmedressing – *taco*

Alle fem er uten tillegg for 4 personer. Lasagnen med ferdiglaget bolognese ble forkastet
(«tillegg +79 kr for 4 personer»), og svin ble droppet fordi uka hadde 8 storfe-alternativer.

**HelloFresh, med regelmotoren:** Fajitabowl med reker (reserve for laks), Hvitløk- og chilistekte reker i
spaghetti, Frikadeller og potetsalat, Gresk hakkebiff og BBQ-marinert «Pulled Chicken»-burger.

**Samlet anbefaling:** Godtlevert passet best med disse reglene denne uka.

## Prosjektstruktur

```
middagskos/
  leverandorer/     adaptere per leverandør (registreres i leverandorer/__init__.py)
  klassifisering.py protein, tilbehør, rettstype og stikkord fra navn og ingredienser
  regler.py         regelmotoren (deterministisk, ingen modellkall)
  ki/               KI-modus: klient for beslutningsmodell, velger og kvoteteller
  database.py       SQLite-historikk, «oppdater» (også --historikk) og dekningsstatistikk
  matvaretabellen.py næringsberegning fra ingredienser (data/matvaretabellen.json)
  bibliotek.py      rene funksjoner for bruk fra et HTTP-API
  cli.py, utdata.py kommandolinje og utdataformater
eksempler/          regelfil, prompt og ekte utdata for uke 45
tests/              tester med lagrede API-svar (kjører uten nett)
docs/               API-funn, ukemenyen, KI, regler og oppdatering
```

## Tester

```bash
python3 -m unittest discover -s tests -t .     # eller: python3 -m pytest
```

Kjerne- og API-testene bruker lagrede svar og går ikke mot leverandørene:
`python3 -m pytest -q tests api/tests --ignore=tests/browser`.
API-testene alene: `python3 -m pytest -q api/tests`.

Nettlesertestene kjører mot lokale menyer og en testmodell, og dekker første skjermbilde uten hero,
KI-valg med ett klikk og lagret filter (lagring, gjenlasting og sletting), avkrysningen for
pristillegg, Velg selv, utviklerpanelet, feiltilstander og kvote, kontrast i lyst og mørkt tema og mobilvisning:

```bash
python3 -m pip install -r requirements-browser.txt
python3 -m playwright install chromium  # Windows-testene bruker installert Edge
python3 -m pytest -q tests/browser
```

## Drift, domene og dokumentasjon

- [docs/BRUKERVEILEDNING.md](docs/BRUKERVEILEDNING.md) – full veiledning for nettsiden, uten tekniske forkunnskaper
- [docs/AZURE.md](docs/AZURE.md) – hosting på Azure (Static Web Apps + Functions Flex), kostnader og oppsett.
  Hver push til `main` testes og rulles ut automatisk (CI → API → nettside), se «Utrulling ved hver push»
- [docs/DOMENE.md](docs/DOMENE.md) – middagskos.no med Cloudflare DNS
- [docs/LEVERANDORER.md](docs/LEVERANDORER.md) – alle norske leverandører, datakilder og adapterstatus
- [docs/API.md](docs/API.md), [docs/UKEMENY.md](docs/UKEMENY.md) – hva vi fant i leverandørenes API-er
- [docs/REGLER.md](docs/REGLER.md), [docs/KI.md](docs/KI.md), [docs/OPPDATERING.md](docs/OPPDATERING.md)
- [ROADMAP.md](ROADMAP.md) – produktplan, milepæler og vekst mot landsdekkende bruk
- [BACKLOG.md](BACKLOG.md) – tekniske oppgaver; [MONETISERING.md](MONETISERING.md) – inntektsmodell

## Kontakt

Kontakt: salnikov@gmail.com

Den samme adressen skal inn i miljøvariabelen `MIDDAGSKOS_KONTAKT` der Middagskos kjører
(Azure: app-innstilling). Den sendes i User-Agent, slik f.eks. Odas robots.txt krever av roboter
(«bot», programnavn og kontaktinfo). Repo: github.com/webmaxru/middagskos (privat foreløpig).

## Ansvar og vilkår

Middagskos er et uavhengig hobbyprosjekt og har ingen tilknytning til Godtlevert, Cheffelo,
HelloFresh eller Oda. Næringsberegningen bruker data fra Matvaretabellen (Mattilsynet). API-ene vi bruker er de samme som nettstedene selv bruker, men de er ikke dokumenterte
partner-API-er og kan endres uten varsel. Bruk verktøyet med måte (bufferen er der av en grunn), og
sjekk alltid pris og innhold hos leverandøren før du bestiller. Se også [MONETISERING.md](MONETISERING.md)
om vilkår og juridisk risiko.

## Lisens

MIT – se [LICENSE](LICENSE).
