---
name: "Middagskos"
description: "En nøktern arbeidsflate for matvalg på egne vilkår."
colors:
  bg: "#f3f5f7"
  surface: "#ffffff"
  soft: "#edf1f7"
  text: "#202936"
  muted: "#536172"
  line: "#d6dce4"
  control: "#8793a3"
  accent: "#244fc4"
  accent-hover: "#183b9e"
  on-accent: "#ffffff"
  selected: "#eaf0ff"
  danger: "#a22727"
  danger-bg: "#fff1ef"
  warning: "#704c13"
  warning-bg: "#fff7e6"
  disabled: "#e6e9ee"
  bg-dark: "#14181f"
  surface-dark: "#1d232d"
  soft-dark: "#272f3c"
  text-dark: "#edf1f7"
  muted-dark: "#b0bdcf"
  line-dark: "#3b4758"
  control-dark: "#7d8ba0"
  accent-dark: "#a7bdff"
  accent-hover-dark: "#c4d2ff"
  on-accent-dark: "#14234d"
  selected-dark: "#293750"
  danger-dark: "#ffb4ad"
  danger-bg-dark: "#39252a"
  warning-dark: "#efd198"
  warning-bg-dark: "#342e23"
  disabled-dark: "#303947"
typography:
  headline:
    fontFamily: '"Segoe UI", -apple-system, BlinkMacSystemFont, "Helvetica Neue", Arial, sans-serif'
    fontSize: "2.25rem"
    fontWeight: 650
    lineHeight: 1.25
    letterSpacing: "-.035em"
  title:
    fontFamily: '"Segoe UI", -apple-system, BlinkMacSystemFont, "Helvetica Neue", Arial, sans-serif'
    fontSize: "1.5rem"
    fontWeight: 650
    lineHeight: 1.25
    letterSpacing: "-.025em"
  title-small:
    fontFamily: '"Segoe UI", -apple-system, BlinkMacSystemFont, "Helvetica Neue", Arial, sans-serif'
    fontSize: "1rem"
    fontWeight: 650
    lineHeight: 1.25
  title-list:
    fontFamily: '"Segoe UI", -apple-system, BlinkMacSystemFont, "Helvetica Neue", Arial, sans-serif'
    fontSize: "1.125rem"
    fontWeight: 650
    lineHeight: 1.4
  body:
    fontFamily: '"Segoe UI", -apple-system, BlinkMacSystemFont, "Helvetica Neue", Arial, sans-serif'
    fontSize: "1rem"
    fontWeight: 400
    lineHeight: 1.55
  body-small:
    fontFamily: '"Segoe UI", -apple-system, BlinkMacSystemFont, "Helvetica Neue", Arial, sans-serif'
    fontSize: ".875rem"
    fontWeight: 400
    lineHeight: 1.55
  label:
    fontFamily: '"Segoe UI", -apple-system, BlinkMacSystemFont, "Helvetica Neue", Arial, sans-serif'
    fontSize: ".875rem"
    fontWeight: 600
    lineHeight: 1.4
  field:
    fontFamily: '"Segoe UI", -apple-system, BlinkMacSystemFont, "Helvetica Neue", Arial, sans-serif'
    fontSize: "1rem"
    fontWeight: 400
    lineHeight: 1.4
  supporting:
    fontFamily: '"Segoe UI", -apple-system, BlinkMacSystemFont, "Helvetica Neue", Arial, sans-serif'
    fontSize: ".8125rem"
    fontWeight: 400
    lineHeight: 1.5
  caption:
    fontFamily: '"Segoe UI", -apple-system, BlinkMacSystemFont, "Helvetica Neue", Arial, sans-serif'
    fontSize: ".75rem"
    fontWeight: 400
    lineHeight: 1.55
rounded:
  radius: "5px"
  chip: "3px"
spacing:
  quarter: ".25rem"
  half: ".5rem"
  three-quarter: ".75rem"
  one: "1rem"
  one-quarter: "1.25rem"
  one-half: "1.5rem"
  two: "2rem"
