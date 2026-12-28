# Eget domene: velg.middagskos.no med Cloudflare

Steg for steg for å koble **velg.middagskos.no** til nettsiden (Azure Static Web Apps) og eventuelt
**api.middagskos.no** til API-et (Azure Functions Flex Consumption), med DNS hos Cloudflare.
Opprinnelig skrevet 27.10.2026 for `middagskos.no`; oppdatert 27.12.2026 da verktøyet flyttet til
`velg.middagskos.no` og `middagskos.no` ble frigjort til spillet (se kapittel 5).
«Ikke verifisert» betyr at det bygger på søkeresultater eller erfaring og bør sjekkes.

## 0. Status for domenet

| Sjekk | Resultat |
|---|---|
| `https://velg.middagskos.no` | Verktøyets adresse. CNAME → `delightful-river-01069b003.1.azurestaticapps.net`, validert med CNAME (`cname-delegation`), HTTPS 200 |
| `https://middagskos.no` og `https://www.middagskos.no` | Spillet (webmaxru/middagskos-spill), med egne sertifikater. Flyttet 28.12.2026 (kapittel 5) |
| API | Standardadresse: `https://middagskos-prod-api-uhu77n.azurewebsites.net/api` |

Domenet er allerede satt opp; ikke registrer det på nytt. Resten av veiledningen beskriver
oppsettet for en ny installasjon. For andre domenenavn kan tilgjengelighet sjekkes før bestilling:

```bash
curl -s https://rdap.norid.no/domain/middagskos.no | head -c 200
# «Domain is not registered» = ledig. Får du JSON med «ldhName», er det tatt.
```

## 1. Registrere middagskos.no

### Hvem kan registrere? (Norids regelverk, lest)

