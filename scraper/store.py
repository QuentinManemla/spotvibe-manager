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

    def find_existing_event(self, name: str, date: datetime, url: str) -> dict | None:
        """Single query to find an existing event by URL or name+date.
        Returns the full event document or None.
        """
        normalized_name = re.sub(r"\s+", " ", name.strip().lower())
        existing = self.events.find_one({"url": url})
        if existing:
            return existing
        name_pattern = re.compile(f"^\\s*{re.escape(normalized_name)}\\s*$", re.IGNORECASE)
        existing = self.events.find_one({"name": name_pattern, "date": date})
        if existing:
            return existing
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

    def cleanup_stale_reviews(self) -> int:
        """Remove pending reviews whose existing event no longer exists in the DB."""
        pending = self.reviews.find({"status": "pending"})
        stale_ids = []
        for review in pending:
            existing_id = review.get("existingEventId")
            if not existing_id or existing_id == "None":
                stale_ids.append(review["_id"])
                continue
            try:
                if not self.events.find_one({"_id": ObjectId(existing_id)}):
                    stale_ids.append(review["_id"])
            except Exception:
                stale_ids.append(review["_id"])
        if stale_ids:
            self.reviews.update_many(
                {"_id": {"$in": stale_ids}},
                {"$set": {"status": "stale", "resolvedAt": datetime.now(timezone.utc)}},
            )
        return len(stale_ids)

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
