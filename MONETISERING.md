# Monetisering – realistiske muligheter

*Status 27.10.2026; prinsippene og avsnitt 4 er oppdatert 01.11.2026 etter nettsideutgaven med ett
KI-klikk. Ingen avtaler er inngått og ingen leverandører er kontaktet. Tall merket «målt» er
fra egne kjøringer; «estimat» er regnestykker; «ikke offentlig» betyr at vi ikke har funnet tallet.*

## Prinsipper

- **Ingen abonnement.** **Velg selv** er gratis for alle, alltid, og det samme gjelder et lagret filter
  (ingen modellkall).
- **Beskriv hva dere liker** (KI) er gratis innenfor en liten kvote, betalt av tjenesten selv (brukerne
  trenger ingen nøkkel). Ett klikk bruker høyst ett KI-valg, og lagrer brukeren filteret, slipper de KI
  neste gang.
- Inntekter fra **annonser** og **integrasjoner/partnerlenker** – tydelig merket, og de skal aldri påvirke
  hvilke retter som velges.

## 1. Partnerlenker (affiliate) – hovedinntekt

Begge de store matkasseleverandørene i Norge har partnerprogram via **Adtraction**:

| Leverandør | Program | Det vi vet | Kilde |
|---|---|---|---|
| HelloFresh NO | Adtraction, id 1618121353 (eksklusivt) | provisjon per salg, 30 dagers cookie, eksklusive rabattkoder; provisjon i NOK **ikke offentlig** | adtraction.com/no/annonsor/1618121353, hellofresh.no/about/affiliates |
| Godtlevert NO | Adtraction, id 1480341325 (eksklusivt) | provisjon per salg; sats og cookie-lengde **ikke offentlig** | adtraction.com/no/annonsor/1480341325 |

- Tredjepartssider nevner «ca. 10 USD per ny kunde» for HelloFresh globalt – **ubekreftet**, ikke norsk.
- HelloFresh betaler ikke provisjon når kunden bruker en personlig «inviter en venn»-kode.
- **Personlige vervekoder er ikke en inntektskilde:** HelloFresh har maks 25 invitasjoner og trekker dem fra
  partnerutbetalingen; Godtlevert gir bare rabatt; Oda forbyr kommersiell bruk av vervelenker.
- Teknisk er det klart: `[partnerlenker]` i innstillingsfila eller `MIDDAGSKOS_PARTNERLENKE_<LEVERANDØR>`
  (tom som standard). Alle slike lenker merkes «annonselenke», og HTML-siden får en opplysningstekst.

**Neste steg:** opprett gratis partnerkonto hos Adtraction, legg inn Middagskos som kanal (krever en
nettside med ekte innhold), søk på begge programmene.

## 2. Annonser

- Diskrete, merkede annonser på nettsiden («Annonse»), helst relevante (kjøkkenutstyr, dagligvarer).
- Realistisk først ved en del trafikk; inntekten per besøk er lav. Krever samtykke til informasjonskapsler.

## 3. Integrasjoner og partnerskap

- Når Middagskos har brukere: spør HelloFresh («Bli partner»-skjema) og Cheffelo om **tillatelse eller
  offisiell tilgang til menydata**, med argumentet at verktøyet gir dem bestillinger. Dette reduserer også
  den juridiske risikoen (se under).
- Mulige integrasjoner senere: handleliste til nettbutikk (Oda m.fl.), kalender, «bestill disse fem»-lenke
  hvis leverandørene åpner for det.
- B2B/data (f.eks. prisutvikling og menyhistorikk) er bare aktuelt **med** leverandørenes tillatelse.

## 4. Enhetsøkonomi for KI-modus

**Pris:** TypeSafe Jev og Microsoft-Decision-1 koster begge **0,042 USD per million input-tokens**, output
gratis (docs.typesafe.ai/models.md; Microsofts kunngjøring 9.10.2026). Priser i USD; omregning til NOK
avhenger av kurs.

**Tokens per kjøring (målt 27.10.2026, uke 45, jev-1.14.0):**

