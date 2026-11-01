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

1. **Harde filtre i koden:** tillegg for porsjonsstørrelsen, vegetar, panering osv. (regelfilen hvis
   oppgitt, ellers bare «ingen tillegg» og variasjonskvoter).
2. **Én forespørsel:** `state` = instruks + husholdningens ønsker; ett `noul`-spørsmål per gjenværende
   rett: «Passer denne middagen husholdningens ønsker? <navn> | hovedprotein | tilbehør | type».
   Spørsmålene heter `r1`, `r2`, … for å spare tokens.
3. **Valg i koden:** sannsynlighet × 10 er poengsummen. Krav og kvoter fra regelfilen gjelder fortsatt
   (laksefilet med reserver, maks én pasta/burger/taco, maks én svinerett).
4. **Forklaringer** lages av koden fra rettens egenskaper, reglene og sannsynligheten
   («KI: 88 % sannsynlig at den passer ønskene»).
5. **Validering:** svar på spørsmål vi ikke stilte ignoreres og rapporteres; manglende svar gir 0; alle
   valgte ID-er sjekkes mot ukemenyen og de harde filtrene før resultatet vises.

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

Svaret bufres per (leverandør, uke, modell, nøyaktig forespørsel). Samme ønsker mot samme meny koster
derfor ingenting ved buffertreff, og teller da ikke mot kvoten. Bufferten er lokal per
Functions-instans; ved skalering kan et nytt kall gå til en instans uten samme buffer.
Kvoten telles per bruker og menyuke:
lokal JSON-fil i kommandolinjen, Azure Table Storage i sky-API-et.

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

## Fra KI-tekst til innstillinger uten KI

Nettsiden tilbyr også **Gjør teksten til faste valg**. `POST /api/tolk-onsker` bruker den samme
Decision-1-klienten, men spør om avgrensede preferanser i stedet for om enkeltretter.
Modellen velger ikke kode, JSON-nøkler eller TOML: serveren bygger et validert profilobjekt og
regelsett fra en tillatt liste. Spørsmål om konkrete matvalg og næringsgrenser stilles bare når
tilhørende ord er nevnt i teksten, slik at modellen ikke kan legge til en helt uomtalt utelukkelse.
Eksplisitte fisketall som «to fiskemiddager» brukes som tallkandidater; modellen vurderer fortsatt
om tallet er et ønsket antall/minimum, ikke en øvre grense eller et avvist ønske.
Bare sikre svar tas med; usikkerhet og ustøttede ønsker varsles.
Manglende, ugyldige eller motstridende svar avvises uten å endre skjemaet.

Brukeren må kontrollere og godta forslaget før det settes inn i skjemaet, og lagring i nettleseren
krever en egen handling. Deretter sendes profilen til `/api/velg` og tolkes deterministisk uten
modellkall. Rå fritekst lagres ikke i nettleserprofilen. Konverteringen lager ikke et permanent
profilarkiv på serveren. Ett tolkningsforsøk reserverer ett valg fra eksisterende KI-kvote før
modellkallet, også hvis svaret senere avvises.

Støttede felt, begrensninger og hele brukerflyten: [BRUKERVEILEDNING.md](BRUKERVEILEDNING.md).
