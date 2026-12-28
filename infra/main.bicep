// Middagskos – all Azure-infrastruktur på ressursgruppenivå.
//
// Prinsipp: lavest mulig fast kostnad. Ingenting her har en månedspris ved null trafikk,
// bortsett fra noen få øre lagring. Se docs/AZURE.md for arkitektur, priser og oppsett.
//
// Ressurser:
//   * Lagringskonto (Blob: ukemenyer som JSON + SQLite-database, Table: KI-kvote,
//     Blob-container for Flex Consumption-pakken). Kun Entra ID – ingen delte nøkler.
//   * Brukertildelt administrert identitet for funksjonsappen.
//   * Log Analytics + Application Insights med daglig tak og sampling.
//   * Key Vault (RBAC) for hemmeligheter (TYPESAFE_API_KEY, ev. Foundry-nøkkel).
//   * Azure Functions Flex Consumption (Python) – HTTP-API + ukentlig tidsutløser.
//   * Azure Static Web Apps (Free) – frontend.
//   * Valgfritt: Microsoft Foundry-ressurs med Microsoft-Decision-1 (EU-datasone).
//   * Valgfritt: månedlig budsjett med e-postvarsel.

targetScope = 'resourceGroup'

// ---------------------------------------------------------------- parametere

@description('Kort prefiks for ressursnavn (små bokstaver og tall).')
@minLength(3)
@maxLength(11)
param prefiks string = 'middagskos'

@description('Miljø, f.eks. prod eller test. Inngår i navnene.')
@allowed([ 'prod', 'test', 'dev' ])
param miljo string = 'prod'

@description('Region for backend og lagring. Sweden Central: nærmest Norge til standardpris for Flex Consumption (Norway East er ca. 40 % dyrere per GB-s).')
param lokasjon string = resourceGroup().location

@description('Region for Static Web Apps-metadata (tjenesten er global; bare noen regioner er tillatt).')
@allowed([ 'westeurope', 'eastus2', 'centralus', 'westus2', 'eastasia' ])
param swaLokasjon string = 'westeurope'

@description('GitHub-repo som allerede publiserer nettsiden fra main. Bevarer kildemetadata ved ny utrulling; tomt for en ny, frakoblet nettside.')
param swaRepoUrl string = ''

@description('Python-versjon for funksjonsappen.')
@allowed([ '3.11', '3.12', '3.13' ])
param pythonVersjon string = '3.12'

@description('Minne per instans i MB. 512 er billigst og holder for dette API-et.')
@allowed([ 512, 2048, 4096 ])
param instansMinneMB int = 512

@description('Maks antall on-demand-instanser. Et lavt tak er en kostnadsbrems mot misbruk.')
@minValue(1)
@maxValue(1000)
param maksInstanser int = 10

@description('Ekstra tillatte CORS-opphav, f.eks. eget domene: [ \'https://velg.middagskos.no\' ].')
param ekstraCorsOpphav array = []

@description('Kontaktadresse (e-post eller URL) som sendes i User-Agent mot leverandørene. Fyll inn før publisering.')
param kontakt string = ''

@description('Eget domene for nettsiden, f.eks. «velg.middagskos.no». Tomt = bare standardadressen (*.azurestaticapps.net). Se docs/DOMENE.md: sett opp DNS i Cloudflare FØR du fyller inn denne, ellers feiler valideringen.')
param egetDomene string = ''

@description('Koble også www.<egetDomene> til nettsiden. Slå av når egetDomene er et underdomene uten www, som velg.middagskos.no.')
param egetDomeneMedWww bool = true

@description('Valideringsmetode for egetDomene. cname-delegation for et underdomene (CNAME må finnes i DNS før utrullingen), dns-txt-token for et rotdomene (TXT på _dnsauth.www.<domene>).')
@allowed([ 'cname-delegation', 'dns-txt-token' ])
param egetDomeneValidering string = 'cname-delegation'

@description('KI-leverandør: typesafe (Jev), azure (Microsoft-Decision-1 i Foundry) eller mock (ingen kall).')
@allowed([ 'typesafe', 'azure', 'mock' ])
param kiLeverandor string = 'mock'

