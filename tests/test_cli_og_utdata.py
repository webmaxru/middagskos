import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from middagskos.cli import begrens_til_synlig_liste, main
from middagskos.partnerlenker import Partnerlenker
from middagskos.regler import Regelsett, velg
from middagskos.utdata import som_html, tekst
from tests.hjelp import buffer_med_fixturer, meny

ROT = Path(__file__).resolve().parent.parent


def kjor(*argv):
    ut, feil = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(ut), contextlib.redirect_stderr(feil):
        kode = main(list(argv))
    return kode, ut.getvalue(), feil.getvalue()


class TestCLI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.buffer = buffer_med_fixturer()
        cls.felles = ["--buffer", str(cls.buffer.katalog), "--frakoblet", "--ttl", "1000000", "-u", "2026-W45"]

    def test_velg_godtlevert(self):
        kode, ut, _ = kjor("velg", *self.felles, "-l", "godtlevert", "-r", str(ROT / "eksempler/regler.toml"))
        self.assertEqual(kode, 0)
        self.assertIn("UKENS VALG", ut)
        self.assertIn("Hvorfor valgt", ut)
        self.assertIn("FORKASTET", ut)

    def test_velg_alle_leverandorer_med_samlet_anbefaling(self):
        kode, ut, _ = kjor("velg", *self.felles, "-r", str(ROT / "eksempler/regler.toml"), "-f", "json")
        data = json.loads(ut)
        # Nye leverandører kan komme til; de to store skal alltid være med.
        self.assertLessEqual({"godtlevert", "hellofresh"}, {d["leverandor"] for d in data["per_leverandor"]})
        self.assertIn("SAMLET ANBEFALING", data["samlet_anbefaling"])

    def test_ki_med_mock(self):
        kode, ut, feil = kjor("ki", *self.felles, "-l", "godtlevert", "--ki-leverandor", "mock", "--uten-kvote",
                              "--prompt", str(ROT / "eksempler/prompt.txt"), "-r", str(ROT / "eksempler/regler.toml"))
        self.assertEqual(kode, 0, feil)
        self.assertIn("Modus: med KI", ut)

    def test_meny(self):
        kode, ut, _ = kjor("meny", *self.felles, "-l", "hellofresh")
        self.assertEqual(kode, 0)
        self.assertIn("58 retter", ut)

    def test_synlig_liste(self):
        m = meny("godtlevert")
        liste = "4personer Elgburger med rørte tyttebær og bløtstekt løk\n• 4personer Ferdiglaget pasta bolognese\nFinnes ikke"
        feil = io.StringIO()
        begrenset = begrens_til_synlig_liste(m, liste, logg=feil)
        self.assertEqual(len(begrenset.retter), 2)
        self.assertIn("Finnes ikke", feil.getvalue())


class TestUtdata(unittest.TestCase):
    def setUp(self):
        self.res = velg(meny("godtlevert").retter, Regelsett.fra_fil(ROT / "eksempler/regler.toml"),
                        leverandor="godtlevert", uke="2026-W45")

    def test_ingen_annonselenker_som_standard(self):
        self.assertNotIn("annonselenke", tekst(self.res))
        self.assertNotIn("annonselenke", som_html(self.res))

    def test_partnerlenker_merkes(self):
        with mock.patch.dict(os.environ, {"MIDDAGSKOS_PARTNERLENKE_GODTLEVERT": "https://spor.example/?url={url}"}):
            partner = Partnerlenker.last()
        html = som_html(self.res, partner)
        self.assertIn("annonselenke", html)
        self.assertIn('rel="sponsored noopener"', html)
        self.assertIn("annonsørlenker", html)
        self.assertIn("(annonselenke)", tekst(self.res, partner))

    def test_html_er_selvstendig_og_mobilvennlig(self):
        html = som_html(self.res)
        self.assertIn('<meta name="viewport"', html)
        self.assertIn('lang="nb"', html)
        self.assertNotIn("{", html.split("<style>")[0])


if __name__ == "__main__":
    unittest.main()
