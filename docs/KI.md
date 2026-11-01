# KI-modus

## Idé

Brukeren skriver ønskene med vanlige ord (se [`eksempler/prompt.txt`](../eksempler/prompt.txt)).
I stedet for en tekstgenererende språkmodell bruker Middagskos en **beslutningsmodell** – en ny type
modell som svarer på typede spørsmål med kalibrerte sannsynligheter, uten å skrive fritekst.
To leverandører har samme API-form («System One»):

| Leverandør | Modell | Endepunkt | Autentisering | Pris (input) |
|---|---|---|---|---|
| TypeSafe AI | Jev (`jev-latest`, målt: `jev-1.14.0`) | `https://api.typesafe.ai/v1/systemone` | `Authorization: Bearer …` | 0,042 USD per million tokens, output gratis¹ |
| Microsoft Foundry | Microsoft-Decision-1 | `<foundry-endpoint>/providers/microsoft/v1/systemone` | Entra Bearer-token (Azure Functions), alternativt `api-key: …` | 0,042 USD per million tokens, output gratis² |

¹ docs.typesafe.ai/models.md (lest 27.10.2026). ² Microsofts kunngjøring 9.10.2026 (commandline.microsoft.com).
Microsoft-oppsettet er verifisert i produksjon 01.11.2026: Azure Functions bruker administrert identitet
med **Cognitive Services User** på den eksisterende Foundry-ressursen, uten lagret modellnøkkel.
`dep-decision-1` returnerer modellnavnet `microsoft-decision-1`. Et ekte nettleserkall vurderte 135 retter,
brukte 9 066 input-tokens og ga fem middager (ca. 0,000381 USD etter prisanslaget over).

## Flyt

Nettsiden har én KI-knapp, «Velg middager med KI», og ett kall: `POST /api/velg-ki` med `tolk: true`.
Ett klikk gjør to ting etter hverandre: beslutningsmodellen gjør først teksten om til et vanlig filter, og
vurderer deretter hver rett som består filteret.

