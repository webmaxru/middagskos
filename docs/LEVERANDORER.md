# Leverandører av matkasser og middagsposer i Norge

Kartlagt 27.10.2026 for Middagskos. Målet var å finne alle som selger matkasser,
middagskasser eller middagsposer i Norge, se hvordan ukemenyen er tilgjengelig,
og koble til dem der det går.

**Kildemerking:** «lest» betyr at siden eller API-et ble hentet og lest under
kartleggingen. «Søk (ubekreftet)» betyr at opplysningen bare kommer fra et
søkeresultat og ikke er sjekket mot kilden. Vi har ikke registrert oss noe sted
og har ikke kontaktet noen.

## Kort oppsummert

* **Ekte matkasser med ukemeny:** HelloFresh, Godtlevert og Kokkeløren. Alle tre
  sammenligningstjenestene matkasse.guide, matkasser.no og matkassetorget.no
  lister de samme tre (lest). Kokkeløren selges også i MENY.
* **Matkasse uten abonnement:** Oda har «Ukens middagstips», der du kjøper alle
  varene til en oppskrift med ett klikk.
* **Ferdigretter levert på døren** er en annen kategori (oppvarming, ikke
  matlaging): Spisriktig, Trenogmat, God Matlyst og Fitme. De er tatt med for
  oversiktens skyld, men har ikke fått adaptere.
* **Butikkonsepter** som Extra Middagsdisken, Obs «Ukas middag» og MENY «Ukens
  middag» er oppskrifter og tilbud i butikk. De har ingen fast pose og ingen
  maskinlesbar ukemeny.
* **Adaptere:** `hellofresh` og `godtlevert` fantes fra før. Nye i denne runden
  er `kokkeloren` og `oda`.

## Tabell

