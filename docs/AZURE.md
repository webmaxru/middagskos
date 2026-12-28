# Middagskos på Azure – arkitektur, kostnader og oppsett

Dette dokumentet beskriver hvordan Middagskos kjøres på Azure til **lavest mulig kostnad**,
hva det koster ved 1 000 / 10 000 / 100 000 brukere, og nøyaktig hva som må gjøres én gang
for å få alt opp å gå.

> Status 28.12.2026: Produksjon er rullet ut på https://velg.middagskos.no. `middagskos.no` og
> `www.middagskos.no` tilhører spillet (webmaxru/middagskos-spill). Rekkefølgen som ble brukt står i
> [DOMENE.md](DOMENE.md) kapittel 5.
> Ny brukerflate, lokale middagsvalg, KI-til-regler, menyoppdatering og ekte Decision-1-valg er verifisert.
> Eksisterende backend/lagring/Foundry ligger i **Norway East**, nettsiden i **West Europe**.
> Prisene nedenfor er fortsatt anslag hentet 27.10.2026, ikke målt produksjonsforbruk.

---

## Mandagsbrev

### UX og arkitektur

Påmelding ligger ved middagslisten, ikke i en popup: kontroller eksisterende matvalg,
skriv adresse, gi samtykke og bekreft via e-post. Ingen konto, passord eller ny profilbygger.
Hvert brev har lenker til endring, pause/gjenopptakelse og avmelding/sletting. Et eget
«hent ny lenke»-skjema gjør administrasjonen tilgjengelig også uten et gammelt brev.
Lokale filtre og serverlagret abonnement holdes adskilt; ingen automatisk overskriving.

- **Sending:** Azure Communication Services Email, europeisk datalokasjon, eget underdomene
  `epost.middagskos.no`, avsender `middager@epost.middagskos.no`.
- **Lagring:** tabellen `epost` i eksisterende lagringskonto i Norway East. Abonnementer,
  hash av private lenker, kortvarige sendeoperasjoner og misbruksgrenser. Ingen ny databaseplan.
- **Identitet:** eksisterende administrert identitet med den innebygde rollen
  **Communication and Email Service Owner**, avgrenset til bare `middagskos-prod-kommunikasjon`.
  ACS støtter ikke egendefinerte roller pålitelig. Rollen gir også nøkkeltilgang på denne ene
  ressursen, men appen bruker aldri nøkler eller tilkoblingsstrenger; ingen tilgang til andre ressurser.
- **Planlegger:** eksisterende Functions Flex, hvert tiende minutt. Mandagsbrev sendes bare
  mandag kl. 08–21 i `Europe/Oslo`, med automatisk sommer-/vintertid. Andre dager ryddes
  utløpte data og utsatte bekreftelser behandles. Ingen «Always ready»-instanser.
- **Utvalg:** eksisterende deterministiske profilvelger, uten KI-kall. Matkasser bruker nøyaktig
  neste ISO-uke; Oda bruker inneværende uke. Manglende/over seks dager gammel meny sendes ikke.
  Menyjobben kjører mandag 05 UTC før brevet, i tillegg til onsdag.
- **Kontroll:** Azure-operasjons-ID og ETag-krav hindrer parallelle arbeidere og manuelle
  omkjøringer i å sende samme ukebrev på nytt. En eksplisitt 429 prøves senere etter minst
  `Retry-After`. Ved tidsavbrudd, krasj eller tvetydig feil spør vi etter status; vi sender
  aldri blindt på nytt. En uavklart levering krever oppfølging i loggen. «Succeeded» hos ACS
  betyr sendt videre for levering, ikke at e-posten nødvendigvis kom i innboksen.

### Billigste planlegger og kostnadsramme

Kontrollert mot offentlige priskilder **02.11.2026**:

| Alternativ | Marginalkostnad og begrensninger | Valg |
|---|---|---|
| Functions-timer i eksisterende Flex-app | Ingen ny fast månedspris. Omtrent 4 464 korte vedlikeholdskall/mnd, pluss faktisk sendetid og lagring. Kan inngå i abonnementsdelte gratisgrenser på 250 000 kall / 100 000 GB-s hvis tilbudet er kvalifisert | **Valgt:** eksisterende identitet, drift og overvåking |
| GitHub Actions-cron | Private repoer bruker inkluderte minutter; utover kvoten koster vanlig Linux 2-core 0,006 USD/min, avrundet per jobb. Standardkjørere er gratis for offentlige repoer. Planlagte jobber kan forsinkes eller falle bort ved belastning; offentlige repoer deaktiveres etter 60 dagers inaktivitet | Kan være 0 USD, men ikke en bedre driftsavhengighet her |
| Logic Apps / egen jobbplattform | Ny ressurs og egen forbruks-/driftsmodell | Ikke nødvendig for en jobb eksisterende Functions kan gjøre |

GitHub Actions er tilgjengelig som **manuell reserve** i `epost.yml` («Behandle e-post nå»).
Den bruker OIDC og en maskert funksjonsnøkkel hentet under kjøringen; ingen nye GitHub-hemmeligheter.
Den omgår ikke mandagsvindu, samtykke, kvoter eller duplikatvern. Ikke aktiver en ekstra cron
uten å ta stilling til om den skal erstatte, ikke duplisere, timeren.

Et enkelt testbrev kan sendes med funksjonsnøkkel til `POST /api/epost-kjor` med
`{"testadresse":"<bekreftet adresse>","testid":"<UUID>"}`. Bruk samme test-ID ved nytt forsøk
for å unngå dobbel sending. Testen bruker lagrede matvalg, fersk tilgjengelig meny og den vanlige
brevmalen med «Test» i emnet. Den kan kjøres utenom mandag, men endrer ikke abonnementet
eller ukebrevets duplikatvern. Den viser tilgjengelig meny nå, ikke nødvendigvis menyen som
blir tilgjengelig neste mandag. Mottakeren må ha et bekreftet, aktivt abonnement; kvotene gjelder.

Azure Retail Prices API returnerte for Email / West Europe og Global:
**0,00025 USD per sendt mottakere-post + 0,00012 USD/MB**.
Med 4,33 brev/måned og **0,05 MB per brev som regneantakelse**, blir ren e-postkostnad:

| Bekreftede abonnenter | Ukebrev/mnd | E-postkostnad/mnd, anslag |
|---|---|---|
| 100 | 433 | 0,11 USD |
| 1 000 | 4 330 | 1,11 USD |
| 10 000 | 43 300 | 11,08 USD |

Bekreftelser og administrasjonslenker, Functions, lagringsoperasjoner og eventuell logging kommer
i tillegg. Dette er ikke et pristilbud eller en lovnad om gratis Azure-forbruk; gratisgrenser
avhenger også av abonnementstilbudet og annet forbruk. Ingen vedlegg eller innebygde bilder.

**Kvoter er ikke gratiskvoter.** Azure-administrert domene har 5/min og **10/time**, uten økning.
Verifisert eget domene starter på **30/min og 100/time per abonnement**. Vår grense er
20/min, 90/time og **500/døgn totalt**, også bekreftelser. Dette er et forsiktig lanseringstak:
1 000 abonnenter krever høyere døgntak; 10 000 krever også godkjent Azure-kvoteøkning før lansering.
Jobben prøver senere samme mandag, men lover ikke levering hvis kapasiteten er brukt opp.
Øk gradvis og følg leveringsfeil/sperringer i ACS; ikke bare skru opp appens tall.

