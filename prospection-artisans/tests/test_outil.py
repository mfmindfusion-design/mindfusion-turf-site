import csv, io, json, tempfile, unittest, urllib.error
from unittest import mock
from pathlib import Path

from prospection import base, classement, maquette, sources, textes

RACINE = Path(__file__).resolve().parent.parent


def repond(etat):
    return lambda url: etat


class Classement(unittest.TestCase):
    def test_sans_appel_reseau(self):
        def interdit(url):
            raise AssertionError("aucune requête attendue : " + url)
        cas = {
            "": "aucun_site",
            "   ": "aucun_site",
            "https://www.facebook.com/dupont": "reseau_social_seulement",
            "instagram.com/dupont": "reseau_social_seulement",
            "https://linktr.ee/dupont": "reseau_social_seulement",
            "https://www.pagesjaunes.fr/pros/123": "reseau_social_seulement",
            "https://www.planity.com/dupont": "reseau_social_seulement",
            "https://sites.google.com/view/dupont": "reseau_social_seulement",
            "https://maps.google.com/?cid=42": "aucun_site",
        }
        for url, attendu in cas.items():
            self.assertEqual(classement.classer(url, interdit)[0], attendu, url)

    def test_domaine_propre(self):
        self.assertEqual(classement.classer("https://dupont.fr", repond("repond"))[0], "vrai_site")
        self.assertEqual(classement.classer("dupont.fr", repond("mort"))[0], "site_mort")

    def test_dans_le_doute_on_ecarte(self):
        classe, note = classement.classer("dupont.fr", repond("inconnu"))
        self.assertEqual(classe, "vrai_site")
        self.assertIn("vérifier", note)

    def test_adresses_jamais_visitees(self):
        for url in ("http://127.0.0.1/x", "http://localhost:8000", "https://maps.google.com/x",
                    "https://www.google.com/maps/place/x", "file:///etc/passwd"):
            self.assertFalse(classement.visitable(url), url)


def fiche(**k):
    f = dict(nom="Toitures Martin", metier="couvreur", ville="Bordeaux", telephone="05 36 49 00 01",
             adresse="1 rue des Lilas, 33000 Bordeaux", classe="aucun_site", note=None, nb_avis=None,
             exemple=0)
    f.update(k)
    return f


REGLAGES = dict(nom="Michel Exemple", entreprise="Studio Test", telephone="06 39 98 00 00",
                email="moi@exemple.fr", prix="", mensuel="0", url_base="")


class Textes(unittest.TestCase):
    def setUp(self):
        self.metiers = maquette.charger_metiers()

    def t(self, f=None, r=None):
        return textes.textes_contact(f or fiche(), r or REGLAGES, self.metiers, 7)

    def test_sms_court_identite_et_stop(self):
        sms = self.t(fiche(nom="Entreprise " + "très " * 40 + "longue"))["sms"]
        self.assertLess(len(sms), 300)
        for attendu in ("Michel Exemple", "STOP", "maquette", "06 39 98 00 00"):
            self.assertIn(attendu, sms)

    def test_prix_seulement_si_rempli(self):
        self.assertNotIn("€", json.dumps(self.t(), ensure_ascii=False))
        avec = self.t(r=dict(REGLAGES, prix="200"))
        for cle in ("sms", "mail_corps", "appel"):
            self.assertIn("200 €", avec[cle], cle)

    def test_formule_selon_la_classe(self):
        self.assertIn("ne répond pas", self.t(fiche(classe="site_mort"))["sms"])
        self.assertIn("réseau social ou un annuaire", self.t(fiche(classe="reseau_social_seulement"))["mail_corps"])

    def test_mail(self):
        t = self.t()
        self.assertIn("toiture", t["mail_objet"].lower())
        self.assertIn("maquette", t["mail_corps"].lower())
        self.assertIn("STOP", t["mail_corps"])
        self.assertIn("[lien de la maquette]", t["mail_corps"])
        self.assertIn("https://x.fr/m/7/", self.t(r=dict(REGLAGES, url_base="https://x.fr/m/"))["mail_corps"])

    def test_jamais_de_promesse(self):
        tout = json.dumps(self.t(r=dict(REGLAGES, prix="200")), ensure_ascii=False).lower()
        for interdit in ("gagner des clients", "par jour", "en ligne depuis"):
            self.assertNotIn(interdit, tout)