| Leverandør | Status | Modell | Ukemeny | Datakilde | Adapter | Partnerprogram |
|---|---|---|---|---|---|---|
| **HelloFresh** (hellofresh.no) | Aktiv | Ukentlig abonnement, du velger retter | 58 retter i uke 45, åpen uten innlogging | Gateway-API `gw/menus-service` med anonymt token; `__NEXT_DATA__` som reserve | `hellofresh` (fantes) | Adtraction «HelloFresh NO», 30 dagers cookie (lest, se middagskos-partnere.md) |
| **Godtlevert** (godtlevert.no, Cheffelo) | Aktiv. Har også Roedekassen | Ukentlig abonnement, du velger retter | 150 retter i uke 45, åpen | Cheffelos GraphQL `graph.cheffelo.com/graphql` (`pickAndMix`, `recipesByIds`) | `godtlevert` (fantes) | Adtraction «Godtlevert NO» (lest) |
| **Kokkeløren** (kokkeloren.no), også i MENY | Aktiv | Ukentlig abonnement med **fast meny**: 3 middager, kunden velger ikke. 1049 / 1249 / 1449 kr per uke for 2 voksne / 2 voksne + 2 barn / 4 voksne (lest på forsiden) | 3 retter per uke, åpen. Publiseres flere uker fram: uke 45–48 lå ute 27.10 | **Offentlig Sanity-datasett** (prosjekt `4n8l0ce9`, `production`), spurt med GROQ via API-CDN (lest) | **`kokkeloren` (ny)** | Ikke funnet. Har «verv en venn» for kunder (dokumenttypene `referralLandingPage`/`referralAccountPage` finnes i datasettet). Lenkene på sammenligningssidene er vanlige, ikke affiliate (lest) |
| **Oda** (oda.com) | Aktiv | Nettbutikk. «Ukens middagstips» har 4 oppskrifter, og alle varene kjøpes med ett klikk. Ingen abonnement | 4 tips per uke på oppskriftsforsiden, åpen. Bare inneværende uke | HTML-seksjonen «Ukens middagstips» + åpent JSON-API `oda.com/api/v1/recipes/<id>/` med ingredienser, varer og pris per porsjon (lest) | **`oda` (ny)** | Ikke funnet. Kundeverving på 100 kr, men vilkårene forbyr verving «i profesjonell skala eller til kommersielle formål» (lest, se middagskos-partnere.md) |
| **Rågo** (raago.no), Trondheim | Aktiv | Kasse med lokale grønnsaker og lokalmat. «RÅGO Middag» koster 815 kr og har 3 fisk- eller kjøttprodukter + 10–15 grønnsaker (lest) | Ingen ukemeny med retter, bare et fast oppskriftsbibliotek (229 oppskrifter) | Åpent JSON-API: `POST raago.no/api/front-office/<Handler>/handle`, f.eks. `CrateCatalogQueryHandler` og `RecipeQueryHandler` (lest) | Hoppet over: ingen ukentlige middager å velge mellom | Ikke funnet |
| **Fisketorget Stavanger** | Aktiv | Helgekasse «Fiks ferdig fisk» med 2–3 retter, hentes fredag. 550–675 kr (lest) | Én helgemeny som HTML (WooCommerce-produkt) | HTML / WooCommerce | Hoppet over: lokal henting, ikke en ukentlig middagsmeny | Ikke funnet |
| **Innom** (innom.no), 3 butikker i Oslo | Aktiv butikk | Middagspose med råvarer og oppskrift i butikk (Instagram, søk (ubekreftet)) | Ingen på nett | – | Hoppet over: bare i butikk | – |
| **Extra Middagsdisken** (Coop) | Aktiv | Konsept i butikk: tilbud og oppskrifter samlet i én disk (lest coop.no/extra/middagsdisken) | Utvalgte oppskrifter, ingen fast pose | HTML | Hoppet over: ikke en kasse | – |
| **Obs «Ukas 4 middagstilbud»** (Coop) | Aktiv | 4 oppskrifter i uka basert på tilbud (lest obs.no/ukas-middag) | 4 oppskrifter, åpen | HTML (stor side) | Hoppet over: oppskrifter, ikke kasse. Kan bli en fremtidig kilde for «billig uke» | – |
| **MENY «Ukens middag»** | Aktiv | Ferdigretter og varm middag i butikk (lest meny.no/menys-kjokken/dagens-middag) | Varierer per butikk | – | Hoppet over | – |
| **Spisriktig** (spisriktig.no) | Aktiv nettside | Ferdigretter én gang i uka, kalorimål. Du velger retter innen mandag 23.59 | Menysiden viste «Uke 18, leveres 26. april» 27.10, så den virker utdatert (lest) | HTML / WooCommerce | Hoppet over: ferdigretter, og menyen er utdatert | Ikke funnet; vanlige lenker hos matkassetorget (lest) |
| **Trenogmat** (trenogmat.no) | Aktiv | Ferdigretter for trening, 50+ retter, app og abonnement (lest) | Meny på /menu (Nuxt-app, ikke analysert) | Nuxt | Hoppet over: ferdigretter | Kundeverving på trenogmat.no/refferal (søk (ubekreftet)) |
| **God Matlyst** (godmatlyst.no) | Aktiv | Ferdige middager til eldre: 5 eller 7 i uka, 949 / 1099 kr, levering onsdag (lest) | Åpen ukemeny med allergener, HTML (lest /ukemeny) | HTML | Hoppet over: ferdigretter for eldre | Ikke funnet |
| **Fitme** (fitme.no) | Ukjent | Ferdigretter (søk (ubekreftet)) | Siden svarte med en botsjekk (HTTP 202) | – | Hoppet over | – |
| **Adams Matkasse** | **Nedlagt** 11.03.2026 og flyttet til Godtlevert (lest adamsmatkasse.no) | – | – | – | – | – |
| **Proviant.no** (Cheffelos lavpriskasse) | **Nedlagt**: domenet er til salgs (lest) | – | – | – | – | – |
| **Kolonihagen** | **Nedlagt** 2018 (REMA kjøpte og avviklet; matkasse.guide, lest) | – | – | – | – | – |
| **Den Grønne Kassa**, **MatKomfort** (Norge), **Marked.no**, **Kolonial.no** (nå Oda) | **Nedlagt** (matkasse.guide «Utgåtte matkasser», lest) | – | – | – | – | – |
| **Marley Spoon / Dinnerly** | Ikke i Norge (marleyspoon.no og dinnerly.no svarer ikke) | – | – | – | – | – |
| **Linas Matkasse / RetNemt** (Cheffelo) | Bare i Sverige / Danmark | – | – | – | – | – |
| **SPAR Middagspose** | Lansert 2015 (pressemelding, lest). Om den finnes i dag er ukjent | – | – | – | – | – |
| **REMA 1000, KIWI, Joker, Bunnpris** | Ingen matkasse eller middagspose funnet. Bare oppskrifter og «billig middag»-tips. Jokers kategori «Middag kit» er nudler (søk (ubekreftet)) | – | – | – | – | – |

Fast meny eller fritt valg har mye å si for Middagskos. Hos Kokkeløren og Oda
er det ingenting å velge *innenfor* kassen. Der kan Middagskos bare si om ukens
retter passer reglene, eller foreslå leverandøren som et alternativ for uka.

## Adapterne

