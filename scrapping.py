import os
import sys
import time
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Any

from dotenv import load_dotenv
from instagrapi import Client
from instagrapi.exceptions import ChallengeRequired, LoginRequired
from instagrapi.mixins.challenge import ChallengeChoice
from pymongo import MongoClient, ASCENDING, errors

load_dotenv()

MONGODB_URI = os.getenv("MONGODB_URI", "mongodb://localhost:27017")
MONGODB_DB = os.getenv("MONGODB_DB", "postoryai")
MONGODB_COLLECTION = os.getenv("MONGODB_COLLECTION", "influencer_posts")

SESSION_DIR = Path(__file__).resolve().parent / "session"
SESSION_DIR.mkdir(exist_ok=True)
SESSION_FILE = SESSION_DIR / "instagram_session.json"
SCRAPE_DELAY = int(os.getenv("SCRAPE_DELAY_SECONDS", "5"))

# -------------------------------------------------------------------
# 1) Connexion MongoDB
# -------------------------------------------------------------------
def get_mongo_collection():
    client = MongoClient(MONGODB_URI)
    db = client[MONGODB_DB]
    collection = db[MONGODB_COLLECTION]
    collection.create_index(
        [("post_id", ASCENDING), ("brand", ASCENDING)],
        unique=True,
        name="uniq_post_brand"
    )
    return collection

# -------------------------------------------------------------------
# 2) Client Instagram avec gestion améliorée
# -------------------------------------------------------------------
def _challenge_code_handler(username: str, choice: ChallengeChoice) -> str:
    """Demande le code à l'utilisateur"""
    channel = "SMS" if choice == ChallengeChoice.SMS else "email"
    print(f"\n🔐 Instagram demande une vérification par {channel}")
    print(f"📱 Pour le compte: {username}")
    
    while True:
        code = input("➡️  Entre le code à 6 chiffres reçu: ").strip()
        if code and len(code) == 6 and code.isdigit():
            return code
        print("❌ Le code doit être exactement 6 chiffres")

def login_instagram() -> Client:
    """Connexion Instagram avec gestion des challenges"""
    
    username = os.getenv("INSTAGRAM_USERNAME", "").strip()
    password = os.getenv("INSTAGRAM_PASSWORD", "")
    
    if not username or not password:
        print("❌ Erreur: INSTAGRAM_USERNAME et INSTAGRAM_PASSWORD doivent être définis dans .env")
        sys.exit(1)
    
    print(f"📱 Tentative de connexion avec: {username}")
    cl = Client()
    cl.delay_range = [3, 6]  # Délais plus longs
    cl.challenge_code_handler = _challenge_code_handler
    
    # Supprimer l'ancienne session si demandé
    if SESSION_FILE.exists():
        print("🗑️  Suppression de l'ancienne session...")
        SESSION_FILE.unlink()
    
    try:
        print("🔄 Connexion en cours...")
        cl.login(username, password)
        print("✅ Connexion réussie!")
        cl.dump_settings(SESSION_FILE)
        return cl
        
    except ChallengeRequired as e:
        print("\n⚠️  Challenge Instagram détecté!")
        print("Le script va tenter de le résoudre...")
        
        try:
            # Attendre un peu avant de résoudre le challenge
            time.sleep(3)
            cl.challenge_resolve(cl.last_json)
            print("✅ Challenge résolu!")
            cl.dump_settings(SESSION_FILE)
            return cl
            
        except Exception as challenge_error:
            print(f"\n❌ Impossible de résoudre le challenge automatiquement: {challenge_error}")
            print("\n📋 Solution manuelle:")
            print("1. Ouvre https://www.instagram.com dans ton navigateur")
            print("2. Connecte-toi avec:", username)
            print("3. Suis les instructions de vérification (SMS/email)")
            print("4. Une fois connecté, reviens ici et relance le script")
            print("\n💡 Astuce: Après connexion manuelle, le script pourra utiliser la session")
            sys.exit(1)
            
    except LoginRequired as e:
        print(f"❌ Erreur de connexion: {e}")
        print("Vérifie tes identifiants dans le fichier .env")
        sys.exit(1)
        
    except Exception as e:
        print(f"❌ Erreur inattendue: {e}")
        sys.exit(1)

