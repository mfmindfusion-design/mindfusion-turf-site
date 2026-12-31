"""D'où viennent les fiches : l'API Google Places officielle, ou un CSV Outscraper."""
import csv
import io
import json
import math
import re
import unicodedata
import urllib.error
import urllib.request

PLAFOND = 60
URL_GOOGLE = "https://places.googleapis.com/v1/places:searchText"
PRIX_PAR_APPEL = 0.035  # dollars, ordre de grandeur à vérifier sur le tarif Google
MASQUE = ",".join("places." + c for c in (
    "id", "displayName", "formattedAddress", "addressComponents", "nationalPhoneNumber", "websiteUri",
    "rating", "userRatingCount", "googleMapsUri", "location", "businessStatus")) + ",nextPageToken"


def plafonner(maximum):
    return max(1, min(PLAFOND, int(maximum or PLAFOND)))


def estimer(maximum):
    appels = 1 + math.ceil(plafonner(maximum) / 20)
    return {"appels": appels, "cout_dollars": round(appels * PRIX_PAR_APPEL, 2)}


def normaliser_telephone(tel):
    tel = (tel or "").strip()
    chiffres = re.sub(r"\D", "", tel)
    if tel.startswith("+33") or (chiffres.startswith("33") and len(chiffres) == 11):
        chiffres = "0" + chiffres[2:].lstrip("0")
    if len(chiffres) == 10 and chiffres.startswith("0"):
        return " ".join(chiffres[i:i + 2] for i in range(0, 10, 2))
    return tel


def ville_de(adresse):
    trouve = re.findall(r"\b\d{5}\s+([^,]+)", adresse or "")
    return trouve[-1].strip() if trouve else ""


def _nombre(texte):
    try:
        n = float(str(texte).replace(",", ".").strip())
        return n if math.isfinite(n) else None
    except ValueError:
        return None


COLONNES = {
    "nom": ("nom", "name"), "adresse": ("adresse", "fulladdress", "address"),
    "telephone": ("telephone", "phone", "phonenumber"), "site": ("site", "website", "siteweb"),
    "note": ("note", "rating"), "nb_avis": ("nombredavis", "nbavis", "reviews", "reviewscount"),
    "url_fiche": ("urldelafiche", "locationlink", "googlemapsurl", "url"),
    "latitude": ("latitude",), "longitude": ("longitude",), "ville": ("ville", "city"),
    "place_id": ("placeid",),
}


def _cle_colonne(titre):
    sans = unicodedata.normalize("NFKD", titre or "").encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", sans.lower())


def _cle_fiche(f, place_id):
    if place_id:
        return "place:" + place_id
    if f["url_fiche"]:
        return "fiche:" + f["url_fiche"]
    return f"nom:{f['nom']}|{f['adresse']}".lower()


def lire_csv(texte, metier, ville, maximum):
    """Rend (fiches, nombre de lignes ignorées à cause du plafond)."""
    texte = texte.lstrip("\ufeff")
    premiere = texte.split("\n", 1)[0]
    separateur = max(",;\t", key=premiere.count)
    csv.field_size_limit(10_000_000)
    lecteur = csv.DictReader(io.StringIO(texte), delimiter=separateur)
    titres = {_cle_colonne(t): t for t in lecteur.fieldnames or []}
    colonnes = {champ: next((titres[n] for n in noms if n in titres), None)
                for champ, noms in COLONNES.items()}
    if not colonnes["nom"]:
        raise ValueError("Colonne « nom » (ou « name ») introuvable dans ce CSV.")
    lignes = [ligne for ligne in lecteur if (ligne.get(colonnes["nom"]) or "").strip()]
    maximum = plafonner(maximum)
    fiches = []
    for ligne in lignes[:maximum]:
        v = {c: (ligne.get(t) or "").strip() if t else "" for c, t in colonnes.items()}
        avis = _nombre(v["nb_avis"])
        url = v["url_fiche"] if v["url_fiche"].startswith(("http://", "https://")) else ""
        f = dict(nom=v["nom"], metier=metier, adresse=v["adresse"], site=v["site"], url_fiche=url,
                 ville=v["ville"] or ville_de(v["adresse"]) or ville,
                 telephone=normaliser_telephone(v["telephone"]), note=_nombre(v["note"]),
                 nb_avis=None if avis is None else int(avis),
                 latitude=_nombre(v["latitude"]), longitude=_nombre(v["longitude"]), exemple=0)
        f["cle"] = _cle_fiche(f, v["place_id"])
        fiches.append(f)
    return fiches, max(0, len(lignes) - maximum)


