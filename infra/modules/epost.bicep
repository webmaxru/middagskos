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

// ACS krever Read/Write for Entra-basert sending. Ikke ListKeys, sletting eller tilgang til andre ressurser.
resource senderRolle 'Microsoft.Authorization/roleDefinitions@2022-04-01' = {
  name: guid(resourceGroup().id, navn, 'epost-sender')
  properties: {
    roleName: '${navn} e-postsender'
    description: 'Sender e-post via ACS med administrert identitet, uten lagrede nøkler.'
    type: 'CustomRole'
    assignableScopes: [resourceGroup().id]
    permissions: [
      {
        actions: [
          'Microsoft.Communication/CommunicationServices/Read'
          'Microsoft.Communication/CommunicationServices/Write'
        ]
        notActions: []
        dataActions: []
        notDataActions: []
      }
    ]
  }
}

resource tildeling 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: kommunikasjon
  name: guid(kommunikasjon.id, identitetPrincipalId, senderRolle.id)
  properties: {
    principalId: identitetPrincipalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: senderRolle.id
  }
}

output endepunkt string = 'https://${kommunikasjon.properties.hostName}'
output avsenderadresse string = 'middager@${domene}'
output domeneId string = avsenderdomene.id
output dns object = avsenderdomene.properties.verificationRecords
