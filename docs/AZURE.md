# Middagskos på Azure – arkitektur, kostnader og oppsett

Dette dokumentet beskriver hvordan Middagskos kjøres på Azure til **lavest mulig kostnad**,
hva det koster ved 1 000 / 10 000 / 100 000 brukere, og nøyaktig hva som må gjøres én gang
for å få alt opp å gå.

> Status 27.10.2026: All infrastruktur er skrevet som kode (Bicep) og bygger lokalt uten feil
> (`bicep build`, Bicep CLI 0.48.1). **Ingenting er rullet ut ennå** – det krever tilgang til et
> Azure-abonnement. Priser er hentet fra Azures offentlige pris-API samme dag (se «Kilder»).

---

## 1. Arkitektur i korte trekk

```
 Nettleser ──► Azure Static Web Apps (Free)          web/  – HTML/CSS/JS, gratis
     │
     └──────► Azure Functions, Flex Consumption       api/  – Python 3.12, 512 MB, skalerer til null
                 │  HTTP:  /api/uker, /api/meny/…, /api/velg, /api/velg-ki, /api/kvote
                 │  Tidsutløser: oppdater_ukentlig (onsdag 05:00 UTC)
                 │
                 ├─► Lagringskonto (finnes uansett – Flex krever den)
                 │     Blob  data/indeks.json, data/meny/<lev>/<uke>.json, data/db/middagskos.sqlite
                 │     Table kikvote  (KI-kvote per bruker, per IP og globalt per døgn)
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

**Region: Sweden Central** for alt unntatt SWA-metadata (West Europe; SWA er global og bare noen
regioner kan velges). Flex Consumption har prisoppføringer i Norway East, men der koster utførelsestid
0,000037 USD/GB-s mot 0,000026 i Sweden Central, North Europe og West Europe (+42 %). Sweden Central er
nærmest Norge til standardpris, og Microsoft-Decision-1 kan kjøres i EU-datasonen derfra *(regionen for
Decision-1 er ikke verifisert, se kap. 6)*. Sjekk at Flex fortsatt er tilgjengelig før utrulling:
`az functionapp list-flexconsumption-locations -o table`.

**Ukentlig oppdatering: tidsutløseren i funksjonsappen**, ikke GitHub Actions-cron. GitHub skrur av
planlagte arbeidsflyter etter 60 dager uten aktivitet i repoet, kallene ville kommet fra GitHubs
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

### Innebygde kostnadsbremser
- `maksInstanser` (standard 10): taket på antall Flex-instanser.
- `kiGratisPerUke`, `kiMaksPerIpPerUke`, `kiMaksPerDogn`: KI-kall per bruker, per IP og globalt.
  Med 5 000 per døgn og ~15 000 tokens per kall blir maks KI-kostnad ≈ 3 USD/døgn *(anslag)*.
- Log Analytics med daglig tak på 0,15 GB og 30 dagers oppbevaring (inkludert i prisen).
  Application Insights med 10 % sampling, i tillegg til adaptiv sampling i `host.json`.
- Budsjett med e-postvarsel ved 80 % faktisk og 100 % prognose (standard 10 USD/mnd).
- Blob-livssyklus sletter gamle KI-buffere etter 30 dager.

---

## 3. Engangsoppsett (for Maxim)

Du trenger: Azure CLI ≥ 2.60 (`az version`), en konto med **Owner** på abonnementet (eller
Contributor + User Access Administrator), og GitHub CLI (`gh`) for å legge inn hemmeligheter.
Alle kommandoene kjøres fra roten av repoet.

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
RG=rg-middagskos-prod
az group create --name $RG --location swedencentral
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

Merk: `budsjettStart` i `main.bicepparam` må være første dag i inneværende eller en senere måned.

### 3.5 Legg API-nøkkelen i Key Vault og slå på KI
Nøkkelen skal aldri ligge i repoet, i parameterfiler eller i skallhistorikken:
```bash
read -s -p "TypeSafe API-nøkkel: " NOKKEL; echo
az keyvault secret set --vault-name $KV --name typesafe-api-key --value "$NOKKEL" -o none
unset NOKKEL
az functionapp config appsettings set -g $RG -n $FUNKSJON --settings MIDDAGSKOS_KI_LEVERANDOR=typesafe -o none
az functionapp restart -g $RG -n $FUNKSJON
```
Sett også `kiLeverandor = 'typesafe'` i `infra/main.bicepparam`, slik at neste utrulling ikke stiller den
tilbake til `mock`. Uten hemmeligheten i Key Vault svarer KI-modus med en tydelig feilmelding, og
regelmodus virker som normalt.

### 3.6 GitHub → Azure uten passord (OIDC)
Opprett en app-registrering med en «federated credential» som bare stoler på arbeidsflyter i
GitHub-miljøet `produksjon` i ditt repo:
```bash
REPO="<github-bruker-eller-org>/middagskos"
APP_ID=$(az ad app create --display-name middagskos-github --query appId -o tsv)
az ad sp create --id $APP_ID -o none

