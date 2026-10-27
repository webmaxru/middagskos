import datetime as dt
import gzip
import json
import tempfile
import unittest
from pathlib import Path

from middagskos.database import koble_til, lagre_uke, retter_for_uke
from middagskos.leverandorer.godtlevert import Godtlevert
from middagskos.nett import HoefligKlient, Hurtigbuffer, NettFeil
from middagskos.uker import IsoUke, godtlevert_frist, neste_salgsuke
from tests.hjelp import UKE45, buffer_med_fixturer, meny


class TestBuffer(unittest.TestCase):
    def test_skriv_les_og_ttl(self):
        buffer = Hurtigbuffer(Path(tempfile.mkdtemp()), ttl_timer=1)
        buffer.skriv("x", "2026-W45", "meny", {"a": 1})
        self.assertEqual(buffer.les("x", "2026-W45", "meny"), {"a": 1})
        sti = buffer.sti("x", "2026-W45", "meny")
        with gzip.open(sti, "rt", encoding="utf-8") as f:
            data = json.load(f)
        data["hentet"] = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=2)).isoformat()
        with gzip.open(sti, "wt", encoding="utf-8") as f:
            json.dump(data, f)
        self.assertIsNone(buffer.les("x", "2026-W45", "meny"))
        self.assertEqual(buffer.les("x", "2026-W45", "meny", ignorer_ttl=True), {"a": 1})
        self.assertEqual(buffer.tom(), 1)

    def test_frakoblet_klient_gjor_ingen_nettkall(self):
        with self.assertRaises(NettFeil):
            HoefligKlient(frakoblet=True).hent("https://www.godtlevert.no/")

    def test_utlopt_buffer_brukes_naar_nettet_svikter(self):
        buffer = buffer_med_fixturer()
        buffer.ttl_timer = 0  # alt regnes som utløpt …
        lev = Godtlevert(buffer=buffer, klient=HoefligKlient(frakoblet=True))  # … og nettet er av
        self.assertEqual(len(lev.ukemeny(UKE45).retter), 150)

    def test_user_agent_er_ascii(self):
        HoefligKlient().user_agent.encode("ascii")


class TestUker(unittest.TestCase):
    def test_frist_uke45(self):
        frist = godtlevert_frist(IsoUke(2026, 45)).astimezone(dt.timezone.utc)
        self.assertEqual(frist.isoformat(), "2026-10-27T22:59:59+00:00")

    def test_neste_salgsuke(self):
        oslo = godtlevert_frist(IsoUke(2026, 45)).tzinfo
        self.assertEqual(str(neste_salgsuke(dt.datetime(2026, 10, 27, 12, 0, tzinfo=oslo))), "2026-W45")
        self.assertEqual(str(neste_salgsuke(dt.datetime(2026, 10, 28, 0, 30, tzinfo=oslo))), "2026-W46")

    def test_tolk_uke(self):
        self.assertEqual(IsoUke.fra_tekst("2026-W45"), IsoUke(2026, 45))
        self.assertEqual(IsoUke.fra_tekst("2026-45"), IsoUke(2026, 45))
        self.assertEqual(IsoUke(2026, 45).beskrivelse(), "uke 45 (2.–8. november 2026)")
        self.assertEqual(IsoUke(2026, 53).pluss(1), IsoUke(2027, 1))


class TestDatabase(unittest.TestCase):
    def test_lagre_er_idempotent_og_kan_leses_tilbake(self):
        db = koble_til(Path(tempfile.mkdtemp()) / "test.sqlite")
        m = meny("godtlevert")
        lagre_uke(db, "godtlevert", "Godtlevert", "2026-W45", m.retter)
        lagre_uke(db, "godtlevert", "Godtlevert", "2026-W45", m.retter)
        self.assertEqual(db.execute("SELECT COUNT(*) FROM meny").fetchone()[0], 150)
        self.assertEqual(db.execute("SELECT COUNT(*) FROM rett").fetchone()[0], 150)
        self.assertGreater(db.execute("SELECT COUNT(*) FROM ingrediens").fetchone()[0], 100)
        tilbake = retter_for_uke(db, "godtlevert", "2026-W45")
        lasagne = next(r for r in tilbake if r.navn.startswith("Lasagne med ferdiglaget"))
        self.assertEqual(lasagne.tillegg_for(4), 79.0)
        self.assertTrue(lasagne.allergener)
        self.assertIn("kcal", lasagne.naering)


if __name__ == "__main__":
    unittest.main()
