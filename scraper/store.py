import re
from datetime import datetime, timezone
from pymongo.database import Database
from bson import ObjectId


class EventStore:
    def __init__(self, db: Database):
        self.db = db
        self.events = db["Events"]
        self.reviews = db["ScraperReview"]
        self.runs = db["ScraperRuns"]

    def insert_event(self, event: dict) -> ObjectId:
        result = self.events.insert_one(event)
        return result.inserted_id

    def is_duplicate(self, name: str, date: datetime, url: str) -> bool:
        normalized_name = re.sub(r"\s+", " ", name.strip().lower())
        if self.events.find_one({"url": url}):
            return True
        name_pattern = re.compile(f"^\\s*{re.escape(normalized_name)}\\s*$", re.IGNORECASE)
        if self.events.find_one({"name": name_pattern, "date": date}):
            return True
        return False

    def get_existing_event_id(self, name: str, date: datetime, url: str) -> ObjectId | None:
        normalized_name = re.sub(r"\s+", " ", name.strip().lower())
        existing = self.events.find_one({"url": url})
        if existing:
            return existing["_id"]
        name_pattern = re.compile(f"^\\s*{re.escape(normalized_name)}\\s*$", re.IGNORECASE)
        existing = self.events.find_one({"name": name_pattern, "date": date})
        if existing:
            return existing["_id"]
        return None

    def flag_for_review(self, howler_data: dict, existing_event_id: str, reason: str):
        self.reviews.insert_one({
            "howlerData": howler_data,
            "existingEventId": existing_event_id,
            "reason": reason,
            "status": "pending",
            "createdAt": datetime.now(timezone.utc),
        })

    def create_run_record(self, category: str) -> ObjectId:
        result = self.runs.insert_one({
            "startedAt": datetime.now(timezone.utc),
            "completedAt": None,
            "category": category,
            "eventsFound": 0,
            "inserted": 0,
            "duplicates": 0,
            "failures": 0,
        })
        return result.inserted_id

    def update_run_record(self, run_id: ObjectId, events_found: int = 0,
                          inserted: int = 0, duplicates: int = 0, failures: int = 0):
        self.runs.update_one({"_id": run_id}, {"$set": {
            "completedAt": datetime.now(timezone.utc),
            "eventsFound": events_found,
            "inserted": inserted,
            "duplicates": duplicates,
            "failures": failures,
        }})

    def get_pending_reviews(self) -> list[dict]:
        return list(self.reviews.find({"status": "pending"}))

    def approve_review(self, review_id: ObjectId):
        review = self.reviews.find_one({"_id": review_id})
        if review and review["status"] == "pending":
            self.events.insert_one(review["howlerData"])
            self.reviews.update_one({"_id": review_id}, {"$set": {"status": "approved"}})

    def skip_review(self, review_id: ObjectId):
        self.reviews.update_one({"_id": review_id}, {"$set": {"status": "skipped"}})

    def update_existing_from_review(self, review_id: ObjectId):
        review = self.reviews.find_one({"_id": review_id})
        if review and review["status"] == "pending":
            existing_id = review["existingEventId"]
            self.events.replace_one({"_id": ObjectId(existing_id)}, review["howlerData"])
            self.reviews.update_one({"_id": review_id}, {"$set": {"status": "approved"}})

    def get_run_history(self, limit: int = 20) -> list[dict]:
        return list(self.runs.find().sort("startedAt", -1).limit(limit))
