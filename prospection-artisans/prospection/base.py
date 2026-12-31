"""Stockage local SQLite. Rien ne quitte la machine."""
import json
import sqlite3
from contextlib import closing

STATUTS = ("", "à appeler", "appelé", "intéressé", "refusé", "rappel")
CHAMPS = ("cle", "nom", "metier", "ville", "telephone", "adresse", "site", "classe", "note_verif", "note",
          "nb_avis", "url_fiche", "latitude", "longitude", "exemple")


class Base:
    def __init__(self, chemin):
        self.chemin = str(chemin)
        with self._ouvrir() as c, c:
            c.execute(f"""CREATE TABLE IF NOT EXISTS fiches(id INTEGER PRIMARY KEY AUTOINCREMENT,
                {', '.join(CHAMPS)}, statut TEXT NOT NULL DEFAULT '', UNIQUE(cle))""")
            c.execute("CREATE TABLE IF NOT EXISTS reglages(cle TEXT PRIMARY KEY, valeur TEXT)")

    def _ouvrir(self):
        c = sqlite3.connect(self.chemin, timeout=10)
        c.row_factory = sqlite3.Row
        return closing(c)

    def ajouter(self, fiches):
        """Ajoute ou met à jour (le statut saisi à la main est conservé).
        Rend les numéros des exemples supprimés."""
        with self._ouvrir() as c, c:
            anciens = []
            if any(not f.get("exemple") for f in fiches):
                anciens = [r["id"] for r in c.execute("SELECT id FROM fiches WHERE exemple = 1")]
                c.execute("DELETE FROM fiches WHERE exemple = 1")
            maj = ", ".join(f"{x} = excluded.{x}" for x in CHAMPS if x != "cle")
            c.executemany(
                f"INSERT INTO fiches({', '.join(CHAMPS)}) VALUES({', '.join('?' * len(CHAMPS))}) "
                f"ON CONFLICT(cle) DO UPDATE SET {maj}",
                [[f.get(x) for x in CHAMPS] for f in fiches])
        return anciens

    def liste(self):
        with self._ouvrir() as c:
            return [dict(r) for r in c.execute("SELECT * FROM fiches ORDER BY nom COLLATE NOCASE")]

    def fiche(self, ident):
        with self._ouvrir() as c:
            r = c.execute("SELECT * FROM fiches WHERE id = ?", (ident,)).fetchone()
        return dict(r) if r else None

    def statut(self, ident, valeur):
        if valeur not in STATUTS:
            raise ValueError("Statut inconnu")
        with self._ouvrir() as c, c:
            c.execute("UPDATE fiches SET statut = ? WHERE id = ?", (valeur, ident))

    def reglages(self):
        with self._ouvrir() as c:
            enregistres = {r["cle"]: json.loads(r["valeur"]) for r in c.execute("SELECT * FROM reglages")}
        return {"nom": "", "entreprise": "", "telephone": "", "email": "", "prix": "", "mensuel": "0",
                "url_base": "", **enregistres}

    def enregistrer_reglages(self, valeurs):
        connus = self.reglages()
        with self._ouvrir() as c, c:
            c.executemany("INSERT OR REPLACE INTO reglages VALUES(?, ?)",
                          [(k, json.dumps(str(v)[:200])) for k, v in valeurs.items() if k in connus])
