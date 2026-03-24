import logging
from datetime import datetime, timezone
import requests
from pymongo.database import Database

logger = logging.getLogger("howler-scraper")

GEOCODE_API_URL = "https://maps.googleapis.com/maps/api/geocode/json"


class Geocoder:
    def __init__(self, db: Database, api_key: str):
        self.db = db
        self.api_key = api_key
        self.cache_collection = db["GeocodingCache"]

    def geocode(self, address: str) -> dict:
        """Geocode an address, using MongoDB cache first."""
        cached = self.cache_collection.find_one({"address": address})
        if cached:
            return {"lat": cached["lat"], "lon": cached["lon"], "province": cached["province"]}

        try:
            resp = requests.get(GEOCODE_API_URL, params={
                "address": address,
                "key": self.api_key,
            }, timeout=10)
            data = resp.json()
        except Exception as e:
            logger.warning(f"Geocoding request failed for '{address}': {e}")
            return {"lat": 0.0, "lon": 0.0, "province": ""}

        if data.get("status") != "OK" or not data.get("results"):
            logger.warning(f"Geocoding failed for '{address}': {data.get('status')}")
            return {"lat": 0.0, "lon": 0.0, "province": ""}

        result = data["results"][0]
        lat = result["geometry"]["location"]["lat"]
        lon = result["geometry"]["location"]["lng"]

        province = ""
        for component in result.get("address_components", []):
            if "administrative_area_level_1" in component.get("types", []):
                province = component["long_name"]
                break

        self.cache_collection.insert_one({
            "address": address,
            "lat": lat,
            "lon": lon,
            "province": province,
            "cachedAt": datetime.now(timezone.utc),
        })

        return {"lat": lat, "lon": lon, "province": province}
