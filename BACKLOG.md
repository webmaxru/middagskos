# Backlog

Ting som er designet eller påbegynt, men ikke ferdige. Status 27.10.2026.

## Data og leverandører

- [ ] Beregnet næring fra ingredienser via Matvaretabellen (matvaretabellen.no, åpne data): undersøk
      API/nedlasting og lisens, lag navnematching ingrediens → matvare, merk verdier som «beregnet».
      Trengs for Godtlevert (bare kcal, protein og karbohydrater fra leverandøren) og for fett/fiber/salt.
- [ ] HelloFresh-allergener: feltet finnes først når oppskriften er publisert – hent på nytt nærmere
      leveringsuken og oppdater databasen.
- [ ] Bruk `mainRecipeId` hos Godtlevert som stabil nøkkel på tvers av uker (samme rett kan få ny
      `recipeId`), og koble historikk per rett.
- [ ] Engangsimport av historikk (begge API-ene har data tilbake til 2024) – én gang, rolig tempo.
- [ ] Merk Godtlevert-uker langt frem i tid som «foreløpig» (planlagte menyer kan endres før salg).
- [ ] HelloFresh-bestillingsfrist: les den fra API-et i stedet for å anta.
- [ ] Bekreft at innlogget «Min matkasse» og mobilappen viser de samme 150 rettene (se docs/UKEMENY.md).

## Regelmotor

- [ ] Ferdige kostholdsprofiler (lavkarbo, glutenfri, laktosefri, pescetariansk) som kan slås på med én linje.
- [ ] «Unngå retter vi hadde nylig» ved hjelp av databasen.
- [ ] Bedre klassifisering av HelloFresh-retter før ingrediensene publiseres (f.eks. «kjøttdeig» uten dyreslag).

## KI-modus

- [ ] Test Microsoft-Decision-1 mot en ekte Azure-deployment (implementert etter dokumentasjonen, ikke testet).
- [ ] Systematisk evaluering av norsk kvalitet (flere uker, flere husholdninger) for begge modeller.
- [ ] Kvoteteller i database i stedet for JSON-fil når tjenesten får flere brukere.

## Lansering og juss

- [ ] Sjekk regler for samtykke til informasjonskapsler (ekomloven, nye regler fra 2025) før annonser og
      partnerlenker tas i bruk.
- [ ] Sjekk krav til åpenhet om rangering (markedsføringsloven) hvis vi får provisjon fra leverandørene.
- [ ] Kontakt HelloFresh og Cheffelo om tillatelse/offisiell tilgang til menydata før kommersiell lansering.
- [ ] Søk partnerprogrammene hos Adtraction når nettsiden har ekte innhold.