@description('Antall gratis KI-valg per bruker per uke.')
param kiGratisPerUke int = 3

@description('Maks KI-kall per IP-adresse per uke (misbruksvern).')
param kiMaksPerIpPerUke int = 20

@description('Globalt tak på KI-kall per døgn (kostnadsbrems). 0 = av.')
param kiMaksPerDogn int = 5000

@description('CRON (NCRONTAB, UTC) for ukentlig oppdatering. Standard: onsdag 05:00 UTC.')
param oppdaterCron string = '0 0 5 * * 3'

@description('Opprett ACS Email og eget avsenderdomene. Krever eksplisitt godkjenning før utrulling.')
param opprettEpost bool = false

@description('Åpne påmelding og sending først etter verifisering av domene, SPF og begge DKIM-poster.')
param epostAktiv bool = false

@description('Eget avsenderdomene; bruk et underdomene for å skille fra vanlig e-post.')
param epostDomene string = ''

@description('Sendetak under ACS-standardkvoten for verifiserte egne domener. Øk først etter godkjent Azure-kvote.')
@minValue(1)
param epostPerTime int = 90

@description('Globalt døgntak for alle brev, også bekreftelser. Kostnadsbrems, ikke en leveringsgaranti.')
@minValue(1)
param epostPerDogn int = 500

@secure()
@description('TypeSafe API-nøkkel. Tom = ikke sett nå (kan legges inn i Key Vault senere).')
param typesafeApiNokkel string = ''

@secure()
@description('Foundry API-nøkkel for Microsoft-Decision-1. Tom = bruk administrert identitet (anbefalt).')
param foundryApiNokkel string = ''

@description('Eksisterende Foundry-endepunkt (https://<ressurs>.services.ai.azure.com). Tomt når opprettFoundry = true.')
param foundryEndepunkt string = ''

@description('Navnet på Microsoft-Decision-1-deploymenten i Foundry.')
param foundryDeployment string = 'microsoft-decision-1'

@description('Opprett egen Foundry-ressurs med Microsoft-Decision-1 (EU-datasone).')
param opprettFoundry bool = false

@description('Region for Foundry-ressursen (må støtte Microsoft-Decision-1 DataZoneStandard; UVERIFISERT for Sweden Central).')
param foundryLokasjon string = 'swedencentral'

@description('Objekt-ID til administrator (az ad signed-in-user show --query id -o tsv). Får Key Vault Secrets Officer. Tom = hopp over.')
param adminPrincipalId string = ''

@description('Application Insights: andel telemetri som beholdes (prosent).')
@minValue(1)
@maxValue(100)
param telemetriSamplingProsent int = 10

@description('Log Analytics: daglig tak i GB (0,15 GB/dag ≈ 4,5 GB/mnd – innenfor 5 GB gratis).')
param loggDagligTakGb string = '0.15'

@description('Månedlig budsjett i USD for ressursgruppen. 0 = ikke opprett.')
param budsjettUsd int = 10

@description('E-post for budsjettvarsel.')
param budsjettEpost string = ''

@description('Første dag i budsjettperioden (YYYY-MM-01). Må være inneværende eller senere måned.')
param budsjettStart string = '2026-11-01'

param tagger object = {
  prosjekt: 'middagskos'
  miljo: miljo
}

// ---------------------------------------------------------------- navn

var suffiks = uniqueString(subscription().id, resourceGroup().id, prefiks, miljo)
var navnBase = '${prefiks}-${miljo}'
var lagringNavn = take(toLower(replace('${prefiks}${miljo}${suffiks}', '-', '')), 24)
var hvelvNavn = take('${prefiks}-kv-${suffiks}', 24)
var funksjonNavn = '${navnBase}-api-${take(suffiks, 6)}'
var deployContainer = 'app-pakke'
var dataContainer = 'data'
var kvoteTabell = 'kikvote'

