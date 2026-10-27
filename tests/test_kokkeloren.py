"""Tester for Kokkeløren-adapteret (lagrede Sanity-svar for uke 45 og 48, hentet 27.10.2026)."""

import json
import tempfile
import unittest
from pathlib import Path

from middagskos.leverandorer.kokkeloren import UKE_SPORRING, Kokkeloren, sanity_url
from middagskos.nett import HoefligKlient, Hurtigbuffer
from middagskos.uker import IsoUke

FIXTURER = Path(__file__).parent / "fixtures" / "kokkeloren"


def les(uke: int) -> dict:
    return json.loads((FIXTURER / f"2026-W{uke}.json").read_text(encoding="utf-8"))


def adapter() -> Kokkeloren:
    buffer = Hurtigbuffer(Path(tempfile.mkdtemp(prefix="middagskos-test-")), ttl_timer=24 * 365 * 100)
    for uke in (45, 48):
        buffer.skriv("kokkeloren", str(IsoUke(2026, uke)), "meny", les(uke))
    return Kokkeloren(buffer=buffer, klient=HoefligKlient(frakoblet=True))


class TestKokkeloren(unittest.TestCase):
    def test_uke45_har_tre_faste_retter(self):
        meny = adapter().ukemeny(IsoUke(2026, 45))
        self.assertEqual([r.navn for r in meny.retter],
                         ["Indisk Kerala Fish Stew", "Kokkelørens Baked Ziti", "Peking Chicken"])
        for rett in meny.retter:
            self.assertEqual(rett.leverandor, "kokkeloren")
            self.assertEqual(rett.tillegg_for(4), 0.0)  # fast ukepris, ingen tillegg
            self.assertEqual(rett.porsjoner, [2, 4])
            self.assertTrue(rett.lenke.startswith("https://kokkeloren.no/recipes/"))
            self.assertTrue(rett.ingredienser)

    def test_fiskegryte_med_laks_i_ingrediensene_blir_laks(self):
        meny = adapter().ukemeny(IsoUke(2026, 45))
        kerala = meny.retter[0]
        self.assertEqual(kerala.hovedprotein, "laks")
        self.assertIn("Laks", kerala.ingredienser)
        self.assertEqual(kerala.tid_min, 25)

    def test_proteiner_uke48(self):
        meny = adapter().ukemeny(IsoUke(2026, 48))
        proteiner = {r.navn: r.hovedprotein for r in meny.retter}
        self.assertEqual(proteiner["Laks Ranch Potetsalat"], "laks")
        self.assertEqual(proteiner["Benedictes Lammekøfte"], "lam")

    def test_hjemmevarer_havner_sist_og_i_merknad(self):
        ziti = adapter().ukemeny(IsoUke(2026, 45)).retter[1]
        self.assertTrue(any("har du hjemme" in m for m in ziti.merknader))
        self.assertEqual(ziti.ingredienser[-1], "Nøytral stekeolje")

    def test_upublisert_uke_gir_tom_meny_med_merknad(self):
        meny = adapter().tolk({"result": None}, IsoUke(2026, 49))
        self.assertEqual(meny.retter, [])
        self.assertIn("ikke publisert", meny.merknader[-1])

    def test_sporrings_url_kodes_riktig(self):
        url = sanity_url(UKE_SPORRING, {"aar": 2026, "uke": 45})
        self.assertTrue(url.startswith("https://4n8l0ce9.apicdn.sanity.io/"))
        self.assertIn("%24aar=2026", url)
        self.assertIn("%24uke=45", url)


if __name__ == "__main__":
    unittest.main()
