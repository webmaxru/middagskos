"""Middagskos HTTP-API og ukentlig oppdatering (Azure Functions, Python v2-modellen).

Endepunkter (alle under /api):

    GET  /helse                      – status og versjon
    GET  /uker                       – hvilke uker som finnes per leverandør (bare leverandører med adapter)
    GET  /meny/{leverandor}/{uke}    – ukemenyen (uke = 2026-W45 eller «neste»)
    POST /velg                       – «Velg selv»: filteret/profilen fra klienten, alltid gratis
    POST /velg-ki                    – KI-valg med serverens nøkkel og gratis kvote. Med «tolk» gjøres teksten
                                       først om til et filter (returneres som «filter») som brukes som harde
                                       regler; med «logg» følger modellkallene med i info.ki.logg
    GET  /innstillinger              – tilgjengelige, nøytrale husholdningsvalg
    POST /tolk-onsker                – KI-ønsker til kontrollerbare innstillinger (egen tolking uten valg)
    GET  /kvote?bruker=…             – gjenstående gratis KI-valg denne uka
    POST /oppdater                   – kjør oppdateringen nå (krever funksjonsnøkkel)

Tidsutløser: ``oppdater_ukentlig`` kjører etter CRON-uttrykket i appinnstillingen
MIDDAGSKOS_OPPDATER_CRON (standard onsdag 05:00 UTC).
"""

from __future__ import annotations

import gzip
import json
import logging

import azure.functions as func

from middagskos_api import konfig

fjernet = konfig.rydd_uloste_kv_referanser()
if fjernet:
    logging.warning("Key Vault-referanser ikke løst (hemmelighet mangler?): %s", ", ".join(fjernet))

from middagskos_api import epost, oppdatering, tjenester  # noqa: E402
from middagskos_api.datalager import Minnecache, standard_lager  # noqa: E402
from middagskos_api.kvote import KvoteVakt, standard_tellere  # noqa: E402

app = func.FunctionApp(http_auth_level=func.AuthLevel.ANONYMOUS)

_cache: Minnecache | None = None


def cache() -> Minnecache:
    global _cache
    if _cache is None:
        _cache = Minnecache(standard_lager())
    return _cache


def _svar(data, status: int = 200, maks_alder: int = 0, req: func.HttpRequest | None = None) -> func.HttpResponse:
    hoder = {"Content-Type": "application/json; charset=utf-8", "Vary": "Accept-Encoding"}
    hoder["Cache-Control"] = f"public, max-age={maks_alder}" if maks_alder else "no-store"
    kropp = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    # Functions komprimerer ikke svar selv. Menyene er 60–200 kB, gzip gir ca. 85–90 % mindre
    # utgående trafikk (første 100 GB/mnd er gratis, deretter betaler vi per GB).
    if req is not None and len(kropp) > 1024 and "gzip" in req.headers.get("accept-encoding", ""):
        kropp = gzip.compress(kropp, 6)
        hoder["Content-Encoding"] = "gzip"
    return func.HttpResponse(kropp, status_code=status, headers=hoder)


def _feil(feil: Exception) -> func.HttpResponse:
    if isinstance(feil, tjenester.ApiFeil):
        return _svar({"feil": feil.melding}, feil.status)
    logging.exception("Uventet feil")
    return _svar({"feil": "Noe gikk galt hos oss. Prøv igjen om litt."}, 500)


def _kropp(req: func.HttpRequest) -> dict:
    try:
        data = req.get_json()
    except ValueError:
        raise tjenester.ApiFeil(400, "Forespørselen må være gyldig JSON.") from None
    if not isinstance(data, dict):
        raise tjenester.ApiFeil(400, "Forespørselen må være et JSON-objekt.")
    return data


def _ip(req: func.HttpRequest) -> str:
    videresendt = req.headers.get("x-forwarded-for", "")
    ip = videresendt.split(",")[0].strip()
    return ip.rsplit(":", 1)[0] if ip.count(":") == 1 else ip  # «1.2.3.4:5678» → «1.2.3.4»


@app.route(route="helse", methods=["GET"])
def helse(req: func.HttpRequest) -> func.HttpResponse:
    return _svar(tjenester.helse())


@app.route(route="uker", methods=["GET"])
def uker(req: func.HttpRequest) -> func.HttpResponse:
    try:
        return _svar(tjenester.uker(cache()), maks_alder=600, req=req)
    except Exception as feil:
        return _feil(feil)


@app.route(route="meny/{leverandor}/{uke}", methods=["GET"])
def meny(req: func.HttpRequest) -> func.HttpResponse:
    try:
        data = tjenester.meny(cache(), req.route_params.get("leverandor"), req.route_params.get("uke"))
        return _svar(data, maks_alder=3600, req=req)
    except Exception as feil:
        return _feil(feil)


@app.route(route="velg", methods=["POST"])
def velg(req: func.HttpRequest) -> func.HttpResponse:
    try:
        return _svar(tjenester.velg_regler(cache(), _kropp(req)), req=req)
    except Exception as feil:
        return _feil(feil)


@app.route(route="velg-ki", methods=["POST"])
def velg_ki(req: func.HttpRequest) -> func.HttpResponse:
    try:
        from middagskos_api.ki_klient import lag_klient

        kvote = KvoteVakt(standard_tellere(), _ip(req))
        return _svar(tjenester.velg_ki(cache(), _kropp(req), kvote, lag_klient), req=req)
    except Exception as feil:
        return _feil(feil)


