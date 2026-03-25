from datetime import datetime, timezone
import mongomock
from scraper.store import EventStore


def _make_store():
    client = mongomock.MongoClient()
    db = client["Envibe-prod"]
    return EventStore(db=db), db


def _sample_event(name="Test Event", date=None, url="https://www.howler.co.za/test"):
    return {
        "name": name,
        "date": date or datetime(2026, 6, 15, 0, 0, 0, tzinfo=timezone.utc),
        "url": url,
        "address": "123 Test St",
        "type": "main",
        "price": 100.0,
        "description": "A test event",
    }


def test_insert_event():
    store, db = _make_store()
    event = _sample_event()
    result = store.insert_event(event)
    assert result is not None
    assert db["Events"].count_documents({}) == 1


def test_find_existing_event_by_name_and_date():
    store, db = _make_store()
    db["Events"].insert_one({
        "name": "Existing Event",
        "date": datetime(2026, 6, 15, 0, 0, 0, tzinfo=timezone.utc),
        "url": "https://other.com/event",
    })
    assert store.find_existing_event("Existing Event", datetime(2026, 6, 15, 0, 0, 0, tzinfo=timezone.utc), "https://howler.co.za/new") is not None
    assert store.find_existing_event("  existing event  ", datetime(2026, 6, 15, 0, 0, 0, tzinfo=timezone.utc), "https://howler.co.za/new") is not None


def test_find_existing_event_by_url():
    store, db = _make_store()
    db["Events"].insert_one({
        "name": "Some Event",
        "date": datetime(2026, 6, 15, 0, 0, 0, tzinfo=timezone.utc),
        "url": "https://www.howler.co.za/some-event",
    })
    assert store.find_existing_event("Different Name", datetime(2026, 1, 1, 0, 0, 0, tzinfo=timezone.utc), "https://www.howler.co.za/some-event") is not None


def test_find_existing_event_returns_none():
    store, db = _make_store()
    assert store.find_existing_event("New Event", datetime(2026, 6, 15, 0, 0, 0, tzinfo=timezone.utc), "https://howler.co.za/new") is None


def test_flag_for_review():
    store, db = _make_store()
    event_data = _sample_event()
    store.flag_for_review(event_data, "existing_id_123", "duplicate: name + date match")
    reviews = list(db["ScraperReview"].find({}))
    assert len(reviews) == 1
    assert reviews[0]["status"] == "pending"
    assert reviews[0]["existingEventId"] == "existing_id_123"
    assert reviews[0]["reason"] == "duplicate: name + date match"


def test_find_existing_event_returns_full_doc():
    store, db = _make_store()
    inserted = db["Events"].insert_one({
        "name": "Existing",
        "date": datetime(2026, 6, 15, 0, 0, 0, tzinfo=timezone.utc),
        "url": "https://howler.co.za/existing",
    })
    existing = store.find_existing_event("existing", datetime(2026, 6, 15, 0, 0, 0, tzinfo=timezone.utc), "https://howler.co.za/other")
    assert existing is not None
    assert str(existing["_id"]) == str(inserted.inserted_id)


def test_create_run_record():
    store, db = _make_store()
    run_id = store.create_run_record("festivals")
    assert run_id is not None
    run = db["ScraperRuns"].find_one({"_id": run_id})
    assert run["category"] == "festivals"
    assert run["eventsFound"] == 0


def test_update_run_record():
    store, db = _make_store()
    run_id = store.create_run_record("all")
    store.update_run_record(run_id, events_found=10, inserted=7, duplicates=2, failures=1)
    run = db["ScraperRuns"].find_one({"_id": run_id})
    assert run["eventsFound"] == 10
    assert run["inserted"] == 7
    assert run["completedAt"] is not None