components:
  button-primary:
    backgroundColor: "{colors.accent}"
    textColor: "{colors.on-accent}"
    typography: "{typography.label}"
    rounded: "{rounded.radius}"
    padding: ".65rem 1rem"
  button-primary-hover:
    backgroundColor: "{colors.accent-hover}"
    textColor: "{colors.on-accent}"
  button-primary-action:
    backgroundColor: "{colors.accent}"
    textColor: "{colors.on-accent}"
    rounded: "{rounded.radius}"
    padding: ".65rem 1rem"
  button-secondary:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.text}"
    typography: "{typography.label}"
    rounded: "{rounded.radius}"
    padding: ".65rem 1rem"
  button-secondary-hover:
    backgroundColor: "{colors.soft}"
  button-subtle:
    textColor: "{colors.muted}"
    typography: "{typography.label}"
    rounded: "{rounded.radius}"
    padding: ".65rem .25rem"
  button-subtle-hover:
    textColor: "{colors.accent}"
  button-disabled:
    backgroundColor: "{colors.disabled}"
    textColor: "{colors.muted}"
  field-number:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.text}"
    typography: "{typography.field}"
    rounded: "{rounded.radius}"
    padding: ".6rem .7rem"
  navigation-link:
    textColor: "{colors.muted}"
    typography: "{typography.body-small}"
  navigation-link-hover:
    textColor: "{colors.accent-hover}"
  tab:
    textColor: "{colors.muted}"
    typography: "{typography.body-small}"
    padding: ".5rem 0"
  tab-selected:
    textColor: "{colors.accent}"
  checkbox-option:
    size: "18px"
  chip:
    backgroundColor: "{colors.soft}"
    textColor: "{colors.text}"
    rounded: "{rounded.chip}"
    padding: ".3rem .55rem"
  chip-exclusion:
    backgroundColor: "{colors.selected}"
    textColor: "{colors.accent}"
  disclosure:
    textColor: "{colors.text}"
    padding: ".8rem 0"
  meal-row:
    padding: "1.5rem 0"
  message:
    backgroundColor: "{colors.soft}"
    typography: "{typography.body-small}"
    rounded: "{rounded.radius}"
    padding: "{spacing.one}"
  message-error:
    backgroundColor: "{colors.danger-bg}"
    textColor: "{colors.danger}"
  message-warning:
    backgroundColor: "{colors.warning-bg}"
    textColor: "{colors.warning}"
---

# Design System: Middagskos

## Overview

**Creative North Star: "Handlelisten"**

Handlelisten er en rolig, nøktern arbeidsflate for egne matvalg. Kjølig papir, grafittgrå tekst og blått blekk gjør innstillinger, innhold og handlinger lette å skille. Uttrykket skal støtte brukerens vurdering, ikke etterligne en salgsside eller gjøre teknologien til hovedperson.

Hierarkiet bygges av skriftvekt, luft og rette skillelinjer. Flater er flate, kontroller er gjenkjennelige, og små merker oppsummerer faktiske valg fremfor å dekorere. Mørkt tema beholder den samme rollefordelingen. Opplysninger som begrunner et valg skal kunne leses uten at resten av grensesnittet konkurrerer om oppmerksomheten.

**Key Characteristics:**
- Kjølige nøytraler og ett blått handlingsspråk.
- Systemskrift, nøkterne størrelser og tydelige tekstnivåer.
- Vanlige skjemakontroller, rette linjer og beskjedent avrundede hjørner.
- Begrunnelser, tilstander og tastaturfokus er synlige deler av grensesnittet.

Dette dokumentet gjelder det delte websystemet. Verdiene er hentet fra `web\stil.css`; komponentbruk og tilstander fra `web\index.html` og `web\app.js`, og temavalg fra `web\tema.js`. YAML-frontmatter er normativt. Navn på typografi- og avstandsroller samler observerte verdier; de innebærer ikke at tilsvarende CSS-variabler allerede finnes. Den konkrete sidekomposisjonen og oppgavestrategien hører til `.impeccable\surfaces\web-index-html.md`, ikke til en mal for alle framtidige sider.

## Colors

Paletten har ett blått aksentspor på kjølige papir- og grafittflater, med egne fargepar for feil og advarsler.

### Primary

- **Blått blekk** (`accent`) markerer primærhandling, vanlige lenker, avkrysning, aktive faner, valgt-antall og tastaturfokus. Logopunktet bruker samme aksent.
- **Fordypet blekk** (`accent-hover`) er pekerresponsen på primærknapper og vanlige lenker.
- **Tekst på blekk** (`on-accent`) brukes på fylte primærknapper; ikke anta at den alltid er hvit.
- **Valgt papir** (`selected`) er bakgrunn for utelukkelsesmerker, lagret filter og tekstmarkering. Det er ikke en dekorativ sekundærpalett.

### Neutral

