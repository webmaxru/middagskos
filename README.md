# Middagskos 🍲

*Kos deg med middagen – vi tar oss av velgingen.*

Middagskos hjelper norske husholdninger å velge ukens middager fra matkassene til
**Godtlevert** og **HelloFresh**. Du forteller hva dere liker – enten som en regelfil eller med
vanlige ord – og Middagskos foreslår fem retter for neste uke, med en forklaring på hvorfor hver
rett ble valgt og hvorfor de andre ble valgt bort.

Prosjektet ble til hjemme hos en familie som brukte for mye tid hver søndag på å bla gjennom 150
retter, sjekke pristillegg for riktig porsjonsstørrelse og huske hvem som ikke spiser hva. Nå gjør
Middagskos grovarbeidet, og den som lager maten har fortsatt siste ord.

## Dette kan Middagskos

- **Henter ukemenyen direkte fra leverandørenes egne API-er** (ikke skjermskraping):
  Godtlevert via Cheffelos GraphQL-API og HelloFresh via deres meny-API. Se [docs/API.md](docs/API.md).
- **Viser riktig pristillegg for din porsjonsstørrelse.** Hos Godtlevert er tillegget forskjellig for
  2, 3, 4, 5 og 6 personer (lasagnen i uke 45 kostet +39 kr for 2 personer og +79 kr for 4).
- **Høflig mot nettstedene:** svar bufres på disk (standard 12 timer), minst 2 sekunder mellom kall,
  tydelig User-Agent og få, rolige nye forsøk.
- **To måter å velge på:**
  - **Uten KI (gratis, standard):** en regelmotor som leser preferansene fra en TOML-fil – harde
    filtre, krav (f.eks. «én rett med laksefilet, ellers torsk/blåskjell/reker»), kvoter
    («maks én pasta») og poeng. Helt deterministisk og forklarbar.
  - **Med KI:** skriv ønskene med vanlige ord. En *beslutningsmodell* vurderer hver rett som er igjen
    etter de harde filtrene, og koden velger fem med variasjonsreglene. Modellen kan bare svare på
    retter vi har sendt inn, så den kan ikke finne på retter – og alle valg sjekkes mot ukemenyen og
    filtrene til slutt. Se [docs/KI.md](docs/KI.md).
- **Min leverandør eller «det spiller ingen rolle»:** velg én leverandør, eller `alle` for å få de
  beste fem *per leverandør* pluss en samlet anbefaling om hvilken kasse som passer best den uka.
- **Næring og allergener** fra leverandøren (kcal, protein, karbohydrater m.m.) og kostholdsfiltre
  som `kcal_over`, `protein_under` og `allergen` i regelfilen.
- **Lokal database (SQLite)** som samler menyhistorikk over mange uker, og en `oppdater`-kommando
  som passer for cron eller GitHub Actions. Se [docs/OPPDATERING.md](docs/OPPDATERING.md).
- **Utdata** som tekst, Markdown, JSON eller en selvstendig HTML-side.

## Kom i gang

Krever Python 3.11 eller nyere. Ingen andre avhengigheter.

```bash
git clone https://github.com/<bruker>/middagskos.git
cd middagskos
python3 -m pip install -e .          # gir kommandoen «middagskos»
# eller uten installasjon: python3 -m middagskos …

middagskos uker                       # hvilken uke kan bestilles, og når er fristen?
middagskos meny -l godtlevert         # hele ukemenyen med tillegg for 4 personer
middagskos velg -r eksempler/regler.toml                 # fem forslag fra begge leverandører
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
Samme ønsker mot samme meny hentes fra bufferen og koster ingenting.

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

**Godtlevert, uten KI:**

1. Laks med ovnsbakte poteter og blomkål, urteyoghurt og løksalat med persille – *kravet om laksefilet*
2. Kremet pasta linguine med biffstrimler og karamellisert paprika – *ukens pasta, storfe*
3. Elgburger med rørte tyttebær og bløtstekt løk, steinsoppmajones og potetstaver – *burger*
4. Kremet biffgryte med sopp, grønnsaker og jasminris – *storfe, ris*
5. Chicken fajitas med rømmedressing – *taco*

Alle fem er uten tillegg for 4 personer. Lasagnen med ferdiglaget bolognese ble forkastet
(«tillegg +79 kr for 4 personer»), og svin ble droppet fordi uka hadde 8 storfe-alternativer.

**HelloFresh, uten KI:** Fajitabowl med reker (reserve for laks), Hvitløk- og chilistekte reker i
spaghetti, Frikadeller og potetsalat, Gresk hakkebiff og BBQ-marinert «Pulled Chicken»-burger.

**Samlet anbefaling:** Godtlevert passet best med disse reglene denne uka.

## Prosjektstruktur

```
middagskos/
  leverandorer/     adaptere per leverandør (registreres i leverandorer/__init__.py)
  klassifisering.py protein, tilbehør, rettstype og stikkord fra navn og ingredienser
  regler.py         regelmotoren (uten KI)
  ki/               KI-modus: klient for beslutningsmodell, velger og kvoteteller
  database.py       SQLite-historikk og «oppdater»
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

Testene bruker lagrede svar fra uke 45 og går aldri mot nettet.

## Ansvar og vilkår

Middagskos er et uavhengig hobbyprosjekt og har ingen tilknytning til Godtlevert, Cheffelo eller
HelloFresh. API-ene vi bruker er de samme som nettstedene selv bruker, men de er ikke dokumenterte
partner-API-er og kan endres uten varsel. Bruk verktøyet med måte (bufferen er der av en grunn), og
sjekk alltid pris og innhold hos leverandøren før du bestiller. Se også [MONETISERING.md](MONETISERING.md)
om vilkår og juridisk risiko.

## Lisens

MIT – se [LICENSE](LICENSE).
