import unittest

from middagskos.leverandorer.hellofresh import HelloFresh, les_next_data
from middagskos.nett import HoefligKlient
from tests.hjelp import FIXTURER, UKE45, buffer_med_fixturer, les_fixtur, meny


class FalskKlient(HoefligKlient):
    """Returnerer den lagrede /menus-siden og simulerer at API-et er nede."""

    def hent(self, url, **kwargs):
        if "/gw/" in url:
            raise RuntimeError("API nede")
        return (FIXTURER / "hellofresh_menus_utdrag.html").read_bytes()


class TestHelloFresh(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.meny = meny("hellofresh")

    def finn(self, navn):
        return next(r for r in self.meny.retter if r.navn.startswith(navn))

    def test_hovedmenyen_uten_varianter(self):
        # /menus viste 58 retter; API-et har i tillegg 17 proteinvarianter (index ≥ 1000).
        self.assertEqual(len(self.meny.retter), 58)
        alle = HelloFresh.__new__(HelloFresh).tolk(les_fixtur("hellofresh_2026-W45.json.gz"), UKE45,
                                                     ta_med_varianter=True)
        self.assertEqual(len(alle.retter), 75)

    def test_tillegg_i_ore(self):
        reker = self.finn("Tropisk kokospanerte kongereker")
        self.assertAlmostEqual(reker.tillegg_for(4), 39.95)
        self.assertIn("panert", reker.stikkord)
        self.assertEqual(self.finn("BBQ-marinert 'Pulled Chicken'-burger").tillegg_for(4), 0.0)

    def test_naering_fra_leverandor_og_beregnet_salt(self):
        rett = self.meny.retter[0]
        self.assertIn("kcal", rett.naering)
        self.assertIn("salt", rett.naering)
        self.assertIn("natrium", rett.naering_kilde)

    def test_ingredienser_ikke_publisert_er_merket(self):
        self.assertTrue(any("ikke publisert" in m for m in self.meny.retter[0].merknader))

    def test_reserve_leser_next_data(self):
        lev = HelloFresh(buffer=buffer_med_fixturer(), klient=FalskKlient())
        data = lev._hent_side(UKE45)
        self.assertEqual(data["kilde"], "__NEXT_DATA__")
        meny = lev.tolk(data, UKE45)
        self.assertEqual(len(meny.retter), 5)
        self.assertTrue(meny.merknader)

    def test_les_next_data(self):
        html = (FIXTURER / "hellofresh_menus_utdrag.html").read_text(encoding="utf-8")
        auth = les_next_data(html)["props"]["pageProps"]["ssrPayload"]["serverAuth"]
        self.assertEqual(auth["access_token"], "TEST-TOKEN")


if __name__ == "__main__":
    unittest.main()