- **Kjølig bakgrunn** (`bg`) omgir arbeidsflatene.
- **Arbeidspapir** (`surface`) bærer skjema, felt og nøytrale knapper.
- **Dempet papir** (`soft`) skiller merker, hjelpetilstander og diskret pekerrespons fra hovedflaten.
- **Grafitt** (`text`) er hovedtekst og rettstitler. **Sekundær grafitt** (`muted`) brukes på forklaringer, metadata og diskrete handlinger.
- **Skillelinje** (`line`) deler innhold. **Kontur** (`control`) avgrenser inndata og sekundærknapper tydeligere.
- **Utilgjengelig flate** (`disabled`) brukes sammen med sekundær grafitt på deaktiverte knapper.

### Tilstandsfarger

**Feiltekst og feilflate** (`danger`, `danger-bg`) brukes sammen i feilmeldinger; feilfargen brukes også i rammen. **Varseltekst og varselflate** (`warning`, `warning-bg`) brukes til forbehold og manglende treff. Begge tilstander forklares med tekst, ikke farge alene. Dette er semantiske tilstander, ikke konkurrerende merkevareaksenter.

### Tema og kildeformat

Fargenavn uten suffiks gjengir `:root`. Hver `-dark`-nøkkel gjengir den tilsvarende variabelen under `html[data-theme="dark"]`; suffikset er dokumentets navnerom, ikke en ny CSS-variabel. Komponentene bruker fortsatt de usuffikserte CSS-variablene, som temaet overstyrer. Komponentverdiene i frontmatter viser lyst tema; mørkt tema bytter hele rolleparet, ikke enkeltfarger.

De eksisterende heksadesimale formatene beholdes. Sidefilens åttetrinns OKLCH-ramper er avledet visningsmetadata, ikke nye produksjonstokens eller godkjente kontrastpar. Ingen separat sekundær- eller tertiær merkevarepalett er innført.

### Named Rules

**The Blått blekk Rule.** Bruk blått til handling, fokus og markerte valg; bruk grafitt til vanlig innhold. Feil og advarsler beholder egne tekstforklarte tilstandsfarger.

## Typography

**Body Font:** Den lokale systemstakken i `typography.body`, med Segoe UI først og sans-serif som siste reserve.

**Character:** Én skriftfamilie binder overskrifter, felt og forklaringer sammen. Hierarkiet er funksjonelt: kompakte halvfete overskrifter, rolig brødtekst og mindre støtteopplysninger. Det finnes ingen egen dekorativ displayskrift eller fast geometrisk skalafaktor.

### Hierarchy

- **Headline** (`headline`): generell hovedoverskrift. De to smale brekkpunktene reduserer størrelsen til henholdsvis (1.875rem) og (1.625rem), uten å endre skriftvekten eller sperringen.
- **Title** (`title`) og **Title small** (`title-small`): seksjons- og underoverskrifter. Unngå å gjøre hver etikett til en ny overskrift.
- **List title** (`title-list`): navn på en rett. På det smaleste brekkpunktet brukes samme størrelse som `title-small`, men linjehøyden for listen beholdes.
- **Body** (`body`) og **Body small** (`body-small`): hovedtekst, kortere forklaringer, navigasjon og meldinger.
- **Label** (`label`): feltetiketter og knapper; normal setningsskriving, ikke versaler.
- **Field** (`field`): tall- og valgfelt inni etiketter; den vanlige tekststørrelsen beholdes også når etiketten er mindre.
- **Supporting** (`supporting`): felthjelp og korte forbehold.
- **Caption** (`caption`): kilder, tillegg og annen metadata. Kostnadsmetadata og tellere bruker tabellsifre (`tabular-nums`).

Dokumenterte tekstbredder i hjelpeinnhold ligger omkring (68–75ch); dette er lesebegrensninger for løpende forklaring, ikke en universell bredde for skjema og lister. Nettstedets utviklerlogg har en lokal monospace-stil, men den definerer ikke produktets typografiske identitet.

### Named Rules

**The Lesbart belegg Rule.** La titler identifisere, etiketter styre og mindre tekst forklare. Behold lesbare begrunnelser og forbehold; ikke erstatt dem med merker, poeng eller farge alene.

## Layout

Den felles ytterrammen er sentrert og begrenset til (1160px), med (4rem) trukket fra tilgjengelig bredde. Ved `max-width: 55rem` blir rammen maksimalt (680px) med (2rem) trukket fra; ved `max-width: 25rem` trekkes (1.5rem) fra. Dette er observerte responsive rammer, ikke et fast kolonnetall.