class Maquette(unittest.TestCase):
    def test_cinq_metiers(self):
        m = maquette.charger_metiers()
        for cle in ("couvreur", "plombier", "electricien", "menuisier", "paysagiste"):
            self.assertEqual(len(m[cle]["services"]), 4)
            for champ in ("titre", "accroche", "zone", "cherche"):
                self.assertTrue(m[cle][champ])

    def test_contenu(self):
        h = maquette.page(fiche(), maquette.charger_metiers())
        for attendu in ("Maquette, non publiée", "Toitures Martin", "Bordeaux", 'href="tel:0536490001"',
                        "Devis gratuit", "Ceci est une maquette", "toiture", 'name="viewport"'):
            self.assertIn(attendu, h)
        for interdit in ("Note Google", "★", "SIRET", "action=", "http://", "https://"):
            self.assertNotIn(interdit, h)

    def test_note_et_infos_manquantes(self):
        m = maquette.charger_metiers()
        self.assertIn("Note Google : 4,6/5 sur 38 avis", maquette.page(fiche(note=4.6, nb_avis=38), m))
        h = maquette.page(fiche(telephone="", ville=""), m)
        self.assertIn("À compléter avec vous", h)
        self.assertNotIn("tel:", h)

    def test_echappement(self):
        h = maquette.page(fiche(nom="<script>x</script>"), maquette.charger_metiers())
        self.assertNotIn("<script>x", h)


class Sources(unittest.TestCase):
    def test_csv_francais(self):
        texte = ("nom;adresse;téléphone;site;note;nombre d'avis;catégorie;url de la fiche;latitude;longitude\n"
                 "Toit 33;3 rue A, 33700 Mérignac;+33 5 36 49 00 02;;4,6;38;Couvreur;https://maps.google.com/?cid=1;44.8;-0.6\n")
        fiches, ignorees = sources.lire_csv(texte, "couvreur", "Bordeaux", 60)
        f = fiches[0]
        self.assertEqual((f["nom"], f["ville"], f["note"], f["nb_avis"]), ("Toit 33", "Mérignac", 4.6, 38))
        self.assertEqual(f["telephone"], "05 36 49 00 02")
        self.assertEqual(ignorees, 0)

    def test_csv_outscraper_anglais_et_plafond(self):
        s = io.StringIO()
        w = csv.writer(s)
        w.writerow(["name", "full_address", "phone", "site", "rating", "reviews", "location_link"])
        for i in range(75):
            w.writerow([f"A{i}", "", "", "", "", "", f"u{i}"])
        fiches, ignorees = sources.lire_csv(s.getvalue(), "plombier", "Lyon", 500)
        self.assertEqual((len(fiches), ignorees, fiches[0]["ville"]), (60, 15, "Lyon"))

    def test_csv_sans_colonne_nom(self):
        with self.assertRaises(ValueError):
            sources.lire_csv("a,b\n1,2\n", "plombier", "Lyon", 60)

    def test_google_plafond_pages_et_rayon(self):
        appels = []
        def faux(corps, masque, cle):
            appels.append(corps)
            if masque == "places.location":
                return {"places": [{"location": {"latitude": 44.84, "longitude": -0.58}}]}
            lieux = [{"id": f"p{len(appels)}-{i}", "displayName": {"text": "X"},
                      "location": {"latitude": 44.84, "longitude": -0.58}} for i in range(19)]
            lieux.append({"id": f"loin{len(appels)}", "displayName": {"text": "Loin"},
                          "location": {"latitude": 45.9, "longitude": -0.58}})
            return {"places": lieux, "nextPageToken": "suite"}
        fiches = sources.chercher_google("couvreur", "Bordeaux", 15, 500, "cle", faux)
        self.assertEqual(len(appels), 4)  # 1 pour la ville, 3 pages au plus
        self.assertEqual(len(fiches), 57)
        self.assertNotIn("Loin", [f["nom"] for f in fiches])
        self.assertIn("locationRestriction", appels[1])

    def test_estimation(self):
        self.assertEqual(sources.estimer(60)["appels"], 4)
        self.assertEqual(sources.estimer(20)["appels"], 2)


