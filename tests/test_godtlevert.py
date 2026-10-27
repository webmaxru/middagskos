import unittest

from middagskos.leverandorer.godtlevert import Godtlevert, slug
from tests.hjelp import UKE45, les_fixtur, meny

# Rettene husholdningen faktisk så og bestilte i uke 45 (limt inn fra Godtlevert 27.10.2026).
SETT_PAA_MENYEN = [
    "Elgburger med rørte tyttebær og bløtstekt løk, steinsoppmajones og potetstaver",
    "Hjemmelaget fiskesuppe med laks, dill og grove bagetter",
    "Koreanske kyllingvingeklubber i spicy ingefærsaus med jasminris og mango- og pak choysalat",
    "Indisk wrap med butter chicken, kålsalat og tomatraita",
    "Ferdiglaget pasta bolognese med frisk salat og revet ost",
    "Lasagne med ferdiglaget bolognese- og bechamelsaus",
]
# Retter som husholdningen sa de ikke så – men som står i den samme ukemenyen (se docs/UKEMENY.md).
I_DATA_MEN_IKKE_SETT = ["Biffsnadder med mørbrad", "Kremet pasta linguine med biffstrimler",
                        "Bakt potet med mørbrad", "Pannebiff"]
UKE45_BESTILT = [
    "Koreanske kyllingvingeklubber", "Elgburger", "Hjemmelaget fiskesuppe med laks",
    "Indisk wrap med butter chicken", "Ferdiglaget pasta bolognese",
]


class TestGodtlevert(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.meny = meny("godtlevert")

    def finn(self, navn):
        treff = [r for r in self.meny.retter if r.navn.startswith(navn)]
        self.assertTrue(treff, f"fant ikke {navn}")
        return treff[0]

    def test_antall_retter_som_paa_nettsiden(self):
        # Den offentlige /menyen viste «Alle 150» for uke 45 (sjekket i nettleser 27.10.2026).
        self.assertEqual(len(self.meny.retter), 150)
        self.assertEqual(self.meny.uke, UKE45)

    def test_rettene_husholdningen_saa_finnes(self):
        for navn in SETT_PAA_MENYEN:
            self.finn(navn)

    def test_samme_ukemeny_inneholder_ogsaa_de_omstridte_rettene(self):
        for navn in I_DATA_MEN_IKKE_SETT:
            self.finn(navn)

    def test_lasagne_har_tillegg_per_porsjonsstorrelse(self):
        lasagne = self.finn("Lasagne med ferdiglaget")
        self.assertEqual(lasagne.tillegg_for(4), 79.0)
        self.assertEqual(lasagne.tillegg_for(2), 39.0)
        self.assertEqual(lasagne.tillegg_for(3), 0.0)

    def test_bestilt_uke45_er_uten_tillegg_for_fire(self):
        for navn in UKE45_BESTILT:
            self.assertEqual(self.finn(navn).tillegg_for(4), 0.0, navn)

    def test_retter_som_tidligere_ble_feil_omtalt_som_uten_tillegg(self):
        self.assertEqual(self.finn("Wok med marinerte storfestrimler").tillegg_for(4), 79.0)
        self.assertEqual(self.finn("Mørbradbiff").tillegg_for(4), 129.0)
        self.assertEqual(self.finn("Biffsnadder med mørbrad").tillegg_for(4), 79.0)
        self.assertEqual(self.finn("Bakt potet med mørbrad").tillegg_for(4), 79.0)

    def test_toppnivaa_pris_er_villedende_null(self):
        raa = les_fixtur("godtlevert_2026-W45.json.gz")
        produkt = next(p for p in raa["meny"]["pickAndMix"]
                       if p["recipes"] and p["recipes"][0]["recipeName"].startswith("Lasagne med ferdiglaget"))
        attributter = {a["name"]: a["value"] for v in produkt["product"]["variations"] for a in v["attributes"]
                       if v["name"].endswith("_4")}
        self.assertEqual(attributter.get("price"), "0")

    def test_klassifisering_og_ingredienser(self):
        elg = self.finn("Elgburger")
        self.assertEqual(elg.hovedprotein, "vilt")
        self.assertIn("burger", elg.rettstyper)
        self.assertIn("inneholder_svin", elg.stikkord)
        self.assertIn("potet", elg.tilbehor)
        self.assertTrue(elg.ingredienser)
        self.assertIn("Egg", elg.allergener)
        self.assertIn("kcal", elg.naering)
        laks = self.finn("Laks med ovnsbakte poteter")
        self.assertIn("laksefilet", laks.stikkord)
        suppe = self.finn("Hjemmelaget fiskesuppe med laks")
        self.assertEqual(suppe.hovedprotein, "laks")
        self.assertNotIn("laksefilet", suppe.stikkord)

    def test_lenke_og_slug(self):
        self.assertEqual(slug("Tabbouleh med couscous, falafler og bakte beter med røkt chili"),
                         "tabbouleh-med-couscous-falafler-og-bakte-beter-med-rokt-chili")
        elg = self.finn("Elgburger")
        self.assertTrue(elg.lenke.startswith("https://www.godtlevert.no/oppskrift/"))
        self.assertEqual(elg.porsjoner, [2, 3, 4, 5, 6])

    def test_tom_uke_gir_ingen_retter(self):
        lev = Godtlevert.__new__(Godtlevert)
        tom = lev.tolk({"meny": {"pickAndMix": [{"productId": "x", "recipes": [], "product": {}}]},
                        "ingredienser": {}}, UKE45)
        self.assertEqual(tom.retter, [])


if __name__ == "__main__":
    unittest.main()