Gjentatte avstander finnes i `spacing`. Bruk dem til nærhet mellom relaterte kontroller, innvendig luft og seksjonsskiller. Mindre optiske mellomrom og kontrollpadding følger de konkrete komponentene; implementasjonen er ikke et strengt modulrutenett.

Feltgrupper bruker grid med krympbare kolonner, mens handlingsrader og merkegrupper kan brytes over flere linjer. Flere kolonner reduseres når bredden krever det. Bevar meningsfull dokument- og fokusrekkefølge; ikke gjør innhold utilgjengelig for å holde en bestemt komposisjon.

Vanlige knapper, navigasjonslenker og avkrysningsrader har minimumshøyde (44px). Standard sammendrag for utvidbart innhold har minimumshøyde (48px); mer kompakte sammendrag forekommer i allerede avgrensede resultat- og lagringsområder. Inndata og sammendrag har rulleklaring (7rem), slik at fokusert innhold får plass ved handlinger som følger visningskanten.

Filterkolonnens konkrete bredde, resultatets plassering og den klebrige hovedhandlingen er løsninger for middagsvelgeren. De skal ikke kopieres som globale identitetskrav.

## Elevation & Depth

Websystemet bruker ingen skygger, glassflater eller løft ved pekerbevegelse. Dybde uttrykkes med nøytrale flater, skillelinjer og konturer. Valgt papir og tilstandsflater viser betydning, ikke høyde.

Tastaturfokus tegnes som en heltrukket aksentkontur (3px) med avstand (3px); den er ikke en skygge. Knapper og faner endrer bare bakgrunns- og tekstfarge i korte overganger (.15s, `ease-out`), og bare når redusert bevegelse ikke er valgt. Programmatisk navigasjon bruker jevn rulling, eller umiddelbar rulling når redusert bevegelse er valgt.

### Named Rules

**The Flatt papir Rule.** Skill områder med linjer og rolige flater, ikke skygger eller svevende kort. Behold den tydelige fokuskonturen som interaksjonstilstand.

## Shapes

Hjørnene er svakt avrundet etter `rounded.radius` på kontroller, arbeidsrammer, meldinger og rettbilder. Oppsummeringsmerker bruker den mindre `rounded.chip`. Liste- og seksjonsskiller er rette; en rad er ikke et individuelt innrammet kort.

Vanlige skillelinjer og kontrollkanter er heltrukne (1px), med ulike farger for struktur og betjening. Avkrysninger og valglister beholder nettleserens gjenkjennelige form. Filtre er ikke kapselknapper; små flate merker er tillatt når de faktisk oppsummerer et valg.

## Components

### Buttons

Knapper er nøkterne, tekstlige handlinger med tydelig prioritet.

- **Primær:** aksentflate og tekst-på-aksent, felles radius og padding fra `button-primary`.
- **Sekundær:** arbeidspapir, grafitt og en kontrollkontur. Pekerrespons bruker dempet papir.
- **Diskret:** uten fylt flate, med understreket sekundær tekst. Pekerrespons bruker aksenten.
- **Deaktivert:** utilgjengelig flate, sekundær tekst, gjennomsiktig ramme og utilgjengelig peker. Primær- og sekundærknappers pekerrespons gjelder bare når knappen er aktivert.
- **Fokus:** felles tydelig kontur. Ingen egen transformasjon eller spesialtegnet trykktilstand er innført.

Middagsvelgerens brede hovedhandling har større minimumshøyde (48px) og vanlig brødtekststørrelse. Det er en handlingsvariant, ikke standarden for alle knapper.

### Inputs / Fields

Vanlige `select`, tallfelt og tekstområde bruker arbeidspapir, grafitt, kontrollkontur og felles radius. Etiketten står over feltet; felthjelp følger etiketten eller feltet. Minimumshøyden for valg- og tallfelt er den samme som for vanlige knapper. `select` beholder den innebygde pilen og har egen høyrepadding (.25rem). Tekstområdet kan endres vertikalt, har minimumshøyde (9rem) og linjehøyde (1.5).

Avkrysningsrader har et ordinært felt, klikkbar etikett og god radhøyde. I valggrupper markeres avkrysset tekst med aksent og vekt (600); pekerrespons legger dempet papir bak raden. Avkrysningen er det primære tilstandsbeviset.