Kilde: [Regelverk for norske domenenavn](https://www.norid.no/no/om-domenenavn/regelverk-for-no/), punkt 5–7.

- **Organisasjoner** registrert i Enhetsregisteret (har organisasjonsnummer): inntil 100 navn direkte under .no.
- **Privatpersoner**: over 18 år, registrert i Folkeregisteret med norsk fødselsnummer og norsk
  postadresse – **inntil 5 navn direkte under .no**.
- Søknaden **må sendes via en domeneforhandler som har avtale med Norid** (pkt. 7.1). Man kan ikke
  registrere direkte hos Norid.
- Det må oppgis **minst to fungerende navnetjenere** for domenet når søknaden kommer inn (pkt. 6.1),
  men søker trenger ikke drive dem selv (pkt. 6.3) – Cloudflare sine navnetjenere er helt greit.

Hvem bør stå som eier? Hvis Middagskos skal ha inntekter (annonser/partnerlenker), er det ryddigst at
et foretak (f.eks. et enkeltpersonforetak med organisasjonsnummer) eier domenet. Det går fint å
starte som privatperson og overføre til foretaket senere (ikke verifisert i detalj – se forhandlerens
vilkår for eierskifte).

### Kan Cloudflare Registrar registrere .no?

**Nei.** .no står ikke på Cloudflares liste over toppdomener de kan registrere
([cloudflare.com/tld-policies](https://www.cloudflare.com/tld-policies/), lest 27.10.2026 – lista har
landskoder som .uk, .ca, .co, .nz, .me, .io, .us, men ikke .no), og Cloudflare står ikke som Norid-forhandler.
Løsningen er vanlig og enkel: **kjøp domenet hos en norsk forhandler, og pek navnetjenerne til Cloudflare.**
Cloudflare DNS (gratisplanen) fungerer for alle domener uansett hvor de er kjøpt.

### Velg forhandler

Hele lista over forhandlere med avtale med Norid:
[norid.no/no/nytt-domenenavn/registrarliste-full/](https://www.norid.no/no/nytt-domenenavn/registrarliste-full/).
Krav til forhandleren for vårt oppsett: lar deg bruke **egne navnetjenere** og legge inn **DS-post** (DNSSEC).
Et vanlig valg er Domeneshop (domeneshop.no / domene.shop), som har FAQ om egne navnetjenere og DNSSEC
([domene.shop/faq?id=14](https://domene.shop/faq?id=14), [id=274](https://domene.shop/faq?id=274)) –
*ikke verifisert at de står på Norid-lista i dag; sjekk lista over.*

Rekkefølgen som unngår at Norid avviser navnetjenerne (de må fungere når søknaden kommer inn):

1. **Opprett sonen i Cloudflare først:** Cloudflare-dashbordet → *Add a domain* → `middagskos.no` →
   gratisplan. Cloudflare viser to navnetjenere tildelt akkurat din konto, f.eks.
   `ada.ns.cloudflare.com` og `bob.ns.cloudflare.com` (dine vil hete noe annet – bruk de som vises).
2. **Bestill domenet hos forhandleren** og velg «egne navnetjenere» med de to fra Cloudflare.
   Som privatperson trenger du vanligvis en PID (personidentifikator) fra Norid
   ([pid.norid.no](https://pid.norid.no)) – forhandleren forklarer det i bestillingen.
   Du må også godta Norids egenerklæring.
3. Vent til Cloudflare viser sonen som **Active** (minutter til timer).
4. **DNSSEC (anbefalt):** Cloudflare → *DNS → Settings → DNSSEC → Enable* → kopier DS-posten →
   legg den inn hos forhandleren. Sjekk med [dnscheck.norid.no](https://dnscheck.norid.no).

> Har du allerede kjøpt domenet hos en forhandler med deres egne navnetjenere: legg først inn sonen i
> Cloudflare, kopier eventuelle eksisterende poster, og bytt deretter navnetjenere hos forhandleren.

## 2. Nettsiden: velg.middagskos.no → Static Web Apps

Kilder: [Custom domains with Azure Static Web Apps](https://learn.microsoft.com/en-us/azure/static-web-apps/custom-domain)
(lest 27.12.2026), [Set up an apex domain](https://learn.microsoft.com/en-us/azure/static-web-apps/apex-domain-external),
[Cloudflare CNAME flattening](https://developers.cloudflare.com/dns/cname-flattening/).

SWA lager **gratis TLS-sertifikater** automatisk for egne domener (også på Free-planen), og Free-planen
gir plass til **to egne domener per nettside**. Verktøyet bruker ett: `velg.middagskos.no`. Et underdomene
valideres med **CNAME** (`cname-delegation`): CNAME-en må ligge i DNS før utrullingen, og Azure bekrefter
den. Ingen TXT-post trengs. Et rotdomene må i stedet bruke TXT på `_dnsauth.www.<domene>`.
`www.velg.middagskos.no` er ikke i bruk, og `egetDomeneMedWww = false` hindrer at Bicep prøver å opprette det.

Finn standardadressen til nettsiden (output fra Bicep-utrullingen, eller):

```bash
az staticwebapp show -g <ressursgruppe> -n <navn>-web --query defaultHostname -o tsv
# f.eks. lively-sea-0a1b2c3d4.6.azurestaticapps.net
```

### 2a. DNS-poster i Cloudflare

| Type | Navn | Innhold | Proxy |
|---|---|---|---|
| CNAME | `velg` | `<standardadresse>.azurestaticapps.net` | **DNS only** (grå sky) |

Ingen TXT-post trengs for et underdomene.

### 2b. Legg til domenene i Azure

**Alternativ A – Bicep (anbefalt, alt i kode):** sett `param egetDomene = 'velg.middagskos.no'` og
`param egetDomeneMedWww = false` og `param egetDomeneValidering = 'cname-delegation'` i
`infra/main.bicepparam` (først når CNAME `velg` finnes i DNS) og kjør utrullingen på nytt
(`az deployment group create …`, se [AZURE.md](AZURE.md)). Den lager domenet på nettsiden, legger det til i
CORS for API-et og setter `MIDDAGSKOS_EPOST_NETTSTED`. For et rotdomene setter du
`egetDomeneValidering = 'dns-txt-token'` og bruker outputen `egetDomeneValideringstoken` som TXT-verdi.

**Alternativ B – kommandolinje:**

```bash
RG=<ressursgruppe>; SWA=<navn>-web
az staticwebapp hostname set -g $RG -n $SWA --hostname velg.middagskos.no --validation-method cname-delegation
```

Valideringen tar fra noen minutter til noen timer. Status: Azure-portalen → nettsiden → *Custom domains*.

### 2c. Proxy (oransje sky) – av eller på?

- **Under validering og utstedelse av sertifikat: AV (grå sky).** Med proxy på ser Azure Cloudflares
  IP-er i stedet for CNAME-en, og valideringen/fornyelsen av SWA-sertifikatet kan feile.
- **Etterpå – anbefaling: la den stå AV.** SWA har allerede et globalt CDN, gratis sertifikat og
  HTTPS. Proxy gir lite ekstra for oss og en kjent risiko: brukere har rapportert at SWA-sertifikater
  ikke fornyes / domenet slutter å svare når trafikken går via Cloudflare-proxy
  ([GitHub-sak](https://github.com/Azure/static-web-apps/issues/888), *ikke verifisert om det fortsatt gjelder*).
- Vil du likevel bruke proxy (f.eks. for Cloudflare-statistikk eller WAF): slå den på først når
  domenet viser «Ready» i Azure, og sett SSL/TLS-modus til **Full (strict)**.

### 2d. Cloudflare-innstillinger

- **SSL/TLS → Overview → Full (strict)** ([doc](https://developers.cloudflare.com/ssl/origin-configuration/ssl-modes/full-strict/)).
  Har betydning bare når proxy er på, men er riktig innstilling uansett – aldri «Flexible».
- **Always Use HTTPS: på.** (Gjelder bare proxyede poster; SWA sender uansett HTTP → HTTPS.)
- **HSTS:** vent til alt har virket i noen uker. Slå så på HSTS i Cloudflare (bare med proxy) eller legg
  inn `Strict-Transport-Security` i `web/staticwebapp.config.json` under `globalHeaders`, start med
  `max-age=86400` og øk til `31536000`. Ikke bruk `preload` før dere er sikre – det er vanskelig å angre.
- Vil dere at `www` skal sende videre til apex (eller omvendt): lag en *Redirect Rule* i Cloudflare
  (krever proxy på den posten), eller la begge vise siden – SWA svarer på begge.

## 3. API-et: standardadresse eller api.middagskos.no?

SWA Free kan ikke kobles til en egen Function App som «linked backend» (det krever Standard-planen),
så nettsiden kaller API-et direkte (`window.MIDDAGSKOS_API` i `web/config.js`, satt av
deploy-arbeidsflyten fra repo-variabelen `MIDDAGSKOS_API_URL`).

**Anbefaling: behold standardadressen** `https://<funksjonsapp>.azurewebsites.net/api` til å begynne med.
Den virker med en gang, har gyldig sertifikat og krever ingen DNS. Brukerne ser den ikke (nettsiden kaller
den i bakgrunnen). CORS for `velg.middagskos.no` legges til automatisk når `egetDomene` er satt i Bicep.

Vil dere ha **api.middagskos.no** (penere, og lett å flytte API-et senere):

1. Cloudflare: `CNAME api → <funksjonsapp>.azurewebsites.net`, **DNS only (grå sky)** – må være grå både
   ved utstedelse og ved hver automatiske fornyelse av det administrerte sertifikatet.
2. Cloudflare: `TXT asuid.api → <Custom Domain Verification ID>` (finnes i portalen under *Custom domains*, eller
   `az functionapp show -g $RG -n <app> --query customDomainVerificationId -o tsv`).
3. Azure-portalen → funksjonsappen → *Settings → Custom domains → Add custom domain* →
   *App Service Managed Certificate*, *SNI SSL* → *Add*. Flex Consumption støtter gratis administrerte
   sertifikater (site-scoped); utstedelsen kan ta opptil 10 minutter
   ([Flex Consumption how-to](https://learn.microsoft.com/en-us/azure/azure-functions/flex-consumption-how-to), lest).
4. Sett repo-variabelen `MIDDAGSKOS_API_URL` til `https://api.middagskos.no/api` og kjør
   deploy-arbeidsflyten for nettsiden på nytt.

Dette steget er bevisst ikke i Bicep: bindingen av et administrert sertifikat krever at DNS-postene
finnes først og må gjøres i to omganger. *Ikke testet mot ekte Azure.*

## 4. Sjekkliste

- [x] `middagskos.no` registrert, med DNS i Cloudflare
- [ ] DNSSEC: DS-post fra Cloudflare lagt inn hos forhandleren
- [x] `egetDomene = 'velg.middagskos.no'` og `egetDomeneMedWww = false` i `main.bicepparam`
- [x] CNAME `velg` i Cloudflare; `velg.middagskos.no` «Ready» i Azure med HTTPS 200
- [x] `middagskos.no` og `www.middagskos.no` flyttet til spillet og fjernet fra nettsiden (kapittel 5)
- [ ] SSL/TLS «Full (strict)» i Cloudflare
- [ ] (Valgfritt) api.middagskos.no + `MIDDAGSKOS_API_URL`
- [x] Kontaktadressen er satt i README, parameterfil og appinnstillinger

DNSSEC og Cloudflare-kontoens SSL-/proxy-innstillinger er ikke kontrollert i denne utrullingen.

## 5. Bytte av domene: verktøyet til velg.middagskos.no, spillet til middagskos.no

**Gjennomført 28.12.2026.** Rekkefølgen står her som referanse for et tilsvarende bytte senere.

Free-planen har plass til to egne domener, og et domene kan bare være bundet til én nettside om gangen.
Rekkefølgen under flytter begge uten at noen av sidene blir borte, bortsett fra noen minutter på `www`
dersom spillets nettside havner i samme Azure-slice som denne (se fotnoten).

1. **Spillet på plass først.** Publiser spillet til sin egen nettside og kontroller at den svarer på sin
   standardadresse (`<navn>.azurestaticapps.net` eller tilsvarende).
2. **Valider eierskapet i spillets nettside, uten å røre DNS-trafikken.** Legg til `middagskos.no` og
   `www.middagskos.no` som egne domener der med TXT-validering, og legg inn
   `TXT _dnsauth.middagskos.no` og `TXT _dnsauth.www.middagskos.no` med tokenene Azure gir.
   Trafikken går fortsatt til verktøyet.
3. **Pek DNS om når begge står som `Ready` hos spillet:** `CNAME @` og `CNAME www` i Cloudflare skal peke på
   spillets standardadresse, fortsatt **DNS only**. Nå svarer `middagskos.no` med spillet.
4. **Fjern `middagskos.no` og `www.middagskos.no` fra verktøyets nettside** (*Settings → Custom domains*).
   Trafikken er allerede flyttet, så dette gir ingen nedetid. TXT-posten på `@` fra den gamle valideringen
   kan stå eller slettes; den brukes ikke lenger.
5. **Legg `velg.middagskos.no` til verktøyets nettside** (kapittel 2): CNAME `velg`, validert med
   `cname-delegation`, deretter `Ready`.
6. **Rull ut infrastrukturen** med `egetDomene = 'velg.middagskos.no'` (se [AZURE.md](AZURE.md) 3.9). Det
   setter CORS for det nye domenet og `MIDDAGSKOS_EPOST_NETTSTED`, slik at lenker i utgående e-post peker
   på `velg.middagskos.no` og ikke på spillet.
7. **Oppdater repo-variabelen** `MIDDAGSKOS_NETTSIDE_URL` til `https://velg.middagskos.no`, ellers feiler
   sluttkontrollen i *Deploy nettside* fordi den leter etter commit-SHA-en på det gamle domenet.

> E-post: mandagsbrevet sendes mandager mellom 08 og 21 norsk tid, og bekreftelseslenker går ut hele uken.
> Lenkebasen må peke på en adresse som svarer. Står `MIDDAGSKOS_EPOST_NETTSTED` på `velg.middagskos.no` før
> domenet er `Ready`, får mottakerne døde lenker.

> Samme Azure-slice: to Static Web Apps i samme slice kan ikke ha samme domene samtidig. Sjekk tallet i
> standardadressene (`<navn>.<slice>.azurestaticapps.net`). Er de like, må domenet fjernes fra verktøyet
> (steg 4) før det kan legges til hos spillet – da er `middagskos.no` nede i noen minutter, og bare den
> rekkefølgen virker.
