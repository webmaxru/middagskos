// To trinn: opprett domenet, legg DNS-postene i Cloudflare, aktiver deretter sending.
param navn string
param domene string
param aktiv bool = false
param identitetPrincipalId string
param tagger object = {}

resource epost 'Microsoft.Communication/emailServices@2023-03-31' = {
  name: '${navn}-epost'
  location: 'global'
  tags: tagger
  properties: { dataLocation: 'Europe' }
}

resource avsenderdomene 'Microsoft.Communication/emailServices/domains@2023-03-31' = {
  parent: epost
  name: domene
  location: 'global'
  properties: {
    domainManagement: 'CustomerManaged'
    userEngagementTracking: 'Disabled'
  }
}

resource kommunikasjon 'Microsoft.Communication/communicationServices@2023-03-31' = {
  name: '${navn}-kommunikasjon'
  location: 'global'
  tags: tagger
  properties: {
    dataLocation: 'Europe'
    linkedDomains: aktiv ? [avsenderdomene.id] : []
  }
}

resource avsender 'Microsoft.Communication/emailServices/domains/senderUsernames@2023-03-31' = if (aktiv) {
  parent: avsenderdomene
  name: 'middager'
  properties: {
    username: 'middager'
    displayName: 'Middagskos'
  }
}

// Innebygd «Communication and Email Service Owner». ACS støtter ikke egendefinerte roller pålitelig,
// og utrullingsidentiteten kan tildele, men ikke opprette roller. Avgrenset til bare senderressursen.
var senderRolleId = subscriptionResourceId('Microsoft.Authorization/roleDefinitions', '09976791-48a7-449e-bb21-39d1a415f350')

resource tildeling 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: kommunikasjon
  name: guid(kommunikasjon.id, identitetPrincipalId, senderRolleId)
  properties: {
    principalId: identitetPrincipalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: senderRolleId
  }
}

output endepunkt string = 'https://${kommunikasjon.properties.hostName}'
output avsenderadresse string = 'middager@${domene}'
output domeneId string = avsenderdomene.id
output dns object = avsenderdomene.properties.verificationRecords
