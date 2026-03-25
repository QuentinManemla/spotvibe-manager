import argparse
import logging
import sys
from pymongo import MongoClient
from scraper.config import (
    MONGODB_CONNECTION_STRING, MONGODB_DATABASE_NAME, GOOGLE_MAPS_API_KEY,
    HOWLER_BASE_URL, CATEGORIES, GCS_SERVICE_ACCOUNT_PATH, GCS_BUCKET_NAME,
    ENABLE_IMAGE_UPLOAD,
)
from scraper.client import HowlerClient
from scraper.geocoder import Geocoder
from scraper.store import EventStore
from scraper.pipeline import run_pipeline
from scraper.uploader import ImageUploader

logging.basicConfig(
    level=logging.INFO,
    format="[howler-scraper] %(message)s",
)
logger = logging.getLogger("howler-scraper")


def main():
    parser = argparse.ArgumentParser(description="Scrape events from Howler into Envibe")
    parser.add_argument(
        "--category",
        choices=["festivals", "music", "all"],
        default="all",
        help="Category to scrape (default: all)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Fetch and parse but don't write to database",
    )
    args = parser.parse_args()

    mongo_client = MongoClient(MONGODB_CONNECTION_STRING)
    db = mongo_client[MONGODB_DATABASE_NAME]

    try:
        mongo_client.admin.command("ping")
        logger.info("Connected to MongoDB")
    except Exception as e:
        logger.error(f"Failed to connect to MongoDB: {e}")
        sys.exit(1)

    client = HowlerClient()
    geocoder = Geocoder(db=db, api_key=GOOGLE_MAPS_API_KEY)
    store = EventStore(db=db)

    uploader = None
    if not args.dry_run and ENABLE_IMAGE_UPLOAD:
        try:
            uploader = ImageUploader(GCS_SERVICE_ACCOUNT_PATH, GCS_BUCKET_NAME)
            logger.info("GCS image uploader initialized")
        except Exception as e:
            logger.warning(f"GCS uploader init failed (images will be skipped): {e}")
    elif not ENABLE_IMAGE_UPLOAD:
        logger.info("Image upload disabled (ENABLE_IMAGE_UPLOAD=false)")

    if args.category == "all":
        categories_to_scrape = CATEGORIES.items()
    else:
        categories_to_scrape = [(args.category, CATEGORIES[args.category])]

    total_inserted = 0
    total_duplicates = 0
    total_failures = 0

    for cat_name, cat_id in categories_to_scrape:
        category_url = f"{HOWLER_BASE_URL}/categories/{cat_id}"
        result = run_pipeline(
            client=client,
            geocoder=geocoder,
            store=store,
            category_url=category_url,
            category_name=cat_name,
            dry_run=args.dry_run,
            uploader=uploader,
        )
        total_inserted += result.inserted
        total_duplicates += result.duplicates
        total_failures += result.failures

    if args.dry_run:
        logger.info("\n[DRY RUN] No data was written to the database.")
    else:
        logger.info(f"\nTotal: {total_inserted} inserted, {total_duplicates} duplicates, {total_failures} failures")

    mongo_client.close()


if __name__ == "__main__":
    main()