class Base(unittest.TestCase):
    def test_exemples_remplaces_et_statut_conserve(self):
        with tempfile.TemporaryDirectory() as d:
            b = base.Base(Path(d) / "x.sqlite")
            b.ajouter([dict(fiche(exemple=1), cle="ex1")])
            vraie = dict(fiche(nom="Vrai"), cle="place:1")
            b.ajouter([vraie])
            self.assertEqual([f["nom"] for f in b.liste()], ["Vrai"])
            b.statut(b.liste()[0]["id"], "rappel")
            b.ajouter([vraie])
            self.assertEqual([(f["nom"], f["statut"]) for f in b.liste()], [("Vrai", "rappel")])
            with self.assertRaises(ValueError):
                b.statut(1, "n'importe quoi")

    def test_exemples_fournis(self):
        ex = json.loads((RACINE / "data/exemples.json").read_text(encoding="utf-8"))
        self.assertEqual(len(ex), 8)
        self.assertEqual(sum(e["metier"] == "couvreur" for e in ex), 3)
        self.assertTrue(all("exemple" in e["nom"].lower() for e in ex))


class VerificationDeSite(unittest.TestCase):
    def etat(self, erreur, internet=True):
        ouvreur = mock.Mock()
        ouvreur.open.side_effect = erreur
        with mock.patch("urllib.request.build_opener", return_value=ouvreur), \
                mock.patch.object(classement, "_internet_marche", return_value=internet):
            return classement.etat_site("dupont.fr")

    def test_reponses(self):
        def http(code):
            return urllib.error.HTTPError("u", code, "x", {}, None)
        self.assertEqual(self.etat(http(404)), "mort")
        self.assertEqual(self.etat(http(503)), "mort")
        self.assertEqual(self.etat(http(403)), "repond")
        self.assertEqual(self.etat(urllib.error.URLError("Name or service not known")), "mort")
        self.assertEqual(self.etat(urllib.error.URLError("Name or service not known"), False), "inconnu")
        self.assertEqual(self.etat(urllib.error.URLError("CERTIFICATE_VERIFY_FAILED")), "repond")
        self.assertEqual(self.etat(urllib.error.URLError("Tunnel connection failed: 403")), "inconnu")


class Serveur(unittest.TestCase):
    def test_ancienne_maquette_supprimee_et_confirmation(self):
        import app
        with tempfile.TemporaryDirectory() as d, mock.patch.object(app, "SITES", Path(d) / "sites"), \
                mock.patch.dict("os.environ", {"GOOGLE_PLACES_API_KEY": "x"}), \
                mock.patch.object(classement, "etat_site", return_value="repond"):
            e = app.Ecran.__new__(app.Ecran)
            e.base = base.Base(Path(d) / "x.sqlite")
            d1 = {"metier": "couvreur", "ville": "Bordeaux", "csv": "nom,site\nDupont,\n"}
            e.action_import(d1)
            e.action_maquettes({"ids": [1]})
            self.assertTrue(app.chemin_maquette(1).exists())
            fiches = e.base.liste()
            e.enregistrer([dict(fiches[0], site="https://facebook.com/x")])
            self.assertTrue(app.chemin_maquette(1).exists())
            with mock.patch.object(classement, "classer", return_value=("vrai_site", "")):
                e.enregistrer([dict(fiches[0])])
            self.assertFalse(app.chemin_maquette(1).exists())
            with self.assertRaises(ValueError):
                e.action_recherche({"metier": "couvreur", "ville": "Bordeaux"})


class Export(unittest.TestCase):
    def test_pas_de_formule(self):
        import app
        sortie = app.exporter_csv([fiche(nom="=1+1", telephone="+33 1", id=1, statut="", url_fiche="",
                                         site="", maquette=0, note_verif="")])
        self.assertIn("'=1+1", sortie)
        self.assertIn(";+33 1;", sortie)


if __name__ == "__main__":
    unittest.main()