@app.route(route="kvote", methods=["GET"])
def kvote(req: func.HttpRequest) -> func.HttpResponse:
    try:
        bruker = req.params.get("bruker", "")
        if not bruker:
            raise tjenester.ApiFeil(400, "Mangler bruker.")
        vakt = KvoteVakt(standard_tellere(), _ip(req))
        return _svar(tjenester.kvote_status(cache(), vakt, bruker, req.params.get("leverandor"),
                                            req.params.get("uke")))
    except Exception as feil:
        return _feil(feil)


@app.route(route="innstillinger", methods=["GET"])
def innstillinger(req: func.HttpRequest) -> func.HttpResponse:
    from middagskos_api.profil import skjema

    return _svar({**skjema(), "epost": epost.innstillinger()})


@app.route(route="tolk-onsker", methods=["POST"])
def tolk_onsker(req: func.HttpRequest) -> func.HttpResponse:
    try:
        from middagskos_api.ki_klient import lag_klient

        vakt = KvoteVakt(standard_tellere(), _ip(req))
        return _svar(tjenester.tolk_onsker(cache(), _kropp(req), vakt, lag_klient), req=req)
    except Exception as feil:
        return _feil(feil)


@app.route(route="oppdater", methods=["POST"], auth_level=func.AuthLevel.FUNCTION)
def admin_oppdater(req: func.HttpRequest) -> func.HttpResponse:
    try:
        rapport = oppdatering.kjor(standard_lager())
        cache().tom()
        return _svar(rapport)
    except Exception as feil:
        return _feil(feil)


@app.timer_trigger(arg_name="timer", schedule="%MIDDAGSKOS_OPPDATER_CRON%", run_on_startup=False,
                   use_monitor=True)
def oppdater_ukentlig(timer: func.TimerRequest) -> None:
    if timer.past_due:
        logging.warning("Oppdateringen er forsinket – kjører nå.")
    rapport = oppdatering.kjor(standard_lager())
    cache().tom()
    feil = [r for r in rapport.get("uker", []) if r.get("status", "").startswith("feil")]
    logging.info("Ukentlig oppdatering: %d publisert, %d feil", len(rapport.get("publisert", [])), len(feil))
    if feil:
        logging.error("Feil under oppdatering: %s", json.dumps(feil, ensure_ascii=False))


@app.route(route="epost/{handling}", methods=["POST"])
def epost_api(req: func.HttpRequest) -> func.HttpResponse:
    try:
        if len(req.get_body()) > 12000:
            raise tjenester.ApiFeil(413, "E-postforespørselen er for stor.")
        kropp = _kropp(req)
        handling = req.route_params.get("handling")
        tjeneste = epost.standard(cache())
        if handling in ("pameld", "lenke"):
            data = tjeneste.be_om_lenke(kropp, _ip(req), gjenopprett=handling == "lenke")
        elif handling == "vis":
            data = tjeneste.vis(kropp.get("token"), kropp.get("formal", "endre"))
        elif handling == "administrer":
            data = tjeneste.administrer(kropp)
        else:
            raise tjenester.ApiFeil(404, "Ukjent e-posthandling.")
        return _svar(data)
    except tjenester.ApiFeil as feil:
        return _svar({"feil": feil.melding}, feil.status)
    except epost.Konflikt:
        return _svar({"feil": "Abonnementet ble endret samtidig. Åpne lenken på nytt."}, 409)
    except Exception as feil:
        logging.error("E-postforespørsel feilet (%s); personopplysninger logges ikke.", type(feil).__name__)
        return _svar({"feil": "Kunne ikke behandle e-postforespørselen. Prøv igjen senere."}, 503)


@app.route(route="epost-kjor", methods=["POST"], auth_level=func.AuthLevel.FUNCTION)
def admin_epost(req: func.HttpRequest) -> func.HttpResponse:
    try:
        kropp = _kropp(req) if req.get_body() else {}
        tjeneste = epost.standard(cache())
        if "testadresse" in kropp:
            return _svar(tjeneste.testbrev(kropp["testadresse"], kropp.get("testid")))
        rapport = tjeneste.kjor()
        return _svar(rapport, 503 if rapport["feil"] else 200)
    except tjenester.ApiFeil as feil:
        return _svar({"feil": feil.melding}, feil.status)


@app.timer_trigger(arg_name="timer", schedule="0 */10 * * * *", run_on_startup=False, use_monitor=True)
def epost_vedlikehold(timer: func.TimerRequest) -> None:
    if not epost.aktivert():
        return
    rapport = epost.standard(cache()).kjor()
    logging.info("E-postvedlikehold: %s", json.dumps(rapport))
    if rapport["feil"]:
        raise RuntimeError("E-postvedlikehold har uavklarte feil; se operasjons-ID-er i loggen.")


@app.route(route="abonnement-admin", methods=["GET"], auth_level=func.AuthLevel.FUNCTION)
def admin_abonnement(req: func.HttpRequest) -> func.HttpResponse:
    try:
        try:
            side = int(req.params.get("side", "1"))
        except ValueError:
            raise tjenester.ApiFeil(400, "Ugyldig sidenummer.") from None
        return _svar(epost.standard(cache()).oversikt(
            req.params.get("sok", ""), req.params.get("status", ""), side))
    except tjenester.ApiFeil as feil:
        return _svar({"feil": feil.melding}, feil.status)
    except Exception as feil:
        logging.error("Abonnementsoversikt feilet (%s); personopplysninger logges ikke.", type(feil).__name__)
        return _svar({"feil": "Kunne ikke hente abonnementer. Prøv igjen senere."}, 503)
