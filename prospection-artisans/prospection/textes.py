"""Les trois textes de contact. Rien n'est envoyé : ils sont seulement affichés pour être copiés."""

CONSTAT = {
    "aucun_site": "je n'ai pas vu de site sur votre fiche Google",
    "reseau_social_seulement": "votre fiche Google renvoie vers un réseau social ou un annuaire, pas vers un site",
    "site_mort": "le site indiqué sur votre fiche Google ne répond pas",
}


def _court(texte, taille):
    return texte if len(texte) <= taille else texte[: taille - 1].rstrip() + "…"


def _prix(r):
    prix = str(r.get("prix") or "").strip()
    if not prix:
        return ""
    mensuel = str(r.get("mensuel") or "").strip() or "0"
    return f"{prix} € la mise en ligne, {mensuel} €/mois"


def textes_contact(f, r, metiers, ident):
    m = metiers[f["metier"]]
    constat = CONSTAT.get(f["classe"], CONSTAT["aucun_site"])
    moi = (r.get("nom") or "").strip() or "[votre nom]"
    societe = (r.get("entreprise") or "").strip()
    tel = (r.get("telephone") or "").strip() or "[votre téléphone]"
    mail = (r.get("email") or "").strip()
    qui = f"{moi} ({societe})" if societe else moi
    base = (r.get("url_base") or "").strip().rstrip("/")
    lien = f"{base}/{ident}/" if base else "[lien de la maquette]"
    prix = _prix(r)
    ville = f.get("ville") or "votre ville"

    def sms(nom):
        parties = [f"Bonjour {nom}, ici {_court(qui, 45)}.", constat[0].upper() + constat[1:] + ".",
                   "J'ai préparé une maquette de site.", f"{prix}." if prix else "",
                   f"{tel}. Répondez STOP pour ne plus être contacté."]
        return " ".join(p for p in parties if p)

    texte_sms = sms(f["nom"])
    if len(texte_sms) >= 300:
        texte_sms = sms(_court(f["nom"], max(8, len(f["nom"]) - (len(texte_sms) - 299))))
    if len(texte_sms) >= 300:
        texte_sms = _court(sms("").replace("Bonjour ,", "Bonjour,"), 299)

    corps = [
        f"Bonjour, je suis {qui}. En cherchant un {m['nom']} à {ville}, {constat}.",
        f"J'ai préparé une maquette de site pour {f['nom']} (non publiée) : {lien}",
        f"Si elle vous convient, je peux la mettre en ligne : {prix}." if prix
        else "Si elle vous intéresse, on la complète ensemble avec vos informations.",
        f"Vous pouvez me joindre au {tel}" + (f" ou à {mail}" if mail else "") + ".",
        "Pour ne plus recevoir de message de ma part, répondez simplement STOP.",
    ]
    appel = (f"Bonjour, {qui} à l'appareil. Je vous appelle parce que {constat}. "
             f"J'ai préparé une maquette de site pour {f['nom']}, avec vos services de {m['nom']}. "
             + (f"La mise en ligne serait à {prix}. " if prix else "")
             + "Je peux vous la montrer ? Et si vous ne souhaitez pas être rappelé, dites-le-moi, je le note.")
    return {"sms": texte_sms,
            "mail_objet": f"{m['objet']} à {ville} : une maquette de site pour {f['nom']}",
            "mail_corps": "\n".join(corps),
            "appel": appel}
