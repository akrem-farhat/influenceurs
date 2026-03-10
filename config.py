import os
from dotenv import load_dotenv
load_dotenv()
# MongoDB
MONGODB_URI = os.getenv("MONGODB_URI", "mongodb://localhost:27017")
MONGODB_DB = os.getenv("MONGODB_DB", "postoryai")
MONGODB_COLLECTION = os.getenv("MONGODB_COLLECTION", "influencer_posts")
# Instagram
INSTAGRAM_USERNAME = os.getenv("INSTAGRAM_USERNAME", "")
INSTAGRAM_PASSWORD = os.getenv("INSTAGRAM_PASSWORD", "")
# Scraping
SCRAPE_DELAY_SECONDS = int(os.getenv("SCRAPE_DELAY_SECONDS", "3"))