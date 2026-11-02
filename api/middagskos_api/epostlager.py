"""Private abonnementer i Table Storage, med ETag-vern mot samtidige endringer."""

from __future__ import annotations

import copy
import json
import threading


class Konflikt(Exception):
    pass


class Minnelager:
    """Samme samtidighetskontrakt som Azure, bare for tester."""

    def __init__(self):
        self.rader = {}
        self.laas = threading.Lock()

    def hent(self, gruppe, nokkel):
        with self.laas:
            return copy.deepcopy(self.rader.get((gruppe, nokkel)))

    def skriv(self, gruppe, nokkel, data, versjon=None):
        with self.laas:
            gammel = self.rader.get((gruppe, nokkel))
            if (gammel[1] if gammel else None) != versjon:
                raise Konflikt()
            self.rader[gruppe, nokkel] = (copy.deepcopy(data), (versjon or 0) + 1)

    def slett(self, gruppe, nokkel, versjon):
        with self.laas:
            gammel = self.rader.get((gruppe, nokkel))
            if gammel is not None:
                if gammel[1] != versjon:
                    raise Konflikt()
                del self.rader[gruppe, nokkel]

    def alle(self, gruppe):
        with self.laas:
            return [(k, copy.deepcopy(d), v) for (g, k), (d, v) in self.rader.items() if g == gruppe]


class Tabellager:
    def __init__(self, konto, tabell="epost"):
        from azure.data.tables import TableClient
        from azure.identity import DefaultAzureCredential

        self.tabell = TableClient(f"https://{konto}.table.core.windows.net", tabell,
                                 credential=DefaultAzureCredential())

    @staticmethod
    def _les(rad):
        return json.loads(rad["data"]), rad.metadata["etag"]

    def hent(self, gruppe, nokkel):
        from azure.core.exceptions import ResourceNotFoundError

        try:
            return self._les(self.tabell.get_entity(gruppe, nokkel))
        except ResourceNotFoundError:
            return None

    def skriv(self, gruppe, nokkel, data, versjon=None):
        from azure.core import MatchConditions
        from azure.core.exceptions import ResourceExistsError, ResourceModifiedError, ResourceNotFoundError
        from azure.data.tables import UpdateMode

        rad = {"PartitionKey": gruppe, "RowKey": nokkel, "data": json.dumps(data, ensure_ascii=False)}
        try:
            if versjon is None:
                self.tabell.create_entity(rad)
            else:
                self.tabell.update_entity(rad, mode=UpdateMode.REPLACE, etag=versjon,
                                         match_condition=MatchConditions.IfNotModified)
        except (ResourceExistsError, ResourceModifiedError, ResourceNotFoundError):
            raise Konflikt() from None

    def slett(self, gruppe, nokkel, versjon):
        from azure.core import MatchConditions
        from azure.core.exceptions import ResourceModifiedError, ResourceNotFoundError

        try:
            self.tabell.delete_entity(gruppe, nokkel, etag=versjon,
                                     match_condition=MatchConditions.IfNotModified)
        except ResourceNotFoundError:
            return
        except ResourceModifiedError:
            raise Konflikt() from None

    def alle(self, gruppe):
        for rad in self.tabell.query_entities("PartitionKey eq @gruppe", parameters={"gruppe": gruppe}):
            data, versjon = self._les(rad)
            yield rad["RowKey"], data, versjon