Placeholdertekst er dempet, men fullt opak. Behold synlige etiketter; en placeholder er ikke en erstatning. Valideringsfeil vises med forklarende melding, ikke en udokumentert serie individuelle røde feltvarianter.

### Navigation

Vanlige navigasjonslenker er små, understrekede og dempede før pekerrespons. Ordmerket er tekstlig og har et lite aksentpunkt, ikke en billedlogo.

Faner har gjennomsiktig bakgrunn og en felles nedre skillelinje. Aktiv fane har en aksentlinje (2px), aksenttekst og skriftvekt (650); pekerrespons endrer tekstfargen. `aria-selected`, tilknyttet panel og roterende tabulatorstopp følger faktisk valg. Venstre/høyre pil, Home og End flytter mellom fanene i implementasjonen.

### Chips

Oppsummeringsmerker er små, flate listeelementer, ikke klikkbare valgkontroller. Standardvarianten viser grafitt på dempet papir. Utelukkelsesvarianten bruker aksent på valgt papir. Begge har den lille radiusen og kompakt padding fra frontmatter; gruppen brytes ved behov.

### Disclosure

`details` og `summary` brukes til utvidbart innhold med nettleserens trekantmarkør. Rammen er en rett skillelinje, ikke et kort. Sammendraget er halvfett, og valgte-antall kan stå i aksentfarge også når innholdet er lukket. Åpning skjer uten en egen høydeanimasjon.

### Middagsrad

En rett er et listeelement med øvre skillelinje, metadata, tittel og begrunnelser. Eventuelt leverandørbilde er et støttebilde med kvadratisk utsnitt (100px); på det smaleste brekkpunktet blir det (72px). Bildet er valgfritt og skjules ved lastefeil; innholdet må fungere uten.

Tilleggsstatus står over rettens navn. Begrunnelser vises som lesbar liste; utvidede poengdetaljer er ikke et dekorativt hovedmerke. Rettstitler med lenke får understreking ved pekerrespons, og den separate leverandørlenken har tydelig handlingstekst. Annonselenker merkes som tekst. Ikke lag oppdiktede matbilder eller fyll inn ukjente kostnader med antakelser.

### Meldinger og tilgjengelighet

Meldinger, arbeidsstatus, advarsler og merknader har en enkel flate, kontur, felles radius og innvendig luft. Arbeidsstatus bruker aksenttekst; feil og advarsler bruker sine semantiske fargepar. Status meldes med `role="status"` eller en høflig live-region, feil med `role="alert"`. Pågående arbeid setter relevant område som opptatt og deaktiverer handlinger.

Hoppelenken blir synlig ved tastaturfokus. I tvungne farger får primærknapper og merker systemfarget kant; aktiv fane får en tykkere systemfarget linje (3px). Utskrift prioriterer resultattekst og skillelinjer, uten kontroller eller rettbilder. Det er en medietilpasning, ikke en alternativ nettidentitet.

Sidefilen viser ti kildebaserte komponentutdrag med isolerte `ds-`-klasser. CSS-variabler arves fra verten; fallbackverdiene gjengir lyst tema når variablene mangler. Utdragene demonstrerer utseende og native tilstander, ikke API-kall eller fanenes applikasjonslogikk. Dataplassholderen i den bildeløse middagsraden er uttrykkelig ikke en publisert rett.

## Do's and Don'ts

### Do:

- **Do** bruk de semantiske fargeparene samlet i lyst og mørkt tema.
- **Do** behold tydelige etiketter, native kontroller og synlig tastaturfokus.
- **Do** bruk linjer, avstander og skriftvekt til å skille innholdsnivåer.
- **Do** la merker oppsummere faktiske valg og la tekst forklare begrunnelser, kostnader og forbehold.
- **Do** la komponenter bryte og stable uten å endre meningsfull lese- og fokusrekkefølge.
- **Do** respekter redusert bevegelse, tvungne farger og innhold uten bilder.

### Don't:

- **Don't** innfør dekorative kort, skygger, glass eller salgsmerker som konkurrerer med matvalgene.
- **Don't** gjør oppsummeringsmerker til erstatning for vanlige avkrysninger.
- **Don't** bytt ut etiketter, begrunnelser eller advarsler med bare farge eller ikoner.
- **Don't** framhev leverandørrangering eller KI som et dekorativt kvalitetsstempel.
- **Don't** gjør middagsvelgerens kolonnetall, innholdsrekkefølge eller klebrige handling til en universell sidemal.
- **Don't** bruk sidefilens syntetiske fargeramper som nye produksjonsfarger.
