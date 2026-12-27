# Backlog

Tekniske oppgaver og gjennomførte milepæler. Status 01.11.2026.

[ROADMAP.md](ROADMAP.md) beskriver målet om landsdekkende bruk, prioritering, faser og målbare
utgangskriterier. Start med P0-1–P0-5 der: nettleserbuffer, datakvalitet, robust leveranse,
nøytrale standardvalg og pilot/rettighetsavklaring. Punktene under er tekniske detaljer, ikke
en konkurrerende leveranserekkefølge. Historiske datamålinger er datert separat.

Database etter engangsimporten 27.10.2026 (lokal fil, ikke i repoet): Godtlevert 151 uker
(2024-W01–2026-W47), HelloFresh 112 uker (2024-W40–2026-W47), Kokkeløren 47 uker (2025-W50–2026-W47,
3 tomme sommeruker; leverandøren er senere tatt ut, se under), Oda 1 uke. Næring: 99,4 % av rettene
fra leverandøren, 0,3 % beregnet, 0,3 % mangler (historiske tall som også omfatter Kokkeløren).

## Data og leverandører

- [x] Beregnet næring fra ingredienser via Matvaretabellen (27.10.2026): `middagskos/matvaretabellen.py`,
      merket «beregnet». Godtlevert viste seg å ha full næring (også fett, fiber, salt) i API-et.
- [ ] Bedre treff i Matvaretabellen: synonymlista (≈200 nøkkelord) mangler mange ferdigprodukter og
      krydderposer (f.eks. «lett urtedressing», «piadina»-varianter og ferdige krydderblandinger),
      og pakningsstørrelser er antatt. Median kcal-avvik 12 % mot Godtleverts egne tall. Ideer: bruk
      leverandørens egne pakningsvekter, egen synonymfil som kan redigeres uten kode, og logg de vanligste
      ukjente ingrediensene fra databasen (`rett_ingrediens` der `matvare` er tom).
- [x] Kokkeløren tatt ut som leverandør (01.11.2026): kassen har en fast meny med tre retter, så brukeren
      har ingenting å velge mellom. Adapteren, testene og testdataene er fjernet, og den utdaterte
      `kokkeloren`-oppføringen i den publiserte `indeks.json` fjernes/filtreres bort. Eldre importerte
      data og tallet fra før uttaket (62 av 117 retter hadde godkjent næringsberegning) er historikk.
- [ ] Oda: 3 av 4 retter har godkjent næringsberegning. Oda har ingen allergener – `glutenfri`/`laktosefri`
      forkaster dem derfor (med mindre `godta_ukjent = true`).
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
- [x] Kostholdsvalg i nettsiden som enkle kontroller (01.11.2026): nøytral profil, favoritter,
      utelukkelser, fisk/pasta, næringsgrenser og lokalt lagret filter.
- [x] KI-tekst til godkjennbare innstillinger som kan gjenbrukes uten modellkall, med 24 eksempeltekster
      og full veiledning for ikke-tekniske brukere (01.11.2026). Erstattet av flyten med ett klikk
      (se «KI-modus»): det gamle løpet «Gjør teksten til faste valg → kryss av → Bruk disse valgene»
      er fjernet fra nettsiden, men endepunktet `/api/tolk-onsker` finnes fortsatt.
- [x] Pristillegg som avkrysning (01.11.2026): profilnøkkelen `unnga_tillegg` (standard på) erstatter
      `maks_tillegg_kr` i nettsiden. Gamle lagrede profiler flyttes over (0 kr → på, andre grenser →
      av). En bestemt kronegrense støttes ikke fra nettsiden og gir en advarsel i KI-flyten;
      TOML-filen og kommandolinjen har fortsatt `maks_tillegg_kr`.
- [ ] Pescetariansk/vegetar bygger på klassifisert hovedprotein; retter med «ukjent» protein forkastes.
      Bedre klassifisering (ingredienslisten) vil slippe gjennom flere riktige retter.
- [ ] «Unngå retter vi hadde nylig» ved hjelp av databasen.
- [ ] Bedre klassifisering av HelloFresh-retter før ingrediensene publiseres (f.eks. «kjøttdeig» uten dyreslag).

## KI-modus

- [x] Test Microsoft-Decision-1 mot en ekte Azure-deployment (01.11.2026): verifisert i produksjon
      med administrert identitet, menyvaliderte forslag og buffer. Se [docs/AZURE.md](docs/AZURE.md).
- [ ] Systematisk evaluering av norsk kvalitet (flere uker, flere husholdninger) for begge modeller.
- [x] Kvoteteller i database for sky-API-et (01.11.2026): Azure Table Storage er i produksjon.
      Kommandolinjens lokale kvoteteller er fortsatt filbasert; større samtidighet og kapasitet
      inngår i roadmapens lasttesting.
- [x] Én knapp for KI-valg (01.11.2026): **Velg middager med KI** gjør teksten om til et vanlig filter
      og velger middager i samme kall (`POST /velg-ki` med `tolk: true`). Avkrysningen «Lagre som filter
      jeg kan bruke uten KI» er på fra start; nettleseren lagrer filteret (aldri teksten) og viser det
      som «Ditt lagrede filter», med «Finn middager med filteret» og «Slett filter». Ett klikk bruker
      høyst ett gratis KI-valg i uka, og et identisk klikk er gratis takket være bufferen. I KI-modus
      brukes ikke de andre valgene under «Velg selv»; teksten er kilden, og bare personer, middager og
      pristillegg hentes fra feltene over fanene.
- [x] Utviklerpanel (01.11.2026): viser JSON til og fra beslutningsmodellen og antall tokens (input og
      output, per kall og totalt), uten nøkler eller adresser. Azure Functions kan ikke strømme svar, så
      oppføringene vises når serveren har svart.

## Nettside

- [x] Nytt, lysere og mer fargerikt design for lyst og mørkt tema (01.11.2026). Hero-seksjonen er
      fjernet, så planleggeren ligger på første skjermbilde både på skjerm og mobil.
- [x] To veier i planleggeren (01.11.2026): ✨ **Beskriv hva dere liker** (valgt fra start, bruker KI og
      sier det åpent) og **Velg selv** (alltid gratis). Ordet «uten KI» brukes ikke lenger som navn på
      en valgmodus i nettsiden.

## Lansering og juss

- [x] Fyll inn ekte kontaktadresse i README («Kontakt: …») og som `kontakt` i `infra/main.bicepparam`
      (blir `MIDDAGSKOS_KONTAKT` i User-Agent; Odas robots.txt krever kontaktinfo).
- [x] Koble middagskos.no og www.middagskos.no til produksjon (01.11.2026), se [docs/DOMENE.md](docs/DOMENE.md).
      Valgfritt api.middagskos.no er ikke satt opp og er ikke nødvendig for dagens løsning.
- [ ] Flytt verktøyet til velg.middagskos.no og gi middagskos.no til spillet, i rekkefølgen i
      [docs/DOMENE.md](docs/DOMENE.md).

- [ ] Sjekk regler for samtykke til informasjonskapsler (ekomloven, nye regler fra 2025) før annonser og
      partnerlenker tas i bruk.
- [ ] Sjekk krav til åpenhet om rangering (markedsføringsloven) hvis vi får provisjon fra leverandørene.
- [ ] Kontakt HelloFresh og Cheffelo om tillatelse/offisiell tilgang til menydata før kommersiell lansering.
- [ ] Søk partnerprogrammene hos Adtraction når nettsiden har ekte innhold.
