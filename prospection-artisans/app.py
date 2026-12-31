#!/usr/bin/env python3
"""Lance l'écran local : python3 app.py puis ouvrir http://127.0.0.1:8765"""
import csv
import io
import json
import os
import re
import shutil
import sys
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from prospection import base, classement, maquette, sources, textes

RACINE = Path(__file__).resolve().parent
SITES = RACINE / "sites"
GARDEES = ("aucun_site", "reseau_social_seulement", "site_mort")
METIERS = maquette.charger_metiers()


def charger_exemples(b):
    exemples = json.loads((RACINE / "data" / "exemples.json").read_text(encoding="utf-8"))
    for e in exemples:
        etat = e.pop("etat", "repond")
        e["classe"], e["note_verif"] = classement.classer(e["site"], lambda url: etat)
        e.update(exemple=1, cle="exemple:" + e["nom"], url_fiche="")
    b.ajouter(exemples)


def classer_toutes(fiches):
    with ThreadPoolExecutor(8) as ensemble:
        for f, (classe, note) in zip(fiches, ensemble.map(lambda f: classement.classer(f["site"]), fiches)):
            f["classe"], f["note_verif"] = classe, note
    return fiches


def chemin_maquette(ident):
    return SITES / str(int(ident)) / "index.html"


def exporter_csv(fiches):
    def sur(v):
        v = "" if v is None else str(v)
        # Empêche un tableur d'exécuter une formule venue d'une fiche.
        return "'" + v if re.match(r"[=@\t\r]|[+-](?![\d ])", v) else v

    colonnes = ("nom", "metier", "ville", "telephone", "adresse", "classe", "note", "nb_avis", "site",
                "url_fiche", "statut")
    sortie = io.StringIO()
    w = csv.writer(sortie, delimiter=";", lineterminator="\r\n")
    w.writerow(colonnes)
    for f in fiches:
        w.writerow([sur(f.get(c)) for c in colonnes])
    return sortie.getvalue()


