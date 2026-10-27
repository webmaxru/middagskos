"""Tynt HTTP-lag (Azure Functions) rundt kjernepakken ``middagskos``.

Modulene her inneholder ingen menylogikk – alt om leverandører, regler og KI ligger i
``middagskos``. Her ligger bare det som er spesielt for skyen:

* ``konfig``      – miljøvariabler og Key Vault-referanser
* ``datalager``   – ukemenyer (JSON) og SQLite-databasen i Blob Storage (eller lokal mappe)
* ``kvote``       – KI-kvote per bruker, per IP og globalt i Table Storage (eller i minnet)
* ``ki_klient``   – beslutningsmodell-klient, med administrert identitet mot Microsoft Foundry
* ``tjenester``   – ren forretningslogikk bak endepunktene (testbar uten Azure)
* ``oppdatering`` – den ukentlige jobben som henter nye uker og publiserer JSON
"""

API_VERSJON = "0.1.0"