// Innebygde roller (ID-er er faste i Azure).
var rolle = {
  blobDataOwner: 'b7e6dc6d-f1e8-4753-8033-0f276bb0955b'
  queueDataContributor: '974c5e8b-45b9-4653-ba55-5f855dd0fb88'
  tableDataContributor: '0a9a7e1f-b9d0-4cc4-a60d-0319b160aaa3'
  monitoringMetricsPublisher: '3913510d-42f4-4e42-8a64-420c390055eb'
  keyVaultSecretsUser: '4633458b-17de-408a-b874-0445c86b69e6'
  keyVaultSecretsOfficer: 'b86a8fe4-44ce-4948-aee5-eccb2c155cd7'
}

// ---------------------------------------------------------------- identitet

resource identitet 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: '${navnBase}-id'
  location: lokasjon
  tags: tagger
}

// ---------------------------------------------------------------- lagring

resource lagring 'Microsoft.Storage/storageAccounts@2023-05-01' = {
  #disable-next-line BCP334 // navnet har alltid 13-tegns suffiks fra uniqueString
  name: lagringNavn
  location: lokasjon
  tags: tagger
  kind: 'StorageV2'
  sku: { name: 'Standard_LRS' }
  properties: {
    accessTier: 'Hot'
    allowBlobPublicAccess: false
    allowSharedKeyAccess: false // kun Entra ID / administrert identitet
    minimumTlsVersion: 'TLS1_2'
    supportsHttpsTrafficOnly: true
    defaultToOAuthAuthentication: true
    publicNetworkAccess: 'Enabled'
  }
}

resource blobTjeneste 'Microsoft.Storage/storageAccounts/blobServices@2023-05-01' = {
  parent: lagring
  name: 'default'
  properties: {
    deleteRetentionPolicy: { enabled: true, days: 7 }
  }
}

resource deployBeholder 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = {
  parent: blobTjeneste
  name: deployContainer
}

resource dataBeholder 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = {
  parent: blobTjeneste
  name: dataContainer
}

resource tabellTjeneste 'Microsoft.Storage/storageAccounts/tableServices@2023-05-01' = {
  parent: lagring
  name: 'default'
}

resource kvote 'Microsoft.Storage/storageAccounts/tableServices/tables@2023-05-01' = {
  parent: tabellTjeneste
  name: kvoteTabell
}

resource epostTabell 'Microsoft.Storage/storageAccounts/tableServices/tables@2023-05-01' = if (opprettEpost) {
  parent: tabellTjeneste
  name: 'epost'
}

module epost 'modules/epost.bicep' = if (opprettEpost) {
  name: 'epost'
  params: {
    navn: navnBase
    domene: epostDomene
    aktiv: epostAktiv
    identitetPrincipalId: identitet.properties.principalId
    tagger: tagger
  }
}

// Livssyklus: slett gamle KI-svar-buffere etter 30 dager (ukemenyer beholdes for historikk).
resource livssyklus 'Microsoft.Storage/storageAccounts/managementPolicies@2023-05-01' = {
  parent: lagring
  name: 'default'
  properties: {
    policy: {
      rules: [
        {
          name: 'slett-gamle-ki-buffere'
          enabled: true
          type: 'Lifecycle'
          definition: {
            filters: { blobTypes: [ 'blockBlob' ], prefixMatch: [ '${dataContainer}/ki-buffer/' ] }
            actions: { baseBlob: { delete: { daysAfterModificationGreaterThan: 30 } } }
          }
        }
      ]
    }
  }
}

// ---------------------------------------------------------------- overvåking

resource logg 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: '${navnBase}-logg'
  location: lokasjon
  tags: tagger
  properties: {
    sku: { name: 'PerGB2018' }
    retentionInDays: 30 // 30 dager er inkludert uten ekstra kostnad
    workspaceCapping: { dailyQuotaGb: json(loggDagligTakGb) }
    features: { enableLogAccessUsingOnlyResourcePermissions: true }
  }
}

resource innsikt 'Microsoft.Insights/components@2020-02-02' = {
  name: '${navnBase}-innsikt'
  location: lokasjon
  tags: tagger
  kind: 'web'
  properties: {
    Application_Type: 'web'
    WorkspaceResourceId: logg.id
    SamplingPercentage: telemetriSamplingProsent
    DisableLocalAuth: true // telemetri sendes med Entra ID (administrert identitet)
    IngestionMode: 'LogAnalytics'
  }
}

// ---------------------------------------------------------------- Key Vault

