# «Er dette virkelig ukemenyen?» – Godtlevert

## Bakgrunn

Da familien bak prosjektet byttet til Godtlevert i uke 45 (2.–8. november 2026), foreslo vi blant annet
«Biffsnadder med mørbrad», «Kremet pasta linguine med biffstrimler», «Bakt potet med mørbrad» og
«Pannebiff». Kokken svarte at hun ikke så dem i menyen sin. Rettene hun valgte selv – «Elgburger»,
«Hjemmelaget fiskesuppe med laks», «Koreanske kyllingvingeklubber», «Indisk wrap med butter chicken»,
«Ferdiglaget pasta bolognese» og «Lasagne med ferdiglaget bolognese- og bechamelsaus» – fant vi også
i dataene. Spørsmålet var om dataene (`pickAndMix`, ca. 150 retter) var noe annet enn menyen kunden ser.

## Hva vi undersøkte (27.10.2026)

1. **Den offentlige /menyen i en ekte nettleser.** Siden viste filteret «Alle 150» og nøyaktig 150 kort
   for uke 45 – også «Biffsnadder med mørbrad» og de andre omstridte rettene.
2. **API-et direkte.** `pickAndMix` for uke 45 gir de samme 150 produktene som sidedataene.
   Kategorien appen bruker for innlogget meny (`PICKANDMIX_LOGGED_IN`) gir også de samme 150.
3. **Koden for innlogget «Min matkasse» (`/app/min-matkasse/uke/[week]/[year]`).** Siden bygger lista fra
   samme `pickAndMix`-spørring. Den filtrerer ikke bort retter; den sorterer dem etter personlige
   anbefalinger (`recommendedRecipes`) og favoritter, og har filterknapper og søk.
   (`withPortions(n)` velger bare riktig variasjon for porsjonsstørrelsen – den fjerner ingenting.)
4. **Lager, attributter og ukenummer.** Ingen felt skilte de «sette» fra de «usette» rettene.

## Konklusjon

Så langt vi kan se, **er** de 150 rettene i `pickAndMix` den ekte ukemenyen, og alle kan velges.
Den mest sannsynlige forklaringen er at den innloggede lista er sortert personlig, så rettene havnet langt
ned. Vi kan ikke se kundens egen innloggede visning, og mobilappen er ikke undersøkt – det er derfor
**ikke bekreftet**.

Det som faktisk var feil i de første forslagene, var pristillegget: flere av rettene hadde tillegg for
4 personer (Biffsnadder +79 kr, Bakt potet med mørbrad +79 kr, Wok med marinerte storfestrimler +79 kr,
Mørbradbiff +129 kr), fordi feil prisfelt ble lest. Middagskos leser nå tillegget per porsjonsstørrelse,
og testene sjekker nettopp disse rettene.

## Hva Middagskos gjør

- Bruker `pickAndMix` som ukemeny (samme kilde som nettsiden og «Min matkasse»).
- Testene sjekker at både de «sette» og de omstridte rettene finnes i uke 45, og at tilleggene er riktige.
- `--synlig-liste FIL` lar brukeren lime inn lista de faktisk ser (f.eks. «4personer Elgburger …»),
  og da velges det bare blant de rettene. Navn uten treff skrives ut som en advarsel.
