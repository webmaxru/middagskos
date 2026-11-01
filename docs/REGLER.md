# Regelfilen (TOML)

Se [`eksempler/regler.toml`](../eksempler/regler.toml) for et komplett eksempel.

## Seksjoner

```toml
[husholdning]
porsjoner = 4            # porsjonsstørrelsen dere bestiller
antall_retter = 5
leverandor = "alle"      # «godtlevert», «hellofresh» eller «alle»

[filter]
maks_tillegg_kr = 0              # høyeste tillatte tillegg (kr) for porsjonsstørrelsen; -1 = ingen grense
godta_ukjent_tillegg = false
krev_porsjonsstorrelse = true

[innstillinger]
vurdering_vekt = 0.5             # kundevurdering: (snitt − 4,0) × vekt
samme_protein_straff = 1.0       # trekk per allerede valgt rett med samme protein
```

## Matcher

En *matcher* beskriver hvilke retter en regel gjelder for. Alle nøkler må stemme (OG); innenfor en liste
holder det med ett treff (ELLER).

| Nøkkel | Eksempel | Betydning |
|---|---|---|
| `protein` / `ikke_protein` | `["storfe"]` | hovedprotein: laks, torsk, blaaskjell, reker, annen_fisk, annen_sjomat, storfe, svin, kylling, lam, vilt, vegetar, ukjent |
| `rettstype` / `ikke_rettstype` | `["pasta"]` | pasta, lasagne, bolognese, burger, taco, karbonader, suppe, gryte, wok, wrap, pizza, bowl, grateng |
| `tilbehor` / `ikke_tilbehor` | `["potet", "ris"]` | potet, søtpotet, ris, ratatouille, pasta, nudler, bulgur, couscous, quinoa, brød, tortilla, puré, rotgrønnsaker |
| `stikkord` / `ikke_stikkord` | `["panert"]` | panert, kjottdeig, laksefilet, ferdiglaget, inneholder_svin |
| `navn` / `ikke_navn` | `["lasagne"]` | tekst i rettens navn |
| `har_tillegg` | `true` | har tillegg for porsjonsstørrelsen |
| `kcal_over`, `protein_under`, `karbo_over`, `fett_over` | `700` | næring per porsjon (når leverandøren oppgir det) |
| `allergen` | `["Hvete", "Laktose"]` | inneholder et av allergenene (Godtlevert oppgir allergener) |
| `mangler_naering` | `true` | ingen næringsdata (verken fra leverandør eller beregnet) |
| `mangler_naeringsfelt` | `["kcal"]` | ett av feltene mangler i næringsdataene |
| `mangler_allergener` | `true` | leverandøren har ikke oppgitt allergeninformasjon for retten |
| `leverandor` | `["godtlevert"]` | gjelder bare én leverandør |

## Regeltyper

- `[[forkast]]` – matcher + `grunn`. Hard regel: retten forkastes.
- `[[forkast_hvis]]` – `match`, `hvis`, `hvis_minst`, `grunn`. Forkast `match` bare når minst
  `hvis_minst` andre godkjente retter matcher `hvis` (f.eks. dropp svin når det finnes 2+ storfe-retter).
- `[[krav]]` – `navn`, `match`, `antall`, `reserve` (liste med matchere i prioritert rekkefølge) og
  `kun_som_reserve` (retter som bare er lov når de brukes som reserve).
- `[[maks]]` – `navn`, `match`, `antall`. Kvote.
- `[[poeng]]` – `match`, `poeng`, `grunn`. Positive eller negative poeng.

## Kosthold – ferdige filtre (`[kosthold]`)

Den enkleste måten å filtrere på kosthold er seksjonen `[kosthold]`. Hver linje blir til harde
filtre (forkast-regler) med forklaring i utdataene.

```toml
[kosthold]
maks_kcal = 650        # maks kalorier per porsjon
min_protein = 30       # minst gram protein per porsjon
lavkarbo = true        # maks 30 g karbohydrater per porsjon (eller et tall: lavkarbo = 40)
glutenfri = true       # ingen allergener: Gluten, Hvete, Rug, Bygg, Havre, Spelt(hvete), Khorasanhvete, Durumhvete
laktosefri = true      # ingen allergener: Melk, Laktose
pescetariansk = true   # ingen storfe, svin, kylling/fjærfe, lam eller vilt
godta_ukjent = false   # se under
```

**Ukjente data.** Når et filter trenger næring eller allergener som mangler for en rett, forkastes
retten («næringsinnhold (kcal) er ukjent – kostholdsfilteret kan ikke sjekkes» / «leverandøren har
ikke oppgitt allergener for retten»). Med `godta_ukjent = true` slipper slike retter gjennom. For
`pescetariansk` forkastes retter med usikkert hovedprotein («ukjent»), med mindre `godta_ukjent = true`.

**Hvor kommer tallene fra?** Næring per porsjon kommer fra leverandøren der den finnes
(Godtlevert: kcal, protein, fett, karbohydrater, fiber, salt; HelloFresh: det samme). Oda oppgir
ikke næring – der beregnes den fra ingrediensmengdene via Matvaretabellen og merkes
`naering_kilde = "beregnet"` (se `middagskos/matvaretabellen.py`). Allergener kommer bare fra
leverandøren (Godtlevert; HelloFresh når oppskriften er publisert og hentet med `oppdater`).
Beregnede tall er anslag: mot Godtlevert sine egne tall for uke 45 var median avvik i kcal 12 %.

**Merk:** «glutenfri» og «laktosefri» her betyr at leverandøren ikke oppgir allergenet for retten.
Det er ikke en garanti – ved allergi/cøliaki må dere alltid sjekke leverandørens egen merking.

## Kostholdseksempler med egne regler

```toml
[[forkast]]
kcal_over = 750
grunn = "maks 750 kcal per porsjon"

[[forkast]]
allergen = ["Hvete", "Bygg", "Rug", "Havre"]
grunn = "glutenfritt"

[[forkast]]
protein = ["storfe", "svin", "kylling", "lam", "vilt"]
grunn = "pescetariansk"

[[poeng]]
match = { protein_under = 30 }
poeng = -2
grunn = "lite protein"
```

## Hvordan valget gjøres

1. Harde filtre (porsjonsstørrelse, tillegg, utsolgt, `[[forkast]]`).
2. Retter som bare er lov som reserve settes til side; `[[forkast_hvis]]` vurderes.
3. Poeng beregnes (`[[poeng]]` + kundevurdering; i KI-modus: KI-sannsynlighet × 10).
4. Kravene fylles først (med reserver), deretter resten etter poeng innenfor kvotene, med et lite trekk for
   gjentatt protein. Likt poeng avgjøres av kundevurdering (når vekten er på), så navn og rett-ID.
   `vurdering_vekt = 0` slår av kundevurderinger både som poeng og ved lik poengsum.
   Nettsidens husholdningsprofil setter alltid denne vekten til 0: egne valg, ikke leverandørens
   kundevurderinger eller menyrekkefølge, styrer utvalget. Kommandolinjens standardvekt er uendret.
5. Utdata forklarer hvorfor hver rett ble valgt, forkastet eller ikke valgt.