1. **Tolking:** modellen svarer på avgrensede spørsmål om en tillatt liste med innstillinger (se
   [Fra tekst til lagret filter](#fra-tekst-til-lagret-filter)). Serveren bygger et validert profilobjekt av
   de sikre svarene. Skjemaets `porsjoner`, `antall_retter` og `unnga_tillegg` er utgangspunktet; teksten er
   fasit og kan overstyre dem når den sier det tydelig. Øvrige valg under «Velg selv» brukes ikke her.
2. **Harde filtre i koden:** reglene fra profilen (pristillegg, kosthold, uønskede proteiner og tilbehør,
   fiskekrav osv.) fjerner retter før modellen ser dem. Bare reglene fra tolkingen gjelder.
3. **Én forespørsel om rettene:** `state` = instruks + husholdningens ønsker; ett `noul`-spørsmål per
   gjenværende rett: «Passer denne middagen husholdningens ønsker? <navn> | hovedprotein | tilbehør | type».
   Spørsmålene heter `r1`, `r2`, … for å spare tokens.
4. **Valg i koden:** sannsynlighet × 10 er poengsummen, og modellens vurdering alene avgjør rekkefølgen
   (regelpoeng som «liker pasta» legges ikke oppå). Krav og kvoter fra profilen (fiskekrav, pastagrense)
   gjelder fortsatt.
5. **Forklaringer** lages av koden fra rettens egenskaper, reglene og sannsynligheten
   («KI: 88 % sannsynlig at den passer ønskene»).
6. **Validering:** svar på spørsmål vi ikke stilte ignoreres og rapporteres; manglende svar gir 0; alle
   valgte ID-er sjekkes mot ukemenyen og de harde filtrene før resultatet vises.
7. **Svar:** valgene i samme form som fra `/api/velg`, pluss `filter` (`profil`, `oppsummering`, `advarsler`,
   `tomt`) og `info.ki` med tokens og varighet summert over begge modellkallene.

Hvis tolkingen mislykkes (ufullstendig eller motstridende svar, eller feil hos modellen), brukes skjemaets
grunnvalg: `filter.tomt` er `true`, en advarsel sier at ingenting kan lagres, og KI velger likevel ut fra ordene.
Nevner teksten et antall personer menyen ikke har retter for, beholdes skjemaets antall, med en advarsel.
Slipper filteret ingen retter gjennom, får brukeren et tomt utvalg og en forklaring i stedet for en feil, og
modellen spørres ikke om rettene.

Uten `tolk` (og i kommandolinjen, `middagskos ki`) hoppes trinn 1 over: reglene kommer fra regelfilen eller
profilen som følger med, ellers fra «ingen tillegg» og variasjonskvoter (maks én pasta, burger, taco og
svinerett). `logg` virker også da; `antall_retter` og `unnga_tillegg` gjelder bare standardreglene.

## Åpenhet om KI

Siden sier det før brukeren trykker: «Dette valget bruker KI. Teksten din sendes til en beslutningsmodell som
gjør ønskene om til vanlige valg og vurderer hver rett på ukemenyen. Ikke skriv navn, diagnoser eller andre
personopplysninger.» Resultatet merkes «Valgt med KI-hjelp». «Velg selv» bruker ingen modell og er alltid gratis.
Serveren lagrer ikke teksten; bufferen under inneholder bare modellens sannsynligheter og tokentall, under en
hash av forespørselen.

## Konfigurasjon (kun på serveren)

| Variabel | Betydning |
|---|---|
| `MIDDAGSKOS_KI_LEVERANDOR` | `typesafe`, `azure` eller `mock` |
| `TYPESAFE_API_KEY` | nøkkel for TypeSafe |
| `MIDDAGSKOS_KI_MODELL` | modell for TypeSafe (standard `jev-latest`) |
| `MIDDAGSKOS_AZURE_ENDPOINT`, `MIDDAGSKOS_AZURE_NOKKEL`, `MIDDAGSKOS_AZURE_DEPLOYMENT` | Microsoft Foundry |
| `MIDDAGSKOS_KI_PRIS_USD_PER_MILLION` | pris for kostnadsestimat (standard 0,042) |
| `MIDDAGSKOS_KI_GRATIS_PER_UKE` | gratiskvote per bruker og uke (standard 3) |

Nøkler skal aldri inn i repoet (`.gitignore` utelater `*.env`, `secrets/` m.m.), og klienten skriver
aldri nøkkelen til logg.

## Buffer og kvote

Begge modellkallene (tolkingen og vurderingen av rettene) bufres per (leverandør, uke, modell, nøyaktig
forespørsel). Samme ønsker mot samme meny koster derfor ingenting ved buffertreff: et nytt trykk på samme
knapp gir samme svar uten modellkall og uten kvote. Bufferten er lokal per Functions-instans; ved skalering
kan et nytt kall gå til en instans uten samme buffer.

Kvoten telles per bruker og menyuke: lokal JSON-fil i kommandolinjen, Azure Table Storage i sky-API-et.
Ett klikk med `tolk: true` bruker høyst **ett** gratisvalg, selv om det gjør to modellkall:

* Kvoten sjekkes rett før det første *ekte* modellkallet. Er den brukt opp, svarer API-et 429 uten at
  modellen kalles. Et klikk som er helt bufret, trenger ingen kvote.
* Ett valg registreres bare hvis minst ett ekte modellkall ble gjort og svaret ble levert. Feiler modellen
  eller valget, koster det ingenting.
* Endrer brukeren noe som gir andre retter etter filteret (for eksempel pristillegg), er tolkingen bufret,
  men vurderingen er et nytt kall og koster ett valg.

## Sporing av modellkall

Med `logg: true` i forespørselen får svaret `info.ki.logg`: én post per modellkall, i rekkefølge: `tolk`
(«Tolker ønskene dine»), så `velg` («Vurderer N retter»). Nettsidens utviklerpanel viser dem. Formen
(forkortet, verdiene er eksempler):

```json
{ "trinn": "velg", "tittel": "Vurderer 3 retter", "modell": "microsoft-decision-1",
  "fra_buffer": false, "varighet_s": 0.2, "input_tokens": 210, "output_tokens": 60,
  "foresporsel": { "model": "…", "state": { "…": "…" },
                   "questions": { "r1": { "type": "noul", "instructions": "…" },
                                  "r2": { "type": "noul", "instructions": "…" },
                                  "r3": { "type": "noul", "instructions": "…" } } },
  "svar": { "model": "…",
            "answers": { "r1": { "type": "noul", "noul": 0.88 }, "r2": { "type": "noul", "noul": 0.41 },
                         "r3": { "type": "noul", "noul": 0.07 } },
            "usage": { "input_tokens": 210, "output_tokens": 60 } } }
```

Posten viser nøyaktig det som ble sendt til modellen (`model`, `state`, `questions`) og det den svarte, aldri
URL, headere eller nøkler. Ved buffertreff bygges forespørselen opp igjen, svarene lages av de lagrede
sannsynlighetene, `fra_buffer` er `true` og tokens er 0. Uten `logg: true` følger ikke sporet med.

## Målinger (ekte kjøringer 27.10.2026, uke 45, `jev-1.14.0`)

| Kjøring | Retter vurdert | Input-tokens | Output-tokens | Kostnad | Tid |
|---|---|---|---|---|---|
| Godtlevert, regelfil + prompt | 78 | 5 488 | 1 399 | 0,000230 USD | 0,2 s |
| HelloFresh, regelfil + prompt | 23 | 1 946 | 409 | 0,000082 USD | 0,1 s |
| Godtlevert, bare prompt (kun «ingen tillegg») | 126 | 8 424 | 2 290 | 0,000354 USD | 0,2 s |

Omtrent 65–70 input-tokens per rett. Kostnaden er beregnet med 0,042 USD per million input-tokens
(output er gratis ifølge leverandøren). Full utskrift ligger i `eksempler/utdata/ki-*.txt`.

**Kvalitet:** Valgene var fornuftige (laks med poteter, biffpasta, biffgryte, reker), og modellen rangerte
retter som bryter med ønskene lavt. TypeSafe oppgir at engelsk fungerer best; norsk er ikke systematisk
evaluert – tre kjøringer er ikke en evaluering.

## Fra tekst til lagret filter

Tolkingen (trinn 1 i flyten) bruker den samme Decision-1-klienten, men spør om avgrensede preferanser i
stedet for om enkeltretter. Modellen velger ikke kode, JSON-nøkler eller TOML: serveren bygger et validert
profilobjekt og regelsett fra en tillatt liste. Spørsmål om konkrete matvalg og næringsgrenser stilles bare
når tilhørende ord er nevnt i teksten, slik at modellen ikke kan legge til en helt uomtalt utelukkelse.
Eksplisitte fisketall som «to fiskemiddager» brukes som tallkandidater; modellen vurderer fortsatt
om tallet er et ønsket antall/minimum, ikke en øvre grense eller et avvist ønske.
Bare sikre svar tas med; usikkerhet og ustøttede ønsker varsles.
Manglende, ugyldige eller motstridende svar avvises uten å endre profilen.

**Pristillegg** er et av/på-valg (`unnga_tillegg`, standard på: retter med pristillegg velges bort).
Spørsmålene om det stilles bare når teksten nevner tillegg, ekstra eller pristillegg: vil husholdningen unngå
dem (på), eller sier teksten at tillegg er greit (av)? Svarer modellen ja på begge, beholdes skjemaets valg med
en advarsel. En grense i kroner («maks 50 kr») støttes ikke og varsles som et ønske som ikke kan lagres.

Svaret fra `/api/velg-ki` har `filter`: `profil` (versjon 1), en lesbar `oppsummering`, `advarsler` og
`tomt` (`true` = ingen sikre innstillinger funnet, så det er ingenting å lagre). Nettsiden viser filteret
sammen med resultatet og lagrer det i nettleseren hvis «Lagre som filter jeg kan bruke uten KI» er på
(avkrysset som standard). Avkrysningen sendes aldri til serveren, og resultatet er det samme uansett.
Neste gang kan filteret brukes under «Velg selv»: profilen sendes til `/api/velg` og tolkes deterministisk
uten modellkall. Rå fritekst lagres ikke i nettleseren, og serveren har ikke noe permanent profilarkiv.

`POST /api/tolk-onsker` finnes fortsatt for den som bare vil ha tolkingen uten utvalg, men nettsiden bruker
den ikke lenger. Den returnerer `profil`, `regler`, `oppsummering`, `advarsler`, `tomt` og `ki`, bufres ikke
og reserverer ett valg fra KI-kvoten før modellkallet, også hvis svaret senere avvises.

Støttede felt, begrensninger og hele brukerflyten: [BRUKERVEILEDNING.md](BRUKERVEILEDNING.md).
