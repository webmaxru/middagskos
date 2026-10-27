# Funn: leverandørenes API-er

Undersøkt 27.10.2026 ved å lese nettstedenes egne JavaScript-filer, sidedata (`__NEXT_DATA__`) og
nettverkstrafikken i en ekte nettleser. Ingen av API-ene er offisielt dokumentert for tredjeparter.

## Godtlevert (Cheffelo)

| | |
|---|---|
| Endepunkt | `POST https://graph.cheffelo.com/graphql` (Apollo GraphQL) |
| Innlogging | Ikke nødvendig for menyspørringene (appen merker dem `anonymous: true`) |
| Firma-ID | `companyId = 09ECD4F0-AE58-4539-8E8F-9275B1859A19` (konstant i appens kode) |
| Produkttype | Velg&Vrak: `cac333ea-ec15-4eea-9d8d-2b9ef60ec0c1` |
| Språk | `language = "no"` |

Nettappen (Next.js med RTK Query) sender spørringene som «persisted queries» med GET og faller
tilbake til POST med full spørring. Vi bruker POST med en slank spørring som bare ber om feltene vi
trenger.

**Spørringer vi bruker**

- `pickAndMix(companyId, productTypeId, week, year, language)` – ukens retter. Gir alltid 150
  «plasser» (produktene GL 001–GL 150). Hver plass har én oppskrift (`recipeData`) og
  produktvariasjoner per porsjonsstørrelse.
- `recipesByIds(recipeIds, language)` – ingredienslister og allergener for alle ukens retter i
  ett kall (`instructions.portions[].ingredientSections[].ingredients[].name` og
  `instructions.portions[].allergies[]`).

**Pristillegg per porsjonsstørrelse.** Tillegget ligger i
`product.variations[]`: variasjonen med navn som slutter på `_4` er 4 personer, og
`flexiblePriceV2(week, year).finalPrice` er tillegget i kroner. Feltet `finalPrice` på selve
variasjonen og attributtet `price` er 0 og villedende. Eksempel uke 45, «Lasagne med ferdiglaget
bolognese- og bechamelsaus»: 39 kr (2 pers.), 0 (3), **79 kr (4)**, 0 (5), 0 (6).

**Næring.** `recipeData.portions[]` har `energyKcal` og `nutritionFacts.recipeNutritionPerPortion`
med `protein` og `carbs`. Fett, fiber og salt finnes ikke i denne typen (`fiber` gir valideringsfeil).

**Hvor langt API-et rekker.** Tidligere uker kunne hentes tilbake til minst uke 40 i 2024.
Fremover var uke 46–52 i 2026 fylt med retter (planlagte menyer – kan endres før salg), mens
2027-W02 bare hadde tomme plasser. Nettsiden selger tre uker om gangen (`weeks[]` i sidedata).

**Andre konstanter fra appen** (ikke brukt ennå): kategorier for innlogget meny
(`PICKANDMIX_LOGGED_IN = 55eb86ee-…`, gir de samme 150), «Min matkasse», og spørringer som
`recommendedRecipes` (personlige anbefalinger, krever innlogging).

## HelloFresh Norge

| | |
|---|---|
| Endepunkt | `GET https://www.hellofresh.no/gw/menus-service/menus?country=NO&locale=nb-NO&week=2026-W45` |
| Innlogging | Krever `Authorization: Bearer <token>`, men et **anonymt** token (gyldig ca. 30 dager) ligger i `/menus`-sidens `__NEXT_DATA__` → `props.pageProps.ssrPayload.serverAuth.access_token` |
| Svar | `items[]` per produkt: `classic-box` (middager) og `menu-addons-*` (tillegg) |

- `classic-box.courses[]` har `recipe` (navn, undertittel, tagger, næring, bilde, lenke) og
  `chargeSetting` (tillegg). `chargeSetting != null` betyr tillegg; `amount` er i øre
  (3995 = 39,95 kr), `strategy` var `per_meal` for alle tillegg vi så.
- Kurs med `index` ≥ 1000 (uke 45: 2008–2550) er **proteinvarianter** («Tilpass protein», se
  `modularity`), ikke egne retter på `/menus`. Middagskos tar dem ikke med som standard. Uke 45:
  75 kurs i API-et, 58 retter på nettsiden.
- Ingredienser er tomme før oppskriften publiseres, og oppskriftssidene for kommende uker gir 404.
  Klassifiseringen bruker da navn og undertittel, og utdata sier det.
- Næring (`nutrition[]`) finnes også før publisering: kalorier, fett, karbohydrater, fiber, protein og
  natrium (salt beregnes som natrium × 2,5).
- **Hvor langt API-et rekker:** tilbake til minst 2024-W40, fremover til 2026-W48 (W49 var tom).
- **Reserve:** feiler API-et, leses `ssrPayload.courses` fra `/menus`-siden.
- `/gw/api/menus` svarte «no healthy upstream», og `/gw/my-deliveries/menu` krever innlogget kunde.

## Høflighet

- User-Agent: `middagskos/0.1.0 (hobbyprosjekt med apen kildekode; …)`. Den må være ren ASCII:
  en variant med «å» ble avvist med 403 av hellofresh.no sin brannmur.
- Minst 2 sekunder mellom kall til samme vert, maks 3 forsøk med økende pause ved 429/5xx.
- Bufferen gjør at en vanlig bruker henter hver uke høyst én gang per 12 timer.
