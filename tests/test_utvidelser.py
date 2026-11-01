"""Tester for leverandørregister, «alle»-robusthet, små menyer, kosthold, Matvaretabellen og historikk."""

from __future__ import annotations

import contextlib
import io
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from middagskos import bibliotek
from middagskos.cli import main
from middagskos.database import dekning, koble_til, lagre_uke, oppdater, retter_for_uke, uker_mellom
from middagskos.leverandorer import LEVERANDORER
from middagskos.leverandorer.base import Leverandor, Ukemeny
from middagskos.leverandorer.godtlevert import Godtlevert
from middagskos.leverandorer.hellofresh import tolk_oppskrift
from middagskos.matvaretabellen import ALIAS, Matvaretabell, beregn_for_rett, standard_tabell
from middagskos.modell import Rett
from middagskos.nett import HoefligKlient, Hurtigbuffer
from middagskos.regler import RegelFeil, Regelsett, velg
from middagskos.uker import IsoUke
from tests.hjelp import FIXTURER, buffer_med_fixturer, les_fixtur, meny

ROT = Path(__file__).resolve().parent.parent


def kjor(*argv):
    ut, feil = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(ut), contextlib.redirect_stderr(feil):
        kode = main(list(argv))
    return kode, ut.getvalue(), feil.getvalue()


def rett(id_="X-1", **kw) -> Rett:
    standard = dict(leverandor="test", id=id_, navn=f"Rett {id_}", hovedprotein="storfe", tillegg={0: 0.0},
                    porsjoner=[4])
    standard.update(kw)
    return Rett(**standard)


class TestRegister(unittest.TestCase):
    def test_alle_tre_leverandorer_er_registrert(self):
        self.assertEqual(set(LEVERANDORER), {"godtlevert", "hellofresh", "oda"})

    def test_stabile_symboler(self):
        for navn in ("oppdater", "hent_meny", "EKSEMPEL_REGLER"):
            self.assertTrue(hasattr(bibliotek, navn), navn)
        from middagskos.ki import ki_velg  # noqa: F401
        from middagskos.partnerlenker import Partnerlenker
        from middagskos.utdata import som_dict  # noqa: F401
        self.assertTrue(callable(Partnerlenker.last))

    def test_fra_dict_taaler_ukjente_og_manglende_felt(self):
        r = rett(naering={"kcal": 500.0})
        d = r.til_dict()
        d["felt_fra_fremtiden"] = 1
        self.assertEqual(Rett.fra_dict(d), r)
        gammel = {k: v for k, v in r.til_dict().items() if k not in ("ingrediens_mengder", "allergener_kjent")}
        self.assertEqual(Rett.fra_dict(gammel).ingrediens_mengder, [])


class TestAlleOgSmaaMenyer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.buffer = buffer_med_fixturer()
        cls.felles = ["--buffer", str(cls.buffer.katalog), "--frakoblet", "--ttl", "1000000", "-u", "2026-W45"]

    def test_alle_hopper_over_leverandor_som_feiler(self):
        # Oda har ingen buffer i testene → frakoblet klient feiler → skal hoppes over med advarsel.
        kode, ut, feil = kjor("velg", *self.felles, "-r", str(ROT / "eksempler/regler.toml"), "-f", "json")
        self.assertEqual(kode, 0, feil)
        self.assertIn("Advarsel: hopper over Oda", feil)
        lev = {d["leverandor"] for d in json.loads(ut)["per_leverandor"]}
        self.assertEqual(lev, {"godtlevert", "hellofresh"})

    def test_alle_hopper_over_tom_meny(self):
        tom = Ukemeny("oda", IsoUke(2026, 45), [], merknader=[])
        with mock.patch("middagskos.leverandorer.oda.Oda.ukemeny", return_value=tom):
            kode, _, feil = kjor("meny", *self.felles)
        self.assertEqual(kode, 0)
        self.assertIn("Oda – menyen for 2026-W45 er tom", feil)

    def test_en_bestemt_leverandor_som_feiler_gir_feil(self):
        kode, _, feil = kjor("velg", *self.felles, "-l", "oda", "-r", str(ROT / "eksempler/regler.toml"))
        self.assertNotEqual(kode, 0)

    def test_oda_med_fire_tips_sier_fra(self):
        from tests.test_oda import UKE, adapter_med_buffer

        fire_tips = adapter_med_buffer().ukemeny(UKE)
        with mock.patch("middagskos.leverandorer.oda.Oda.ukemeny", return_value=fire_tips):
            kode, ut, _ = kjor("velg", *self.felles, "-l", "oda", "-r", str(ROT / "eksempler/regler.toml"))
        self.assertIn("Oda har bare 4 retter denne uken – du ønsket 5", ut)
        self.assertEqual(kode, 2)  # bare én leverandør, og den kan ikke gi fem

    def test_motoren_velger_det_som_passer_fra_liten_meny(self):
        regler = Regelsett.fra_dict({"husholdning": {"antall_retter": 5}})
        res = velg([rett("A"), rett("B"), rett("C")], regler)
        self.assertEqual(len(res.valgt), 3)
        self.assertTrue(any("Fant bare 3" in a for a in res.advarsler))


