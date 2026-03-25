import logging
from dataclasses import dataclass, field

from google.cloud.storage import Client as GCSClient
from pymongo.database import Database

logger = logging.getLogger("howler-scraper")


@dataclass
class CleanupResult:
    orphaned: list[str] = field(default_factory=list)
    deleted: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


class ImageCleanup:
    """Finds and removes GCS images not referenced by any event in MongoDB."""

    def __init__(self, service_account_path: str, bucket_name: str, db: Database):
        client = GCSClient.from_service_account_json(service_account_path)
        self._bucket = client.bucket(bucket_name)
        self._db = db

    def find_orphans(self) -> list[str]:
        """Return list of GCS image filenames not referenced by any event."""
        gcs_filenames = {
            blob.name.removeprefix("images/")
            for blob in self._bucket.list_blobs(prefix="images/")
            if blob.name != "images/"
        }

        referenced = {
            doc["imgPath"]
            for doc in self._db["Events"].find(
                {"imgPath": {"$ne": "", "$exists": True}},
                {"imgPath": 1, "_id": 0},
            )
            if doc.get("imgPath")
        }

        orphans = sorted(gcs_filenames - referenced)
        logger.info(f"GCS: {len(gcs_filenames)} images, DB: {len(referenced)} referenced, {len(orphans)} orphaned")
        return orphans

    def delete_orphans(self, filenames: list[str]) -> CleanupResult:
        """Delete the given filenames from GCS."""
        result = CleanupResult(orphaned=list(filenames))

        for filename in filenames:
            try:
                self._bucket.blob(f"images/{filename}").delete()
                result.deleted.append(filename)
                logger.info(f"Deleted orphaned image: images/{filename}")
            except Exception as e:
                msg = f"{filename}: {e}"
                result.errors.append(msg)
                logger.warning(f"Failed to delete images/{filename}: {e}")

        return result