cat > /tmp/fic.json <<EOF
{
  "name": "github-produksjon",
  "issuer": "https://token.actions.githubusercontent.com",
  "subject": "repo:${REPO}:environment:produksjon",
  "audiences": ["api://AzureADTokenExchange"]
}
EOF
az ad app federated-credential create --id $APP_ID --parameters /tmp/fic.json

# Rettigheter: bare på ressursgruppen
az role assignment create --assignee $APP_ID --role Contributor \
  --scope /subscriptions/$SUB/resourceGroups/$RG
# Bare hvis du vil rulle ut Bicep fra GitHub (infra.yml): rollen kan opprette rolletildelinger
az role assignment create --assignee $APP_ID --role "Role Based Access Control Administrator" \
  --scope /subscriptions/$SUB/resourceGroups/$RG
```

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
```

### 3.8 Første deploy og første oppdatering
1. Push til `main`, eller kjør arbeidsflytene **Deploy API** og **Deploy nettside** manuelt i Actions-fanen.
2. Kjør **Oppdater menyer nå** (henter neste uker fra leverandørene og publiserer JSON).
3. Åpne `frontendUrl` fra utdataene. `GET $API_URL/helse` skal svare `{"status":"ok", …}`.

### 3.9 Eget domene (valgfritt)
Static Web Apps Free tillater 2 egne domener med gratis sertifikat:
```bash
az staticwebapp hostname set -n $WEB -g $RG --hostname middagskos.no
```
Legg domenet i `ekstraCorsOpphav` i `main.bicepparam` (f.eks. `['https://middagskos.no']`) og rull ut på nytt.

---

## 4. Hva du må ha klart

| Hva | Hvor det brukes |
|---|---|
| Azure-abonnement med Owner (eller Contributor + User Access Administrator) | 3.1–3.6 |
| Navn på GitHub-repoet (`bruker/middagskos`) | federated credential (3.6) |
| TypeSafe API-nøkkel (eller Foundry-tilgang, se kap. 6) | Key Vault (3.5) |
| E-post for budsjettvarsel | 3.4 |
| (Valgfritt) domene, f.eks. middagskos.no | 3.9 |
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
| `.github/workflows/ci.yml` | Tester (kjerne + API), Bicep-bygg, sjekk av nettsiden |
| `.github/workflows/deploy-api.yml` | Bygger pakken (kopierer inn `middagskos/`) og deployer med OIDC |
| `.github/workflows/deploy-web.yml` | Skriver API-adressen i `config.js` og deployer til SWA |
| `.github/workflows/infra.yml` | Manuell `what-if`/`create` av Bicep fra GitHub |
| `.github/workflows/oppdater.yml` | Manuell oppdatering av menyene |