resource hvelv 'Microsoft.KeyVault/vaults@2023-07-01' = {
  name: hvelvNavn
  location: lokasjon
  tags: tagger
  properties: {
    tenantId: subscription().tenantId
    sku: { family: 'A', name: 'standard' }
    enableRbacAuthorization: true
    enableSoftDelete: true
    softDeleteRetentionInDays: 7
    publicNetworkAccess: 'Enabled'
  }
}

resource hemmeligTypesafe 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = if (!empty(typesafeApiNokkel)) {
  parent: hvelv
  name: 'typesafe-api-key'
  properties: { value: typesafeApiNokkel }
}

resource hemmeligFoundry 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = if (!empty(foundryApiNokkel)) {
  parent: hvelv
  name: 'foundry-api-key'
  properties: { value: foundryApiNokkel }
}

// ---------------------------------------------------------------- rolletildelinger

resource rolleBlob 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: lagring
  name: guid(lagring.id, identitet.id, rolle.blobDataOwner)
  properties: {
    principalId: identitet.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', rolle.blobDataOwner)
  }
}

resource rolleKo 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: lagring
  name: guid(lagring.id, identitet.id, rolle.queueDataContributor)
  properties: {
    principalId: identitet.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', rolle.queueDataContributor)
  }
}

resource rolleTabell 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: lagring
  name: guid(lagring.id, identitet.id, rolle.tableDataContributor)
  properties: {
    principalId: identitet.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', rolle.tableDataContributor)
  }
}

resource rolleInnsikt 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: innsikt
  name: guid(innsikt.id, identitet.id, rolle.monitoringMetricsPublisher)
  properties: {
    principalId: identitet.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', rolle.monitoringMetricsPublisher)
  }
}

resource rolleHvelv 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: hvelv
  name: guid(hvelv.id, identitet.id, rolle.keyVaultSecretsUser)
  properties: {
    principalId: identitet.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', rolle.keyVaultSecretsUser)
  }
}

resource rolleHvelvAdmin 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (!empty(adminPrincipalId)) {
  scope: hvelv
  name: guid(hvelv.id, adminPrincipalId, rolle.keyVaultSecretsOfficer)
  properties: {
    principalId: adminPrincipalId
    principalType: 'User'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', rolle.keyVaultSecretsOfficer)
  }
}

// ---------------------------------------------------------------- Foundry (valgfritt)

module foundry 'modules/foundry.bicep' = if (opprettFoundry) {
  name: 'foundry'
  params: {
    navn: '${navnBase}-ki-${take(suffiks, 6)}'
    lokasjon: foundryLokasjon
    deploymentNavn: foundryDeployment
    identitetPrincipalId: identitet.properties.principalId
    tagger: tagger
  }
}

var kiEndepunkt = opprettFoundry ? foundry!.outputs.endepunkt : foundryEndepunkt

// ---------------------------------------------------------------- Static Web Apps (Free)

resource frontend 'Microsoft.Web/staticSites@2024-04-01' = {
  name: '${navnBase}-web'
  location: swaLokasjon
  tags: tagger
  sku: { name: 'Free', tier: 'Free' }
  properties: union({
    allowConfigFileUpdates: true
    stagingEnvironmentPolicy: 'Enabled'
  }, empty(swaRepoUrl) ? {} : {
    // Bevar metadata fra forrige publisering. Actions bruker fortsatt deploy-token, ikke repositoryToken.
    repositoryUrl: swaRepoUrl
    branch: 'main'
    provider: 'GitHub'
  })
}

// ---------------------------------------------------------------- Functions Flex Consumption

// Eget domene (valgfritt, se docs/DOMENE.md). Valideringsmetoden er en parameter, fordi den må stemme med
// domenet som faktisk er bundet: å endre den tvinger fram et nytt domenet og et nytt sertifikat.
// * Underdomene (velg.middagskos.no): cname-delegation. CNAME → <navn>.azurestaticapps.net må ligge i DNS
//   før utrullingen; Azure bekrefter den, og ingen TXT-post trengs.
// * Rotdomene: dns-txt-token. Da kommer tokenet ut som «egetDomeneValideringstoken» og legges inn som
//   TXT-post på _dnsauth.www.<domene>.
// * www.<domene> valideres med CNAME og lages bare når egetDomeneMedWww er sann.
// Gratis sertifikater lages automatisk for alle.
resource domeneWww 'Microsoft.Web/staticSites/customDomains@2024-04-01' = if (!empty(egetDomene) && egetDomeneMedWww) {
  parent: frontend
  name: 'www.${egetDomene}'
  properties: { validationMethod: 'cname-delegation' }
}