| Kjøring | Retter vurdert | Input-tokens | Kostnad |
|---|---|---|---|
| Godtlevert med regelfil | 78 | 5 488 | 0,000230 USD |
| HelloFresh med regelfil | 23 | 1 946 | 0,000082 USD |
| Godtlevert, bare fritekst | 126 | 8 424 | 0,000354 USD |

En typisk kjøring med «alle leverandører» og regelfil = 5 488 + 1 946 = **7 434 tokens ≈ 0,00031 USD** (målt).

**Per bruker og måned** (1 kjøring per uke ≈ 4,33 per måned): ≈ **0,0013 USD** (estimat).

| Brukere | 1 kjøring/uke | Hele gratiskvoten brukt (3 kjøringer/uke, alle unike) |
|---|---|---|
| 1 000 | ≈ 1,35 USD/mnd | ≈ 4,1 USD/mnd |
| 10 000 | ≈ 13,5 USD/mnd | ≈ 41 USD/mnd |
| 100 000 | ≈ 135 USD/mnd | ≈ 406 USD/mnd |

*(Estimat ut fra målingene over. Gjentatte kjøringer med samme ønsker og meny hentes fra bufferen og koster
0. Hosting, lagring og nettverk kommer i tillegg og er ikke regnet med her.)*

**To modellkall per klikk på nettsiden (fra 01.11.2026).** Ett klikk på **Velg middager med KI** gjør nå
både et kall som gjør teksten om til et filter og et kall som vurderer rettene. Tabellen over er målt for
utvalget alene. Tolkingen sender teksten pluss faste instruksjoner; tokenbruken er **ikke målt**, men
anslås til rundt 2 000 input-tokens (estimat), ca. 0,00008 USD. Det er ca. 24–36 % mer for en stor
meny som Godtleverts og omtrent det dobbelte for en liten som HelloFresh. Identiske klikk hentes
fortsatt fra bufferen, og utviklerpanelet på nettsiden viser faktiske tokens per kall.

Til sammenligning (estimat fra publiserte priser, ikke målt): en liten tekstgenererende modell med
ca. 6 000 tokens inn og 600 ut koster ca. 0,0009 USD per kjøring – omtrent 3 ganger mer, men gir ferdige
norske forklaringer. Beslutningsmodellen gir ikke tekst, så forklaringene lages av koden.

**Konklusjon:** KI-kostnaden er så lav at en gratiskvote på 3 kjøringer per uke er trygg selv ved
100 000 brukere, også med tolkingen i tillegg (øvre grense ≈ 515 USD/mnd, estimat). Den virkelige
kostnaden er drift og utvikling, ikke tokens.

## 5. Vilkår og juridisk risiko (ærlig vurdering)

- **API-ene er ikke offentlige partner-API-er.** Middagskos bruker de samme endepunktene som nettstedene,
  uten innlogging, men det finnes ingen avtale som gir oss rett til det. Leverandørene kan endre eller
  stenge dem når som helst, og vilkårene deres kan forby automatisert innhenting. Vi har ikke funnet en
  eksplisitt tillatelse.
- **Risikoen øker med kommersiell bruk.** Et hobbyverktøy som henter én uke av og til, er noe annet enn en
  tjeneste med annonser som henter data for tusenvis av brukere. Før lansering: kontakt leverandørene og
  be om tillatelse eller en datadelingsavtale.
- **Opphavsrett/databasevern:** rettenavn og priser er fakta, men bilder og oppskriftstekster er beskyttet.
  Vis bilder via lenke til leverandøren eller etter avtale, ikke kopier oppskrifter.
- **Markedsføringsloven:** partnerlenker er reklame og skal merkes («annonselenke»/«Annonse»), jf.
  Forbrukertilsynets veiledning. Rangerer vi tilbud og får betalt av dem, må hovedparametrene for
  rangeringen opplyses (ikke verifisert i detalj – sjekk før lansering).
- **Informasjonskapsler:** sporingscookies fra partnerprogram og annonser krever samtykke.
- **Personvern:** KI-modus sender bare meny og ønsker – ingen personopplysninger trengs. Leverandørene er i
  USA (TypeSafe) og EU-datasone (Microsoft Foundry); velg EU-datasone hvis mulig.
- **Varemerker:** «Godtlevert» og «HelloFresh» brukes bare beskrivende; ingen logoer uten avtale.