class TestKosthold(unittest.TestCase):
    def setUp(self):
        self.retter = [
            rett("lett", naering={"kcal": 450, "protein": 35, "karbohydrater": 20}, allergener=[],
                 allergener_kjent=True, hovedprotein="laks"),
            rett("tung", naering={"kcal": 900, "protein": 30, "karbohydrater": 90}, allergener=["Hvete", "Melk"],
                 allergener_kjent=True),
            rett("ukjent", naering={}, allergener=[], allergener_kjent=False),
            rett("kylling", naering={"kcal": 500, "protein": 40, "karbohydrater": 25}, allergener=["Laktose"],
                 allergener_kjent=True, hovedprotein="kylling"),
        ]

    def valgt(self, kosthold):
        regler = Regelsett.fra_dict({"husholdning": {"antall_retter": 4}, "kosthold": kosthold})
        return {v.rett.id for v in velg(self.retter, regler).valgt}

    def test_maks_kcal_og_ukjent_forkastes(self):
        self.assertEqual(self.valgt({"maks_kcal": 600}), {"lett", "kylling"})

    def test_godta_ukjent(self):
        self.assertEqual(self.valgt({"maks_kcal": 600, "godta_ukjent": True}), {"lett", "kylling", "ukjent"})

    def test_min_protein_og_lavkarbo(self):
        self.assertEqual(self.valgt({"min_protein": 38}), {"kylling"})
        self.assertEqual(self.valgt({"lavkarbo": True}), {"lett", "kylling"})
        self.assertEqual(self.valgt({"lavkarbo": 22}), {"lett"})

    def test_glutenfri_laktosefri(self):
        self.assertEqual(self.valgt({"glutenfri": True}), {"lett", "kylling"})
        self.assertEqual(self.valgt({"laktosefri": True}), {"lett"})

    def test_pescetariansk(self):
        self.assertEqual(self.valgt({"pescetariansk": True}), {"lett"})

    def test_forklaring_og_ukjent_nokkel(self):
        regler = Regelsett.fra_dict({"kosthold": {"maks_kcal": 600}})
        res = velg(self.retter, regler)
        tung = next(v for v in res.forkastet if v.rett.id == "tung")
        self.assertIn("over 600 kcal per porsjon (kosthold)", tung.forkastet)
        with self.assertRaises(RegelFeil):
            Regelsett.fra_dict({"kosthold": {"vegansk": True}})

    def test_kosthold_paa_ekte_godtlevert_meny(self):
        retter = meny("godtlevert").retter
        regler = Regelsett.fra_dict({"husholdning": {"antall_retter": 5}, "kosthold": {"maks_kcal": 650,
                                                                                        "glutenfri": True}})
        res = velg(retter, regler)
        self.assertEqual(len(res.valgt), 5)
        for v in res.valgt:
            self.assertLessEqual(v.rett.naering["kcal"], 650)
            self.assertFalse({"hvete", "gluten"} & {a.lower() for a in v.rett.allergener})


