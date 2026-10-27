# Backlog

Ting som er designet eller påbegynt, men ikke ferdige. Status 27.10.2026.

Database etter engangsimporten 27.10.2026 (lokal fil, ikke i repoet): Godtlevert 151 uker
(2024-W01–2026-W47), HelloFresh 112 uker (2024-W40–2026-W47), Kokkeløren 47 uker (2025-W50–2026-W47,
3 tomme sommeruker), Oda 1 uke. Næring: 99,4 % av rettene fra leverandøren, 0,3 % beregnet, 0,3 % mangler.

## Data og leverandører

- [x] Beregnet næring fra ingredienser via Matvaretabellen (27.10.2026): `middagskos/matvaretabellen.py`,
      merket «beregnet». Godtlevert viste seg å ha full næring (også fett, fiber, salt) i API-et.
- [ ] Bedre treff i Matvaretabellen: synonymlista (≈200 nøkkelord) mangler mange ferdigprodukter og
      krydderposer (f.eks. «Kokkelørens Kerala Krydderblanding», «lett urtedressing», «piadina»-varianter),
      og pakningsstørrelser er antatt. Median kcal-avvik 12 % mot Godtleverts egne tall. Ideer: bruk
      leverandørens egne pakningsvekter, egen synonymfil som kan redigeres uten kode, og logg de vanligste
      ukjente ingrediensene fra databasen (`rett_ingrediens` der `matvare` er tom).
- [ ] Kokkeløren: 62 av 117 retter (53 %) i historikken fikk godkjent beregning; resten har for mange
      ukjente ingredienser (egne krydderblandinger, pastaer, sauser). Oda: 3 av 4. Kokkeløren/Oda har ingen
      allergener – `glutenfri`/`laktosefri` forkaster dem derfor (med mindre `godta_ukjent = true`).
- [ ] HelloFresh-detaljer (ingredienser, mengder, allergener) for hele historikken: krever ett kall per
      oppskrift. Engangsimporten tok de 300 nyeste kallene; resten (≈4 200 oppskrifter, ≈2,5 timer med
      2 s mellom kall) kan tas med `middagskos oppdater --historikk -l hellofresh --maks-detaljkall -1`
      over én eller flere netter. Den ukentlige jobben tar 60 per kjøring.
- [ ] HelloFresh-retter har ny oppskrifts-ID hver uke (4 527 «unike» retter på 112 uker). Koble samme
      rett på tvers av uker (navn + undertittel, eller `uuid`/`slug` hvis de er stabile) for statistikk
      og «unngå retter vi hadde nylig».
- [ ] Bruk `mainRecipeId` hos Godtlevert som stabil nøkkel på tvers av uker (samme rett får ny
      `recipeId` hver uke – historikken har 15 764 «unike» retter på 151 uker), og koble historikk per rett.
- [x] Engangsimport av historikk (27.10.2026): `oppdater --historikk`, se docs/OPPDATERING.md.
- [ ] Kjør historikkimporten i Azure én gang (eller last opp den lokale databasen til Blob som
      `db/middagskos.sqlite`) – den ukentlige tidsutløseren henter bare kommende uker.
- [ ] Merk Godtlevert-uker langt frem i tid som «foreløpig» (planlagte menyer kan endres før salg).
- [ ] HelloFresh-bestillingsfrist: les den fra API-et i stedet for å anta.
- [ ] Bekreft at innlogget «Min matkasse» og mobilappen viser de samme 150 rettene (se docs/UKEMENY.md).

## Regelmotor

- [x] Ferdige kostholdsfiltre i `[kosthold]` (maks_kcal, min_protein, lavkarbo, glutenfri, laktosefri,
      pescetariansk) – 27.10.2026.
- [ ] Kostholdsvalg i nettsiden som avkrysningsbokser (i dag må `[kosthold]` skrives i regelfeltet).
- [ ] Pescetariansk/vegetar bygger på klassifisert hovedprotein; retter med «ukjent» protein forkastes.
      Bedre klassifisering (ingredienslisten) vil slippe gjennom flere riktige retter.
- [ ] «Unngå retter vi hadde nylig» ved hjelp av databasen.
- [ ] Bedre klassifisering av HelloFresh-retter før ingrediensene publiseres (f.eks. «kjøttdeig» uten dyreslag).

## KI-modus

- [ ] Test Microsoft-Decision-1 mot en ekte Azure-deployment (implementert etter dokumentasjonen, ikke testet).
- [ ] Systematisk evaluering av norsk kvalitet (flere uker, flere husholdninger) for begge modeller.
- [ ] Kvoteteller i database i stedet for JSON-fil når tjenesten får flere brukere.

## Lansering og juss

- [ ] Fyll inn ekte kontaktadresse i README («Kontakt: …») og som `kontakt` i `infra/main.bicepparam`
      (blir `MIDDAGSKOS_KONTAKT` i User-Agent; Odas robots.txt krever kontaktinfo).
- [ ] Registrer middagskos.no og koble domenet (docs/DOMENE.md). Valgfritt api.middagskos.no – ikke testet mot ekte Azure.

- [ ] Sjekk regler for samtykke til informasjonskapsler (ekomloven, nye regler fra 2025) før annonser og
      partnerlenker tas i bruk.
- [ ] Sjekk krav til åpenhet om rangering (markedsføringsloven) hvis vi får provisjon fra leverandørene.
- [ ] Kontakt HelloFresh og Cheffelo om tillatelse/offisiell tilgang til menydata før kommersiell lansering.
- [ ] Søk partnerprogrammene hos Adtraction når nettsiden har ekte innhold.
