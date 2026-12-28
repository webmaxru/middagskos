# Roadmap – Middagskos for hele Norge

*Oppdatert 01.11.2026. Dette er en foreslått produkt- og leveranseplan, ikke ferdige funksjoner,
vedtatt budsjett eller lovede lanseringsdatoer.*

## Målet

**Middagskos skal bli det naturlige ukentlige verktøyet for alle i Norge som bruker matkasser:
enklere middagsvalg, tilpasset husholdningen, uten uønskede overraskelser.**

Start med dem som allerede abonnerer og må velge retter hver uke. Gjør denne oppgaven så nyttig
at de kommer tilbake og anbefaler tjenesten. Deretter utvides sammenligning, samarbeid og dekning.
Odas middagstips er et nærliggende tilbud, men skal ikke fremstilles som en matkasse.

Vi måler først husholdninger, ikke hele Norges befolkning: flere personer kan dele samme
middagsplan. Antall norske matkassehusholdninger, dagens aktive brukere og markedsandeler er
**ikke kartlagt**. Nasjonal dekning er ambisjonen, ikke en dokumentert markedsstørrelse.

## Utgangspunktet

Produksjon er tilgjengelig på [middagskos.no](https://middagskos.no); flyttingen til velg.middagskos.no står i
[docs/DOMENE.md](docs/DOMENE.md). Teknisk driftsbevis finnes i
[Azure-dokumentasjonen](docs/AZURE.md); det er ikke bevis på produktetterspørsel eller kapasitet
for hele Norge.

| Område | Finnes nå | Gap før bred bruk |
|---|---|---|
| Leverandører | Godtlevert, HelloFresh og Oda (middagstips). Kokkeløren er tatt ut: fast meny med tre retter, så det er ingenting å velge mellom | Avtaler om databruk, leveringsdekning og tydelig skille mellom fritt valg og middagstips |
| Middagsvalg | **Velg selv** (forklarbar regelmotor, gratis) og **Beskriv hva dere liker** (verifisert Decision-1, bruker KI) med ett klikk og lagret filter | Bytt/lås rett, brukerbekreftet plan og bedre støtte for ønsker som ikke kan bli faste valg |
| Nettside | Planleggeren på første skjermbilde, én leverandør/uke om gangen, avkrysning for pristillegg, 24 eksempeltekster, lagret filter i nettleseren, innsynspanel for utviklere og nytt, lyst design i lyst og mørkt tema | Brukerinnsikt fra pilot, deling og historikk er fortsatt neste steg |
| Sammenligning | `alle` i kommandolinjen gir forslag per leverandør | Finnes ikke i nettsiden/API-et; pristillegg er ikke total kassepris |
| Historikk | SQLite-menyhistorikk og oppdateringsjobb | Ikke husholdningens spisehistorikk; stabil rettsidentitet på tvers av uker mangler |
| Drift og KI-kvote | Azure, menydata i Blob, kvote i Table Storage, nettlesertester og versjonerte nettsidefiler | Lastbevis, målbar datakvalitet og prøvd gjenoppretting |

**Levert i nettsideutgaven 01.11.2026:**

- Planleggeren ligger på første skjermbilde, uten hero.
- To veier: ✨ **Beskriv hva dere liker** (bruker KI, og sier det åpent) og **Velg selv** (alltid gratis).
- Ett klikk på **Velg middager med KI**: teksten gjøres samtidig om til et vanlig filter som
  nettleseren kan lagre (aldri teksten). Neste gang viser **Ditt lagrede filter** at KI ikke trengs,
  og **Slett filter** fjerner det. Samme klikk på nytt er gratis takket være bufferen.
- Pristillegg er en avkrysning, **Unngå retter med pristillegg** (på fra start), ikke en kronegrense.
- Innsynspanel for utviklere med JSON til og fra beslutningsmodellen og antall tokens.
- Nytt, lysere og mer fargerikt design som fungerer i lyst og mørkt tema.
- Kokkeløren er tatt ut som leverandør: kassen har en fast meny med tre retter, så brukeren har
  ingenting å velge mellom.

Se [BACKLOG.md](BACKLOG.md) for tekniske detaljer og [MONETISERING.md](MONETISERING.md) for
inntektsideer og tidligere kostnadsanslag. Roadmapen styrer rekkefølgen; backloggen konkretiserer
arbeidet. Eldre priser og anslag må oppdateres før økonomiske beslutninger.

## Prinsipper for et landsdekkende produkt

- **Gratis og nyttig uten konto.** **Velg selv** og et lagret filter er gratis for alltid; KI-valg
  holdes innenfor en kostnadsstyrt kvote. Ingen abonnement for sluttbrukeren, i tråd med
  monetiseringsplanen.
- **Ingen skjult familieprofil.** Nye brukere velger selv kosthold, budsjett, porsjoner og antall
  middager. Dagens eksempel beholdes som en navngitt demo, ikke en universell preferanse.
- **Tilliten kommer først.** Vis kilde, hentetid, usikkerhet, pristillegg og hva som mangler.
  Ukjent allergeninformasjon betyr ikke allergenfritt; KI skal aldri overstyre harde filtre. Si
  tydelig fra når et valg bruker KI, og vis hva som sendes til modellen.
- **Tilgjengelig for ulike husholdninger.** Små og store familier, enslige, eldre, vegetarianere,
  folk med lite tid og folk med ulike språk- og tilgjengelighetsbehov skal kunne bruke tjenesten.
  Vis leverandørens faktiske porsjonsvalg, ikke størrelser som ikke kan bestilles.
- **Uavhengige anbefalinger.** Provisjon skal ikke påvirke rangeringen. Skill sponsede plasseringer
  fra anbefalinger og forklar sammenligningsgrunnlaget.
- **Brukeren bestiller selv.** Ikke samle leverandørpassord eller love automatisk bestilling.
  Integrasjoner krever tillatelse, og kjøp krever brukerens uttrykkelige bekreftelse.

## Hvordan vi måler framgang

**Hovedmål: ukentlig aktive planleggende husholdninger** – husholdninger som har bekreftet minst
én middagsplan siste sju dager. Et generert forslag eller sidebesøk alene teller ikke som nytte.
«Bekreftet» betyr lagret/markert som valgt i Middagskos, ikke bekreftet bestilling hos leverandøren.

Før husholdningsdeling finnes, rapporteres aktive nettleserprofiler som en egen, ufullkommen
indikator. Vi skal ikke kalle enhets-ID-er unike personer eller husholdninger. Pilotintervjuer kan
gi husholdningsdata med samtykke; ingen identifisering på tvers av enheter uten brukerens valg.

| Måltall | Definisjon | Første mål, ikke dagens resultat |
|---|---|---|
| Første verdi | Andel nye pilotbrukere som bekrefter en plan innen to minutter fra start | Minst 70 %, minst 50 deltakere |
| Fireukers gjenbruk | Andel aktiverte husholdninger som lager ny plan i dag 22–28 etter første plan | Minst 40 %; tell bare kohorter som har nådd uke fire, rapporter pauser separat |
| Planens nytte | Andel spurte brukere som sier planen passet og sparte tid | Minst 80 % av minst 50 svar; oppgi svarprosent og selvseleksjon |
| Menydekning | Andel forventede leverandør-/uke-publiseringer som er oppdatert og validert før relevant bestillingsfrist | Minst 99 % over åtte uker; rapporter per leverandør og antall observasjoner |
| Teknisk kvalitet | Vellykkede gyldige valgforespørsler og responstid ved forventet frist-topp | Minst 99,5 % suksess; p95 under 2 s for regler og 8 s for KI |
| Bærekraftig drift | Samlet drift, KI, lagring, trafikk, overvåking og support per aktiv husholdning | Etabler grunnlinje i pilot og vedta kostnadstak før vekstkampanjer |
| Nasjonal rekkevidde | Aktive husholdninger mot et dokumentert anslag for norske matkassehusholdninger | Kartlegg markedsgrunnlaget før fase 3; oppgi kilde, dato og usikkerhet, ikke bruk folketallet som nevner |

For teknisk kvalitet rapporteres avvisninger på grunn av kvote separat, sammen med andelen brukere
som rammes. Ikke skjul leverandørfeil eller manglende menyer bak et friskt helseendepunkt.

Mål trinnene start → preferanser → forslag → bekreftet plan → frivillig leverandørklikk → gjenbruk.
Lagre ikke rå KI-ønsker, allergier eller andre kostholdsdetaljer i analysehendelser. Avklar
behandlingsgrunnlag, nødvendig samtykke og slettefrister før målingen settes i drift.

## Faseplan

Tidsvinduene regnes fra oppstart av roadmaparbeidet og forutsetter tilgjengelig utviklings- og
produktkapasitet. **Utgangskriterier, ikke kalenderen, avgjør når vi går videre.** Tallene 100,
1 000 og 10 000 nedenfor er lærings- og kapasitetsmilepæler, ikke vekstprognoser.

| Fase | Veiledende vindu | Resultat | Port til neste fase |
|---|---|---|---|
| 0. Trygg pilot | Uke 1–4 | Pålitelig tjeneste og 50–100 rekrutterte testhusholdninger | P0-pakken under er ferdig; 20 intervjuer og to komplette menyoppdateringer er gjennomført |
| 1. Alle kan velge | Uke 5–12 | Enkelt, inkluderende mobilprodukt; sikte mot 100 ukentlig aktive testhusholdninger | Målene for første verdi og fireukers gjenbruk er nådd i pilot, uten åpne kritiske feil |
| 2. Ukentlig vane | Måned 3–6 | Husstandsdeling, mindre gjentakelse og forståelig sammenligning; mål om 1 000 aktive | Nytten holder over åtte uker, databruken er avklart og last-/kostnadstesten dekker neste trinn |
| 3. Nasjonal vekst | Måned 6–12 | Repeterbar distribusjon og drift dimensjonert for minst 10 000 aktive | Dokumentert gjenbruk, bærekraftig kanaløkonomi og kapasitet ved frist-topper |
| 4. Bredere dekning | Fra måned 12 | Flere relevante tilbud og integrasjoner for husholdninger i hele Norge | Hver utvidelse har etterspørsel, datatillatelse, kvalitetsmål og driftsansvar |

### Fase 0: trygg pilot – P0

| ID | Leveranse | Ferdig når |
|---|---|---|
| P0-1 | Forutsigbar oppdatering av nettsiden | Versjonerte statiske filer eller egnet revalidering gjør at eksisterende nettlesere får kompatibel HTML, JS og konfigurasjon uten Ctrl+F5. Gammel → ny versjon inngår i utrullingstesten |
| P0-2 | Synlig datakvalitet og leverandørstatus | Menyene viser hentetid, leverings-/salgsuke og foreløpig/utdatert status; frister bruker Europe/Oslo. Feilet oppdatering varsles, siste gyldige meny merkes tydelig, og Oda vises som nåværende tips |
| P0-3 | Robust leveranse og gjenoppretting | Automatiske nettlesertester dekker alle tre leverandørene, **Velg selv** og KI-valg, kvote, tom/feilet meny og mobil. Tilbakerulling og gjenoppretting av data er prøvd; en navngitt person mottar driftsvarsler |
| P0-4 | Rettferdig førstegangsopplevelse | Nye nettbrukere får nøytrale, synlige standardvalg i stedet for automatisk bruk av familiens eksempelregler. Demoprofil og eksisterende TOML-bruk beholdes; brukeren ser hvorfor færre retter kan passe |
| P0-5 | Pilot, personvern og rettighetsavklaring | Kontakt-/feilrapporteringsvei, forståelig personverninfo og minimal måleplan er klare. 20 intervjuer dekker ulike husholdninger og alle støttede leverandører; datatillatelse og begrensninger er avklart før piloten utvides utover tillatt bruk |

Prioriter feil som kan gi feil uke, feil prisforståelse eller uønskede kostholdsvalg foran nye
KI-funksjoner. Kontakt leverandørene tidlig; åpne endepunkter er ikke en kommersiell datalisens.
Hvis tilgang ikke tillates, begrens eller fjern kilden – ikke omgå innlogging eller sperrer.

### Fase 1: alle kan velge – P1

- **En kort veiviser:** leverandør, tilgjengelige porsjonsstørrelser, antall middager, pristillegg
  (unngå eller greit), tidsbruk og liker/liker ikke. Vanlige kostholdsvalg som kontroller, med TOML
  under «avansert». Brukeren skiller mellom absolutte krav og ønsker som kan nedprioriteres.
  *Delvis levert 01.11.2026: leverandør, porsjoner, antall middager, avkrysningen for pristillegg og
  kostholdsvalgene under **Velg selv** finnes; tidsbruk gjenstår.*
- **Redigerbar plan:** lås en favoritt, bytt én rett, se alternativer og bekreft planen. Forklar
  hvilke ønsker som ikke kan oppfylles; ikke opphev harde begrensninger for å fylle opp.
- **Korrekt behandling av faste kasser:** parkert. Kokkeløren er tatt ut, siden kassen har en fast
  meny med tre retter og brukeren ikke har noe å velge mellom. Kommer en fast kasse tilbake, skal
  resultatet vise om hele kassen passer, ikke antyde at brukeren kan bestille bare den ene retten
  som bestod filtrene. Oda får en egen tips-/vareflyt.
- **Gjenbruk uten innlogging:** lagre frivillige preferanser lokalt, med tydelig slett/nullstill,
  og la brukeren lagre eller skrive ut planen. Kosthold kan være sensitivt også i lokal lagring.
  *Delvis levert 01.11.2026: det lagrede filteret (bare valgene, aldri teksten) ligger i nettleseren,
  med **Slett filter**. Bekreftet og lagret plan gjenstår.*
- **Bedre forklaringer:** vis tilberedningstid, relevante allergen-/næringsdata og datakilde der
  dette finnes. Behandle «ukjent» eksplisitt; «uten svin» skal ikke omtales som sertifisert halal.
- **Universell utforming og språk:** mobil først, tastatur, skjermleser, god kontrast, zoom og
  forståelige feilmeldinger. WCAG 2.2 AA er kvalitetsmålet, ikke en påstand om sertifisering.
  Start med klarspråk på bokmål; lever nynorsk og engelsk for hele kjerneflyten, kvalitetssikret
  med brukere. Flere språk prioriteres etter faktisk behov.
- **Kontrollert KI:** samme synlige harde krav som **Velg selv**, testsett for norske ønsker,
  konflikter og manglende data. Gi en tydelig vei tilbake til **Velg selv**, som alltid er gratis,
  ved feil eller brukt kvote, uten å påstå at alle fritekstønsker automatisk er overført.
  *Delvis levert 01.11.2026: ett klikk gjør teksten om til et vanlig filter, KI-feil og brukt kvote
  viser veien til **Velg selv**, og innsynspanelet viser hva som sendes til modellen. Resten av
  punktet gjelder fortsatt.*

### Fase 2: bli en ukentlig vane – P1/P2

- **Valgfri husstandskonto og deling:** synkronisering mellom enheter, invitasjoner, felles
  preferanser, avstemning og endelig plan. Konto er aldri påkrevd for første forslag.
  Serverlagring krever tilgangskontroll, eksport/sletting og avklart personvern.
- **Favoritter og «ikke nylig»:** koble samme rett på tvers av uker før historikken brukes til
  variasjon. Skill foreslått, valgt og faktisk spist; støtt ferie og pauser.
- **Sammenlign i nettleseren:** bygg videre på `alle` i kjernen. Vis én gyldig plan per leverandør
  for en sammenlignbar leveringsperiode, ikke en blandet liste som ikke kan bestilles som kasse.
  Postnummer kan brukes frivillig til leveringsdekning når pålitelig kilde finnes.
- **Ærlig pris og budsjett:** sammenlign totalpris først når grunnpris, porsjoner, antall retter,
  tillegg og levering er kjent. Skill introduksjonstilbud fra vanlig abonnementspris. Vis
  «ukjent», ikke null, og ikke kåre «billigst» på grunnlag av pristillegg alene.
- **Fristpåminnelser og kalender:** opt-in per kanal og husholdning, enkel avmelding, tidssone og
  leverandørens faktiske frist. Ingen varsler om foreløpige menyer som om de var klare.
- **Delbar plan og tilbakemelding:** lenker skal ikke røpe kostholdsprofilen; private delinger
  må kunne tilbakekalles. Samle «likte vi denne?» med liten innsats, ikke offentlige helseprofiler.

### Fase 3: nasjonal vekst – P2

- **Leverandørpartnerskap:** avtal datatilgang, oppdateringsfrekvens, bilde-/tekstbruk og tydelige
  lenker til bestilling. Test om leverandørene vil anbefale Middagskos til eksisterende kunder,
  ikke bare betale for nykundesalg.
- **Søk og deling:** nyttige, indekserbare leverandørguider og forklaringer av ukesvalg, med riktig
  dato og rettigheter til innholdet. Ikke publiser tynne KI-sider eller private planer for SEO.
- **Frivillige anbefalinger:** enkel deling etter et godt resultat, pilotambassadører og små,
  målbare samarbeid med relevante norske miljøer. Ingen automatisk kontaktimport eller spam.
- **PWA ved dokumentert behov:** installerbar nettside og tilgang til sist lagrede plan. Merk
  offline-data og tidspunkt tydelig; offline priser og tilgjengelighet er ikke en bestillingsgaranti.
- **Kapasitet for frist-topper:** hent leverandørdata sentralt, ikke per besøk. Lasttest hele
  flyten, cache, samtidige kvoteoppdateringer og gjenoppretting ved minst dobbelt forventet topp.
  Gjør meny-/indekspublisering konsistent og skjerm brukerne fra delvise oppdateringer.
- **Kostnadsstyrt drift:** mål faktiske Azure-/modellkostnader, sett budsjettvarsler og
  belastningsvern, og juster hosting og grenser etter målinger. Dagens SWA Free/Functions-oppsett
  og tokenanslag er ikke bevis på kapasitet eller lønnsomhet ved 100 000 husholdninger.

### Fase 4: bredere dekning – P3

Vurder regionale matkasser og andre relevante norske aktører ut fra etterspørsel, faktisk
leveringsområde og datatilgang. Oppdater [leverandørkartleggingen](docs/LEVERANDORER.md) før nye
adaptere prioriteres; ikke anta at kartleggingen fra oktober 2026 dekker hele markedet framover.

Mulige utvidelser er autoriserte handleliste-/handlekurvintegrasjoner, bedre husholdningsbudsjett
og menyhistorikk, og flere språk. Ferdigretter og butikkoppskrifter er egne produktkategorier og
skal bare legges til hvis kjerneproduktet fortsatt fungerer godt. Bestilling forblir
brukerbekreftet, og medisinske kostholdsplaner ligger utenfor tjenestens mål.

## Vekstplan: fra pilot til landsdekkende bruk

| Trinn | Tiltak | Hva vi lærer før mer investering |
|---|---|---|
| Forstå behovet | 20 intervjuer og 50–100 pilothusholdninger via frivillig rekruttering; ta med ulike aldre, regioner, språk og digitale ferdigheter | Om middagsvalg faktisk er problemet, hvilke filtre som trengs, og hvorfor folk ikke kommer tilbake |
| Bevise nytten | Følg pilotkohorter ukentlig; fjern de største hindrene før betalt distribusjon | Aktivering, gjenbruk, tidsbesparelse og kvalitet per leverandør og husholdningstype |
| Finne distribusjon | Prøv søketrafikk, anbefalinger og leverandørsamarbeid som separate, små forsøk | Kostnad per aktivert husholdning som fortsatt bruker tjenesten etter fire uker, ikke bare klikkpris |
| Skalere det som virker | Utvid vinnerkanaler gradvis, bare innenfor datatillatelser og målt driftskapasitet | Om samme nytte og kostnad holder ved 1 000, 10 000 og senere flere aktive husholdninger |

Vekst skal ikke være avhengig av at eksisterende abonnenter bytter leverandør for å utløse
affiliateinntekt. Før betalte kampanjer: avklar faktisk provisjon/partneravtale, total driftskostnad
og akseptabel anskaffelseskostnad. Ikke behandle tidligere affiliate- eller KI-prisanslag som
bekreftet inntekt. Annonser vurderes først når de ikke svekker tillit, tilgjengelighet eller fart.

## Avhengigheter, ansvar og prioritering

| Før dette | Må dette være på plass |
|---|---|
| Bred offentlig markedsføring og kommersielle partnerlenker | Avklart databruk, reklamemerking/personvern, fungerende support og målbar driftskvalitet |
| Husholdningskonto, deling og påminnelser | Valgfri identitet, tilgangskontroll, dataminimering, sletteflyt og nødvendige samtykker |
| «Unngå nylig» | Stabil identitet for retter og brukerbekreftet historikk, ikke bare menyarkiv |
| Pris-/leverandørrangering | Sammenlignbare leveringsperioder, gyldige porsjoner, dekning og kjent prisgrunnlag |
| Større vekstkampanje | Dokumentert gjenbruk, lasttest, kostnadstak og avtalt håndtering av hendelser |

Hver leveranse får én ansvarlig og et akseptansekriterium i backlog/issue før oppstart.
Produktansvarlig følger brukerinnsikt og nytte, teknisk ansvarlig følger data/drift, og
partneransvarlig følger rettigheter og distribusjon. Samme person kan ha flere roller i starten;
juridiske avklaringer må innhentes ved behov, ikke utledes av denne planen.

Start med **P0-1–P0-5**, ikke alle fasene samtidig. Når P0 er ferdig, brytes fase 1 ned i små
leveranser som kan prøves med pilothusholdningene. Prioriter tillitsfeil først, deretter størst
dokumentert brukernytte per innsats. Se på feil og brukersignaler ukentlig, vurder mål og kostnad
månedlig, og revider roadmapen kvartalsvis.

**Ikke nå:** betalingsabonnement for husholdninger, native mobilapper, egen generell KI-chat,
automatisk bestilling, medisinske råd eller ekspansjon utenfor Norge. Først skal vanlige
matkassekunder kunne velge gode middager og ha en grunn til å komme tilbake hver uke.