def appeler_google(corps, masque, cle):
    requete = urllib.request.Request(
        URL_GOOGLE, data=json.dumps(corps).encode(),
        headers={"Content-Type": "application/json", "X-Goog-Api-Key": cle, "X-Goog-FieldMask": masque})
    try:
        with urllib.request.urlopen(requete, timeout=30) as reponse:
            return json.load(reponse)
    except urllib.error.HTTPError as e:
        try:
            detail = json.load(e)["error"]["message"]
        except Exception:
            detail = e.reason
        raise RuntimeError(f"Google a refusé la demande ({e.code}) : {detail}") from None
    except urllib.error.URLError as e:
        raise RuntimeError(f"Google est injoignable : {e.reason}") from None


def _distance_km(a, b, c, d):
    a, b, c, d = map(math.radians, (a, b, c, d))
    h = math.sin((c - a) / 2) ** 2 + math.cos(a) * math.cos(c) * math.sin((d - b) / 2) ** 2
    return 12742 * math.asin(math.sqrt(h))


def chercher_google(metier, ville, rayon_km, maximum, cle, appel=appeler_google):
    maximum = plafonner(maximum)
    rayon = max(1.0, min(100.0, float(rayon_km or 15)))
    commun = {"languageCode": "fr", "regionCode": "FR"}
    lieux = appel({"textQuery": f"{ville}, France", "pageSize": 1, **commun}, "places.location", cle)
    if not lieux.get("places"):
        raise RuntimeError(f"Ville introuvable : {ville}")
    centre = lieux["places"][0]["location"]
    lat, lng = centre["latitude"], centre["longitude"]
    dlat = rayon / 111.32
    dlng = rayon / (111.32 * math.cos(math.radians(lat)))
    corps = {"textQuery": f"{metier} {ville}", "pageSize": 20, **commun, "locationRestriction": {
        "rectangle": {"low": {"latitude": lat - dlat, "longitude": lng - dlng},
                      "high": {"latitude": lat + dlat, "longitude": lng + dlng}}}}
    fiches = []
    for _ in range(math.ceil(maximum / 20)):
        reponse = appel(corps, MASQUE, cle)
        for p in reponse.get("places", []):
            pos = p.get("location") or {}
            if p.get("businessStatus") == "CLOSED_PERMANENTLY":
                continue
            if pos and _distance_km(lat, lng, pos["latitude"], pos["longitude"]) > rayon:
                continue
            commune = next((c.get("longText") for c in p.get("addressComponents", [])
                            if "locality" in c.get("types", [])), "")
            adresse = p.get("formattedAddress", "")
            f = dict(nom=(p.get("displayName") or {}).get("text", ""), adresse=adresse,
                     ville=commune or ville_de(adresse) or ville,
                     telephone=normaliser_telephone(p.get("nationalPhoneNumber")),
                     site=p.get("websiteUri", ""), note=p.get("rating"), nb_avis=p.get("userRatingCount"),
                     url_fiche=p.get("googleMapsUri", ""), latitude=pos.get("latitude"),
                     longitude=pos.get("longitude"), exemple=0)
            f["cle"] = _cle_fiche(f, p.get("id"))
            if f["nom"]:
                fiches.append(f)
        if not reponse.get("nextPageToken") or len(fiches) >= maximum:
            break
        corps = {**corps, "pageToken": reponse["nextPageToken"]}
    return fiches[:maximum]
