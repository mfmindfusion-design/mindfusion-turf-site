"""Fabrique la page d'un artisan : un seul fichier HTML, sans rien d'externe."""
import json
import re
from html import escape
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
MANQUE = "À compléter avec vous"


def charger_metiers():
    return json.loads((RACINE / "data" / "metiers.json").read_text(encoding="utf-8"))


def note_google(f):
    if f.get("note") is None or not f.get("nb_avis"):
        return ""
    return f"Note Google : {str(float(f['note'])).replace('.', ',')}/5 sur {int(f['nb_avis'])} avis"


def page(f, metiers):
    m = metiers[f["metier"]]
    nom = escape(f["nom"])
    ville = escape(f.get("ville") or "")
    tel = re.sub(r"[^\d+]", "", f.get("telephone") or "")
    appeler = (f'<a class="bouton" href="tel:{tel}">Appeler<small>{escape(f["telephone"])}</small></a>'
               if tel else f'<p class="manque">Téléphone : {MANQUE}</p>')
    zone = (f"{escape(m['zone'])} : {ville} et ses environs à préciser avec vous."
            if ville else f"Zone d'intervention : {MANQUE}")
    note = note_google(f)
    services = "".join(f"<li>{escape(s)}</li>" for s in m["services"])
    besoins = "".join(f"<option>{escape(b)}</option>" for b in m["cherche"])
    return f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow">
<title>Maquette : {nom}</title>
<style>
*{{box-sizing:border-box}}
body{{margin:0;font:17px/1.5 system-ui,sans-serif;color:#1d232b;background:#f6f5f2}}
.bandeau{{position:sticky;top:0;background:#ffd43b;text-align:center;font-weight:700;padding:8px}}
header{{background:{m['couleur']};color:#fff;padding:32px 20px}}
h1{{margin:0 0 4px;font-size:1.9rem;overflow-wrap:anywhere}}
h2{{font-size:1.2rem;margin:0 0 10px}}
main,header div{{max-width:640px;margin:auto}}
section{{padding:22px 20px;border-bottom:1px solid #ddd8ce}}
ul{{padding:0;margin:0;list-style:none}}
li{{background:#fff;border-left:5px solid {m['couleur']};padding:12px;margin-bottom:8px}}
.bouton,button{{display:block;width:100%;text-align:center;border:0;border-radius:8px;padding:14px;margin-top:10px;background:{m['couleur']};color:#fff;font:700 1.05rem system-ui,sans-serif;text-decoration:none}}
.bouton small{{display:block;font-weight:400}}
input,select,textarea{{width:100%;padding:12px;margin-top:8px;border:1px solid #bbb;border-radius:8px;font:inherit}}
.manque{{border:2px dashed #999;padding:10px;color:#555}}
</style>
</head>
<body>
<div class="bandeau">Maquette, non publiée</div>
<header><div>
<h1>{nom}</h1>
<p><strong>{escape(m['titre'])}</strong> · {ville or MANQUE}</p>
<p>{escape(m['accroche'])}</p>
</div></header>
<main>
<section>{appeler}<a class="bouton" href="#devis">Devis gratuit</a>{f'<p><strong>{note}</strong></p>' if note else ''}</section>
<section><h2>Nos services</h2><ul>{services}</ul></section>
<section><h2>Zone d'intervention</h2><p>{zone}</p></section>
<section id="devis"><h2>Devis gratuit</h2>
<form onsubmit="document.getElementById('retour').hidden=false;return false">
<input placeholder="Votre nom" aria-label="Votre nom">
<input placeholder="Votre téléphone" aria-label="Votre téléphone" type="tel">
<select aria-label="Votre besoin">{besoins}</select>
<textarea rows="3" placeholder="Votre demande" aria-label="Votre demande"></textarea>
<button>Envoyer</button>
<p id="retour" class="manque" hidden>Ceci est une maquette : rien n'a été envoyé.</p>
</form></section>
</main>
</body>
</html>
"""