resource domeneApex 'Microsoft.Web/staticSites/customDomains@2024-04-01' = if (!empty(egetDomene)) {
  parent: frontend
  name: egetDomene
  properties: { validationMethod: egetDomeneValidering }
  dependsOn: egetDomeneMedWww ? [ domeneWww ] : [] // SWA tar ett domene om gangen
}

var domeneOpphav = empty(egetDomene) ? [] : (egetDomeneMedWww ? [ 'https://${egetDomene}', 'https://www.${egetDomene}' ] : [ 'https://${egetDomene}' ])

resource plan 'Microsoft.Web/serverfarms@2024-04-01' = {
  name: '${navnBase}-plan'
  location: lokasjon
  tags: tagger
  kind: 'functionapp'
  sku: { name: 'FC1', tier: 'FlexConsumption' }
  properties: { reserved: true } // Linux
}

var hvelvRef = 'VaultName=${hvelv.name}'
var appInnstillinger = [
  // Vertslagring via administrert identitet (ingen tilkoblingsstreng med nøkkel).
  { name: 'AzureWebJobsStorage__accountName', value: lagring.name }
  { name: 'AzureWebJobsStorage__credential', value: 'managedidentity' }
  { name: 'AzureWebJobsStorage__clientId', value: identitet.properties.clientId }
  { name: 'APPLICATIONINSIGHTS_CONNECTION_STRING', value: innsikt.properties.ConnectionString }
  { name: 'APPLICATIONINSIGHTS_AUTHENTICATION_STRING', value: 'ClientId=${identitet.properties.clientId};Authorization=AAD' }
  { name: 'AZURE_CLIENT_ID', value: identitet.properties.clientId }
  // Middagskos
  { name: 'MIDDAGSKOS_LAGRING_KONTO', value: lagring.name }
  { name: 'MIDDAGSKOS_DATA_CONTAINER', value: dataContainer }
  { name: 'MIDDAGSKOS_KVOTE_TABELL', value: kvoteTabell }
  { name: 'MIDDAGSKOS_BUFFER', value: '/tmp/middagskos-buffer' }
  { name: 'MIDDAGSKOS_OPPDATER_CRON', value: oppdaterCron }
  { name: 'MIDDAGSKOS_EPOST_AKTIV', value: string(opprettEpost && epostAktiv) }
  { name: 'MIDDAGSKOS_EPOST_ENDPOINT', value: opprettEpost ? epost!.outputs.endepunkt : '' }
  { name: 'MIDDAGSKOS_EPOST_AVSENDER', value: opprettEpost ? epost!.outputs.avsenderadresse : '' }
  // Lenkebasen i utgående e-post. Eget domene når det er satt, ellers standardadressen (koden har samme fallback).
  { name: 'MIDDAGSKOS_EPOST_NETTSTED', value: empty(egetDomene) ? '' : 'https://${egetDomene}' }
  { name: 'MIDDAGSKOS_EPOST_PER_TIME', value: string(epostPerTime) }
  { name: 'MIDDAGSKOS_EPOST_PER_DOGN', value: string(epostPerDogn) }
  { name: 'MIDDAGSKOS_KI_LEVERANDOR', value: kiLeverandor }
  { name: 'MIDDAGSKOS_KONTAKT', value: kontakt }
  { name: 'MIDDAGSKOS_KI_GRATIS_PER_UKE', value: string(kiGratisPerUke) }
  { name: 'MIDDAGSKOS_KI_MAKS_PER_IP_PER_UKE', value: string(kiMaksPerIpPerUke) }
  { name: 'MIDDAGSKOS_KI_MAKS_PER_DOGN', value: string(kiMaksPerDogn) }
  // Hemmeligheter som Key Vault-referanser. Finnes ikke hemmeligheten ennå, ser appen
  // referanseteksten og behandler nøkkelen som manglende (KI svarer da med en tydelig feil).
  { name: 'TYPESAFE_API_KEY', value: '@Microsoft.KeyVault(${hvelvRef};SecretName=typesafe-api-key)' }
  { name: 'MIDDAGSKOS_AZURE_ENDPOINT', value: kiEndepunkt }
  { name: 'MIDDAGSKOS_AZURE_DEPLOYMENT', value: foundryDeployment }
  { name: 'MIDDAGSKOS_AZURE_NOKKEL', value: empty(foundryApiNokkel) ? '' : '@Microsoft.KeyVault(${hvelvRef};SecretName=foundry-api-key)' }
]

