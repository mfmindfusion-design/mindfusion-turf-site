# Artisans sans vrai site

Outil local : une liste d'artisans, seulement ceux sans vrai site, une maquette par artisan, et des textes à copier.
**Il n'envoie aucun message** et ne promet aucun revenu.

## Lancer

Il faut Python 3.9 ou plus récent. Rien d'autre à installer. Dans ce dossier :

```bash
python3 app.py
```

L'écran s'ouvre sur http://127.0.0.1:8765. Sous Windows, la commande peut être `py app.py`.
Au premier lancement, 8 artisans fictifs (marqués « exemple ») permettent d'essayer sans clé.

## La clé Google (facultative)

Dans Google Cloud : créer un projet, activer **Places API (New)**, créer une clé, la limiter à cette API,
et fixer un quota journalier bas. Puis, avant de lancer l'outil :

```bash
export GOOGLE_PLACES_API_KEY="ta-clé"
```

Sous Windows (PowerShell) : `$env:GOOGLE_PLACES_API_KEY="ta-clé"`. Ne mets jamais la clé dans un fichier du projet.

L'outil affiche le nombre d'appels et un coût indicatif, puis attend ta confirmation.
Vérifie le tarif à jour : https://developers.google.com/maps/billing-and-pricing/pricing

L'outil utilise la recherche texte (New), qui rend déjà téléphone, site et note : pas d'appel « Place Details » en plus.

**À savoir** : les conditions de Google Maps Platform limitent la conservation des données reçues de l'API
(hors identifiant du lieu). L'outil les garde dans `donnees.sqlite` comme tu l'as demandé ;
efface ce fichier quand tu n'en as plus besoin.

## Importer un CSV Outscraper

Choisis d'abord le métier et la ville dans l'écran, puis le fichier.
Colonnes reconnues : `nom, adresse, téléphone, site, note, nombre d'avis, catégorie, url de la fiche,
latitude, longitude`, ou leurs noms anglais (`name, full_address, phone, site, rating, reviews, location_link`).
Seule la colonne du nom est obligatoire. La colonne catégorie n'est pas utilisée : c'est le métier choisi qui compte.

## Le plafond de 60 fiches

Il est fixé dans le programme : une recherche ou un import ne dépasse jamais 60 fiches (4 appels à Google au plus).
Les lignes en trop d'un CSV sont ignorées. Pour commencer : 1 métier, 1 ville.

## Le classement

| Classe | Signification |
|---|---|
| aucun_site | champ vide, ou simple lien Google Maps |
| reseau_social_seulement | Facebook, Instagram, Linktree, PagesJaunes, Planity, Google Sites... |
| site_mort | l'adresse ne répond pas (erreur 404, 5xx, domaine introuvable) |
| vrai_site | domaine propre qui répond : pas de maquette |

En cas de doute (site impossible à tester), la fiche est classée `vrai_site` avec « à vérifier ».
Avant d'appeler quelqu'un pour un « site mort », ouvre l'adresse toi-même : une panne peut être passagère.

## Maquettes

Elles sont dans `sites/{numéro}/index.html`. Elles restent sur ton ordinateur : un artisan ne peut pas les ouvrir.
Envoie-lui le fichier ou une capture d'écran. Si tu les héberges toi-même, indique l'adresse dans « Mes réglages » ;
sinon les textes affichent `[lien de la maquette]`, à remplacer avant envoi.

## Vérifier que tout marche

```bash
python3 -m unittest
```
