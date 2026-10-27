# Ukentlig oppdatering og database

`middagskos oppdater` henter kommende uker fra alle registrerte leverandører og lagrer dem i en lokal
SQLite-database (standard `~/.cache/middagskos/middagskos.sqlite`, eller `MIDDAGSKOS_DATABASE`).
Kommandoen er idempotent: samme uke kan lagres mange ganger uten duplikater.

```bash
middagskos oppdater                     # neste salgsuke + 2 uker til, begge leverandører
middagskos oppdater --fra-uke 2026-W40 --antall-uker 8 -l godtlevert
middagskos velg --fra-database ~/.cache/middagskos/middagskos.sqlite -u 2026-W45 -r eksempler/regler.toml
```

## Tabeller

`leverandor`, `uke`, `rett`, `meny` (rett ↔ uke med tillegg per porsjonsstørrelse), `ingrediens`,
`rett_ingrediens`, `naeringsinnhold` (med kilde: «fra leverandør» / «beregnet»), `allergen`.
Rett-ID-ene er leverandørens egne oppskrifts-ID-er med prefiks (`GL-133865`, `HF-6a95a1ea…`).

## Cron

```cron
# Hver onsdag kl. 07:15 (etter at Godtleverts frist tirsdag kveld har passert)
15 7 * * 3  cd /sti/til/middagskos && python3 -m middagskos oppdater >> oppdater.log 2>&1
```

## GitHub Actions (eksempel)

Arbeidsflyter i `.github/workflows/` forvaltes av drifts-oppsettet. Et minimalt eksempel:

```yaml
name: Ukentlig menyoppdatering
on:
  schedule:
    - cron: "15 6 * * 3"   # onsdag 06:15 UTC
  workflow_dispatch:
jobs:
  oppdater:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: "3.12" }
      - run: python -m middagskos oppdater --database data/middagskos.sqlite --antall-uker 3
      - uses: actions/upload-artifact@v4
        with: { name: middagskos-database, path: data/middagskos.sqlite }
```

Merk: Hent bare det dere trenger. Historikk langt bakover (begge API-ene ga data tilbake til 2024) bør
hentes én gang, ikke hver uke.