resource funksjon 'Microsoft.Web/sites@2024-04-01' = {
  name: funksjonNavn
  location: lokasjon
  tags: union(tagger, { 'azd-service-name': 'api' })
  kind: 'functionapp,linux'
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: { '${identitet.id}': {} }
  }
  properties: {
    serverFarmId: plan.id
    httpsOnly: true
    keyVaultReferenceIdentity: identitet.id
    functionAppConfig: {
      deployment: {
        storage: {
          type: 'blobContainer'
          value: '${lagring.properties.primaryEndpoints.blob}${deployContainer}'
          authentication: {
            type: 'UserAssignedIdentity'
            userAssignedIdentityResourceId: identitet.id
          }
        }
      }
      scaleAndConcurrency: {
        maximumInstanceCount: maksInstanser
        instanceMemoryMB: instansMinneMB
      }
      runtime: { name: 'python', version: pythonVersjon }
    }
    siteConfig: {
      minTlsVersion: '1.2'
      ftpsState: 'Disabled'
      cors: {
        allowedOrigins: concat([ 'https://${frontend.properties.defaultHostname}' ], domeneOpphav, ekstraCorsOpphav)
        supportCredentials: false
      }
      appSettings: appInnstillinger
    }
  }
  dependsOn: [
    rolleBlob
    rolleKo
    rolleTabell
    rolleInnsikt
    rolleHvelv
    deployBeholder
  ]
}

// ---------------------------------------------------------------- budsjett (valgfritt)

resource budsjett 'Microsoft.Consumption/budgets@2023-11-01' = if (budsjettUsd > 0 && !empty(budsjettEpost)) {
  name: '${navnBase}-budsjett'
  properties: {
    category: 'Cost'
    amount: budsjettUsd
    timeGrain: 'Monthly'
    timePeriod: { startDate: budsjettStart }
    notifications: {
      faktisk80: {
        enabled: true
        operator: 'GreaterThan'
        threshold: 80
        thresholdType: 'Actual'
        contactEmails: [ budsjettEpost ]
        locale: 'nb-no'
      }
      prognose100: {
        enabled: true
        operator: 'GreaterThan'
        threshold: 100
        thresholdType: 'Forecasted'
        contactEmails: [ budsjettEpost ]
        locale: 'nb-no'
      }
    }
  }
}

// ---------------------------------------------------------------- utdata

output funksjonsappNavn string = funksjon.name
output apiUrl string = 'https://${funksjon.properties.defaultHostName}/api'
output frontendNavn string = frontend.name
output frontendUrl string = 'https://${frontend.properties.defaultHostname}'
output frontendStandardvert string = frontend.properties.defaultHostname
output egenNettadresse string = empty(egetDomene) ? '' : 'https://${egetDomene}'
// Azure utelater validationToken når domenet allerede er validert, og en CNAME-validert ressurs har det aldri.
#disable-next-line outputs-should-not-contain-secrets // ikke en hemmelighet: offentlig DNS-valideringstoken
output egetDomeneValideringstoken string = empty(egetDomene) ? '' : (domeneApex!.properties.?validationToken ?? '')
output lagringskonto string = lagring.name
output nokkelhvelv string = hvelv.name
output identitetClientId string = identitet.properties.clientId
output kiEndepunkt string = kiEndepunkt
output epostDomeneId string = opprettEpost ? epost!.outputs.domeneId : ''
output epostDns object = opprettEpost ? epost!.outputs.dns : {}
