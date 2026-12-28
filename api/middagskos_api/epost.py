"""Samtykke, private administrasjonslenker og mandagsbrev uten modellkall."""

from __future__ import annotations

import datetime as dt
import hashlib
import html
import logging
import re
import secrets
import uuid
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from middagskos.regler import RegelFeil
from middagskos.uker import IsoUke
from middagskos_api import konfig, profil, tjenester
from middagskos_api.epostlager import Konflikt, Tabellager
from middagskos_api.epostsending import AzureEpost, Sendefeil
from middagskos_api.kvote import hash_ip

OSLO = ZoneInfo("Europe/Oslo")
LOGG = logging.getLogger("middagskos.epost")
SAMTYKKE = "mandagsbrev-v1"
KVITTERING = {"melding": "Sjekk innboksen og søppelposten. Hvis adressen kan brukes, får du en lenke om litt."}
UGYLDIG_LENKE = "Lenken er utløpt eller ikke gyldig. Be om en ny lenke under «E-post på mandager»."
# Adressen nettsiden svarer på. Overstyres av MIDDAGSKOS_EPOST_NETTSTED (satt av infra/main.bicep).
STANDARD_NETTSTED = "https://www.middagskos.no"


def aktivert():
    return konfig.tekst("MIDDAGSKOS_EPOST_AKTIV").lower() == "true"


def innstillinger():
    return {"aktiv": aktivert(), "tid": "Mandager fra kl. 08, norsk tid", "samtykke": SAMTYKKE}


def _hash(tekst):
    return hashlib.sha256(tekst.encode("utf-8")).hexdigest()


def _adresse(verdi):
    if not isinstance(verdi, str):
        raise tjenester.ApiFeil(400, "Skriv en gyldig e-postadresse.")
    verdi = verdi.strip().lower()
    if (len(verdi) > 254 or not re.fullmatch(
            r"[a-z0-9!#$%&'*+/=?^_`{|}~-]+(?:\.[a-z0-9!#$%&'*+/=?^_`{|}~-]+)*"
            r"@[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)+", verdi)
            or len(verdi.split("@")[0]) > 64):
        raise tjenester.ApiFeil(400, "Skriv en gyldig e-postadresse uten mellomrom.")
    return verdi


def _matvalg(kropp):
    if kropp.get("leverandor") not in tjenester.LEVERANDORER:
        raise tjenester.ApiFeil(400, "Velg en kjent leverandør.")
    if "profil" not in kropp:
        raise tjenester.ApiFeil(400, "Mangler matvalgene. Velg dem før du melder deg på.")
    try:
        return profil.valider(kropp["profil"])
    except RegelFeil as feil:
        raise tjenester.ApiFeil(400, str(feil)) from None


def _innhold(tittel, avsnitt, lenker=()):
    tekst = "\n\n".join(avsnitt + [f"{navn}: {url}" for navn, url in lenker])
    kropp = "".join(f"<p>{html.escape(p)}</p>" for p in avsnitt)
    kropp += "".join(f'<p><a href="{html.escape(url, quote=True)}">{html.escape(navn)}</a></p>'
                     for navn, url in lenker)
    return {"subject": tittel, "plainText": tekst,
            "html": '<!doctype html><html lang="nb"><head><meta charset="utf-8"></head>'
                    '<body style="font-family:Arial,sans-serif;line-height:1.6;max-width:640px;margin:auto;padding:24px">'
                    f"<h1>{html.escape(tittel)}</h1>{kropp}</body></html>"}


