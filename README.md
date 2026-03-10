# Collecteur Instagram – Influenceurs & Marques (Tunisie)

Script Python qui **scrape** les posts Instagram d’influenceurs tunisiens, détecte les collaborations avec des marques tunisiennes, et enregistre les données dans **MongoDB** (projet PostoryAI / Smart Social Media AI).

## Prérequis

- Python 3.10+
- MongoDB (local ou Atlas)
- Un compte Instagram (de préférence dédié au scraping, pas ton compte perso)

## Installation

```bash
cd instagram-influencer-collector
python -m venv venv
.\venv\Scripts\activate   # Windows
# source venv/bin/activate  # Linux/Mac
pip install -r requirements.txt
```

## Configuration

1. Copie `.env.example` vers `.env` :
   ```bash
   copy .env.example .env
   ```

2. Renseigne dans `.env` :
   - **MONGODB_URI** : URI de ta base (ex. `mongodb://localhost:27017` ou MongoDB Atlas)
   - **MONGODB_DB** : nom de la base (ex. `postoryai`)
   - **INSTAGRAM_USERNAME** / **INSTAGRAM_PASSWORD** : identifiants du compte utilisé pour le scraping
   - **SCRAPE_DELAY_SECONDS** (optionnel) : délai entre requêtes (ex. 3) pour limiter les blocages

## Utilisation

1. Ouvre `scraper.py` et modifie en bas du fichier les listes **INFLUENCERS** et **BRANDS** :

   ```python
   INFLUENCERS = [
       "compte_influenceur_1",
       "compte_influenceur_2",
   ]
   BRANDS = [
       "Orange Tunisie",
       "Ooredoo",
       "Tunisie Telecom",
       # autres marques tunisiennes
   ]
   ```

2. Lance le script :

   ```bash
   python scraper.py
   ```

Le script se connecte à Instagram, récupère les derniers posts de chaque influenceur, garde ceux dont la légende ou les hashtags mentionnent une marque de **BRANDS**, et les insère dans la collection MongoDB (sans doublon).

## Structure des données en base (MongoDB)

Chaque document ressemble à :

```json
{
  "influencer_username": "nom_influenceur",
  "brand": "Marque Tunisienne",
  "post_id": "123456789",
  "caption": "Texte du post...",
  "media_url": "https://...",
  "permalink": "https://www.instagram.com/p/CODE/",
  "timestamp": "2025-03-01T12:34:56",
  "likes": 1234,
  "comments": 56,
  "detected_by": ["caption", "hashtag"],
  "created_at": "2026-03-05T10:00:00"
}
```

## Avertissement

**Remarques :**
- À la première connexion, Instagram peut demander une vérification (code SMS, e-mail). Utilise un compte dédié.
- Si le compte est bloqué ou « challenge », supprime le dossier `session/` et reconnecte-toi.

**Avertissement :** Le scraping d’Instagram est interdit par les Conditions d’utilisation d’Instagram/Meta. Ce script est fourni à titre éducatif / projet (PostoryAI). Utilise un compte dédié, évite les abus (délais entre requêtes), et privilégie à terme l’**Instagram Graph API** si tu veux une solution conforme aux CGU.
