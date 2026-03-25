import os
from dotenv import load_dotenv

load_dotenv()

MONGODB_CONNECTION_STRING = os.getenv("MONGODB_CONNECTION_STRING", "mongodb://localhost:27018/?retryWrites=true&w=majority&appName=Envibe-prod")
MONGODB_DATABASE_NAME = os.getenv("MONGODB_DATABASE_NAME", "Envibe-prod")
GOOGLE_MAPS_API_KEY = os.getenv("GOOGLE_MAPS_API_KEY", "")
SCRAPE_DELAY_SECONDS = float(os.getenv("SCRAPE_DELAY_SECONDS", "1"))
USER_AGENT = os.getenv("USER_AGENT", "EnvibeHowlerScraper/1.0")
GCS_SERVICE_ACCOUNT_PATH = os.getenv("GCS_SERVICE_ACCOUNT_PATH", "./ziwava-service-account.json")
GCS_BUCKET_NAME = os.getenv("GCS_BUCKET_NAME", "envibe")
ENABLE_IMAGE_UPLOAD = os.getenv("ENABLE_IMAGE_UPLOAD", "true").lower() in ("true", "1", "yes")

HOWLER_BASE_URL = "https://www.howler.co.za"
CATEGORIES = {
    "festivals": 51,
    "music": 17,
}