# -------------------------------------------------------------------
# 3) Classes et fonctions de scraping
# -------------------------------------------------------------------
class InstagramClient:
    def __init__(self):
        self._client = None
    
    def get_client(self):
        if not self._client:
            self._client = login_instagram()
        return self._client
    
    def fetch_user_posts(self, username: str, limit: int = 50):
        username = username.strip().lstrip('@')
        cl = self.get_client()
        
        print(f"  🔍 Recherche de l'utilisateur: {username}")
        time.sleep(SCRAPE_DELAY)
        
        try:
            user_id = cl.user_id_from_username(username)
            print(f"  ✅ User ID trouvé: {user_id}")
        except Exception as e:
            print(f"  ❌ Erreur: {e}")
            return []
        
        time.sleep(SCRAPE_DELAY)
        
        try:
            medias = cl.user_medias(user_id, amount=limit)
            print(f"  📸 {len(medias)} posts trouvés")
            return medias
        except Exception as e:
            print(f"  ❌ Erreur récupération posts: {e}")
            return []

def media_to_dict(media):
    """Convertit un objet Media en dictionnaire"""
    return {
        "id": str(media.pk),
        "code": media.code,
        "caption": media.caption_text or "",
        "taken_at": media.taken_at,
        "like_count": getattr(media, 'like_count', 0),
        "comment_count": getattr(media, 'comment_count', 0),
        "media_url": getattr(media, 'video_url', None) or getattr(media, 'thumbnail_url', None),
        "permalink": f"https://www.instagram.com/p/{media.code}/" if media.code else None
    }

def detect_brand(caption: str, brands: List[str]) -> Dict | None:
    """Détecte si une marque est mentionnée"""
    if not caption:
        return None
    
    caption_lower = caption.lower()
    detected = []
    
    for brand in brands:
        brand_lower = brand.lower()
        # Recherche simple
        if brand_lower in caption_lower:
            detected.append(brand)
        # Recherche avec hashtag
        elif f"#{brand_lower.replace(' ', '')}" in caption_lower:
            detected.append(brand)
    
    if detected:
        return {
            "brands": detected,
            "first_brand": detected[0]
        }
    return None

# -------------------------------------------------------------------
# 4) Fonction principale
# -------------------------------------------------------------------
def main():
    print("=" * 50)
    print("📱 COLLECTEUR INSTAGRAM - POSTORY.AI")
    print("=" * 50)
    
    # Configuration
    INFLUENCERS = [
        "nidhal.saadi.officiel",
        "emna_naili_",
    ]
    
    BRANDS = [
        "biwai_vibe",
        "xiaomi.tunisia",
        "fatales_stores",
    ]
    
    # Connexion MongoDB
    try:
        collection = get_mongo_collection()
        print("✅ Connexion MongoDB établie")
    except Exception as e:
        print(f"❌ Erreur MongoDB: {e}")
        return
    
    # Initialisation client Instagram
    ig_client = InstagramClient()
    
    # Pour chaque influenceur
    total_saved = 0
    
    for influencer in INFLUENCERS:
        print(f"\n📊 Traitement de: {influencer}")
        print("-" * 40)
        
        # Récupérer les posts
        medias = ig_client.fetch_user_posts(influencer, limit=30)
        
        if not medias:
            print(f"  ⚠️ Aucun post trouvé pour {influencer}")
            continue
        
        saved_count = 0
        
        for media in medias:
            post = media_to_dict(media)
            
            # Détection de marque
            brand_info = detect_brand(post["caption"], BRANDS)
            
            if brand_info:
                # Créer le document pour MongoDB
                doc = {
                    "influencer_username": influencer,
                    "brand": brand_info["first_brand"],
                    "all_brands": brand_info["brands"],
                    "post_id": post["id"],
                    "post_code": post["code"],
                    "caption": post["caption"][:500] if post["caption"] else None,
                    "media_url": post["media_url"],
                    "permalink": post["permalink"],
                    "timestamp": post["taken_at"].isoformat() if post["taken_at"] else None,
                    "likes": post["like_count"],
                    "comments": post["comment_count"],
                    "collected_at": datetime.utcnow().isoformat()
                }
                
                try:
                    collection.insert_one(doc)
                    saved_count += 1
                    total_saved += 1
                    print(f"  ✅ Post {post['code']} - Marque: {brand_info['first_brand']}")
                except errors.DuplicateKeyError:
                    print(f"  ⏭️  Post {post['code']} déjà existant")
            
            time.sleep(SCRAPE_DELAY)
        
        print(f"  📈 {saved_count} nouveaux posts sauvegardés pour {influencer}")
    
    print("\n" + "=" * 50)
    print(f"✅ FINI! Total sauvegardé: {total_saved} posts")
    print("=" * 50)

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n⏹️  Arrêt demandé par l'utilisateur")
    except Exception as e:
        print(f"\n❌ Erreur inattendue: {e}")