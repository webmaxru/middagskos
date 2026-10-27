"""Velger beslutningsmodell-klient for KI-modus.

* ``typesafe`` og ``mock`` – rett fra kjernen (``middagskos.ki.klient_fra_miljo``).
* ``azure`` med nøkkel (MIDDAGSKOS_AZURE_NOKKEL fra Key Vault) – rett fra kjernen.
* ``azure`` uten nøkkel – Entra ID-token fra appens administrerte identitet
  (rollen «Cognitive Services User» på Foundry-ressursen). Ingen hemmelighet å forvalte.
"""

from __future__ import annotations

import os

from middagskos_api import konfig

FOUNDRY_OMFANG = "https://cognitiveservices.azure.com/.default"


class _TokenKlient:
    """Pakker kjernens SystemOneKlient og fornyer Bearer-tokenet ved hvert kall.

    ``azure-identity`` bufrer tokenet selv, så dette koster ikke et nettkall per forespørsel.
    """

    def __init__(self, url: str, deployment: str):
        from azure.identity import DefaultAzureCredential

        self._legitimasjon = DefaultAzureCredential()
        self.url = url
        self.modell = deployment
        self.navn = "azure"

    def vurder(self, tilstand, sporsmal):
        from middagskos.ki.klient import SystemOneKlient

        token = self._legitimasjon.get_token(FOUNDRY_OMFANG).token
        klient = SystemOneKlient(self.url, "Authorization", f"Bearer {token}", self.modell, navn="azure")
        return klient.vurder(tilstand, sporsmal)


def lag_klient():
    from middagskos.ki.klient import PRESETS, KIFeil, klient_fra_miljo

    leverandor = konfig.tekst("MIDDAGSKOS_KI_LEVERANDOR").lower()
    if leverandor == "azure" and not os.environ.get("MIDDAGSKOS_AZURE_NOKKEL"):
        endepunkt = konfig.tekst("MIDDAGSKOS_AZURE_ENDPOINT").rstrip("/")
        deployment = konfig.tekst("MIDDAGSKOS_AZURE_DEPLOYMENT")
        if not (endepunkt and deployment):
            raise KIFeil("Azure-KI krever MIDDAGSKOS_AZURE_ENDPOINT og MIDDAGSKOS_AZURE_DEPLOYMENT.")
        return _TokenKlient(PRESETS["azure"]["url_mal"].format(endpoint=endepunkt), deployment)
    return klient_fra_miljo(leverandor)
