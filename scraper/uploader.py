import logging
import random
import string

import requests
from google.cloud.storage import Client as GCSClient

logger = logging.getLogger("howler-scraper")

_FILENAME_CHARS = string.ascii_letters + string.digits


def _generate_filename() -> str:
    """Generate a random 10-character alphanumeric filename with .png extension."""
    return "".join(random.choices(_FILENAME_CHARS, k=10)) + ".png"


class ImageUploader:
    """Downloads images from URLs and uploads them to Google Cloud Storage."""

    def __init__(self, service_account_path: str, bucket_name: str):
        client = GCSClient.from_service_account_json(service_account_path)
        self._bucket = client.bucket(bucket_name)

    def upload_from_url(self, image_url: str) -> str:
        """Download image from URL and upload to GCS.

        Returns: filename (e.g., "xK4mPq9wLn.png") or "" on failure.
        """
        try:
            response = requests.get(image_url, timeout=30)
            response.raise_for_status()
        except Exception as e:
            logger.warning(f"Failed to download image {image_url}: {e}")
            return ""

        filename = _generate_filename()
        blob_path = f"images/{filename}"

        try:
            blob = self._bucket.blob(blob_path)
            blob.upload_from_string(response.content, content_type="image/png")
        except Exception as e:
            logger.warning(f"Failed to upload image to GCS ({blob_path}): {e}")
            return ""

        logger.info(f"Uploaded image: {blob_path}")
        return filename