Kilder:
[Azure Retail Prices API](https://prices.azure.com/api/retail/prices?$filter=serviceName%20eq%20%27Email%27),
[ACS-priser](https://learn.microsoft.com/en-us/azure/communication-services/concepts/email-pricing),
[ACS-kvoter](https://learn.microsoft.com/en-us/azure/communication-services/concepts/service-limits#email),
[Flex-priser](https://azure.microsoft.com/en-us/pricing/details/functions/),
[Actions-priser](https://docs.github.com/en/billing/reference/actions-runner-pricing),
[Actions schedule](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule).

### To-trinns aktivering og Cloudflare

**Koden kan rulles ut før infrastrukturen.** Manglende/avslått `MIDDAGSKOS_EPOST_AKTIV`
skjuler påmeldingen, avviser e-postkall med 503 og gjør timeren til en tom kjøring.
`opprettEpost = true`, `epostAktiv = false` i `main.bicepparam` forbereder ressursene,
men krever fortsatt eksplisitt godkjenning før **Infrastruktur / create** kjøres.

Før utrulling må `swaRepoUrl` samsvare med nettsidens eksisterende GitHub-kilde.
Produksjonsparametrene bevarer `repositoryUrl`, `branch = main` og `provider = GitHub`;
Azure kan avvise ny utrulling hvis disse utelates etter at innhold er publisert
([Azure/static-web-apps#516](https://github.com/Azure/static-web-apps/issues/516)).
Dette gir ikke ny GitHub-tilgang og bruker ingen `repositoryToken`.
`deploymentAuthPolicy`, `stableInboundIP` og `trafficSplitting` kan fortsatt vises som
fjernet i forhåndsvisningen selv om de er tjenestestyrte felt
([Azure/arm-template-whatif#390](https://github.com/Azure/arm-template-whatif/issues/390)).
Ikke legg slike felt inn i malen for å skjule varselet. Kontroller de faktiske verdiene
for CORS/TLS og lagringspolicyer, og skill dem fra reelle endringer før godkjenning.

1. Kjør **Infrastruktur** med `modus=what-if`. Kontroller at eksisterende ressurser ikke
   slettes eller flyttes. Etter godkjenning: kjør samme arbeidsflyt med `modus=create`.
   Dette oppretter `middagskos-prod-epost`, `middagskos-prod-kommunikasjon`, domenet,
   tabellen og rolletildelingen. Påmelding er fortsatt avslått, og domenet er ikke koblet for sending.
   Arbeidsflytens eksisterende Contributor og Role Based Access Control Administrator på
   ressursgruppen er nok: malen tildeler en innebygd rolle og oppretter ingen egendefinert rolle.
2. Åpne **Azure Portal → middagskos-prod-epost → Provision domains → epost.middagskos.no**.
   Kopier Azure-genererte **Domain verification**, **SPF**, **DKIM** og **DKIM2**.
   De faktiske postene finnes også i ARM-utrullingens utdata `epostDns`.
   Verifiseringstoken og DKIM-mål må kopieres fra din ressurs, ikke fra et eksempel.
3. I **Cloudflare → middagskos.no → DNS → Records → Add record**, legg inn:

| Type | Name i Cloudflare | Content / Target | Proxy / TTL |
|---|---|---|---|
| TXT | Vertnavnet Azure viser, vanligvis `epost` | Hele Azure-genererte domain-verification-verdien | TTL Auto |
| TXT | SPF-vertsnavnet Azure viser, vanligvis `epost` | Hele Azure-genererte `v=spf1 …`-verdien | TTL Auto |
| CNAME | Azure-generert DKIM-selector, inkludert `._domainkey.epost` | Det første Azure-genererte DKIM-målet | **DNS only**, TTL Auto |
| CNAME | Azure-generert DKIM2-selector, inkludert `._domainkey.epost` | Det andre Azure-genererte DKIM-målet | **DNS only**, TTL Auto |

Cloudflare godtar hele vertsnavn og forkorter normalt sonesuffikset automatisk. Kontroller
at navnet ikke ender med `middagskos.no.middagskos.no`. TXT-verdier limes inn uten ekstra
anførselstegn. CNAME-mål er vertsnavn, ikke nettadresser med `https://`.
**Ingen MX-post, endring av www, nameserver-bytte eller proxy på DKIM er nødvendig.**
Dette underdomenet påvirker ikke eksisterende e-post på hoveddomenet.
Har `epost` allerede en SPF-post, må SPF-avsenderne samles i én post; aldri to `v=spf1`-poster
på samme navn. Ikke endre hoveddomenets SPF for dette underdomenet.

4. Anbefalt DMARC-start: TXT på **`_dmarc.epost`**, verdi **`v=DMARC1; p=none`**, TTL Auto.
   Dette er overvåkingsmodus uten avvisning, ikke endelig beskyttelse mot forfalskning.
   Etter kontroll av autentisering og leveranser kan policy strammes til `quarantine`/`reject`.
   Legg bare til `rua` hvis det finnes en faktisk godkjent adresse som skal motta rapportene.
5. Vent på DNS-spredning (ofte minutter, av og til lenger). Tilbake i Azure: trykk
   **Verify** for domenet, SPF, DKIM og DKIM2 til alle er **Verified**.
6. Sett `epostAktiv = true` i `main.bicepparam`, commit/push, kjør **what-if** og deretter
   godkjent **create**. Malen kobler domenet, lager avsenderen `middager` med visningsnavn
   Middagskos og aktiverer appen. Ikke koble via en annen utrullingsmetode eller legg inn passord.
7. Test med en adresse du eier: påmelding → bekreftelse → endring → pause → start → avmelding.
   Kontroller i faktisk mottatt e-post at SPF/DKIM/DMARC passerer. Mandagsbrevet må også
   kontrolleres i mandagsvinduet mot fersk meny før funksjonen regnes som fullt produksjonsverifisert.

### Personvern, drift og feilhåndtering

#### Privat abonnementsoversikt

Åpne `https://velg.middagskos.no/admin` og velg **Logg inn med GitHub**.
Oversikten er skrivebeskyttet og viser e-postadresse, status, alle matvalg, samtykkeversjon,
påmeldings-/bekreftelsestid, pause, utløp og gjenværende leveringslogg. Søk på adresse,
filtrer status og bla mellom sider med 50 abonnementer. Avmeldte abonnementer slettes;
leveringsloggen er ikke et permanent arkiv. «Sendt» er Azures operasjonsstatus, ikke lesebekreftelse.

SWA Free beholder sin innebygde GitHub-innlogging. Den administrerte Node.js 22-funksjonen
i `swa-api/` godtar bare en SWA-autentisert GitHub-identitet med brukernavn `webmaxru`.
Andre innloggede brukere får 403. Identitetshodet stoles bare på inne i den administrerte
SWA-funksjonen, aldri på det offentlig tilgjengelige Functions-API-et.
Dette API-et krever en egen funksjonsnøkkel for `admin_abonnement`, også ved direkte kall.
Nøkkelen hentes under utrulling via OIDC og lagres bare som serverinnstilling i SWA;
den legges ikke i nettleserkode, repo eller GitHub-hemmeligheter. Ingen endring av miljøet
`produksjon` er nødvendig. `deploy-web.yml` setter også backendadressen og
`MIDDAGSKOS_ADMIN_GITHUB`; endre sistnevnte kontrollert ved bytte av eier.

Feilsøking: oversikten viser feilteksten og HTTP-statusen fra proxyen. `GET /api/oversikt/status`
(uten innlogging) viser bare Node-versjon, om `fetch` finnes og om innstillingene er satt –
aldri verdier eller abonnementsdata. Proxyen venter opptil 40 sekunder på kald start av API-et.

Ingen Standard-oppgradering, ekstra identitetsleverandør eller OAuth-klient kreves.
Den lille SWA-administrerte API-funksjonen inngår i Free-tilbudet; data leses fra samme
Table Storage via den eksisterende API-identiteten. Oversikten skanner gjeldende abonnementer
og leveringsmetadata per oppdatering, egnet for dagens lille abonnentbase. Ved stor vekst
bør filtrering og sideinndeling flyttes til indekserte lagringsspørringer.
Alle datasvar har `Cache-Control: no-store`; token, IP-kvoter og brevinnhold utleveres ikke.


Lenker inneholder 256-bit tilfeldige verdier. Bare SHA-256 lagres i lenketabellen, og formål
og abonnementsgenerasjon sjekkes på hvert kall. Bekreftelse gjelder 48 timer, bestilt
administrasjonslenke én time, lenke fra ukebrev 90 dager og avmelding ett år.
Token går i fragmentet (`#`), fjernes fra adressefeltet og sendes bare i POST-kroppen;
det lagres ikke i localStorage eller query-parametere. Å åpne brevet/lenken endrer ingenting.
En anonym ny påmelding kan aldri endre en eksisterende abonnents matvalg.

Påmelding begrenses per adresse, hash av IP og globalt. Det globale sendetaket gjelder
også bekreftelser. Table-ETag beskytter endringer, tellere og sendekrav.
Ubekreftede påmeldinger slettes etter 48 timer; utgåtte lenker og grenser ryddes hvert tiende
minutt. Sendeposter beholdes inntil åtte dager; innhold og private lenker fjernes fra dem
så snart ACS har godtatt sending. En utsatt bekreftelse utløper etter én time.
Avmelding sletter abonnement og tilknyttede lenker/sendeposter, men kan ikke trekke tilbake
allerede leverte brev. Misbruksgrenser utløper innen to døgn. Pausede abonnementer beholdes.

Ingen åpningstracking, sporingsbilder eller ekstra KI-behandling. Ikke slå på logging av
HTTP-kropper i Functions, ACS-klienten eller API-gatewayen: de inneholder adresser og tokens.
Logger bruker operasjons-ID, feilkode og telleverk, ikke e-post eller matvalg.
Bruk ACS Email Insights/Azure Monitor for leveringsfeil og undertrykte mottakere. ACS har
en administrert suppression-liste; appen lover ikke at en godtatt sending nådde innboksen.
Timerfeil og `feil` i `/api/epost-kjor` er driftsavvik, ikke vellykkede leveranser.
Uavklarte operasjoner skal undersøkes før eventuell manuell korrigering, ikke bare sendes på nytt.

## 1. Arkitektur i korte trekk

```
 Nettleser ──► Azure Static Web Apps (Free)          web/  – HTML/CSS/JS, gratis
     │
     └──────► Azure Functions, Flex Consumption       api/  – Python 3.12, 512 MB, skalerer til null
                 │  HTTP:  /api/uker, /api/meny/…, /api/velg, /api/velg-ki, /api/kvote
                 │  Tidsutløser: oppdater_ukentlig (mandag/onsdag 05:00 UTC)
                 │  E-post: vedlikehold hvert tiende minutt, ukebrev mandag fra kl. 08 norsk tid
                 │
                 ├─► Lagringskonto (finnes uansett – Flex krever den)
                 │     Blob  data/indeks.json, data/meny/<lev>/<uke>.json, data/db/middagskos.sqlite
                 │     Table kikvote  (KI-kvote per bruker, per IP og globalt per døgn)
                 │     Table epost  (samtykke, matvalg og sendekontroll, når aktivert)
                 ├─► Key Vault  (TYPESAFE_API_KEY, ev. Foundry-nøkkel – leses som Key Vault-referanser)
                 ├─► Application Insights + Log Analytics (10 % sampling, daglig tak 0,15 GB)
                 └─► KI: TypeSafe Jev  eller  Microsoft-Decision-1 i Microsoft Foundry (EU-datasone)
```

Alt kjører med **én brukertildelt administrert identitet**: funksjonsappen når lagring, Key Vault,
Application Insights og (valgfritt) Foundry uten passord eller tilkoblingsstrenger.
Lagringskontoen har delte nøkler slått av.

### Hvorfor akkurat dette?

**Frontend: Static Web Apps Free.** Gratis, med 100 GB trafikk i måneden, gratis TLS og to egne
domener. På Free-planen kan man ikke koble til en egen funksjonsapp («bring your own functions» krever
Standard til 9 USD/mnd), så nettsiden kaller API-et direkte. CORS er satt opp i Bicep.

**Backend: Azure Functions Flex Consumption** (ikke Container Apps, ikke vanlig Consumption):

| | Functions Flex Consumption | Container Apps (forbruk) | Functions Consumption (Linux) | SWA «managed functions» |
|---|---|---|---|---|
| Fast kostnad ved null trafikk | 0 | 0 | 0 | 0 |
| Faktureres per | utførelse (min. 1 s × 0,5 GB) | sekund replikaen lever (også nedtrappingstid, standard 300 s) | utførelse | inkludert i SWA |
| Gratis per måned | 100 000 GB-s + 250 000 utførelser | 180 000 vCPU-s + 360 000 GiB-s + 2 mill. forespørsler | — | — |
| Tidsutløser (ukentlig jobb) | ja, innebygd | egen «Container Apps Job» | ja | **nei** (kun HTTP) |
| Administrert identitet / Key Vault-referanser | ja | ja | ja | **nei** |
| Containerregister | trengs ikke | trengs (ACR Basic ≈ 5 USD/mnd, eller offentlig GHCR) | trengs ikke | trengs ikke |
| Python | 3.10–3.14 | valgfritt | **utgår**: Linux Consumption pensjoneres 30.09.2028 og får ingen nye språkversjoner | begrenset |

Avgjørende: Container Apps betaler for hvert sekund en replika lever, også de 300 sekundene
den venter før den skalerer ned. Ved ~10 000 brukere kommer det en forespørsel omtrent hvert
20. sekund, så replikaen dør aldri, og det koster ca. 2–11 USD/mnd *(anslag)*, mens Flex fortsatt er
innenfor gratiskvoten. Ved 100 000 brukere er de omtrent like dyre (se kostnadstabellen). Flex gir i
tillegg tidsutløser, identitet og Key Vault-referanser uten ekstra ressurser, og det er Microsofts
anbefalte serverløse plan.

**Datalager: lagringskontoen som Flex uansett krever.**
- *Ukemenyer* er ferdig beregnet JSON i Blob (én fil per leverandør og uke, 60–190 kB, ~30 kB gzip).
  De endres én gang i uka, holdes i minnet i hver instans i 10 minutter og sendes gzip-komprimert.
- *Historikken* (alle uker, ingredienser, næring, allergener) er kjernens SQLite-database, lagret som
  én fil i Blob. Den ukentlige jobben laster den ned, legger til nye uker og laster den opp igjen.
  Bare jobben skriver, så det oppstår ingen låsekonflikter.
- *KI-kvoten* ligger i Table Storage (0,045 USD/GB/mnd, 0,00036 USD per 10 000 operasjoner).
- Vurdert og valgt bort: **Cosmos DB** (gratisnivå på 1000 RU/s finnes, men det er bare ett per abonnement og
  gir oss ikke noe Table Storage ikke gjør her), og **Azure SQL serverless** (gratistilbud, men kald start
  på opptil et minutt etter pause, og mer å forvalte). Begge ble vurdert ut fra kjente vilkår; prisene
  ble *ikke* sjekket på nytt i dag.

**Anbefalt region ved nytt oppsett: Sweden Central** for alt unntatt SWA-metadata (West Europe; SWA er global og bare noen
regioner kan velges). Flex Consumption har prisoppføringer i Norway East, men der koster utførelsestid
0,000037 USD/GB-s mot 0,000026 i Sweden Central, North Europe og West Europe (+42 %). Sweden Central er
nærmest Norge til standardpris, og Microsoft-Decision-1 kan kjøres i EU-datasonen derfra *(regionen for
Decision-1 er ikke verifisert, se kap. 6)*. Sjekk at Flex fortsatt er tilgjengelig før utrulling:
`az functionapp list-flexconsumption-locations -o table`.
Det eksisterende produksjonsoppsettet bruker **Norway East**. Ikke forsøk å endre regionen ved en
ny utrulling; `lokasjon` arver ressursgruppens region.

**Menyoppdatering: tidsutløseren i funksjonsappen**, mandag og onsdag, ikke GitHub Actions-cron. I offentlige repoer
skrur GitHub av planlagte arbeidsflyter etter 60 dager uten aktivitet; repoet her er privat. Kallene ville kommet fra GitHubs
IP-adresser, og vi måtte gitt GitHub skrivetilgang til lagringen. `oppdater.yml` finnes bare for
manuell kjøring (f.eks. rett etter første deploy).

---

## 2. Kostnadsanslag per måned (uten KI-modellen)

Forutsetninger *(anslag)*: hver bruker gjør 1 besøk og 1 valg per uke (4,33 per måned). Et besøk gir
~3 funksjonskall (`/uker`, `/velg` eller `/velg-ki`, ev. `/kvote`). Hvert kall faktureres minst 1 s
× 0,5 GB, i snitt 0,6 GB-s når KI-kallene tar lengre tid. Alle valg regnes som KI-valg for
kvoteoperasjonene (verste tilfelle). Priser for Sweden Central.

| Brukere | Besøk/mnd | Funksjonskall/mnd | GB-s/mnd | Functions | Table + Blob | Trafikk ut | SWA | Logging | **Sum** |
|---|---|---|---|---|---|---|---|---|---|
| 1 000 | 4 330 | ~13 000 | ~7 900 | 0 (gratiskvote) | ~0,07 USD | ~0,04 GB (gratis) | 0 | 0 | **≈ 0,10 USD** |
| 10 000 | 43 300 | ~130 000 | ~78 000 | 0 (gratiskvote) | ~0,09 USD | ~0,4 GB (gratis) | 0 | 0 | **≈ 0,10–0,50 USD** |
| 100 000 | 433 000 | ~1,3 mill. | ~780 000 | ≈ 18 USD | ~0,25 USD | ~4 GB (gratis) | 0 (≈ 2–7 GB av 100) | 0–13 USD* | **≈ 15–20 USD** (verre tilfelle ~65 USD**) |

\* Logging: daglig tak på 0,15 GB ≈ 4,5 GB/mnd, mindre enn de 5 GB gratis per faktureringskonto. Bruker
andre arbeidsområder på samme konto opp gratiskvoten, er verste tilfelle 4,5 GB × 2,99 USD ≈ 13 USD.
\*\* Pessimistisk: 6 kall per besøk og 1 GB-s per kall. Flex fakturerer instansminnet mens instansen har
minst én aktiv utførelse, så samtidige kall deler tid og virkeligheten bør ligge under anslaget.

Til sammenligning (samme last, 100 000 brukere): Container Apps med én replika som alltid lever
(0,25 vCPU / 0,5 GiB) ≈ 14 USD/mnd + ev. ACR Basic 5 USD. Norway East i stedet for Sweden Central gir
≈ 26 USD/mnd for Functions-delen.

**KI-modellen kommer i tillegg.** Fra `middagsvelger-research.md`: Jev og Microsoft-Decision-1 koster
begge 0,042 USD per million input-tokens (output er gratis). Det gir ≈ 2,7–6,4 USD/mnd ved 1 000
brukere, 27–64 USD ved 10 000 og 270–640 USD ved 100 000, hvis *alle* valg bruker KI. Bufrede svar
(samme meny + samme ønsker) koster ingenting, og gratiskvoten (standard 3 per uke) setter et tak.
Et KI-valg består nå av to modellkall: tolkingen av teksten og vurderingen av rettene. Tolkingen har færre
spørsmål enn vurderingen (ett per rett) og er ikke regnet inn i anslagene.

### Innebygde kostnadsbremser
- `maksInstanser` (standard 10): taket på antall Flex-instanser.
- `kiGratisPerUke`, `kiMaksPerIpPerUke`, `kiMaksPerDogn`: KI-valg per bruker, per IP og globalt. Ett klikk
  er ett valg, også når det gjør to modellkall.
  Med 5 000 per døgn og ~15 000 tokens per vurdering blir maks KI-kostnad ≈ 3 USD/døgn *(anslag, tolkingen
  kommer i tillegg)*.
- Log Analytics med daglig tak på 0,15 GB og 30 dagers oppbevaring (inkludert i prisen).
  Application Insights med 10 % sampling, i tillegg til adaptiv sampling i `host.json`.
- Budsjett med e-postvarsel ved 80 % faktisk og 100 % prognose (standard 10 USD/mnd).
- Blob-livssyklus sletter gamle KI-buffere etter 30 dager.

---

## 3. Engangsoppsett (for Maxim)

Du trenger: Azure CLI ≥ 2.60 (`az version`), en konto med **Owner** på abonnementet (eller
Contributor + User Access Administrator), og GitHub CLI (`gh`) for å legge inn hemmeligheter.
Alle kommandoene kjøres fra roten av repoet, i bash (Linux, macOS, WSL eller Git Bash på Windows).

- Variablene (`SUB`, `RG`, `APP_ID` …) finnes bare i terminalvinduet der de ble satt. Åpner du et nytt
  vindu, må du kjøre kommandoene som setter dem på nytt (3.1, 3.3, 3.4 og 3.6).
- **Git Bash på Windows** gjør om argumenter som begynner med `/` til Windows-stier: `/subscriptions/…`
  blir `C:/Program Files/Git/subscriptions/…`, og Azure svarer `MissingSubscription`. Derfor står
  `MSYS_NO_PATHCONV=1` foran kommandoene som tar en ressurs-ID. Andre steder gjør det ingenting. Ikke sett
  variabelen globalt med `export`, for da finner ikke `az` lenger `/tmp/fic.json` i 3.6.

### 3.1 Logg inn og velg abonnement
```bash
az login
az account list -o table
az account set --subscription "<abonnement-id eller navn>"
SUB=$(az account show --query id -o tsv)
TENANT=$(az account show --query tenantId -o tsv)
```

### 3.2 Registrer ressursleverandører (én gang per abonnement)
```bash
for ns in Microsoft.Web Microsoft.Storage Microsoft.KeyVault Microsoft.Insights \
          Microsoft.OperationalInsights Microsoft.ManagedIdentity Microsoft.Consumption \
          Microsoft.CognitiveServices; do
  az provider register --namespace $ns
done
```

### 3.3 Sjekk region og opprett ressursgruppe
```bash
az functionapp list-flexconsumption-locations --query "[].name" -o tsv | grep -i -E "sweden|norway|europe"
RG=rg-middagskos
if [ "$(az group exists --name "$RG")" = "true" ]; then
  az group show --name "$RG" --query "{name:name,location:location}" -o table
else
  az group create --name "$RG" --location swedencentral
fi
```

### 3.4 Rull ut infrastrukturen
```bash
ADMIN=$(az ad signed-in-user show --query id -o tsv)
az deployment group create \
  --resource-group $RG \
  --name middagskos-init \
  --parameters infra/main.bicepparam \
  --parameters adminPrincipalId=$ADMIN budsjettEpost="<din e-post>"

# Hent utdataene (brukes nedenfor)
az deployment group show -g $RG -n middagskos-init --query properties.outputs -o json
FUNKSJON=$(az deployment group show -g $RG -n middagskos-init --query properties.outputs.funksjonsappNavn.value -o tsv)
API_URL=$(az deployment group show -g $RG -n middagskos-init --query properties.outputs.apiUrl.value -o tsv)
WEB=$(az deployment group show -g $RG -n middagskos-init --query properties.outputs.frontendNavn.value -o tsv)
KV=$(az deployment group show -g $RG -n middagskos-init --query properties.outputs.nokkelhvelv.value -o tsv)
```
Vil du se endringene først: bytt `create` med `what-if`.

`apexValideringstoken` er tomt når domenet allerede er validert; Azure returnerer da ikke
`validationToken`. Bicep håndterer dette, slik at gjentatt utrulling også lykkes.
Ved lokal Windows-feil med `charmap` fra `az bicep build --stdout`, bruk
`az bicep build --file infra/main.bicep --outfile <midlertidig-jsonfil>` i stedet.

Merk: `budsjettStart` i `main.bicepparam` må være første dag i inneværende eller en senere måned.

### 3.5 Legg API-nøkkelen i Key Vault og slå på KI
**Bare for TypeSafe-alternativet.** Produksjon bruker nå Azure/Decision-1 og administrert identitet;
følg kapittel 6 i stedet og behold `kiLeverandor = 'azure'`. Ikke kjør kommandoene nedenfor da.

Nøkkelen skal aldri ligge i repoet, i parameterfiler eller i skallhistorikken:
```bash
read -s -p "TypeSafe API-nøkkel: " NOKKEL; echo
az keyvault secret set --vault-name $KV --name typesafe-api-key --value "$NOKKEL" -o none
unset NOKKEL
az functionapp config appsettings set -g $RG -n $FUNKSJON --settings MIDDAGSKOS_KI_LEVERANDOR=typesafe -o none
az functionapp restart -g $RG -n $FUNKSJON
```
Sett også `kiLeverandor = 'typesafe'` i `infra/main.bicepparam`, slik at neste utrulling ikke stiller den
tilbake til `mock`. Uten hemmeligheten i Key Vault svarer «Velg middager med KI» med en tydelig feilmelding,
og «Velg selv» virker som normalt.

### 3.6 GitHub → Azure uten passord (OIDC)
Opprett en app-registrering med en «federated credential» som bare stoler på arbeidsflyter i
GitHub-miljøet `produksjon` i ditt repo. `subject` må samsvare **nøyaktig** med det GitHub sender.
Ikke bygg den som `repo:${REPO}:environment:produksjon` uten å sjekke repoets OIDC-innstillinger:
repoer med **immutable subject** har også eier- og repo-ID i prefikset. Behold dette formatet når
det er aktivert; ID-ene hindrer at et nytt repo med samme navn arver tilliten.

**Finn først riktig subject** (krever innlogget `gh` med tilgang til repoets OIDC-innstillinger):
```bash
REPO="<github-bruker-eller-org>/middagskos"
OIDC_PREFIX=$(gh api "repos/$REPO/actions/oidc/customization/sub" \
  --jq 'select(.use_default == true) | .sub_claim_prefix // empty')
: "${OIDC_PREFIX:?Fant ikke standard OIDC-prefiks. Stopp og se feilsøkingen nedenfor.}"
OIDC_SUBJECT="${OIDC_PREFIX}:environment:produksjon"
printf 'Azure subject: %s\n' "$OIDC_SUBJECT"
```
Dette bruker GitHubs faktiske prefiks, både med og uten immutable ID-er, uten å endre
OIDC-innstillingene. Ved API-feil, manglende prefiks eller en tilpasset subject-mal (`use_default: false`)
skal du stoppe og finne hele `subject claim` i arbeidsflytloggen, ikke gjette formatet.
For `webmaxru/middagskos` er subject per 01.11.2026:
`repo:webmaxru@1560278/middagskos@1441312203:environment:produksjon`.
Andre repoer/forker får sitt eget prefiks; ikke kopier denne verdien dit.

**Bare ved nytt oppsett:** opprett appen og tjenestekontoen. Finnes appen allerede, bruk samme `APP_ID`
som GitHub-hemmeligheten `AZURE_CLIENT_ID` og følg feilsøkingen nedenfor, ikke opprett en ny app.
```bash
APP_ID=$(az ad app create --display-name middagskos-github --query appId -o tsv)
SP_ID=$(az ad sp create --id $APP_ID --query id -o tsv)
# Finnes tjenestekontoen fra før: SP_ID=$(az ad sp show --id $APP_ID --query id -o tsv)
FIC_NAME=github-produksjon
```

**Opprett credentialen** med subject fra oppslaget:
```bash
: "${APP_ID:?mangler}" "${OIDC_SUBJECT:?mangler}" "${FIC_NAME:?mangler}"
cat > /tmp/fic.json <<EOF
{
  "name": "$FIC_NAME",
  "issuer": "https://token.actions.githubusercontent.com",
  "subject": "$OIDC_SUBJECT",
  "audiences": ["api://AzureADTokenExchange"]
}
EOF
az ad app federated-credential create --id $APP_ID --parameters /tmp/fic.json
az ad app federated-credential list --id "$APP_ID" \
  --query "[].{navn:name,subject:subject,issuer:issuer,audiences:audiences}" -o json
```

**Ved nytt oppsett:** gi tjenestekontoen rettigheter:
```bash
# Rettigheter: bare på ressursgruppen. Stopper med en melding hvis en variabel er tom.
: "${SUB:?mangler, se 3.1}" "${RG:?mangler, se 3.3}" "${SP_ID:?mangler, se over}"
MSYS_NO_PATHCONV=1 az role assignment create --assignee-object-id $SP_ID \
  --assignee-principal-type ServicePrincipal --role Contributor \
  --scope /subscriptions/$SUB/resourceGroups/$RG
# Bare hvis du vil rulle ut Bicep fra GitHub (infra.yml): rollen kan opprette rolletildelinger
MSYS_NO_PATHCONV=1 az role assignment create --assignee-object-id $SP_ID \
  --assignee-principal-type ServicePrincipal --role "Role Based Access Control Administrator" \
  --scope /subscriptions/$SUB/resourceGroups/$RG
```
`--assignee-object-id` med `--assignee-principal-type` hopper over oppslaget i Microsoft Graph. Ellers kan
tildelingen feile med «Cannot find user or service principal» de første minuttene etter at
tjenestekontoen er opprettet.

#### Feilsøking: `AADSTS700213` / «No matching federated identity record»

Feilen gjelder OIDC-tilliten, ikke appkoden eller rollene på ressursgruppen. I det feilede
`azure/login@v2`-steget står **Federated token details** med `subject claim`, `issuer` og `audience`.
Sammenlign alle tre med credentialene på appen som `AZURE_CLIENT_ID` peker på:
```bash
APP_ID="<samme verdi som AZURE_CLIENT_ID i GitHub-miljøet produksjon>"
az ad app federated-credential list --id "$APP_ID" \
  --query "[].{navn:name,subject:subject,issuer:issuer,audiences:audiences}" -o json
```
Mangler det en match: kjør subject-oppslaget øverst i 3.6, sett
`FIC_NAME=github-produksjon-immutable-subject` (eller et annet ubrukt navn), og kjør bare blokken
**Opprett credentialen**. Ved en tilpasset subject-mal setter du i stedet `OIDC_SUBJECT` til hele
verdien fra loggen. Behold eksisterende credentialer under overgangen; ikke endre klient-ID,
gi flere roller eller slå av immutable subject for å omgå feilen. Finnes en eksakt match allerede,
skal du ikke opprette en kopi.

`issuer` skal være `https://token.actions.githubusercontent.com` og `audiences` skal inneholde
`api://AzureADTokenExchange`. Vent noen minutter på spredning av en ny credential før du prøver
arbeidsflyten igjen. **Oppdater menyer nå** oppdaterer faktisk menydata ved en vellykket omkjøring.
`deploy-api.yml`, `infra.yml` og `oppdater.yml` bruker allerede `id-token: write` og
`environment: produksjon`; de trenger ingen endring for immutable subject. Det samme gjelder når
`deploy-api.yml` kalles fra `pipeline.yml` (se «Utrulling ved hver push» i kapittel 5): subject-en kommer
fra miljøet `produksjon`, ikke fra arbeidsflyten som kaller. Endres miljønavnet,
repoets navn/eier eller subject-malen, må Azure-tilliten tilpasses igjen.

Se [GitHubs OIDC-referanse](https://docs.github.com/en/actions/reference/security/oidc) og
[REST-API-et for subject-innstillinger](https://docs.github.com/en/rest/actions/oidc#get-the-customization-template-for-an-oidc-subject-claim-for-a-repository).

### 3.7 Hemmeligheter og variabler i GitHub
```bash
gh api -X PUT repos/$REPO/environments/produksjon   # oppretter miljøet

gh secret set AZURE_CLIENT_ID       --env produksjon --body "$APP_ID"
gh secret set AZURE_TENANT_ID       --env produksjon --body "$TENANT"
gh secret set AZURE_SUBSCRIPTION_ID --env produksjon --body "$SUB"
gh secret set AZURE_STATIC_WEB_APPS_API_TOKEN --env produksjon \
  --body "$(az staticwebapp secrets list -n $WEB -g $RG --query properties.apiKey -o tsv)"

gh variable set MIDDAGSKOS_RESSURSGRUPPE --env produksjon --body "$RG"
gh variable set MIDDAGSKOS_FUNKSJONSAPP  --env produksjon --body "$FUNKSJON"
gh variable set MIDDAGSKOS_API_URL       --env produksjon --body "$API_URL"
# Adressen brukerne bruker. Sluttkontrollen i Deploy nettside leser den; mangler den, hoppes kontrollen over.
gh variable set MIDDAGSKOS_NETTSIDE_URL  --env produksjon --body "https://velg.middagskos.no"
```

### 3.8 Første deploy og første oppdatering
Bicep oppretter ressursene, men laster **ikke** opp API-koden. En funksjonsapp med status `Running`
kan derfor fortsatt være tom.

1. Push til `main`, eller kjør arbeidsflyten **CI/CD** manuelt i Actions-fanen. Den kjører CI, **Deploy API**
   og **Deploy nettside** i den rekkefølgen (se «Utrulling ved hver push» i kapittel 5), og stopper hvis et
   trinn feiler. **Deploy API** og **Deploy nettside** kan også kjøres hver for seg.
   Vent til **Deploy API**, inkludert røyktesten, har lykkes. Har den feilet ved innlogging, rett
   hemmelighetene/OIDC-oppsettet (3.6–3.7) og kjør **Deploy API** på nytt, ikke bare oppdateringsjobben.
2. Kontroller at `GET $API_URL/helse` svarer `{"status":"ok", …}` og at `admin_oppdater` er registrert
   i funksjonsappen (kommandoer nedenfor).
3. Kjør **Oppdater menyer nå** (henter neste uker fra leverandørene og publiserer JSON).
4. Åpne `frontendUrl` fra utdataene.

```bash
: "${RG:?mangler, se 3.3}" "${FUNKSJON:?mangler, se 3.4}"
az functionapp function list -g "$RG" -n "$FUNKSJON" --query "[].name" -o tsv
VERT=$(az functionapp show -g "$RG" -n "$FUNKSJON" \
  --query "properties.defaultHostName || defaultHostName" -o tsv)
: "${VERT:?Fant ikke vertsnavnet til funksjonsappen}"
curl --fail --show-error "https://$VERT/api/helse"
```
Hostname-oppslaget støtter både Azure CLI 2.91 (`properties.defaultHostName`) og eldre CLI-utgaver
(`defaultHostName`). Bare det gamle oppslaget kan gi et tomt vertsnavn.

**`NotFound: Error retrieving function keys` etter vellykket Azure-login:** dette er en annen feil
enn OIDC-feilen i 3.6. En tom funksjonsliste og 404 fra `/api/helse` betyr at API-et ennå ikke er
tilgjengelig. Kontroller at **Deploy API** har lykkes for riktig funksjonsapp. Har deployen lykkes,
men funksjonene fortsatt mangler, sjekk oppstarts-/indekseringsfeil i Application Insights.
Ikke bytt til en host-/master-nøkkel for å omgå problemet; `admin_oppdater` må være registrert først.

**404 fra oppdateringsruten selv om funksjonen er listet:** Azure Functions reserverer ruter som
begynner med `admin`. Den gamle `admin/oppdater` ble derfor avvist under ruteregistrering, selv med
`api` som ruteprefiks. Endepunktet er nå `POST /api/oppdater`, fortsatt med funksjonsnøkkel
(`x-functions-key`); funksjonsnavnet i Azure er fortsatt `admin_oppdater`.

Endringer i arbeidsflytfilene må pushes før de gjelder i Actions. **Re-run jobs** bruker den
opprinnelige commit-en; for å bruke en rettet arbeidsflyt, start en ny kjøring fra oppdatert `main`.

### 3.9 Eget domene (valgfritt)
Static Web Apps Free tillater 2 egne domener med gratis sertifikat. Verktøyet bruker ett,
`velg.middagskos.no`, med DNS i Cloudflare. Proxy og SSL-innstillinger står i [DOMENE.md](DOMENE.md).
`middagskos.no` og `www.middagskos.no` tilhører spillet.

`velg.middagskos.no` er et **underdomene** og valideres med **CNAME** (`cname-delegation`): CNAME-en må
finnes i DNS før utrullingen, og Azure bekrefter den. Ingen TXT-post trengs. Et rotdomene må bruke
`dns-txt-token` og en TXT-post på `_dnsauth.www.<domene>`
([Azures veiledning](https://learn.microsoft.com/azure/static-web-apps/custom-domain), lest 27.12.2026).

1. Finn standardadressen og legg inn CNAME i Cloudflare (*DNS → Records*):

   | Type | Navn | Innhold | Proxy |
   |---|---|---|---|
   | CNAME | `velg` | standardadressen fra kommandoen under, uten `https://` eller sti | **DNS only** (grå sky) |

   ```bash
   : "${WEB:?mangler, se 3.4}" "${RG:?mangler, se 3.3}"
   az staticwebapp show -n "$WEB" -g "$RG" --query defaultHostname -o tsv
   ```
   Bare å rulle ut malen oppretter **ikke** DNS-posten.
2. Sett `egetDomene = 'velg.middagskos.no'`, `egetDomeneMedWww = false` og
   `egetDomeneValidering = 'cname-delegation'` i `infra/main.bicepparam`, og rull ut (3.4). Malen lager
   domenet på nettsiden, legger `https://velg.middagskos.no` i CORS for API-et og setter
   `MIDDAGSKOS_EPOST_NETTSTED`, slik at lenker i utgående e-post peker dit. Uten utrulling kan domenet
   legges til alene:
   ```bash
   : "${WEB:?mangler, se 3.4}" "${RG:?mangler, se 3.3}"
   az staticwebapp hostname set -n "$WEB" -g "$RG" --hostname velg.middagskos.no --validation-method cname-delegation
   ```
3. Følg med til domenet står som `Ready`, og kontroller HTTPS:
   ```bash
   az staticwebapp hostname list -n "$WEB" -g "$RG" --query "[].{domene:domainName, status:status, feil:errorMessage}" -o table
   curl --head --fail https://velg.middagskos.no
   ```
   Ved `Failed`: les `errorMessage` og kontroller CNAME-en før du prøver på nytt.
4. Vil du legge til CORS uten å rulle ut andre parameterendringer:
   ```bash
   : "${FUNKSJON:?mangler, se 3.4}" "${RG:?mangler, se 3.3}"
   az functionapp cors add -n "$FUNKSJON" -g "$RG" --allowed-origins https://velg.middagskos.no
   az functionapp cors show -n "$FUNKSJON" -g "$RG"
   ```
   CORS er en liste malen eier fullt ut: opphav som legges til for hånd, forsvinner ved neste utrulling.
   Behold derfor `egetDomene` i parameterfilen.

#### Les what-if før du ruller ut

`az deployment group create` kjører **inkrementelt**: det som ikke står i malen, blir stående, men det malen
erklærer blir sammenlignet og skrevet. På dagens produksjon skal en utrulling uten parameterendringer gi
`Ignore` eller ingen linje for alt: lagring, identitet, rolletildelinger, Key Vault, Log Analytics,
Application Insights, plan, funksjonsapp, Static Web App og budsjett.

| I what-if | Betydning |
|---|---|
| `Modify` på `Microsoft.Web/sites/<app>` med `appSettings` som **fjernes** | En innstilling som er satt for hånd blir slettet. Legg den i `appInnstillinger` i malen først |
| `Modify` på `Microsoft.Web/sites/<app>` med `cors.allowedOrigins` som fjernes | Et CORS-opphav satt for hånd forsvinner. Skal det bestå, må det stå i malen |
| `Modify` eller `Replace` på `staticSites/customDomains/<domene>` | Domenet lages på nytt og svarer 404 mens sertifikatet utstedes på nytt. Ikke gjør det uten grunn |
| `Delete` på `staticSites/customDomains/<domene>` | Nettsiden mister domenet og blir utilgjengelig der |
| `Delete` på `Microsoft.Web/sites`, `storageAccounts` eller `vaults` | Feil mal eller feil modus. Stopp og les hvorfor |
| noe som helst fra `--mode Complete` | Sletter alt i ressursgruppen som ikke står i malen. Brukes aldri her |

**Rekkefølgen ved bytte av domene** står i [DOMENE.md](DOMENE.md) kapittel 5 (gjennomført 28.12.2026).

---

## 4. Hva du må ha klart

| Hva | Hvor det brukes |
|---|---|
| Azure-abonnement med Owner (eller Contributor + User Access Administrator) | 3.1–3.6 |
| Navn på GitHub-repoet (`bruker/middagskos`) | federated credential (3.6) |
| TypeSafe API-nøkkel (eller Foundry-tilgang, se kap. 6) | Key Vault (3.5) |
| E-post for budsjettvarsel | 3.4 |
| (Valgfritt) domene, f.eks. velg.middagskos.no | 3.9 |
| (Valgfritt) partnerlenker fra Adtraction | appinnstillingene `MIDDAGSKOS_PARTNERLENKE_GODTLEVERT` / `_HELLOFRESH` (malen må inneholde `{url}`) |

---

## 5. Filer

| Fil | Innhold |
|---|---|
| `infra/main.bicep` | Alle ressurser: identitet, lagring, overvåking, Key Vault, Flex-app, SWA, budsjett |
| `infra/modules/foundry.bicep` | Valgfri Foundry-ressurs med Microsoft-Decision-1 (`opprettFoundry = true`) |
| `infra/main.bicepparam` | Parametere for produksjon (ingen hemmeligheter) |
| `api/function_app.py` | HTTP-endepunkter og tidsutløser (Python v2-modellen) |
| `api/middagskos_api/` | Datalager (Blob/lokal), kvote (Table/minne), KI-klient, tjenester, oppdatering |
| `api/tests/` | Tester uten Azure (lokal mappe, minnetellere, mock-KI) |
| `api/host.json`, `requirements.txt` | Functions-oppsett og avhengigheter |
| `web/` | Nettsiden (statisk HTML/CSS/JS) og `staticwebapp.config.json` |
| `.github/workflows/pipeline.yml` | CI/CD: ved hver push til `main` kjøres CI, så Deploy API, så Deploy nettside |
| `.github/workflows/ci.yml` | Tester (kjerne + API), Bicep-bygg, sjekk av nettsiden. Kjører på pull requests og kalles av `pipeline.yml` |
| `.github/workflows/deploy-api.yml` | Bygger pakken (kopierer inn `middagskos/`) og deployer med OIDC. Kalles av `pipeline.yml`; kan kjøres manuelt |
| `.github/workflows/deploy-web.yml` | Skriver API-adressen i `config.js`, deployer til SWA og kontrollerer den publiserte siden. Kalles av `pipeline.yml`; kan kjøres manuelt |
| `.github/workflows/infra.yml` | Manuell `what-if`/`create` av Bicep fra GitHub |
| `.github/workflows/oppdater.yml` | Manuell oppdatering av menyene |
| `.github/copilot-instructions.md` | Regler for AI-agenter, blant annet «push og rull ut etter hver endring» |

### Utrulling ved hver push (CI/CD)
Hver push til `main` starter arbeidsflyten **CI/CD** (`pipeline.yml`), som kaller de andre i rekkefølge:

```text
push til main → CI (tester, Bicep, nettlesertester) → Deploy API (røyktest) → Deploy nettside (kontroll av den publiserte siden)
```

- **Alltid hele `main`.** Produksjon er siste commit på `main`; flyten ser ikke på hva som er endret.
  Unntak: endringer som bare gjelder dokumentasjon (`**.md`, `docs/**`, `LICENSE`) starter ikke flyten,
  siden det ikke er noe å rulle ut.
- **Rød CI stopper alt.** API-et rulles ut før nettsiden, fordi nettsiden bruker nye API-felt. Nettsiden venter
  dessuten på at API-et viser det nye profilskjemaet før den publiseres. Til slutt kontrollerer den at
  `MIDDAGSKOS_NETTSIDE_URL` viser den nye commit-versjonen (`?v=<commit>`). Mellom API-utrullingen og
  nettsiden går det noen minutter der en åpen, gammel fane kan få «Last siden på nytt», så API-endringer skal
  være bakoverkompatible.
- **Hemmeligheter i kalte arbeidsflyter.** Hemmelighetene ligger i miljøet `produksjon`. En kalt arbeidsflyt
  får dem bare når kalleren sender dem videre, derfor har `deploy-api` og `deploy-web` i `pipeline.yml`
  `secrets: inherit`. Uten det er `AZURE_CLIENT_ID` osv. tomme og innloggingen feiler med «Not all values are
  present». Miljøvariabler (`vars.*`) fungerer uten dette. Kjøres Deploy API/Deploy nettside manuelt, er de
  toppnivå-arbeidsflyter og trenger ingenting ekstra.
- **Én utrulling om gangen.** Pushes som kommer mens en kjøring pågår, venter, og bare den nyeste av dem
  kjøres. En utrulling som er i gang blir ikke avbrutt av nyere pushes.
- **Rull ut på nytt uten ny commit:** Actions → **CI/CD** → *Run workflow*, eller
  `gh workflow run pipeline.yml --ref main`. En feilet kjøring kan også kjøres på nytt
  (`gh run rerun <id> --failed`; bare de feilede jobbene kjøres, så en forbigående feil koster ett minutt).
- **Ett nytt forsøk av nettside-opplastingen.** Static Web Apps svarte én gang «No corresponding deployment»
  på statusavspørringen, selv om innholdet ble publisert. Derfor prøver **Deploy nettside** opplastingen én gang
  til hvis den feiler (samme innhold), og sluttkontrollen avgjør om den nye siden faktisk er oppe.
- **Ikke automatisk:** infrastruktur (`infra.yml`, trenger ekstra rettigheter) og menyoppdatering
  (`oppdater.yml`) kjøres manuelt.
- **Pull requests** kjører bare CI. Slås de sammen med `main`, rulles de ut.
- **Forbruk:** omtrent 4–5 minutter fra push til ferdig kjøring (kjørt: 233 sekunder jobbtid, avrundet til 6
  betalte runner-minutter), mest til nettlesertestene. Private repoer har en
  månedlig gratiskvote, og dokumentasjonsendringer koster ingenting fordi de hopper over flyten.
- AI-agenter følger [`.github/copilot-instructions.md`](../.github/copilot-instructions.md): kontrollere, pushe,
  følge kjøringen til den er grønn og verifisere produksjon etter hver endring.

### API-et
| Metode og sti | Beskrivelse |
|---|---|
| `GET /api/helse` | Status, versjoner, hvilken KI-leverandør som er satt |
| `GET /api/uker` | `indeks.json`: uker per leverandør og hvilken som er «neste». Bare leverandører API-et har adapter for (Godtlevert, HelloFresh og Oda) tas med, så gamle oppføringer i den publiserte indeksen vises ikke |
| `GET /api/meny/{leverandor}/{uke}` | Ukemenyen. `uke` = `2026-W45` eller `neste` |
| `POST /api/velg` | «Velg selv»: alltid gratis, uten modellkall og uten kvote. Kropp: `{leverandor, uke?, porsjoner?, profil? \| regler_toml? \| regler?}`. Uten regler brukes `eksempler/regler.toml` |
| `POST /api/velg-ki` | «Velg middager med KI», hele flyten i ett kall. Kropp: `{leverandor, uke?, onsker, bruker, tolk?, porsjoner?, antall_retter?, unnga_tillegg?, logg?}`, se under. 429 når kvoten er brukt opp |
| `GET /api/innstillinger` | Versjonert skjema, nøytral standardprofil og tillatte valg for nettsiden |
| `POST /api/tolk-onsker` | `{leverandor, uke?, onsker, bruker, profil?}` → foreslått profil, regelkonfigurasjon, oppsummering og advarsler. Ett forsøk bruker KI-kvote. Støttes fortsatt, men nettsiden bruker `tolk` på `/velg-ki` i stedet |
| `GET /api/kvote?bruker=…` | Gjenstående gratis KI-valg denne uka |
| `POST /api/oppdater` | Kjører oppdateringen nå (krever funksjonsnøkkel) |

**`POST /api/velg-ki`** gjør hele KI-flyten i ett kall (flyt, buffer og kvote: [KI.md](KI.md)):

- **Kropp:** `tolk` (`true`/`false`) slår på ett-klikksflyten. KI gjør da først teksten om til et validert
  filter og vurderer så rettene som slipper gjennom det. Filteret er harde krav og tak, og KI-vurderingen
  avgjør utvalget. `porsjoner` (1–6), `antall_retter` (1–7) og `unnga_tillegg` er grunnvalg som gjelder der
  teksten ikke sier noe annet. `logg: true` legger modellkallene ved svaret.
- **Svar:** det samme som fra `/velg`, pluss `filter` = `{profil, oppsummering, advarsler, tomt}` og
  `info.ki` = `{modell, input_tokens, output_tokens, kostnad_usd, varighet_s, fra_buffer, antall_sporsmal,
  gjenstaende_gratis}`, summert over begge modellkallene (`fra_buffer` er bare `true` når alle kom fra
  bufferen). `filter.profil` kan sendes rett til `/velg`; `tomt: true` betyr at ingen sikre innstillinger ble
  funnet, så det er ingenting å lagre. Med `logg: true` har `info.ki` også `logg`, se
  [Sporing av modellkall](KI.md#sporing-av-modellkall). Loggen viser det som ble sendt til modellen og det
  den svarte, aldri URL, headere eller nøkler.
- **Kvote:** sjekkes rett før det første *ekte* modellkallet, og ett valg registreres bare hvis minst ett
  ekte kall ble gjort og svaret ble levert. Et identisk klikk på nytt kommer fra bufferen og koster
  ingenting. Brukt opp kvote gir 429 før modellen kalles, og feil i vurderingen gir 502 uten å bruke kvote.
- **Feil og tomme utfall:** feiler tolkingen, brukes grunnvalgene (`filter.tomt` er `true`, med en advarsel).
  Slipper filteret ikke gjennom noen retter, svarer API-et 200 med tom `valgt` og en advarsel i stedet for å
  be KI vurdere ingenting. `tolk: true` sammen med `profil`, `regler` eller `regler_toml` gir 400, og det
  samme gjør ugyldige verdier. Uten `tolk` er oppførselen som før.

`/velg` og (uten `tolk`) `/velg-ki` støtter også `profil`, det versjonerte objektet fra `/innstillinger`.
Profilen valideres og oversettes deterministisk til regelmotoren. Ikke send `profil` sammen med
`regler`/`regler_toml`. Pristillegg er et av/på-valg: `unnga_tillegg` (standard `true`, retter med
pristillegg velges bort; `false`, tillegg er greit). Den gamle kronegrensen `maks_tillegg_kr` finnes ikke
lenger i profilen og avvises. Eldre API-kall uten profil beholder tidligere standardoppførsel. Nettsiden
sender en eksplisitt profil under «Velg selv», bruker `tolk` under «Velg middager med KI» og bruker ikke
familiens eksempelregler.

Frontend-workflowen versjonerer JS/CSS-lenker med commit-SHA og venter på et kompatibelt
`/api/innstillinger` (profilversjon 1 med `unnga_tillegg`) før publisering, slik at den nye nettsiden aldri
publiseres mot et gammelt API. HTML, JS og CSS revalideres i nettleseren for å unngå
gamle filer etter utrulling. Ingen infrastruktur- eller modellendring er nødvendig for denne UX-en.
Veiledning og lokal lagring: [BRUKERVEILEDNING.md](BRUKERVEILEDNING.md).

### Lokal kjøring
```bash
cp api/local.settings.json.eksempel api/local.settings.json
cp -r middagskos eksempler api/          # samme som deploy-arbeidsflyten gjør
cd api && pip install -r requirements.txt && func start   # krever Azure Functions Core Tools v4
```
Med `MIDDAGSKOS_LOKAL_DATA` satt brukes en lokal mappe i stedet for Blob/Table. Første gang kan du fylle
den med `curl -X POST http://localhost:7071/api/oppdater`.

---

## 6. Microsoft-Decision-1 i stedet for TypeSafe (valgfritt)

To måter:
1. **Opprett deploymenten i portalen** (ai.azure.com → modellkatalogen → Microsoft-Decision-1 → Deploy,
   type *Data Zone Standard*). Sett så `foundryEndepunkt` (`https://<ressurs>.services.ai.azure.com`),
   `foundryDeployment` og `kiLeverandor = 'azure'` i `main.bicepparam`, og gi appens identitet tilgang.
   `--scope` må være den fulle ressurs-ID-en (`/subscriptions/…/providers/Microsoft.CognitiveServices/accounts/<navn>`).
   Bare navnet gir feilen `MissingSubscription`. Kommandoene under finner ID-en ut fra navnet:
   ```bash
   # Navnet på Foundry-ressursen, ikke prosjektet. Ser du ikke navnet: az cognitiveservices account list -o table
   FOUNDRY=<navnet på Foundry-ressursen>
   FOUNDRY_ID=$(az resource list --name $FOUNDRY --resource-type Microsoft.CognitiveServices/accounts --query "[0].id" -o tsv)
   PRINCIPAL=$(az identity show -g $RG -n middagskos-prod-id --query principalId -o tsv)
   : "${FOUNDRY_ID:?fant ikke Foundry-ressursen}" "${PRINCIPAL:?mangler, se 3.3}"
   MSYS_NO_PATHCONV=1 az role assignment create --assignee-object-id $PRINCIPAL --assignee-principal-type ServicePrincipal \
     --role "Cognitive Services User" --scope "$FOUNDRY_ID"
   ```
   Appen henter da et Entra ID-token med den administrerte identiteten, uten nøkkel. Alternativt kan du
   sende `foundryApiNokkel` som parameter. Den havner i Key Vault.
2. **`opprettFoundry = true`**: Bicep oppretter Foundry-ressursen og deploymenten. *UVERIFISERT:* modellformat
   (`Microsoft`), versjon (`1`) og om DataZoneStandard finnes i Sweden Central er ikke testet. Sjekk
   katalogsiden og juster parameterne i `infra/modules/foundry.bicep` hvis utrullingen feiler.

Om Azure-kredittene dekker Decision-1 er heller ikke verifisert. Sjekk Cost Management etter de første kallene.

---

## 7. Verifisert drift og gjenværende begrensninger

Produksjonskontroll 01.11.2026, etter UX-utgaven med API `b3b9361` og nettside `7031a8e`:

| Leverandør | Publiserte uker | Retter per uke | Valgt med nøytrale nettsidevalg |
|---|---|---|---|
| Godtlevert | 2026-W46–W48 | 150 | 5 |
| HelloFresh | 2026-W46–W48 | 58 | 5 |
| Oda | 2026-W44 (inneværende tips) | 4 | 4 |

Kokkeløren var også med i kontrollen (3 retter per uke, ingenting å velge mellom). Den er fjernet etter
kontrollen og vises ikke lenger.

Nettsiden starter nå uten de gamle familiespesifikke filtrene. Små menyer kan fortsatt gi færre
enn fem forslag, og personlige filtre kan redusere antallet videre. Nettsiden varsler om dette.
Oda har ikke de samme salgsukene som matkassene.

En ekte Edge/Chromium-nettleser mot produksjon bekreftet følgende:

- Alle leverandørene i kontrollen ga menykontrollerte retter uten pristillegg med nettsidens nøytrale valg.
- Ett av de 24 teksteksemplene ble tolket av Decision-1 til to personer, tre middager, uten svin,
  og preferanse for supper/gryter. Ingen uomtalt utelukkelse av storfe ble lagt til.
- Forslaget krevde uttrykkelig gjennomlesing før bruk. Egen lagring, sideomlasting og nytt
  middagsvalg med profilen ga tre retter uten svin gjennom `/api/velg`, med **null nye KI-kall**.
  Rå fritekst ble ikke lagret i profilen.
- Ekte KI-valg ga tre retter og respekterte profilens svinefilter.
- Numerisk tekst ble korrekt til fire personer, fem middager, minst to fiskemiddager,
  maks én pastamiddag og maks 50 kr tillegg per rett for husholdningen.
- Mobilvisning (390 px), lys/mørk visning, begge egne domener og SWA-standardadressen fungerte.
  Ingen JavaScript-feil eller horisontal overløp ble funnet i de testede flytene.
  Målte introduksjons-, navigasjons- og lagringstekster hadde minst 4,5:1 kontrast i begge temaer;
  dette er ikke en full WCAG-revisjon.
- Publiserte nettleserfiler hadde commit-versjonerte adresser og `Cache-Control: no-cache`.
  `POST /api/oppdater` uten nøkkel svarte 401.

Endret etter denne kontrollen: Kokkeløren er fjernet, pristillegg er et av/på-valg (`unnga_tillegg`) i
stedet for en kronegrense, og «Velg middager med KI» gjør tolking og vurdering i ett kall (`/velg-ki` med
`tolk`). Punktene over om å godta et forslag og «maks 50 kr tillegg» beskriver utgaven før dette. Den nye
utgaven er kontrollert i avsnittet under, men ikke alle punktene over er gjentatt.

Produksjonskontroll 01.11.2026 av redesignet og den automatiske utrullingen, commit `9182a12`
([CI/CD-kjøringen](https://github.com/webmaxru/middagskos/actions/runs/41331702386)): CI, Deploy API og
Deploy nettside, inkludert kontrollen av den publiserte siden, ble grønne. Første forsøk av nettside-opplastingen
feilet fordi Static Web Apps svarte «No corresponding deployment», selv om innholdet var publisert. En ny kjøring
av den feilede jobben lyktes, og derfor prøver Deploy nettside nå opplastingen én gang til.

- Nettsiden viser commit `9182a12` (`?v=` på skript og stil), uten Kokkeløren og uten hero. «Beskriv hva dere
  liker» med sparkles-ikon er standardvalget, «Unngå retter med pristillegg» er avkrysset som standard, og
  utviklerlenken finnes.
- Tekstfeltet ligger helt innenfor første skjerm på 390×844, 360×640 og 1280×800, uten sideveis rulling
  (Edge mot produksjon).
- API-et: `/helse` er ok, `/innstillinger` har `unnga_tillegg: true` som standard, og `/uker` nevner ikke Kokkeløren.
- Ett ekte kall til `/velg-ki`: tre retter fra `microsoft-decision-1`, 8066 tokens inn og 125 ut, med logg og
  et filter som kan lagres.

CI kjører nå **276 tester**: 102 for kjernen, 90 for API-et og 84 nettlesertester (pluss én forventet feil),
i tillegg til JavaScript-syntaks, JSON-kontroll og Bicep-bygg/lint. Nettlesertestene dekker også manglende treff,
feil/kvote, blokkert eller skadet lokal lagring, sletting, tastaturnavigasjon, og at tekstfeltet ligger i første
skjerm uten sideveis rulling fra 320 til 1280 px. De kjører på Linux i CI og på Windows lokalt; brede
standardskrifter på Linux ga andre linjeskift enn Windows, og layouten er rettet slik at begge består.
Tolkingen er fortsatt begrenset til synlige innstillinger; usikre eller ustøttede ønsker gir en advarsel og
blir ikke håndhevet av filteret. Se [brukerveiledningen](BRUKERVEILEDNING.md).

Sporbare, vellykkede kjøringer:
[CI](https://github.com/webmaxru/middagskos/actions/runs/41261121341),
[Deploy API](https://github.com/webmaxru/middagskos/actions/runs/41260836263),
[Deploy nettside](https://github.com/webmaxru/middagskos/actions/runs/41261121345) og
[Oppdater menyer nå](https://github.com/webmaxru/middagskos/actions/runs/41256986176).
Infrastrukturutrullingen heter `middagskos-production-20261101` i `rg-middagskos`.
UX-utgaven gjenbrukte infrastrukturen og modellen uten nye ressurser eller rettigheter.

- **Rullet ut 01.11.2026:** Bicep, API og nettside på eksisterende ressurser i `rg-middagskos`.
  Infrastrukturvalidering og gjentatt utrulling lykkes. `maksInstanser = 10` er akseptert i denne appen.
- **KI-modus i skyen:** ekte Microsoft-Decision-1 med administrert identitet er verifisert i nettleseren,
  inkludert kvote i Table Storage. Ingen TypeSafe-nøkkel eller Foundry-nøkkel er nødvendig.
- **Oppdateringsjobben:** kjørt fra GitHub til Azure med funksjonsnøkkel; publiserer menydata i Blob og
  lagrer SQLite-historikken. Leverandørene kan fortsatt endre sine API-er eller tilgjengelige uker.
- **Foundry-modulen** for å opprette en ny modellressurs (kap. 6) er fortsatt ikke verifisert;
  produksjon bruker den eksisterende ressursen `proj-middagskos-resource` og deploymenten `dep-decision-1`.
- **Nettsiden** bruker fortsatt vanlig HTML/CSS/JavaScript, med veiledede valg, 24 teksteksempler,
  innebygd hjelp og lokal profil. Ingen konto eller teknisk regelfil er nødvendig.

---

## 8. Kilder (hentet 27.10.2026)

Priser er i USD og uten mva., fra Azures offentlige pris-API
(`https://prices.azure.com/api/retail/prices`, filtrert på tjeneste og region):

| Ressurs | Pris (Sweden Central med mindre annet er oppgitt) |
|---|---|
| Functions Flex, on demand utførelsestid | 0,000026 USD/GB-s etter 100 000 gratis GB-s/mnd (Norway East 0,000037; West/North Europe 0,000026) |
| Functions Flex, utførelser | 0,000004 USD per 10 (= 0,40 USD/mill.) etter 250 000 gratis/mnd |
| Functions Flex, always ready (ikke brukt) | grunnlinje 0,000004 USD/GB-s, ingen gratiskvote |
| Container Apps, forbruk | 0,000024 USD/vCPU-s aktiv, 0,000003 USD/GiB-s, 0,40 USD/mill. forespørsler |
| Container Registry Basic | 0,1666 USD/dag (≈ 5 USD/mnd) |
| Table Storage LRS | 0,045 USD/GB/mnd, 0,00036 USD per 10 000 operasjoner |
| Blob Hot LRS | 0,0184 USD/GB/mnd, skriving 0,05 USD og lesing 0,004 USD per 10 000 |
| Log Analytics (Analytics Logs) | 5 GB gratis, deretter 2,99 USD/GB |
| Key Vault Standard | 0,03 USD per 10 000 operasjoner |
| Static Web Apps Standard (til sammenligning) | 9 USD/app/mnd, 0,20 USD/GB over 100 GB |

Dokumentasjon:
- Flex Consumption (fakturering min. 1 000 ms per utførelse, instansstørrelser 512/2048/4096 MB, Python 3.10–3.14):
  https://learn.microsoft.com/azure/azure-functions/flex-consumption-plan
- Functions-priser: https://azure.microsoft.com/pricing/details/functions/
- Linux Consumption pensjoneres 30.09.2028: https://learn.microsoft.com/azure/azure-functions/consumption-plan
- Static Web Apps-planer (Free: kun managed functions, 2 domener): https://learn.microsoft.com/azure/static-web-apps/plans
- Static Web Apps-kvoter (100 GB/mnd, ingen overforbruk på Free): https://learn.microsoft.com/azure/static-web-apps/quotas
- Managed functions i SWA (kun HTTP, ingen administrert identitet eller Key Vault-referanser):
  https://learn.microsoft.com/azure/static-web-apps/apis-functions
- Container Apps-priser og gratiskvote: https://azure.microsoft.com/pricing/details/container-apps/
- Trafikk ut (første 100 GB/mnd gratis): https://azure.microsoft.com/pricing/details/bandwidth/
- KI-priser (Jev / Microsoft-Decision-1): se `middagsvelger-research.md` (docs.typesafe.ai/models.md,
  commandline.microsoft.com/microsoft-decision-1-model-foundry/)
