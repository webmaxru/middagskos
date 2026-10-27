import unittest

from middagskos.klassifisering import klassifiser
from middagskos.modell import Rett


def k(navn, ingredienser=(), kategori="", stikkord=()):
    return klassifiser(Rett("test", "1", navn, ingredienser=list(ingredienser), leverandor_kategori=kategori,
                            leverandor_stikkord=list(stikkord)))


class TestKlassifisering(unittest.TestCase):
    def test_protein_fra_navnet(self):
        self.assertEqual(k("Elgburger med tyttebær").hovedprotein, "vilt")
        self.assertEqual(k("Svinebiff i peppersaus").hovedprotein, "svin")
        self.assertEqual(k("Kremet biffgryte med ris").hovedprotein, "storfe")
        self.assertEqual(k("Fiskeboller i karrisaus toppet med reker").hovedprotein, "annen_fisk")
        self.assertEqual(k("Hjemmelaget fiskesuppe med laks").hovedprotein, "laks")
        self.assertEqual(k("Pasta med hvitløksmarinerte reker").hovedprotein, "reker")
        self.assertEqual(k("Stekt lyrfilet med rotgrønnsaker").hovedprotein, "annen_fisk")

    def test_leverandorkategori_som_reserve(self):
        self.assertEqual(k("Gresk middag med tzatziki", kategori="Storfe").hovedprotein, "storfe")
        self.assertEqual(k("Grønn gryte", kategori="Vegetar").hovedprotein, "vegetar")

    def test_kjottdeig_uten_dyreslag(self):
        r = k("Pad Horapa med kjøttdeig og chili")
        self.assertEqual(r.hovedprotein, "storfe")
        self.assertIn("antatt", r.protein_forklaring)
        self.assertIn("kjottdeig", r.stikkord)

    def test_laksefilet(self):
        self.assertIn("laksefilet", k("Laks med ovnsbakte poteter", ["laksefilet", "poteter"]).stikkord)
        self.assertNotIn("laksefilet", k("Pannestekte laksekaker med rotgrønnsaker").stikkord)
        self.assertNotIn("laksefilet", k("Hjemmelaget fiskesuppe med laks", ["laksefilet"]).stikkord)

    def test_panering(self):
        self.assertIn("panert", k("Sprøpanert sei med ris").stikkord)
        self.assertIn("panert", k("Hjemmelaget svineschnitzel").stikkord)
        # «panko» i ingredienslisten alene (topping/bindemiddel) er ikke panering
        self.assertNotIn("panert", k("Pasta med gremolata", ["panko", "linguine"]).stikkord)

    def test_tilbehor(self):
        self.assertEqual(k("Kylling med jasminris").tilbehor, ["ris"])
        self.assertIn("couscous", k("Laks med couscous").tilbehor)
        self.assertIn("bulgur", k("Kofte med bulgur").tilbehor)
        r = k("Mørbradbiff med søtpotetpuré")
        self.assertIn("søtpotet", r.tilbehor)
        self.assertNotIn("potet", r.tilbehor)
        self.assertNotIn("ris", k("Pris på pasta").tilbehor)

    def test_rettstyper(self):
        self.assertIn("pasta", k("Lasagne med bechamel").rettstyper)
        self.assertIn("karbonader", k("Gresk hakkebiff med poteter").rettstyper)
        self.assertIn("taco", k("Birria tacos med pulled pork").rettstyper)
        self.assertIn("kjottdeig", k("Klassisk kjøttdeiglasagne").stikkord)
        self.assertIn("kjottdeig", k("Storfeburger med pommes").stikkord)


if __name__ == "__main__":
    unittest.main()
