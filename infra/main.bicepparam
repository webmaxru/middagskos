// Parametere for produksjon. Hemmeligheter skal IKKE stå her – send dem på kommandolinjen
// eller legg dem i Key Vault etterpå (se docs/AZURE.md).
using 'main.bicep'

param prefiks = 'middagskos'
param miljo = 'prod'
param swaLokasjon = 'westeurope'
param swaRepoUrl = 'https://github.com/webmaxru/middagskos'
param pythonVersjon = '3.12'
param instansMinneMB = 512
param maksInstanser = 10

// Eget domene: la stå tomt til DNS er satt opp i Cloudflare (se docs/DOMENE.md), deretter 'velg.middagskos.no'.
// Verktøyet bor på velg.middagskos.no; middagskos.no og www.middagskos.no brukes av spillet.
param egetDomene = 'velg.middagskos.no'
param egetDomeneMedWww = false
// velg.middagskos.no er et underdomene med CNAME i Cloudflare, så Azure validerer med CNAME og trenger
// ingen TXT-post. Bruk 'dns-txt-token' bare hvis egetDomene er et rotdomene.
param egetDomeneValidering = 'cname-delegation'

// Kontaktadresse i User-Agent (Odas robots.txt krever kontaktinfo). Fyll inn før publisering.
param kontakt = 'salnikov@gmail.com'

// typesafe | azure | mock – start med mock til nøkkelen ligger i Key Vault.
param kiLeverandor = 'azure'
param kiGratisPerUke = 3
param kiMaksPerIpPerUke = 20
param kiMaksPerDogn = 5000

// Mandag før mandagsbrevet og onsdag etter publisering av flere kommende menyer.
param oppdaterCron = '0 0 5 * * 1,3'

// Utrulling oppretter DNS-verifisering, men åpner ikke påmelding før DNS er verifisert.
param opprettEpost = true
param epostDomene = 'epost.middagskos.no'
param epostAktiv = true
param epostPerTime = 90
param epostPerDogn = 500

param opprettFoundry = false
param foundryEndepunkt = 'https://proj-middagskos-resource.services.ai.azure.com'
param foundryDeployment = 'dep-decision-1'

param telemetriSamplingProsent = 10
param loggDagligTakGb = '0.15'

param budsjettUsd = 10
param budsjettEpost = ''
param budsjettStart = '2026-11-01'

// Fyll inn med: az ad signed-in-user show --query id -o tsv
param adminPrincipalId = ''
