"""
Collecteur de posts Instagram - Influenceurs tunisiens & collaborations marques.
Scraping via instagrapi + stockage MongoDB.
"""
import re
import sys
import time
from datetime import datetime
from pathlib import Path

from instagrapi import Client
from instagrapi.exceptions import LoginRequired, ChallengeRequired
from instagrapi.mixins.challenge import ChallengeChoice
from pymongo import MongoClient, ASCENDING, errors

import config

# Dossier pour sauvegarder la session Instagram (évite de se reconnecter à chaque run)
SESSION_DIR = Path(__file__).resolve().parent / "session"
SESSION_DIR.mkdir(exist_ok=True)
SESSION_FILE = SESSION_DIR / "instagram_session.json"


def get_mongo_collection():
    client = MongoClient(config.MONGODB_URI)
    db = client[config.MONGODB_DB]
    coll = db[config.MONGODB_COLLECTION]
    coll.create_index(
        [("post_id", ASCENDING), ("brand", ASCENDING)],
        unique=True,
        name="uniq_post_brand",
    )
    return coll


def normalize_text(t: str) -> str:
    if not t:
        return ""
    t = t.lower().strip()
    # Enlever accents pour matching (ex: "côte" -> "cote")
    for old, new in [("é", "e"), ("è", "e"), ("ê", "e"), ("à", "a"), ("â", "a"), ("ô", "o"), ("î", "i"), ("û", "u"), ("ç", "c")]:
        t = t.replace(old, new)
    return t


def detect_collaboration(caption: str, brand_names: list[str]) -> dict | None:
    """Détecte si le post mentionne une marque tunisienne (caption, hashtags)."""
    if not caption or not brand_names:
        return None
    text = normalize_text(caption)

    for brand in brand_names:
        b_clean = brand.strip()
        if not b_clean:
            continue
        b_norm = normalize_text(b_clean)
        detected_by = set()
        if b_norm in text:
            detected_by.add("caption")
        tag = "#" + b_norm.replace(" ", "")
        if tag in text:
            detected_by.add("hashtag")
        if detected_by:
            return {"brand": b_clean, "detected_by": list(detected_by)}

    return None


def media_to_doc(influencer_username: str, media, collab_info: dict) -> dict:
    """Transforme un objet Media instagrapi en document MongoDB."""
    caption = (media.caption_text or "").strip()
    # Permalink: https://www.instagram.com/p/{code}/
    permalink = f"https://www.instagram.com/p/{media.code}/" if getattr(media, "code", None) else None
    # Média: image (thumbnail_url) ou vidéo (video_url)
    media_url = getattr(media, "video_url", None) or getattr(media, "thumbnail_url", None)

    return {
        "influencer_username": influencer_username,
        "brand": collab_info["brand"],
        "post_id": str(media.pk),
        "caption": caption or None,
        "media_url": media_url,
        "permalink": permalink,
        "timestamp": media.taken_at.isoformat() if media.taken_at else None,
        "likes": getattr(media, "like_count", None) or 0,
        "comments": getattr(media, "comment_count", None) or 0,
        "detected_by": collab_info["detected_by"],
        "created_at": datetime.utcnow().isoformat(),
    }


def _challenge_code_handler(username: str, choice: ChallengeChoice) -> str | None:
    """Demande a l'utilisateur le code 6 chiffres envoye par Instagram (SMS ou email)."""
    channel = "SMS" if choice == ChallengeChoice.SMS else "email"
    print(f"\n>>> Instagram demande une verification ({channel}).")
    while True:
        code = input(f"Entre le code a 6 chiffres recu pour {username}: ").strip()
        if code and len(code) == 6 and code.isdigit():
            return code
        if code:
            print("Le code doit faire exactement 6 chiffres.")


def _change_password_handler(username: str) -> str | None:
    """Demande un nouveau mot de passe si Instagram exige un changement."""
    print(f"\n>>> Instagram exige un nouveau mot de passe pour {username}.")
    return input("Entre le nouveau mot de passe a utiliser: ").strip() or None


def login_client() -> Client:
    """Connexion Instagram avec reprise de session si possible."""
    cl = Client()
    cl.delay_range = [1, 3]
    cl.challenge_code_handler = _challenge_code_handler
    cl.change_password_handler = _change_password_handler

    if SESSION_FILE.exists():
        try:
            cl.load_settings(SESSION_FILE)
            for _ in range(3):
                try:
                    cl.login(config.INSTAGRAM_USERNAME, config.INSTAGRAM_PASSWORD)
                    return cl
                except ChallengeRequired:
                    cl.challenge_resolve(cl.last_json)
                    time.sleep(2)
        except Exception:
            cl.logout()
            SESSION_FILE.unlink(missing_ok=True)

    if not config.INSTAGRAM_USERNAME or not config.INSTAGRAM_PASSWORD:
        raise ValueError("Renseigne INSTAGRAM_USERNAME et INSTAGRAM_PASSWORD dans .env")

    max_attempts = 5
    for attempt in range(max_attempts):
        try:
            cl.login(config.INSTAGRAM_USERNAME, config.INSTAGRAM_PASSWORD)
            cl.dump_settings(SESSION_FILE)
            return cl
        except ChallengeRequired:
            if attempt == max_attempts - 1:
                print("\n>>> Instagram demande une verification que ce script ne peut pas faire ici.")
                print("    1. Ouvre instagram.com dans ton navigateur et connecte-toi avec ce compte.")
                print("    2. Complete toute verification (code SMS/email, captcha, etc.).")
                print("    3. Supprime le fichier 'session/instagram_session.json' puis relance ce script.")
                sys.exit(1)
            try:
                cl.challenge_resolve(cl.last_json)
            except ChallengeRequired:
                pass
            time.sleep(2)
    return cl


def collect_influencer_posts(
    influencers: list[str],
    brand_names: list[str],
    posts_per_influencer: int = 50,
):
    """Pour chaque influenceur, récupère ses posts, filtre les collaborations, enregistre dans MongoDB."""
    collection = get_mongo_collection()
    cl = login_client()

    for username in influencers:
        username = username.strip().lstrip("@")
        if not username:
            continue
        print(f"\n--- Influenceur: {username} ---")
        time.sleep(config.SCRAPE_DELAY_SECONDS)

        try:
            user_id = cl.user_id_from_username(username)
        except Exception as e:
            print(f"  Erreur user_id {username}: {e}")
            continue

        time.sleep(config.SCRAPE_DELAY_SECONDS)

        try:
            medias = cl.user_medias(user_id, amount=posts_per_influencer)
        except Exception as e:
            print(f"  Erreur medias {username}: {e}")
            continue

        saved = 0
        for media in medias:
            caption = media.caption_text or ""
            collab = detect_collaboration(caption, brand_names)
            if not collab:
                continue
            doc = media_to_doc(username, media, collab)
            try:
                collection.insert_one(doc)
                saved += 1
                print(f"  [OK] Post {media.pk} | {collab['brand']}")
            except errors.DuplicateKeyError:
                pass
            time.sleep(config.SCRAPE_DELAY_SECONDS)

        print(f"  Sauvegardé: {saved} nouveaux posts pour {username}")


if __name__ == "__main__":
    # Liste à personnaliser
    INFLUENCERS = [
        "influenceur_tunisien_1",
        "influenceur_tunisien_2",
    ]
    BRANDS = [
        "Orange Tunisie",
        "Ooredoo",
        "Tunisie Telecom",
        "Marque Tunisienne",
    ]

    collect_influencer_posts(INFLUENCERS, BRANDS, posts_per_influencer=50)