class TestMatvaretabellen(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tabell = standard_tabell()

    def test_datafila_og_synonymene_finnes(self):
        self.assertIsNotNone(self.tabell)
        self.assertGreater(len(self.tabell.etter_navn), 2000)
        mangler = [v for v in ALIAS.values() if v not in self.tabell.etter_navn]
        self.assertEqual(mangler, [])

    def test_matching(self):
        self.assertEqual(self.tabell.finn("Kyllinglårfilet").navn, "Kylling, lår (overlår og lårklubbe), uten skinn, rå")
        self.assertEqual(self.tabell.finn("basmatiris").navn, "Ris, polert, basmatiris, tørr")
        self.assertEqual(self.tabell.finn("Hvitløk").navn, "Hvitløk, rå")
        self.assertIsNone(self.tabell.finn("Kjøkkensjefens hemmelige blanding"))

    def test_beregning_per_porsjon(self):
        mengder = [
            {"navn": "Laks", "mengde": 600, "enhet": "gram", "porsjoner": 4},
            {"navn": "Basmatiris", "mengde": 3, "enhet": "dl", "porsjoner": 4},
            {"navn": "Brokkoli", "mengde": 1, "enhet": "stk", "porsjoner": 4},
            {"navn": "olje", "mengde": 0, "enhet": "ss", "porsjoner": 4},
            {"navn": "salt", "mengde": 0, "enhet": "ts", "porsjoner": 4},
        ]
        b = self.tabell.beregn(mengder)
        self.assertTrue(b.godkjent)
        self.assertEqual(b.dekning, 1.0)
        self.assertTrue(400 < b.naering["kcal"] < 800, b.naering)
        self.assertTrue(25 < b.naering["protein"] < 45, b.naering)
        olje = next(l for l in b.linjer if l.navn == "olje")
        self.assertIn("antatt stekefett", olje.grunn)

    def test_manglende_hovedingrediens_gir_ingen_verdi(self):
        b = self.tabell.beregn([
            {"navn": "Ferdig fiskesuppe fra leverandøren", "mengde": 1400, "enhet": "g", "porsjoner": 4},
            {"navn": "Gulrot", "mengde": 300, "enhet": "g", "porsjoner": 4},
            {"navn": "Sitron", "mengde": 1, "enhet": "stk", "porsjoner": 4},
            {"navn": "Sukker", "mengde": 1, "enhet": "ts", "porsjoner": 4},
        ])
        self.assertGreaterEqual(b.dekning, 0.6)
        self.assertFalse(b.godkjent)  # 1400 g mangler → dekning etter vekt for lav

    def test_beregn_for_rett_overskriver_aldri_leverandor(self):
        r = rett(naering={"kcal": 1.0}, naering_kilde="fra leverandør",
                 ingrediens_mengder=[{"navn": "Laks", "mengde": 600, "enhet": "g", "porsjoner": 4}])
        self.assertIsNone(beregn_for_rett(r, self.tabell))
        self.assertEqual(r.naering, {"kcal": 1.0})
        r2 = rett(ingrediens_mengder=[{"navn": "Laks", "mengde": 600, "enhet": "g", "porsjoner": 4}])
        beregn_for_rett(r2, self.tabell)
        self.assertEqual(r2.naering_kilde, "beregnet")
        self.assertAlmostEqual(r2.naering["protein"], 600 / 4 * self.tabell.finn("laks").per_100g["protein"] / 100,
                               places=0)

    def test_oda_retter_faar_beregnet_naering(self):
        # ukemeny() beregner næring automatisk for retter uten leverandørdata.
        from tests.test_oda import UKE, adapter_med_buffer

        retter = adapter_med_buffer().ukemeny(UKE).retter
        self.assertTrue(all(r.ingrediens_mengder for r in retter))
        beregnet = [r for r in retter if r.naering_kilde == "beregnet"]
        self.assertGreaterEqual(len(beregnet), 1)
        for r in beregnet:
            self.assertTrue(0.6 <= r.naering_dekning <= 1.0)
            self.assertTrue(200 < r.naering["kcal"] < 1500, (r.navn, r.naering))


class TestAdapterdata(unittest.TestCase):
    def test_godtlevert_full_naering_og_mengder(self):
        raa = {"meny": {"pickAndMix": [{"productId": "p", "product": {"variations": []}, "recipes": [{
            "recipeId": 1, "recipeName": "Laks med ris",
            "portions": [{"size": 4, "energyKcal": 600, "nutritionFacts": {"recipeNutritionPerPortion": {
                "protein": 35.5, "carbs": 50.1, "fat": 25.2, "carbsFiber": 4.4, "salt": 1.9}}}]}]}]},
            "ingredienser": {"recipesByIds": [{"recipeId": 1, "instructions": {"portions": [{
                "size": "4", "allergies": [{"name": "Fisk", "showAllergy": True, "hasTraceOf": False},
                                          {"name": "Sesamfrø", "showAllergy": True, "hasTraceOf": True}],
                "ingredientSections": [{"ingredients": [
                    {"name": "laksefilet", "amount": "600", "ingredientAmountType": "g", "isBasis": False}]}]}]}}]}}
        r = Godtlevert(buffer=Hurtigbuffer(Path(tempfile.mkdtemp())), klient=HoefligKlient(frakoblet=True)) \
            .tolk(raa, IsoUke(2026, 45)).retter[0]
        self.assertEqual(r.naering, {"kcal": 600.0, "protein": 35.5, "karbohydrater": 50.1, "fett": 25.2,
                                     "fiber": 4.4, "salt": 1.9})
        self.assertEqual(r.allergener, ["Fisk"])
        self.assertTrue(r.allergener_kjent)
        self.assertEqual(r.ingrediens_mengder[0]["mengde"], 600.0)

    def test_hellofresh_oppskriftsdetaljer(self):
        data = les_fixtur("hellofresh/oppskrift_66a0b388180815c793279a88.json.gz")
        r = rett("HF-66a0b388180815c793279a88", leverandor="hellofresh",
                 merknader=["ingredienser ikke publisert ennå – klassifisert ut fra navnet"])
        tolk_oppskrift(r, data)
        self.assertTrue(r.allergener_kjent)
        self.assertIn("Fisk", r.allergener)
        self.assertNotIn("Peanøtter", r.allergener)  # bare «spor av»
        self.assertTrue(r.ingrediens_mengder)
        self.assertEqual(r.ingrediens_mengder[0]["porsjoner"], 4)
        self.assertEqual(r.merknader, [])

    def test_oda_mengder_og_beregnet_naering(self):
        from tests.test_oda import UKE, adapter_med_buffer

        retter = adapter_med_buffer().ukemeny(UKE).retter
        hoisin = next(r for r in retter if r.navn == "Rask hoisinkylling")
        kylling = next(m for m in hoisin.ingrediens_mengder if m["navn"].startswith("Kyllingfilet"))
        self.assertEqual((kylling["mengde"], kylling["enhet"], kylling["porsjoner"]), (600.0, "g", 4))
        beregn_for_rett(hoisin, standard_tabell())
        self.assertEqual(hoisin.naering_kilde, "beregnet")
        self.assertTrue(350 < hoisin.naering["kcal"] < 900, hoisin.naering)


class FalskLeverandor(Leverandor):
    navn = "godtlevert"
    visningsnavn = "Godtlevert"
    tidligste_uke = "2024-W50"

    def __init__(self, *a, **kw):
        self.kall = []

    def ukemeny(self, uke):
        self.kall.append(str(uke))
        if str(uke) == "2024-W52":
            return Ukemeny(self.navn, uke, [])
        return Ukemeny(self.navn, uke, [rett(f"GL-{uke.uke}", leverandor="godtlevert", uke=str(uke),
                                             ingrediens_mengder=[{"navn": "Laks", "mengde": 600, "enhet": "g",
                                                                  "porsjoner": 4}])])


class TestHistorikk(unittest.TestCase):
    def test_uker_mellom(self):
        self.assertEqual([str(u) for u in uker_mellom(IsoUke(2025, 51), IsoUke(2026, 2))],
                         ["2025-W51", "2025-W52", "2026-W01", "2026-W02"])

    def test_historikk_er_idempotent_og_beregner_naering(self):
        db = str(Path(tempfile.mkdtemp()) / "t.sqlite")
        falsk = FalskLeverandor()
        with mock.patch("middagskos.database.hent_leverandor", return_value=falsk):
            r1 = oppdater(db, leverandorer=["godtlevert"], fra_uke="2025-W03", antall_uker=1, historikk=True,
                          logg=None)
            antall_kall = len(falsk.kall)
            r2 = oppdater(db, leverandorer=["godtlevert"], fra_uke="2025-W03", antall_uker=1, historikk=True,
                          logg=None)
        self.assertEqual(antall_kall, 6)  # 2024-W50 … 2025-W02 (5 uker) + én kommende
        self.assertEqual(len(falsk.kall) - antall_kall, 1)  # andre kjøring: bare den kommende uken
        self.assertIn({"leverandor": "godtlevert", "uke": "historikk", "status": "finnes allerede", "antall": 5},
                      r2["uker"])
        con = koble_til(db)
        self.assertEqual(con.execute("SELECT status FROM uke WHERE uke='2024-W52'").fetchone()[0], "tom")
        lest = retter_for_uke(con, "godtlevert", "2025-W01")[0]
        self.assertEqual(lest.naering_kilde, "beregnet")
        self.assertEqual(lest.ingrediens_mengder[0]["mengde"], 600)
        tall = dekning(con)["godtlevert"]
        self.assertEqual(tall["naering_beregnet"], tall["retter"])
        self.assertTrue(any(u.get("beregnet_naering") for u in r1["uker"]))

    def test_maks_uker_tar_nyeste_forst(self):
        db = str(Path(tempfile.mkdtemp()) / "t.sqlite")
        falsk = FalskLeverandor()
        with mock.patch("middagskos.database.hent_leverandor", return_value=falsk):
            oppdater(db, leverandorer=["godtlevert"], fra_uke="2025-W03", antall_uker=0, historikk=True,
                     maks_uker=2, logg=None)
        self.assertEqual(falsk.kall, ["2025-W01", "2025-W02"])

    def test_gammel_database_migreres(self):
        sti = Path(tempfile.mkdtemp()) / "gammel.sqlite"
        con = sqlite3.connect(sti)
        con.executescript("""
            CREATE TABLE uke (leverandor_id TEXT NOT NULL, uke TEXT NOT NULL, antall_retter INTEGER NOT NULL,
                              hentet TEXT NOT NULL, PRIMARY KEY (leverandor_id, uke));
            CREATE TABLE naeringsinnhold (rett_id TEXT PRIMARY KEY, kcal REAL, protein REAL, fett REAL,
                              karbohydrater REAL, fiber REAL, salt REAL, kilde TEXT);
        """)
        con.close()
        con = koble_til(sti)
        kolonner = {r[1] for r in con.execute("PRAGMA table_info(uke)")}
        self.assertIn("status", kolonner)
        self.assertIn("dekning", {r[1] for r in con.execute("PRAGMA table_info(naeringsinnhold)")})

    def test_beregning_overskriver_ikke_leverandortall_i_databasen(self):
        con = koble_til(Path(tempfile.mkdtemp()) / "t.sqlite")
        lagre_uke(con, "test", "Test", "2026-W01", [rett(naering={"kcal": 500.0}, naering_kilde="fra leverandør")])
        lagre_uke(con, "test", "Test", "2026-W02", [rett(naering={"kcal": 1.0}, naering_kilde="beregnet")])
        self.assertEqual(con.execute("SELECT kcal, kilde FROM naeringsinnhold").fetchone(), (500.0, "fra leverandør"))


if __name__ == "__main__":
    unittest.main()