### `kokkeloren`
* Kilde: `https://4n8l0ce9.apicdn.sanity.io/v2023-05-03/data/query/production`
  med én GROQ-spørring per uke. Spørringen henter uka, de tre oppskriftene og
  ingrediensnavn og enheter i samme kall.
* Ukenummeret er Kokkelørens eget. Bestillingsfristen er søndag 23.59 uken før,
  og levering skjer fredag–tirsdag. Vi bruker ukenummeret som ISO-uke.
* Retter har `tillegg={0: 0}` (fast ukepris), `porsjoner=[2, 4]` og lenke til
  `kokkeloren.no/recipes/<slug>`. Ingredienser som kunden har hjemme
  (`home=true`) står sist og i en merknad. Næring og allergener finnes ikke i
  dataene.
* Navn som «Fish Stew» og «Fiskegryte» gir bare «annen fisk». Adapteret leser da
  ingredienslisten og finner f.eks. laks.
* Uker som ikke er publisert gir en tom meny med merknad.
* Tester: `tests/test_kokkeloren.py`, fixturer i `tests/fixtures/kokkeloren/`
  (uke 45 og 48).

### `oda`
* Kilde: oppskriftsforsiden `https://oda.com/no/recipes/` (seksjonen «Ukens
  middagstips») og `https://oda.com/api/v1/recipes/<id>/` for hver oppskrift.
  Det blir 5 kall per oppdatering.
* Odas robots.txt krever at roboter har «bot», programnavn og kontaktinfo i
  User-Agent. Adapteret sender `middagskos-bot/0.1 (…)`. Kontaktinfoen peker til
  README, så **legg inn en ekte kontaktadresse der før publisering**.
* Bare inneværende ukes tips finnes. Adapteret gir dem for denne og neste uke,
  med merknad om når de ble hentet. Andre uker gir en tom meny uten nettkall.
* Retter har `tillegg={0: 0}`, pris per porsjon i merknad (f.eks. «ca. 86 kr
  per porsjon i varer hos Oda»), tagger, tid, bilde og lenke.
* Tester: `tests/test_oda.py`, fixturer i `tests/fixtures/oda/` (HTML-utdrag og
  fire API-svar fra 27.10.2026).

### Registrering
Alle fire adaptere er registrert i `LEVERANDORER` (`middagskos/leverandorer/__init__.py`) fra
27.10.2026. `velg`/`meny`/`ki` med «alle» hopper over en leverandør som feiler eller har tom meny
(med en advarsel på norsk), så en Kokkeløren- eller Oda-feil stopper ikke resten. Menyer med færre
retter enn ønsket (Kokkeløren 3, Oda 4) gir advarselen «… har bare N retter denne uken – du ønsket 5»,
og motoren velger det som består reglene.

### Næring og historikk per leverandør (27.10.2026)

| Leverandør | Næring | Allergener | Ingrediensmengder | Historikk i API-et |
|---|---|---|---|---|
| Godtlevert | fra leverandør: kcal, protein, fett, karbo, fiber, salt | ja | ja (per porsjonsstørrelse) | fra 2024-W01 (testet også 2023-W40) |
| HelloFresh | fra leverandør (menysvaret) | når oppskriften er publisert (detaljkall per oppskrift) | ja (detaljkall) | fra 2024-W40 |
| Kokkeløren | beregnet (Matvaretabellen) | nei | ja (2 og 4 voksne) | fra 2025-W50 |
| Oda | beregnet (Matvaretabellen) | nei | ja (oppskriftens standard 4 porsjoner) | nei – bare inneværende uke |

## Partnerprogram, kort
* Bare **HelloFresh NO** og **Godtlevert NO** har affiliate, begge via
  Adtraction. Lenkene hos matkassetorget.no og matkasser.no går til
  Adtraction-program 1618121356 (HelloFresh) og 1480341328 (Godtlevert), mens
  Kokkeløren og Spisriktig har vanlige lenker (lest).
* «Kokkeglede NO» på Adtraction er en nettbutikk for kjøkkenutstyr, ikke
  matkasse (lest).
* Detaljer, vilkår og merkeregler («annonselenke») står i
  `middagskos-partnere.md`.

## Juridisk og etikk
* Kokkelørens Sanity-datasett og Odas oppskrifts-API er åpne uten innlogging,
  men ikke dokumenterte offentlige API-er. Hent sjelden: én gang i uka holder,
  og bufferen sørger for det. Be om tillatelse når Middagskos får trafikk.
* Bilder og oppskriftstekster tilhører leverandørene. Vis lenke og kort
  beskrivelse, ikke kopier hele oppskrifter.
