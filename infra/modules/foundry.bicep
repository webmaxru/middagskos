// Valgfri Microsoft Foundry-ressurs med en deployment av Microsoft-Decision-1.
//
// UVERIFISERT (27.10.2026): modellformat, versjon og regiontilgjengelighet for
// DataZoneStandard er ikke testet mot Azure. Sjekk modellkatalogen
// (https://ai.azure.com/catalog/models/Microsoft-Decision-1) og juster parameterne,
// eller opprett deploymenten i portalen og bruk foundryEndepunkt i main.bicep i stedet.

param navn string
param lokasjon string
param deploymentNavn string
param identitetPrincipalId string
param tagger object

@description('Modellnavn i katalogen.')
param modellNavn string = 'Microsoft-Decision-1'

@description('Modellformat (leverandør) i katalogen. UVERIFISERT.')
param modellFormat string = 'Microsoft'

@description('Modellversjon. UVERIFISERT – sjekk katalogen.')
param modellVersjon string = '1'

@description('DataZoneStandard holder inferens innenfor EU-datasonen.')
@allowed([ 'DataZoneStandard', 'GlobalStandard' ])
param deploymentType string = 'DataZoneStandard'

@description('Kapasitet i tusen tokens per minutt (kun en øvre grense – du betaler per token).')
param kapasitet int = 50

var cognitiveServicesUser = 'a97b65f3-24c7-4388-baec-2e87135dc908'

resource konto 'Microsoft.CognitiveServices/accounts@2024-10-01' = {
  name: navn
  location: lokasjon
  tags: tagger
  kind: 'AIServices'
  sku: { name: 'S0' }
  properties: {
    customSubDomainName: navn
    publicNetworkAccess: 'Enabled'
    disableLocalAuth: false // sett til true når appen bare bruker administrert identitet
  }
}

resource modell 'Microsoft.CognitiveServices/accounts/deployments@2024-10-01' = {
  parent: konto
  name: deploymentNavn
  sku: { name: deploymentType, capacity: kapasitet }
  properties: {
    model: {
      format: modellFormat
      name: modellNavn
      version: modellVersjon
    }
  }
}

resource rolle 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: konto
  name: guid(konto.id, identitetPrincipalId, cognitiveServicesUser)
  properties: {
    principalId: identitetPrincipalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', cognitiveServicesUser)
  }
}

output endepunkt string = 'https://${navn}.services.ai.azure.com'
output kontoNavn string = konto.name