### API-et
| Metode og sti | Beskrivelse |
|---|---|
| `GET /api/helse` | Status, versjoner, hvilken KI-leverandør som er satt |
| `GET /api/uker` | `indeks.json`: uker per leverandør og hvilken som er «neste» |
| `GET /api/meny/{leverandor}/{uke}` | Ukemenyen. `uke` = `2026-W45` eller `neste` |
| `POST /api/velg` | Regelmodus. Kropp: `{leverandor, uke?, porsjoner?, regler_toml? \| regler?}`. Uten regler brukes `eksempler/regler.toml` |
| `POST /api/velg-ki` | KI-modus. Kropp: `{leverandor, uke?, porsjoner?, onsker, bruker}`. 429 når kvoten er brukt opp |
| `GET /api/kvote?bruker=…` | Gjenstående gratis KI-valg denne uka |
| `POST /api/admin/oppdater` | Kjører oppdateringen nå (krever funksjonsnøkkel) |

### Lokal kjøring
```bash
cp api/local.settings.json.eksempel api/local.settings.json
cp -r middagskos eksempler api/          # samme som deploy-arbeidsflyten gjør
cd api && pip install -r requirements.txt && func start   # krever Azure Functions Core Tools v4
```
Med `MIDDAGSKOS_LOKAL_DATA` satt brukes en lokal mappe i stedet for Blob/Table. Første gang kan du fylle
den med `curl -X POST http://localhost:7071/api/admin/oppdater`.

---

## 6. Microsoft-Decision-1 i stedet for TypeSafe (valgfritt)

To måter:
1. **Opprett deploymenten i portalen** (ai.azure.com → modellkatalogen → Microsoft-Decision-1 → Deploy,
   type *Data Zone Standard*). Sett så `foundryEndepunkt` (`https://<ressurs>.services.ai.azure.com`),
   `foundryDeployment` og `kiLeverandor = 'azure'` i `main.bicepparam`, og gi appens identitet tilgang:
   ```bash
   PRINCIPAL=$(az identity show -g $RG -n middagskos-prod-id --query principalId -o tsv)
   az role assignment create --assignee-object-id $PRINCIPAL --assignee-principal-type ServicePrincipal \
     --role "Cognitive Services User" --scope <Foundry-ressursens id>
   ```
   Appen henter da et Entra ID-token med den administrerte identiteten, uten nøkkel. Alternativt kan du
   sende `foundryApiNokkel` som parameter. Den havner i Key Vault.
2. **`opprettFoundry = true`**: Bicep oppretter Foundry-ressursen og deploymenten. *UVERIFISERT:* modellformat
   (`Microsoft`), versjon (`1`) og om DataZoneStandard finnes i Sweden Central er ikke testet. Sjekk
   katalogsiden og juster parameterne i `infra/modules/foundry.bicep` hvis utrullingen feiler.

Om Azure-kredittene dekker Decision-1 er heller ikke verifisert. Sjekk Cost Management etter de første kallene.

---

## 7. Hva som er stubbet eller ikke verifisert

- **Ikke rullet ut.** Bicep er bygget og lintet lokalt (null feil, ingen advarsler om ukjente egenskaper),
  men ikke testet mot Azure. Vanlige første-gangs-feil er manglende ressursleverandør, regionkvote for Flex
  eller et lagringsnavn som er tatt.
- **Foundry-modulen** (se kap. 6) er ikke verifisert.
- **`maksInstanser = 10`**: Microsoft har tidligere krevd minst 40 for Flex. Avviser Azure verdien, sett 40.
- **KI-modus i skyen** er testet lokalt med mock-klienten, ikke med en ekte nøkkel fra Azure.
- **Oppdateringsjobben** er kjørt lokalt mot ekte data 27.10.2026 (Godtlevert 150 retter og HelloFresh 58
  retter for 2026-W45, 4 nettkall). Regelmodus ga 5 retter uten tillegg for begge. Fra Azure er den ikke
  kjørt. Leverandørene kan behandle trafikk fra skyens IP-adresser annerledes enn fra en hjemmeforbindelse.
- **Nettsiden** er bevisst enkel. Har kjernen et eget web-grensesnitt, kan det erstatte `web/` så lenge
  `staticwebapp.config.json` og `config.js` beholdes.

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
