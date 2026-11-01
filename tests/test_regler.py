import unittest
from pathlib import Path

from middagskos.klassifisering import klassifiser
from middagskos.modell import Rett
from middagskos.regler import Regelsett, RegelFeil, harde_filtre, valider_valg, velg
from tests.hjelp import meny

EKSEMPEL = Path(__file__).resolve().parent.parent / "eksempler" / "regler.toml"


def rett(id_, navn, tillegg=0.0, ingredienser=(), kategori="", vurdering=None):
    return klassifiser(Rett("test", id_, navn, tillegg={4: tillegg}, porsjoner=[2, 4],
                            ingredienser=list(ingredienser), leverandor_kategori=kategori, vurdering=vurdering))


class TestRegelmotor(unittest.TestCase):
    def setUp(self):
        self.regler = Regelsett.fra_fil(EKSEMPEL)

    def test_eksempelfilen_lastes(self):
        self.assertEqual(self.regler.porsjoner, 4)
        self.assertEqual(self.regler.antall, 5)
        self.assertEqual(len(self.regler.krav), 2)

    def test_harde_filtre_med_grunner(self):
        retter = [
            rett("1", "Lasagne med ferdiglaget bolognese", tillegg=79),
            rett("2", "Vegetarlasagne med ruccola", kategori="Vegetar"),
            rett("3", "Sprøpanert sei med ris"),
            rett("4", "Laks med couscous og paprika", ingredienser=["laksefilet"]),
            rett("5", "Kremet kjøttdeiggryte med ris"),
            rett("6", "Gresk hakkebiff med poteter"),
        ]
        godkjente, forkastede = harde_filtre(retter, self.regler)
        grunner = {v.rett.id: " ".join(v.forkastet) for v in forkastede}
        self.assertIn("tillegg +79", grunner["1"])
        self.assertIn("vegetar", grunner["2"])
        self.assertIn("panering", grunner["3"])
        self.assertIn("couscous", grunner["4"])
        self.assertIn("kjøttdeig", grunner["5"])
        self.assertEqual([v.rett.id for v in godkjente], ["6"])

    def test_reserve_naar_laksefilet_mangler(self):
        retter = [rett("t", "Ovnsbakt torsk med poteter"), rett("r", "Pasta med reker"),
                  rett("b", "Biffgryte med ris"), rett("k", "Kylling med ris"), rett("e", "Elgburger med potetstaver")]
        res = velg(retter, self.regler)
        valgt = [v.rett.id for v in res.valgt]
        self.assertIn("t", valgt)  # torsk er første reserve
        torsk = next(v for v in res.valgt if v.rett.id == "t")
        self.assertIn("reserve 1", torsk.grunner[0])
        self.assertTrue(any("reserve" in a for a in res.advarsler))

    def test_torsk_bare_som_reserve(self):
        retter = [rett("l", "Laks med ovnsbakte poteter", ingredienser=["laksefilet"]), rett("t", "Ovnsbakt torsk med poteter"),
                  rett("b", "Biffgryte med ris")]
        res = velg(retter, self.regler)
        self.assertNotIn("t", [v.rett.id for v in res.valgt])
        torsk = next(v for v in res.ikke_valgt if v.rett.id == "t")
        self.assertIn("reserve", torsk.ikke_valgt)

    def test_svin_droppes_naar_storfe_finnes(self):
        retter = [rett("s", "Svinekoteletter med poteter"), rett("b1", "Biffgryte med ris"),
                  rett("b2", "Gresk hakkebiff med poteter"), rett("l", "Laks med poteter", ingredienser=["laksefilet"])]
        res = velg(retter, self.regler)
        svin = next(v for v in res.forkastet if v.rett.id == "s")
        self.assertIn("storfe", " ".join(svin.forkastet))

    def test_maks_en_pasta_og_krav_om_pasta(self):
        retter = [rett("p1", "Pasta bolognese med salat"), rett("p2", "Linguine med kylling"),
                  rett("l", "Laks med poteter", ingredienser=["laksefilet"]), rett("b", "Biffgryte med ris")]
        res = velg(retter, self.regler)
        pasta = [v for v in res.valgt if "pasta" in v.rett.rettstyper]
        self.assertEqual(len(pasta), 1)
        self.assertIn("én pasta hver uke", pasta[0].grunner[0])
        andre = next(v for v in res.ikke_valgt if v.rett.id in ("p1", "p2"))
        self.assertIn("maks én pasta", andre.ikke_valgt)

    def test_for_faa_retter_gir_advarsel(self):
        res = velg([rett("b", "Biffgryte med ris")], self.regler)
        self.assertEqual(len(res.valgt), 1)
        self.assertTrue(any("Fant bare" in a for a in res.advarsler))

    def test_deterministisk(self):
        m = meny("godtlevert")
        a = [v.rett.id for v in velg(m.retter, self.regler).valgt]
        b = [v.rett.id for v in velg(list(reversed(m.retter)), self.regler).valgt]
        self.assertEqual(a, b)

    def test_avslatt_kundevurdering_brukes_heller_ikke_ved_lik_poengsum(self):
        a = rett("a", "A kyllinggryte", vurdering=1)
        b = rett("b", "B kyllinggryte", vurdering=5)
        regler = Regelsett.fra_dict({"husholdning": {"antall_retter": 1},
                                     "innstillinger": {"vurdering_vekt": 0}})
        for retter in ([a, b], [b, a]):
            res = velg(retter, regler)
            self.assertEqual(res.valgt[0].rett.id, "a")
            self.assertFalse(any("kundevurdering" in g for g in res.valgt[0].grunner))
        regler.vurdering_vekt = 0.5
        self.assertEqual(velg([a, b], regler).valgt[0].rett.id, "b")

    def test_like_navn_sorteres_stabilt_uten_leverandorrekkefolge(self):
        a, b = rett("a", "Kyllinggryte"), rett("b", "Kyllinggryte")
        regler = Regelsett.fra_dict({"husholdning": {"antall_retter": 1},
                                     "innstillinger": {"vurdering_vekt": 0}})
        self.assertEqual(velg([a, b], regler).valgt[0].rett.id, "a")
        self.assertEqual(velg([b, a], regler).valgt[0].rett.id, "a")

    def test_uke45_godtlevert_eksempel(self):
        res = velg(meny("godtlevert").retter, self.regler, leverandor="godtlevert", uke="2026-W45")
        navn = [v.rett.navn for v in res.valgt]
        self.assertEqual(len(navn), 5)
        self.assertTrue(navn[0].startswith("Laks med ovnsbakte poteter"))
        for v in res.valgt:
            self.assertEqual(v.rett.tillegg_for(4), 0.0)
            self.assertNotEqual(v.rett.hovedprotein, "vegetar")
            self.assertNotIn("panert", v.rett.stikkord)
        self.assertEqual(sum("pasta" in v.rett.rettstyper for v in res.valgt), 1)
        self.assertEqual(valider_valg([v.rett.id for v in res.valgt], meny("godtlevert").retter, self.regler), [])

    def test_valider_valg_avviser_oppdiktet_og_tillegg(self):
        m = meny("godtlevert")
        lasagne = next(r for r in m.retter if r.navn.startswith("Lasagne med ferdiglaget"))
        feil = valider_valg(["GL-999999", lasagne.id], m.retter, self.regler)
        self.assertEqual(len(feil), 2)
        self.assertIn("finnes ikke", feil[0])
        self.assertIn("+79", feil[1])

    def test_kostholdsfiltre(self):
        r = Regelsett.fra_dict({"filter": {"maks_tillegg_kr": 0},
                                "forkast": [{"kcal_over": 700, "grunn": "for mye energi"},
                                            {"allergen": ["Hvete"], "grunn": "glutenfri"}]})
        a = rett("a", "Biffgryte med ris"); a.naering = {"kcal": 800}
        b = rett("b", "Kylling med ris"); b.allergener = ["Hvete"]
        c = rett("c", "Laks med poteter"); c.naering = {"kcal": 600}
        godkjente, forkastede = harde_filtre([a, b, c], r)
        self.assertEqual([v.rett.id for v in godkjente], ["c"])

    def test_ukjent_noekkel_gir_feil(self):
        with self.assertRaises(RegelFeil):
            Regelsett.fra_dict({"forkast": [{"proteinn": ["svin"]}]})


if __name__ == "__main__":
    unittest.main()