class Ecran(BaseHTTPRequestHandler):
    base = None

    def log_message(self, *args):
        pass

    def repondre(self, contenu, type_="application/json", code=200, entetes=()):
        if type_ == "application/json":
            contenu = json.dumps(contenu, ensure_ascii=False)
        donnees = contenu.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", type_ + "; charset=utf-8")
        self.send_header("Content-Length", str(len(donnees)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        for cle, valeur in entetes:
            self.send_header(cle, valeur)
        self.end_headers()
        self.wfile.write(donnees)

    def hote_local(self):
        hote = (self.headers.get("Host") or "").rsplit(":", 1)[0]
        return hote in ("127.0.0.1", "localhost")

    def do_GET(self):
        if not self.hote_local():
            return self.repondre({"erreur": "Accès local uniquement"}, code=403)
        url = urlsplit(self.path)
        if url.path == "/":
            return self.repondre((RACINE / "web" / "index.html").read_text(encoding="utf-8"), "text/html")
        trouve = re.fullmatch(r"/sites/(\d+)/(index\.html)?", url.path)
        if trouve and chemin_maquette(trouve[1]).exists():
            return self.repondre(chemin_maquette(trouve[1]).read_text(encoding="utf-8"), "text/html")
        if url.path == "/api/etat":
            reglages = self.base.reglages()
            fiches = self.base.liste()
            for f in fiches:
                f["maquette"] = chemin_maquette(f["id"]).exists()
                if f["classe"] in GARDEES:
                    f["textes"] = textes.textes_contact(f, reglages, METIERS, f["id"])
            return self.repondre({"fiches": fiches, "reglages": reglages, "statuts": base.STATUTS,
                                  "metiers": {k: m["nom"] for k, m in METIERS.items()},
                                  "cle_google": bool(os.environ.get("GOOGLE_PLACES_API_KEY"))})
        if url.path == "/api/export":
            ids = set(parse_qs(url.query).get("ids", [""])[0].split(","))
            contenu = "\ufeff" + exporter_csv([f for f in self.base.liste() if str(f["id"]) in ids])
            return self.repondre(contenu, "text/csv", entetes=[
                ("Content-Disposition", 'attachment; filename="artisans.csv"')])
        self.repondre({"erreur": "Introuvable"}, code=404)

    def do_POST(self):
        # L'en-tête X-Local empêche une page web extérieure de piloter l'outil.
        if not self.hote_local() or self.headers.get("X-Local") != "1":
            return self.repondre({"erreur": "Accès local uniquement"}, code=403)
        try:
            taille = int(self.headers.get("Content-Length") or 0)
            if taille > 10_000_000:
                raise ValueError("Fichier trop gros (10 Mo maximum).")
            d = json.loads(self.rfile.read(taille) or b"{}")
            action = getattr(self, "action_" + urlsplit(self.path).path.removeprefix("/api/"), None)
            if not action:
                return self.repondre({"erreur": "Introuvable"}, code=404)
            self.repondre(action(d))
        except (ValueError, KeyError, TypeError, RuntimeError, csv.Error) as e:
            self.repondre({"erreur": str(e)}, code=400)

    def demande(self, d):
        metier, ville = d.get("metier"), str(d.get("ville") or "").strip()
        if metier not in METIERS or not ville:
            raise ValueError("Choisissez un métier et indiquez une ville.")
        return metier, ville

    def enregistrer(self, fiches):
        perimees = self.base.ajouter(classer_toutes(fiches))
        # Exemples remplacés, et fiches qui ont désormais un vrai site : plus de maquette.
        perimees += [f["id"] for f in self.base.liste() if f["classe"] not in GARDEES]
        for ident in perimees:
            shutil.rmtree(SITES / str(ident), ignore_errors=True)
        return sum(f["classe"] in GARDEES for f in fiches)

    def action_estimation(self, d):
        self.demande(d)
        return sources.estimer(d.get("maximum"))

    def action_recherche(self, d):
        metier, ville = self.demande(d)
        cle = os.environ.get("GOOGLE_PLACES_API_KEY")
        if not cle:
            raise ValueError("Pas de clé GOOGLE_PLACES_API_KEY : importez un CSV.")
        if d.get("confirme") is not True:
            raise ValueError("Recherche non confirmée.")
        fiches = sources.chercher_google(METIERS[metier]["nom"], ville, d.get("rayon"), d.get("maximum"), cle)
        if not fiches:
            raise ValueError("Aucune fiche trouvée.")
        for f in fiches:
            f["metier"] = metier
        gardees = self.enregistrer(fiches)
        return {"message": f"{len(fiches)} fiches trouvées, {gardees} sans vrai site."}

    def action_import(self, d):
        metier, ville = self.demande(d)
        fiches, ignorees = sources.lire_csv(d["csv"], metier, ville, d.get("maximum"))
        if not fiches:
            raise ValueError("Ce CSV ne contient aucune fiche.")
        gardees = self.enregistrer(fiches)
        suite = f" {ignorees} lignes au-delà du plafond ignorées." if ignorees else ""
        return {"message": f"{len(fiches)} fiches importées, {gardees} sans vrai site.{suite}"}

    def action_maquettes(self, d):
        faites = 0
        for ident in d["ids"]:
            f = self.base.fiche(int(ident))
            if f and f["classe"] in GARDEES:
                chemin = chemin_maquette(f["id"])
                chemin.parent.mkdir(parents=True, exist_ok=True)
                chemin.write_text(maquette.page(f, METIERS), encoding="utf-8")
                faites += 1
        return {"message": f"{faites} maquette(s) générée(s)."}

    def action_statut(self, d):
        self.base.statut(int(d["id"]), d["statut"])
        return {}

    def action_reglages(self, d):
        self.base.enregistrer_reglages(d)
        return {"message": "Réglages enregistrés."}


def demarrer(port=8765, fichier=RACINE / "donnees.sqlite"):
    Ecran.base = base.Base(fichier)
    if not Ecran.base.liste():
        charger_exemples(Ecran.base)
    return ThreadingHTTPServer(("127.0.0.1", port), Ecran)


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    serveur = demarrer(port)
    adresse = f"http://127.0.0.1:{port}"
    print(f"Écran ouvert sur {adresse} (Ctrl+C pour arrêter)")
    webbrowser.open(adresse)
    try:
        serveur.serve_forever()
    except KeyboardInterrupt:
        pass
