"""ACS Email over HTTPS med administrert identitet, uten passord eller sporingsbilder."""

from __future__ import annotations

import re
import uuid


class Sendefeil(Exception):
    def __init__(self, status=0, vent=600):
        super().__init__("E-posttjenesten svarte ikke som forventet.")
        self.status, self.vent = status, max(600, min(86400, vent))


class AzureEpost:
    def __init__(self, endepunkt, avsender):
        from azure.core import PipelineClient
        from azure.core.pipeline.policies import BearerTokenCredentialPolicy
        from azure.core.pipeline.transport import RequestsTransport
        from azure.identity import DefaultAzureCredential

        if not re.fullmatch(r"https://[a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)?\.communication\.azure\.com/?", endepunkt):
            raise ValueError("Ugyldig ACS-endepunkt.")
        self.avsender = avsender
        self.klient = PipelineClient(
            base_url=endepunkt.rstrip("/"),
            policies=[BearerTokenCredentialPolicy(DefaultAzureCredential(),
                                                  "https://communication.azure.com/.default")],
            transport=RequestsTransport(connection_timeout=10, read_timeout=20),
        )
        self.endepunkt = endepunkt.rstrip("/")

    def _kall(self, metode, sti, data=None, hoder=None):
        from azure.core.exceptions import AzureError
        from azure.core.rest import HttpRequest

        req = HttpRequest(metode, self.endepunkt + sti, json=data, headers=hoder)
        try:
            svar = self.klient.send_request(req)
        except AzureError:
            # Ikke logg SDK-feilen: den kan inneholde mottaker, innhold eller lenker.
            raise Sendefeil() from None
        if svar.status_code not in (200, 202):
            vent = svar.headers.get("Retry-After", "600")
            raise Sendefeil(svar.status_code, int(vent) if vent.isdigit() else 600)
        try:
            return svar.json()
        except ValueError:
            raise Sendefeil() from None

    def send(self, melding, operasjon):
        uuid.UUID(operasjon)
        return self._kall("POST", "/emails:send?api-version=2023-03-31",
                          {**melding, "senderAddress": self.avsender,
                           "userEngagementTrackingDisabled": True},
                          {"Operation-Id": operasjon})

    def status(self, operasjon):
        uuid.UUID(operasjon)
        return self._kall("GET", f"/emails/operations/{operasjon}?api-version=2023-03-31")
