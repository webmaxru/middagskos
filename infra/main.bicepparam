// Parametere for produksjon. Hemmeligheter skal IKKE stå her – send dem på kommandolinjen
// eller legg dem i Key Vault etterpå (se docs/AZURE.md).
using 'main.bicep'

param prefiks = 'middagskos'
param miljo = 'prod'
param swaLokasjon = 'westeurope'
param pythonVersjon = '3.12'
param instansMinneMB = 512
param maksInstanser = 10

// Eget domene: la stå tomt til DNS er satt opp i Cloudflare (se docs/DOMENE.md), deretter 'middagskos.no'.
param egetDomene = 'middagskos.no'

// Kontaktadresse i User-Agent (Odas robots.txt krever kontaktinfo). Fyll inn før publisering.
param kontakt = 'salnikov@gmail.com'

// typesafe | azure | mock – start med mock til nøkkelen ligger i Key Vault.
param kiLeverandor = 'azure'
param kiGratisPerUke = 3
param kiMaksPerIpPerUke = 20
param kiMaksPerDogn = 5000

// Onsdag 05:00 UTC – etter at begge leverandørene har publisert neste ukes meny.
param oppdaterCron = '0 0 5 * * 3'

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
