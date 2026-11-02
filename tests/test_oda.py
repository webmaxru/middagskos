"""Tester for Oda-adapteret («Ukens middagstips», lagret 27.10.2026)."""

import gzip
import datetime as dt
import json
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from middagskos.leverandorer.oda import Oda, finn_ukens_tips, minutter, slank_oppskrift
from middagskos.nett import HoefligKlient, Hurtigbuffer
from middagskos.uker import IsoUke

FIXTURER = Path(__file__).parent / "fixtures" / "oda"
UKE = IsoUke(2026, 44)  # 27.10.2026 ligger i ISO-uke 44


class FiksturDato(dt.date):
    @classmethod
    def today(cls):
        return cls(2026, 10, 27)


class FiksturOda(Oda):
    def hent_raa(self, uke):
        # Den lagrede menyen må vurderes på innhentingsdagen, ikke på dagen testen kjøres.
        with patch("middagskos.leverandorer.oda.dt.date", FiksturDato):
            return super().hent_raa(uke)


def html() -> str:
    return (FIXTURER / "oppskrifter_utdrag_2026-10-27.html").read_text(encoding="utf-8")


def raa_oppskrifter() -> dict:
    with gzip.open(FIXTURER / "oppskrifter_2026-10-27.json.gz", "rt", encoding="utf-8") as f:
        return json.load(f)


def adapter_med_buffer() -> Oda:
    ider = finn_ukens_tips(html())
    oppskrifter = raa_oppskrifter()
    raa = {
        "hentet": "2026-10-27",
        "hentet_uke": str(UKE),
        "oppskrift_ider": ider,
        "oppskrifter": [slank_oppskrift(oppskrifter[str(i)]) for i in ider],
    }
    buffer = Hurtigbuffer(Path(tempfile.mkdtemp(prefix="middagskos-test-")), ttl_timer=24 * 365 * 100)
    buffer.skriv("oda", str(UKE), "ukens_tips-v2", raa)
    return FiksturOda(buffer=buffer, klient=HoefligKlient(frakoblet=True))


class TestOda(unittest.TestCase):
    def test_oppdater_henter_innevaerende_uke_etter_matkassefristen(self):
        from middagskos.database import oppdater

        class Dato(dt.date):
            @classmethod
            def today(cls):
                return cls(2026, 11, 1)

        with tempfile.TemporaryDirectory() as tmp, \
                patch("middagskos.database.hent_leverandor", return_value=adapter_med_buffer()), \
                patch("middagskos.database.neste_salgsuke", return_value=IsoUke(2026, 46)), \
                patch("middagskos.database.dt.date", Dato):
            rapport = oppdater(Path(tmp) / "test.sqlite", leverandorer=["oda"], logg=None)
        self.assertEqual([(r["uke"], r["status"]) for r in rapport["uker"]], [("2026-W44", "ok")])

    def test_oppdater_beholder_eksplisitt_ukeintervall(self):
        from middagskos.database import oppdater

        with tempfile.TemporaryDirectory() as tmp, \
                patch("middagskos.database.hent_leverandor", return_value=adapter_med_buffer()):
            rapport = oppdater(Path(tmp) / "test.sqlite", leverandorer=["oda"], fra_uke="2026-W44",
                               antall_uker=2, logg=None)
        self.assertEqual([r["uke"] for r in rapport["uker"]], ["2026-W44", "2026-W45"])

    def test_finner_ukens_tips_i_html(self):
        self.assertEqual(finn_ukens_tips(html()), [4696, 4818, 4421, 5065])

    def test_tom_liste_uten_overskrift(self):
        self.assertEqual(finn_ukens_tips("<html><h2>Noe annet</h2></html>"), [])

    def test_ukemeny_fra_buffer(self):
        meny = adapter_med_buffer().ukemeny(UKE)
        navn = [r.navn for r in meny.retter]
        self.assertEqual(navn, ["Rask hoisinkylling", "Smash Burger Tacos",
                                "Tray bake med laks, poteter og chimichurri", "Marry Me Gnocchi"])
        proteiner = {r.navn: r.hovedprotein for r in meny.retter}
        self.assertEqual(proteiner["Rask hoisinkylling"], "kylling")
        self.assertEqual(proteiner["Tray bake med laks, poteter og chimichurri"], "laks")
        taco = meny.finn_navn("Smash Burger Tacos")[0]
        self.assertIn("taco", taco.rettstyper)

    def test_rett_felter(self):
        rett = adapter_med_buffer().ukemeny(UKE).retter[0]
        self.assertEqual(rett.id, "ODA-4696")
        self.assertEqual(rett.tid_min, 20)
        self.assertEqual(rett.tillegg_for(4), 0.0)
        self.assertIn(4, rett.porsjoner)
        self.assertIn("Kyllingfilet, stor", rett.ingredienser)
        self.assertTrue(any("kr per porsjon" in m for m in rett.merknader))
        self.assertTrue(rett.lenke.startswith("https://oda.com/no/recipes/4696-"))

    def test_raatt_api_svar_tolkes_likt(self):
        raa = raa_oppskrifter()["4696"]
        oda = Oda(buffer=Hurtigbuffer(Path(tempfile.mkdtemp())), klient=HoefligKlient(frakoblet=True))
        self.assertEqual(oda._til_rett(raa, UKE).ingredienser,
                         oda._til_rett(slank_oppskrift(raa), UKE).ingredienser)

    def test_annen_uke_gir_merknad(self):
        meny = adapter_med_buffer().tolk(
            {"hentet": "2026-10-27", "hentet_uke": "2026-W44", "oppskrifter": []}, IsoUke(2026, 45))
        self.assertTrue(any("ikke for 2026-W45" in m for m in meny.merknader))

    def test_uke_langt_fram_hentes_ikke(self):
        oda = Oda(buffer=Hurtigbuffer(Path(tempfile.mkdtemp())), klient=HoefligKlient(frakoblet=True))
        meny = oda.ukemeny(IsoUke(2030, 10))  # frakoblet klient: ville feilet hvis den prøvde nettet
        self.assertEqual(meny.retter, [])
        self.assertTrue(any("Ingen tips for 2030-W10" in m for m in meny.merknader))

    def test_minutter(self):
        self.assertEqual(minutter("P0DT00H20M00S"), 20)
        self.assertEqual(minutter("P0DT01H05M00S"), 65)
        self.assertIsNone(minutter(None))


if __name__ == "__main__":
    unittest.main()
