# Eget domene: middagskos.no med Cloudflare

Steg for steg for å koble **middagskos.no** til nettsiden (Azure Static Web Apps) og eventuelt
**api.middagskos.no** til API-et (Azure Functions Flex Consumption), med DNS hos Cloudflare.
Opprinnelig skrevet 27.10.2026; produksjonsstatus oppdatert 01.11.2026.
«Ikke verifisert» betyr at det bygger på søkeresultater eller erfaring og bør sjekkes.

## 0. Status for domenet

| Sjekk | Resultat |
|---|---|
| `https://middagskos.no` | Registrert, Azure-domene `Ready`, HTTPS 200 og nettsiden kjører |
| `https://www.middagskos.no` | Azure-domene `Ready`, CNAME til `delightful-river-01069b003.1.azurestaticapps.net`, HTTPS 200 |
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

## 2. Nettsiden: middagskos.no og www.middagskos.no → Static Web Apps

Kilder: [Custom domains with Azure Static Web Apps](https://learn.microsoft.com/en-us/azure/static-web-apps/custom-domain)
og [Set up an apex domain](https://learn.microsoft.com/en-us/azure/static-web-apps/apex-domain-external)
(begge lest), [Cloudflare CNAME flattening](https://developers.cloudflare.com/dns/cname-flattening/).

SWA lager **gratis TLS-sertifikater** automatisk for egne domener (også på Free-planen). Apex-domenet
(`middagskos.no` uten www) valideres med en **TXT-post**; `www` valideres med **CNAME**.
Cloudflare tillater CNAME på apex og «flater den ut» automatisk (CNAME flattening), så vi slipper A-post
mot én region.

Finn standardadressen til nettsiden (output fra Bicep-utrullingen, eller):

```bash
az staticwebapp show -g <ressursgruppe> -n <navn>-web --query defaultHostname -o tsv
# f.eks. lively-sea-0a1b2c3d4.6.azurestaticapps.net
```

### 2a. DNS-poster i Cloudflare

| Type | Navn | Innhold | Proxy |
|---|---|---|---|
| CNAME | `www` | `<standardadresse>.azurestaticapps.net` | **DNS only** (grå sky) |
| CNAME | `@` | `<standardadresse>.azurestaticapps.net` | **DNS only** (grå sky) |
| TXT | `@` | valideringstokenet fra Azure (se 2b) | – |

### 2b. Legg til domenene i Azure

**Alternativ A – Bicep (anbefalt, alt i kode):** sett `param egetDomene = 'middagskos.no'` i
`infra/main.bicepparam` (først når CNAME for www finnes i DNS) og kjør utrullingen på nytt
(`az deployment group create …`, se [AZURE.md](AZURE.md)). Den lager begge domenene på nettsiden og
legger dem til i CORS for API-et. Outputen `apexValideringstoken` er TXT-verdien du legger inn på `@`.

**Alternativ B – kommandolinje:**

```bash
RG=<ressursgruppe>; SWA=<navn>-web
az staticwebapp hostname set -g $RG -n $SWA --hostname www.middagskos.no
az staticwebapp hostname set -g $RG -n $SWA --hostname middagskos.no --validation-method dns-txt-token --no-wait
az staticwebapp hostname show -g $RG -n $SWA --hostname middagskos.no --query validationToken -o tsv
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
den i bakgrunnen). CORS for `middagskos.no` og `www.middagskos.no` legges til automatisk når `egetDomene`
er satt i Bicep.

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

- [x] `middagskos.no` registrert og peker til produksjonsnettsiden
- [ ] DNSSEC: DS-post fra Cloudflare lagt inn hos forhandleren
- [x] `www` peker til SWA-standardadressen; apex løses til SWA
- [x] `egetDomene = 'middagskos.no'` i `main.bicepparam`; gjentatt utrulling lykkes
- [x] Begge domener «Ready» i Azure; https://middagskos.no og https://www.middagskos.no virker
- [ ] SSL/TLS «Full (strict)» i Cloudflare
- [ ] (Valgfritt) api.middagskos.no + `MIDDAGSKOS_API_URL`
- [x] Kontaktadressen er satt i README, parameterfil og appinnstillinger

DNSSEC og Cloudflare-kontoens SSL-/proxy-innstillinger er ikke kontrollert i denne utrullingen.
