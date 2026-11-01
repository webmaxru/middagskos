import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from middagskos.ki import KIFeil, MockKlient, SystemOneKlient, ki_velg, klient_fra_miljo
from middagskos.ki.klient import Svar as KISvar
from middagskos.ki.kvote import Kvoteteller, KvoteOverskredet
from middagskos.ki.sporing import loggpost
from middagskos.ki.velger import bygg_foresporsel, standard_regler
from middagskos.nett import Hurtigbuffer
from middagskos.regler import Regelsett
from tests.hjelp import meny

EKSEMPEL = Path(__file__).resolve().parent.parent / "eksempler" / "regler.toml"
PROMPT = (Path(__file__).resolve().parent.parent / "eksempler" / "prompt.txt").read_text(encoding="utf-8")


class KlientUtenForesporsel:
    """Modell som ikke oppgir forespørselen i svaret (slik eldre klienter svarte)."""

    navn = "stub"
    modell = "g-1"

    def __init__(self):
        self.kall = []

    def vurder(self, tilstand, sporsmal):
        self.kall.append(sporsmal)
        return KISvar({navn: 0.5 for navn in sporsmal}, "g-1", 10, 2, 0.5)


class TestKIModus(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.meny = meny("godtlevert")
        cls.regler = Regelsett.fra_fil(EKSEMPEL)

    def test_foresporsel_bare_med_godkjente_retter(self):
        klient = MockKlient()
        ki_velg(self.meny.retter, PROMPT, klient, regler=self.regler, logg=None)
        sporsmal = klient.kall[0]["questions"]
        tekst = json.dumps(sporsmal, ensure_ascii=False)
        self.assertNotIn("Lasagne med ferdiglaget", tekst)  # har tillegg → filtrert bort før KI
        self.assertNotIn("Vegetarlasagne", tekst)
        self.assertTrue(all(s["type"] == "noul" for s in sporsmal.values()))

    def test_ki_kan_ikke_innfore_retter_utenfor_menyen(self):
        klient = MockKlient(ekstra_svar={"r9999": 1.0, "GL-oppdiktet": 1.0})
        res = ki_velg(self.meny.retter, PROMPT, klient, regler=self.regler, logg=None)
        ider = {r.id for r in self.meny.retter}
        self.assertTrue(all(v.rett.id in ider for v in res.valgt))
        self.assertTrue(any("ikke stilte" in a for a in res.advarsler))
        for v in res.valgt:
            self.assertEqual(v.rett.tillegg_for(4), 0.0)

    def test_hoyeste_sannsynlighet_vinner_innenfor_kvoter(self):
        tilstand, sporsmal, navn_til_id = bygg_foresporsel(
            [r for r in self.meny.retter if r.tillegg_for(4) == 0], "x", 4)
        id_til_navn = {v: k for k, v in navn_til_id.items()}
        pasta = [r for r in self.meny.retter if "pasta" in r.rettstyper and r.tillegg_for(4) == 0][:2]
        faste = {id_til_navn[p.id]: 0.99 for p in pasta}
        res = ki_velg(self.meny.retter, "pasta", MockKlient(faste=faste), regler=standard_regler(), logg=None)
        valgt_pasta = [v for v in res.valgt if "pasta" in v.rett.rettstyper]
        self.assertEqual(len(valgt_pasta), 1)  # maks én pasta selv om KI vil ha to
        self.assertIn("KI: 99%", " ".join(valgt_pasta[0].grunner))

    def test_buffer_og_kvote(self):
        mappe = tempfile.mkdtemp()
        buffer = Hurtigbuffer(Path(mappe))
        kvote = Kvoteteller(Path(mappe) / "kvote.json", gratis_per_uke=1)
        klient = MockKlient()
        args = dict(regler=self.regler, leverandor="godtlevert", uke="2026-W45", buffer=buffer, kvote=kvote,
                    bruker="ola", logg=None)
        forste = ki_velg(self.meny.retter, PROMPT, klient, **args)
        self.assertFalse(forste.info["ki"]["fra_buffer"])
        andre = ki_velg(self.meny.retter, PROMPT, klient, **args)  # samme ønsker → fra buffer, gratis
        self.assertTrue(andre.info["ki"]["fra_buffer"])
        self.assertEqual(len(klient.kall), 1)
        with self.assertRaises(KvoteOverskredet) as feil:
            ki_velg(self.meny.retter, PROMPT + " Gjerne mer fisk.", klient, **args)
        self.assertIn("«Velg selv»", str(feil.exception))
        self.assertNotIn("regelmodus", str(feil.exception))

    def test_tomme_onsker(self):
        with self.assertRaises(KIFeil):
            ki_velg(self.meny.retter, "  ", MockKlient(), logg=None)

    def test_klient_fra_miljo(self):
        with mock.patch.dict(os.environ, {"MIDDAGSKOS_KI_LEVERANDOR": "typesafe"}, clear=True):
            with self.assertRaises(KIFeil):
                klient_fra_miljo()
        with mock.patch.dict(os.environ, {"MIDDAGSKOS_KI_LEVERANDOR": "typesafe", "TYPESAFE_API_KEY": "hemmelig"},
                             clear=True):
            klient = klient_fra_miljo()
            self.assertEqual(klient.url, "https://api.typesafe.ai/v1/systemone")
            self.assertNotIn("hemmelig", repr(klient))
        with mock.patch.dict(os.environ, {"MIDDAGSKOS_KI_LEVERANDOR": "azure",
                                          "MIDDAGSKOS_AZURE_ENDPOINT": "https://eks.services.ai.azure.com/",
                                          "MIDDAGSKOS_AZURE_NOKKEL": "n", "MIDDAGSKOS_AZURE_DEPLOYMENT": "d1"},
                             clear=True):
            klient = klient_fra_miljo()
            self.assertEqual(klient.url, "https://eks.services.ai.azure.com/providers/microsoft/v1/systemone")
            self.assertEqual(klient.modell, "d1")

    def test_systemone_foresporsel_og_svar(self):
        sendt = {}

        class Svar(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def falsk_urlopen(foresporsel, timeout=None):
            sendt["url"] = foresporsel.full_url
            sendt["headere"] = dict(foresporsel.header_items())
            sendt["kropp"] = json.loads(foresporsel.data)
            return Svar(json.dumps({"model": "jev-1.14.0", "answers": {"r1": {"type": "noul", "noul": 0.9}},
                                    "usage": {"input_tokens": 1234, "output_tokens": 5}}).encode())

        klient = SystemOneKlient("https://api.typesafe.ai/v1/systemone", "Authorization", "Bearer x", "jev-latest")
        with mock.patch("urllib.request.urlopen", falsk_urlopen):
            svar = klient.vurder({"husholdningens_onsker": "laks"}, {"r1": {"type": "noul", "instructions": "?"}})
        self.assertEqual(sendt["kropp"]["model"], "jev-latest")
        self.assertIn("questions", sendt["kropp"])
        self.assertEqual(sendt["headere"]["Authorization"], "Bearer x")
        self.assertEqual(svar.sannsynligheter, {"r1": 0.9})
        self.assertEqual(svar.input_tokens, 1234)
        self.assertEqual(svar.foresporsel, sendt["kropp"])  # akkurat det som ble sendt – ikke URL eller headere
        self.assertEqual(set(svar.foresporsel), {"model", "state", "questions"})
        lekkasje = json.dumps(svar.foresporsel)
        for hemmelig in ("Bearer x", "api.typesafe.ai", "Authorization"):
            self.assertNotIn(hemmelig, lekkasje)


class TestSpor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.meny = meny("godtlevert")
        cls.regler = Regelsett.fra_fil(EKSEMPEL)

    def test_svar_uten_foresporsel_virker_som_for(self):
        self.assertEqual(KISvar({"r1": 0.5}, "m-1", input_tokens=3).foresporsel, {})

    def test_mockklienten_oppgir_foresporselen(self):
        tilstand, sporsmal = {"husholdningens_onsker": "laks"}, {"r1": {"type": "noul", "instructions": "laks?"}}
        svar = MockKlient().vurder(tilstand, sporsmal)
        self.assertEqual(svar.foresporsel, {"model": "mock-1", "state": tilstand, "questions": sporsmal})

    def test_ki_velg_gir_ett_innslag_per_kall_ogsa_for_bufrede(self):
        buffer = Hurtigbuffer(Path(tempfile.mkdtemp()))
        klient, sporing = KlientUtenForesporsel(), []
        args = dict(regler=self.regler, leverandor="godtlevert", uke="2026-W45", buffer=buffer, logg=None,
                    sporing=sporing)
        ki_velg(self.meny.retter, PROMPT, klient, **args)
        ki_velg(self.meny.retter, PROMPT, klient, **args)
        self.assertEqual(len(klient.kall), 1)
        ekte, bufret = sporing
        self.assertEqual((ekte["trinn"], ekte["fra_buffer"], ekte["input_tokens"], ekte["output_tokens"],
                          ekte["varighet_s"]), ("velg", False, 10, 2, 0.5))
        self.assertEqual((bufret["fra_buffer"], bufret["input_tokens"], bufret["output_tokens"],
                          bufret["varighet_s"]), (True, 0, 0, 0))
        self.assertEqual(ekte["tittel"], f"Vurderer {len(klient.kall[0])} retter")
        # Mangler klienten forespørselen i svaret, bygges den av det den fikk
        self.assertEqual(set(ekte["foresporsel"]), {"model", "state", "questions"})
        self.assertEqual(ekte["foresporsel"]["model"], "g-1")
        self.assertEqual(ekte["foresporsel"]["questions"], klient.kall[0])
        self.assertEqual(bufret["foresporsel"], ekte["foresporsel"])
        self.assertEqual(bufret["svar"]["answers"], ekte["svar"]["answers"])
        self.assertEqual(ekte["svar"]["usage"], {"input_tokens": 10, "output_tokens": 2})
        self.assertTrue(all(a == {"type": "noul", "noul": 0.5} for a in ekte["svar"]["answers"].values()))
        json.dumps(sporing, allow_nan=False)

    def test_sporing_er_valgfri(self):
        klient = KlientUtenForesporsel()
        ki_velg(self.meny.retter, PROMPT, klient, regler=self.regler, logg=None)
        self.assertEqual(len(klient.kall), 1)

    def test_ikke_endelige_sannsynligheter_blir_null_i_sporet(self):
        svar = KISvar({"r1": float("nan"), "r2": float("inf"), "r3": 0.25}, "g-1")
        post = loggpost("velg", "x", KlientUtenForesporsel(), {"a": 1}, {"r1": {}, "r2": {}, "r3": {}}, svar=svar)
        self.assertEqual({n: a["noul"] for n, a in post["svar"]["answers"].items()},
                         {"r1": None, "r2": None, "r3": 0.25})
        json.dumps(post, allow_nan=False)


if __name__ == "__main__":
    unittest.main()
