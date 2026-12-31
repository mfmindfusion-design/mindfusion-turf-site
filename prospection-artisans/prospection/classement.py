"""Classe le « site » d'une fiche : aucun_site, reseau_social_seulement, site_mort, vrai_site."""
import ipaddress
import socket
import urllib.error
import urllib.request
from urllib.parse import urlsplit

PAS_UN_SITE = (
    "facebook.com", "fb.com", "fb.me", "instagram.com", "linktr.ee", "tiktok.com", "linkedin.com",
    "twitter.com", "x.com", "youtube.com", "wa.me", "pagesjaunes.fr", "pagespro.com", "planity.com",
    "sites.google.com", "business.site",
)


def _hote(url):
    url = url.strip()
    if "://" not in url:
        url = "http://" + url
    try:
        return (urlsplit(url).hostname or "").lower().rstrip(".")
    except ValueError:
        return ""


def _sous(hote, domaine):
    return hote == domaine or hote.endswith("." + domaine)


def _google(hote):
    return "google" in hote.split(".") or hote in ("goo.gl", "g.page", "maps.app.goo.gl", "g.co")


def visitable(url):
    """Faux pour tout ce que le programme ne doit jamais ouvrir (Google, machine locale...)."""
    if "://" in url and urlsplit(url).scheme not in ("http", "https"):
        return False
    hote = _hote(url)
    if not hote or "." not in hote or hote.endswith((".local", ".localhost")) or _google(hote):
        return False
    try:
        return ipaddress.ip_address(hote).is_global
    except ValueError:
        return True


class _Redirections(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Une redirection vers Google ou la machine locale n'est pas suivie.
        if not visitable(newurl):
            return None
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _internet_marche():
    try:
        socket.getaddrinfo("example.com", 443)
        return True
    except OSError:
        return False


def etat_site(url):
    """Rend « repond », « mort » ou « inconnu » (impossible de vérifier)."""
    if "://" not in url:
        url = "http://" + url
    ouvreur = urllib.request.build_opener(_Redirections)
    requete = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (verification de lien)"})
    for _ in range(2):
        try:
            with ouvreur.open(requete, timeout=10):
                return "repond"
        except urllib.error.HTTPError as e:
            return "mort" if e.code in (404, 410) or e.code >= 500 else "repond"
        except Exception as e:
            raison = str(getattr(e, "reason", e))
            if "CERTIFICATE" in raison.upper() or "SSL" in raison.upper():
                return "repond"
            if "Tunnel connection failed" in raison:
                return "inconnu"
    return "mort" if _internet_marche() else "inconnu"


def classer(url, verifier=etat_site):
    """Rend (classe, remarque)."""
    url = (url or "").strip()
    if not url:
        return "aucun_site", ""
    hote = _hote(url)
    if any(_sous(hote, d) for d in PAS_UN_SITE):
        return "reseau_social_seulement", ""
    if _google(hote):
        return "aucun_site", ""
    if not visitable(url):
        return "vrai_site", "Adresse inhabituelle, à vérifier à la main"
    etat = verifier(url)
    if etat == "mort":
        return "site_mort", ""
    if etat == "inconnu":
        return "vrai_site", "Site non testé, à vérifier à la main"
    return "vrai_site", ""