class Epost:
    def __init__(self, lager, sender, cache, *, nettsted=STANDARD_NETTSTED,
                 klokke=None, per_minutt=20, per_time=90, per_dogn=500):
        self.lager, self.sender, self.cache = lager, sender, cache
        self.nettsted = nettsted.rstrip("/")
        self.klokke = klokke or (lambda: dt.datetime.now(dt.timezone.utc))
        self.grenser = (per_minutt, per_time, per_dogn)

    def naa(self):
        return int(self.klokke().timestamp())

    def _grense(self, nokkel, maks, sekunder):
        for _ in range(8):
            rad = self.lager.hent("grense", nokkel)
            data, v = rad if rad else ({"antall": 0, "utloper": self.naa() + sekunder}, None)
            if data["antall"] >= maks:
                raise tjenester.ApiFeil(429, "For mange e-postforsøk. Vent en time og prøv igjen.")
            data["antall"] += 1
            try:
                self.lager.skriv("grense", nokkel, data, v)
                return
            except Konflikt:
                continue
        raise tjenester.ApiFeil(503, "Stor pågang akkurat nå. Prøv igjen om litt.")

    def _sendekvote(self):
        for sekunder, maks in zip((60, 3600, 86400), self.grenser):
            self._grense(f"send-{sekunder}-{self.naa() // sekunder}", maks, sekunder * 2)

    def _lenke(self, abon, formal, varighet):
        token = secrets.token_urlsafe(32)
        self.lager.skriv("lenke", _hash(token), {
            "abonnement": abon["id"], "generasjon": abon["generasjon"], "formal": formal,
            "utloper": self.naa() + varighet,
        })
        return token, f"{self.nettsted}/#epost={formal}.{token}"

    def _autentiser(self, token, formal):
        if not isinstance(token, str) or not re.fullmatch(r"[A-Za-z0-9_-]{43}", token):
            raise tjenester.ApiFeil(403, UGYLDIG_LENKE)
        lenke = self.lager.hent("lenke", _hash(token))
        if not lenke or lenke[0]["utloper"] <= self.naa() or lenke[0]["formal"] not in formal:
            raise tjenester.ApiFeil(403, UGYLDIG_LENKE)
        l = lenke[0]
        abon = self.lager.hent("abonnement", l["abonnement"])
        if not abon or abon[0]["generasjon"] != l["generasjon"]:
            raise tjenester.ApiFeil(403, UGYLDIG_LENKE)
        return abon

    def _utboks(self, abon, innhold, nokkel=None, varighet=3600):
        nokkel = nokkel or str(uuid.uuid4())
        data = {"abonnement": abon["id"], "generasjon": abon["generasjon"], "operasjon": str(uuid.uuid4()),
                "revisjon": abon["revisjon"], "status": "klar", "opprettet": self.naa(),
                "utloper": self.naa() + varighet,
                "melding": {"recipients": {"to": [{"address": abon["epost"]}]}, "content": innhold}}
        self.lager.skriv("utboks", nokkel, data)
        return nokkel

    def _send(self, nokkel):
        rad = self.lager.hent("utboks", nokkel)
        if not rad:
            return False
        data, v = rad
        if data["status"] != "klar" or data.get("prov_etter", 0) > self.naa():
            return False
        abon = self.lager.hent("abonnement", data["abonnement"])
        if not abon or abon[0]["generasjon"] != data["generasjon"]:
            self.lager.slett("utboks", nokkel, v)
            return False
        if nokkel.startswith("uke-") and not self._aktiv(abon[0]):
            self.lager.slett("utboks", nokkel, v)
            return False
        if nokkel.startswith("uke-") and data["revisjon"] != abon[0]["revisjon"]:
            data["melding"]["content"] = self._mandagsinnhold(abon[0], self.klokke().astimezone(OSLO))
            data["revisjon"] = abon[0]["revisjon"]
        self._sendekvote()
        # Kravet lagres FØR nettverkskallet. En krasj eller tidsavbrudd må aldri gi blind ny sending.
        data["status"] = "sender"
        self.lager.skriv("utboks", nokkel, data, v)
        try:
            svar = self.sender.send(data["melding"], data["operasjon"])
            status = svar.get("status")
            if status not in ("Running", "NotStarted", "Succeeded"):
                raise Sendefeil()
        except Sendefeil as feil:
            data, v = self.lager.hent("utboks", nokkel) or (None, None)
            if data is not None:
                if feil.status == 429:
                    data.update(status="klar", prov_etter=self.naa() + feil.vent)
                elif 400 <= feil.status < 500 and feil.status not in (408, 409):
                    data.update(status="feil")
                    data.pop("melding", None)
                else:
                    data.update(status="ukjent")
                self.lager.skriv("utboks", nokkel, data, v)
            LOGG.error("E-postsendefeil: operasjon=%s http=%d", nokkel, feil.status)
            raise tjenester.ApiFeil(503, "E-posttjenesten er forsinket. Vent litt før du ber om en ny lenke.") from None
        rad = self.lager.hent("utboks", nokkel)
        if rad:
            data, v = rad
            data["status"] = "sendt" if status == "Succeeded" else "godtatt"
            data.pop("melding", None)
            self.lager.skriv("utboks", nokkel, data, v)
        return True

    def be_om_lenke(self, kropp, ip, *, gjenopprett=False):
        adresse = _adresse(kropp.get("epost"))
        p = None
        if not gjenopprett:
            p = _matvalg(kropp)
            if kropp.get("samtykke") is not True:
                raise tjenester.ApiFeil(400, "Du må samtykke til lagring av e-post og matvalg for mandagsbrevet.")
        naa = self.naa()
        self._grense(f"foresporsel-{naa // 86400}", self.grenser[2] * 2, 2 * 86400)
        self._grense(f"ip-{hash_ip(ip or 'ukjent')}-{naa // 86400}", 10, 2 * 86400)
        self._grense(f"adresse-{_hash(adresse)}-{naa // 3600}", 1, 2 * 3600)
        self._grense(f"adresse-dogn-{_hash(adresse)}-{naa // 86400}", 3, 2 * 86400)
        id_ = _hash(adresse)
        rad = self.lager.hent("abonnement", id_)
        if not rad and gjenopprett:
            return dict(KVITTERING)
        if not rad:
            abon = {"id": id_, "epost": adresse, "generasjon": str(uuid.uuid4()), "profil": p,
                    "leverandor": kropp["leverandor"], "status": "venter", "pause_til": 0,
                    "opprettet": naa, "utloper": naa + 48 * 3600, "samtykke": SAMTYKKE,
                    "revisjon": str(uuid.uuid4())}
            try:
                self.lager.skriv("abonnement", id_, abon)
            except Konflikt:
                rad = self.lager.hent("abonnement", id_)
                if not rad:
                    raise tjenester.ApiFeil(409, "Abonnementet ble endret. Prøv igjen.") from None
                abon = rad[0]
        else:
            abon = rad[0]
        # Et anonymt skjema får aldri erstatte valgene til et eksisterende abonnement.
        formal = "bekreft" if abon["status"] == "venter" else "endre"
        if formal == "bekreft" and abon["utloper"] <= naa:
            raise tjenester.ApiFeil(409, "Påmeldingen er utløpt og ryddes bort snart. Prøv igjen om en time.")
        _, url = self._lenke(abon, formal, 48 * 3600 if formal == "bekreft" else 3600)
        tittel = "Bekreft mandagsbrevet ditt" if formal == "bekreft" else "Administrer mandagsbrevet ditt"
        avsnitt = [
            "Middagskos foreslår middager fra leverandøren din hver mandag fra kl. 08, norsk tid. Ingen bestilling skjer.",
            "Matvalgene: " + "; ".join(profil.oppsummer(abon["profil"])),
            "Åpne lenken og bekreft på siden. Den gjelder i 48 timer." if formal == "bekreft"
            else "Lenken gjelder i én time. Du kan endre matvalg, ta pause eller melde deg av.",
            "Ba du ikke om dette? Se bort fra e-posten. Ingen nye matvalg blir aktivert uten bekreftelse.",
        ]
        nokkel = self._utboks(abon, _innhold(tittel, avsnitt, [(tittel, url)]))
        self._send(nokkel)
        return dict(KVITTERING)

    def _aktiv(self, abon):
        return abon["status"] == "aktiv" or (abon["status"] == "pause"
                                             and 0 < abon["pause_til"] <= self.naa())

    def vis(self, token, formal="endre"):
        if formal not in ("endre", "bekreft", "stopp"):
            raise tjenester.ApiFeil(403, UGYLDIG_LENKE)
        abon, _ = self._autentiser(token, {formal})
        if formal == "stopp":
            return {"status": "kan_avmeldes"}
        return {k: abon[k] for k in ("epost", "profil", "leverandor", "revisjon", "pause_til")} | {
            "status": "aktiv" if self._aktiv(abon) else abon["status"],
            "oppsummering": profil.oppsummer(abon["profil"]),
        }

    def administrer(self, kropp):
        handling, token = kropp.get("handling"), kropp.get("token")
        formal = "bekreft" if handling == "bekreft" else "endre"
        tillatt = {"stopp", "endre"} if handling == "stopp" else {formal}
        abon, v = self._autentiser(token, tillatt)
        if handling == "stopp":
            self.lager.slett("abonnement", abon["id"], v)
            self._slett_tilknyttet(abon)
            return {"status": "slettet", "melding": "Du er meldt av. E-postadressen og matvalgene er slettet."}
        if handling == "bekreft":
            if abon["status"] == "venter":
                if abon["utloper"] <= self.naa():
                    raise tjenester.ApiFeil(403, UGYLDIG_LENKE)
                abon.update(status="aktiv", bekreftet=self.naa(), utloper=0, revisjon=str(uuid.uuid4()))
                self.lager.skriv("abonnement", abon["id"], abon, v)
            ny, _ = self._lenke(abon, "endre", 90 * 86400)
            return {**self.vis(ny), "token": ny}
        if handling not in ("lagre", "pause", "start"):
            raise tjenester.ApiFeil(400, "Ukjent handling.")
        if kropp.get("revisjon") != abon["revisjon"]:
            raise tjenester.ApiFeil(409, "Valgene er endret i et annet vindu. Åpne lenken på nytt.")
        if handling == "lagre":
            abon.update(profil=_matvalg(kropp), leverandor=kropp["leverandor"])
        elif handling == "pause":
            uker = kropp.get("uker")
            if type(uker) is not int or uker not in (0, 2, 4):
                raise tjenester.ApiFeil(400, "Velg pause i 2 uker, 4 uker eller til du starter igjen.")
            abon.update(status="pause", pause_til=self.naa() + uker * 7 * 86400 if uker else 0)
        else:
            abon.update(status="aktiv", pause_til=0)
        abon["revisjon"] = str(uuid.uuid4())
        self.lager.skriv("abonnement", abon["id"], abon, v)
        return self.vis(token)

    def _slett_tilknyttet(self, abon):
        for gruppe in ("lenke", "utboks"):
            for nokkel, data, v in self.lager.alle(gruppe):
                if data.get("abonnement") == abon["id"] and data.get("generasjon") == abon["generasjon"]:
                    try:
                        self.lager.slett(gruppe, nokkel, v)
                    except Konflikt:
                        LOGG.warning("Samtidig opprydding i e-postlager; prøves ved neste kjøring.")

    def rydd(self):
        for gruppe in ("abonnement", "lenke", "utboks", "grense"):
            for nokkel, data, v in self.lager.alle(gruppe):
                if 0 < data.get("utloper", 0) <= self.naa():
                    try:
                        self.lager.slett(gruppe, nokkel, v)
                        if gruppe == "abonnement":
                            self._slett_tilknyttet(data)
                    except Konflikt:
                        LOGG.warning("Samtidig endring under opprydding i e-postlager.")

    def _mandagsinnhold(self, abon, naa):
        uke = IsoUke.fra_dato(naa.date())
        if abon["leverandor"] != "oda":
            uke = uke.pluss(1)
        meny = tjenester.meny(self.cache, abon["leverandor"], str(uke))
        publisert = meny.get("publisert")
        if not publisert:
            raise tjenester.ApiFeil(503, "Menyen mangler publiseringsdato.")
        try:
            alder = naa - dt.datetime.fromisoformat(publisert)
        except (ValueError, TypeError):
            raise tjenester.ApiFeil(503, "Menyen har ugyldig publiseringsdato.") from None
        if not dt.timedelta(0) <= alder <= dt.timedelta(days=6):
            raise tjenester.ApiFeil(503, "Menyen er for gammel til mandagsbrevet.")
        res = tjenester.velg_regler(self.cache, {"leverandor": abon["leverandor"],
                                                "uke": str(uke), "profil": abon["profil"]})
        _, endre = self._lenke(abon, "endre", 90 * 86400)
        _, stopp = self._lenke(abon, "stopp", 365 * 86400)
        avsnitt = [f"{abon['leverandor'].capitalize()} · {uke.beskrivelse()} · "
                   f"{abon['profil']['porsjoner']} personer. Valgt med matvalgene dine, uten KI."]
        lenker = []
        if not res["valgt"]:
            avsnitt.append("Ingen retter passer matvalgene denne uka. Vi har ikke løsnet på filtrene dine.")
        for rett in res["valgt"]:
            tillegg = rett["tillegg_kr"]
            pris = "Tillegg ukjent" if tillegg is None else (
                "Uten pristillegg" if tillegg == 0 else f"Pristillegg: {tillegg:g} kr")
            avsnitt.append(f"{rett['navn']} — {pris}. " + "; ".join(rett["hvorfor_valgt"]))
            url = rett.get("lenke", "")
            if urlsplit(url).scheme == "https" and urlsplit(url).hostname:
                lenker.append((rett["navn"] + (" (annonselenke)" if rett["annonselenke"] else ""), url))
        avsnitt.extend(res["advarsler"])
        if res.get("opplysning_annonselenker"):
            avsnitt.append(res["opplysning_annonselenker"])
        avsnitt += ["Kontroller alltid pris, bestillingsfrist, ingredienser og allergener hos leverandøren. "
                    "Dette er forslag, ikke en bestilling eller allergigaranti.",
                    "Du får brevet fordi du bekreftet påmeldingen til Middagskos. "
                    "Del ikke administrasjonslenken; den gir tilgang til matvalgene dine."]
        lenker.extend([("Endre matvalg eller ta pause", endre), ("Meld meg av og slett matvalgene", stopp)])
        return _innhold(f"Middagskos: dine middager for uke {uke.uke}", avsnitt, lenker)

    def testbrev(self, adresse, testid):
        adresse = _adresse(adresse)
        try:
            testid = str(uuid.UUID(testid))
        except (ValueError, TypeError, AttributeError):
            raise tjenester.ApiFeil(400, "Testbrevet krever en gyldig test-ID (UUID).") from None
        rad = self.lager.hent("abonnement", _hash(adresse))
        if not rad or not self._aktiv(rad[0]):
            raise tjenester.ApiFeil(409, "Testbrev krever et bekreftet, aktivt abonnement.")
        abon = rad[0]
        nokkel = "test-" + _hash(abon["generasjon"] + testid)
        if not self.lager.hent("utboks", nokkel):
            innhold = self._mandagsinnhold(abon, self.klokke().astimezone(OSLO))
            innhold["subject"] = "Test – " + innhold["subject"]
            try:
                self._utboks(abon, innhold, nokkel)
            except Konflikt:
                pass  # Samme test-ID er allerede opprettet av en samtidig forespørsel.
        try:
            self._send(nokkel)
        except Konflikt:
            raise tjenester.ApiFeil(409, "Testbrevet behandles allerede. Bruk samme test-ID ved nytt forsøk.") from None
        data, _ = self.lager.hent("utboks", nokkel)
        if data["status"] == "feil":
            raise tjenester.ApiFeil(503, "E-posttjenesten avviste testbrevet.")
        return {"test": True, "status": data["status"], "operasjon": data["operasjon"]}

    def oversikt(self, sok="", status="", side=1):
        if status not in ("", "aktiv", "venter", "pause") or type(side) is not int or side < 1:
            raise tjenester.ApiFeil(400, "Ugyldig status eller sidenummer.")
        if not isinstance(sok, str) or len(sok) > 254:
            raise tjenester.ApiFeil(400, "Søket er for langt.")
        abonnementer = [a for _, a, _ in self.lager.alle("abonnement")]
        telling = {"aktiv": 0, "venter": 0, "pause": 0}
        leveranser = {}
        for _, data, _ in self.lager.alle("utboks"):
            # Bare driftsmetadata; aldri meldingsinnhold eller private lenker.
            leveranser.setdefault((data["abonnement"], data["generasjon"]), []).append({
                k: data[k] for k in ("status", "opprettet", "utloper", "operasjon") if k in data
            })
        treff = []
        for abon in abonnementer:
            tilstand = "aktiv" if self._aktiv(abon) else abon["status"]
            telling[tilstand] += 1
            if status and status != tilstand:
                continue
            if sok.strip().lower() not in abon["epost"].lower():
                continue
            data = {k: abon[k] for k in (
                "epost", "leverandor", "profil", "samtykke", "opprettet", "bekreftet", "pause_til", "utloper"
            ) if k in abon}
            data.update(status=tilstand, oppsummering=profil.oppsummer(abon["profil"]),
                        leveranser=sorted(leveranser.get((abon["id"], abon["generasjon"]), []),
                                          key=lambda l: l["opprettet"], reverse=True))
            treff.append(data)
        treff.sort(key=lambda a: (-a["opprettet"], a["epost"]))
        return {"antall": len(abonnementer), "telling": telling, "treff": len(treff),
                "side": side, "sidestorrelse": 50, "abonnementer": treff[(side - 1) * 50:side * 50],
                "hentet": self.naa()}

    def kjor(self):
        self.rydd()
        rapport = {"sendt": 0, "venter": 0, "feil": 0, "utenfor_mandag": False}
        naa = self.klokke().astimezone(OSLO)
        # Gjør ferdig bekreftelser og undersøk usikre leveranser også utenom mandag.
        ventende = [(k, d) for k, d, _ in self.lager.alle("utboks")
                    if d["status"] in ("godtatt", "ukjent", "sender")
                    or (d["status"] == "klar" and not k.startswith("uke-"))]
        ventende.sort(key=lambda rad: (rad[1].get("sist_sjekket", 0), rad[1]["opprettet"]))
        for nokkel, data in ventende[:20]:
            try:
                rad = self.lager.hent("utboks", nokkel)
                if not rad:
                    continue
                data, v = rad
                if self.naa() - data.get("sist_sjekket", 0) < 120:
                    continue
                data["sist_sjekket"] = self.naa()
                self.lager.skriv("utboks", nokkel, data, v)
            except Konflikt:
                continue
            if data["status"] in ("godtatt", "ukjent", "sender"):
                if self.naa() - data["opprettet"] < 120:
                    continue
                try:
                    svar = self.sender.status(data["operasjon"])
                    status = svar.get("status")
                    if status not in ("Succeeded", "Failed", "Canceled"):
                        continue
                    rad = self.lager.hent("utboks", nokkel)
                    if rad:
                        ny, v = rad
                        ny["status"] = "sendt" if status == "Succeeded" else "feil"
                        ny.pop("melding", None)
                        self.lager.skriv("utboks", nokkel, ny, v)
                    if status != "Succeeded":
                        rapport["feil"] += 1
                        LOGG.error("ACS avviste e-postoperasjon %s", data["operasjon"])
                except Sendefeil as feil:
                    rapport["feil"] += 1
                    LOGG.error("Uavklart e-postoperasjon %s, http=%d; sendes ikke på nytt",
                               data["operasjon"], feil.status)
                except Konflikt:
                    continue
            elif data["status"] == "klar" and not nokkel.startswith("uke-"):
                try:
                    rapport["sendt"] += int(self._send(nokkel))
                except (tjenester.ApiFeil, Konflikt):
                    rapport["venter"] += 1
        if naa.weekday() != 0 or not 8 <= naa.hour < 21:
            rapport["utenfor_mandag"] = True
            return rapport
        uke = str(IsoUke.fra_dato(naa.date()))
        for _, abon, _ in self.lager.alle("abonnement"):
            if not self._aktiv(abon):
                continue
            nokkel = "uke-" + _hash(abon["generasjon"] + uke)
            try:
                if not self.lager.hent("utboks", nokkel):
                    innhold = self._mandagsinnhold(abon, naa)
                    self._utboks(abon, innhold, nokkel, varighet=8 * 86400)
                rapport["sendt"] += int(self._send(nokkel))
            except Konflikt:
                continue
            except tjenester.ApiFeil as feil:
                rapport["venter"] += 1
                if feil.status == 429:
                    break
                rapport["feil"] += 1
                LOGG.error("Mandagsbrev utsatt: abonnement=%s status=%d", abon["id"][:12], feil.status)
        return rapport


_standard = None


def standard(cache):
    global _standard
    if not aktivert():
        raise tjenester.ApiFeil(503, "E-post er ikke åpnet ennå. Du kan fortsatt finne middager her.")
    if _standard is None:
        endepunkt, avsender = konfig.tekst("MIDDAGSKOS_EPOST_ENDPOINT"), konfig.tekst("MIDDAGSKOS_EPOST_AVSENDER")
        if not endepunkt or not avsender or not konfig.lagringskonto():
            raise tjenester.ApiFeil(503, "E-postoppsettet er ikke klart. Prøv igjen senere.")
        _standard = Epost(Tabellager(konfig.lagringskonto()), AzureEpost(endepunkt, avsender), cache,
                          nettsted=konfig.tekst("MIDDAGSKOS_EPOST_NETTSTED") or STANDARD_NETTSTED,
                          per_minutt=konfig.heltall("MIDDAGSKOS_EPOST_PER_MINUTT", 20),
                          per_time=konfig.heltall("MIDDAGSKOS_EPOST_PER_TIME", 90),
                          per_dogn=konfig.heltall("MIDDAGSKOS_EPOST_PER_DOGN", 500))
    return _standard
