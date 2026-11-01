# Middagskos

<!-- impeccable:product-schema 1 -->

## Platform

web

## Brukere og oppgave

Norske husholdninger som skal velge middager fra en ukemeny. Brukerhistorien:
«Som den som planlegger middagen, vil jeg velge bort mat vi ikke spiser og uønskede
pristillegg, slik at jeg får et forståelig utvalg uten å følge leverandørens anbefalinger.»

Arbeidsantakelse etter ubesvart produktspørsmål: først hjelpe brukeren med en
leverandør de allerede bruker, ikke sammenligne abonnementer eller totalpriser.

## Formål og mekanisme

Egne, eksplisitte filtre styrer utvalget fra leverandørens publiserte meny.
Regelmotoren håndhever begrensninger før favoritter og variasjon i hovedprotein prioriteres.
Nettsidens profil slår av leverandørens kundevurderingspoeng og rangering ved lik poengsum.
Brukeren får begrunnelser for valgte og forkastede retter og bestiller selv hos
leverandøren. Eventuelle annonselenker merkes og påvirker ikke utvalget.

## Muligheter og begrensninger

- Godtlevert, HelloFresh og Odas middagstips; én leverandør og menyuke om gangen.
- Personer, antall middager, pristillegg, kosthold, hovedprotein, tilbehør,
  favoritter, fiskemål, pastagrense, kcal, protein og oppgitte allergener.
- Filtre er gratis og deterministiske. KI er et valgfritt, kvotebegrenset alternativ
  som tolker tekst og vurderer retter. Teksten er da kilden, ikke de manuelle filtrene.
- Filter kan lagres lokalt i nettleseren; ingen konto, bestilling eller abonnementshåndtering.
- Klassifisering og leverandørdata kan være ufullstendige. Ingen allergigaranti,
  totalprisberegning eller garanti for bestillbarhet.
- Odas fire middagstips er ikke en matkasse eller en framtidig salgsuke.

## Produktprinsipper

1. Vis valgene brukeren styrer før teknologien bak dem.
2. Skill absolutte begrensninger fra ønsker; ikke svekk filtre i det skjulte.
3. Forklar både treff og manglende treff.
4. Hold sekundært innhold utenfor hovedoppgaven.
5. Bevar personvern, tastaturbetjening, mobilbruk og lesbarhet i begge temaer.

## Språk og belegg

Navnet Middagskos beholdes. UI, kommentarer og dokumentasjon bruker norsk bokmål.
Funksjonaliteten dokumenteres i README.md, docs/BRUKERVEILEDNING.md og
api/middagskos_api/profil.py. Ekte menydata og bilder kommer fra leverandørene.
Ingen oppdiktede retter, priser, omtaler eller uavhengighetsgarantier skal legges til.
