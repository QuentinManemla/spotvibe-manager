from datetime import datetime, timezone
from scraper.mapper import map_to_envibe_event


SAMPLE_PARSED = {
    "name": "Test Festival",
    "description": "A great event",
    "start_date": "2026-06-15T14:00:00+02:00",
    "end_date": "2026-06-15T23:00:00+02:00",
    "address": "123 Main St, Cape Town",
    "venue_name": "Cool Venue",
    "image": "https://cdn.howler.co.za/poster.jpg",
    "offers": [
        {"name": "Early Bird", "price": "150.00", "currency": "ZAR", "availability": ""},
        {"name": "General", "price": "300.00", "currency": "ZAR", "availability": ""},
    ],
    "performers": [
        {"name": "DJ Test", "url": "https://instagram.com/djtest"},
    ],
}

GEOCODE_RESULT = {"lat": -33.93, "lon": 18.37, "province": "Western Cape"}


def test_maps_basic_fields():
    event = map_to_envibe_event(SAMPLE_PARSED, GEOCODE_RESULT, "https://www.howler.co.za/test-fest")
    assert event["name"] == "Test Festival"
    assert event["description"] == "A great event"
    assert event["address"] == "123 Main St, Cape Town"
    assert event["type"] == "main"
    assert event["phoneNumber"] == ""
    assert event["url"] == "https://www.howler.co.za/test-fest"


def test_maps_date_as_utc_midnight():
    event = map_to_envibe_event(SAMPLE_PARSED, GEOCODE_RESULT, "https://howler.co.za/x")
    assert event["date"] == datetime(2026, 6, 15, 0, 0, 0, tzinfo=timezone.utc)


def test_maps_time_as_hh_mm_ss_string():
    event = map_to_envibe_event(SAMPLE_PARSED, GEOCODE_RESULT, "https://howler.co.za/x")
    assert event["startTime"] == "14:00:00"
    assert event["endTime"] == "23:00:00"


def test_maps_price_as_lowest_float():
    event = map_to_envibe_event(SAMPLE_PARSED, GEOCODE_RESULT, "https://howler.co.za/x")
    assert event["price"] == 150.0


def test_maps_geocode_result():
    event = map_to_envibe_event(SAMPLE_PARSED, GEOCODE_RESULT, "https://howler.co.za/x")
    assert event["lat"] == -33.93
    assert event["lon"] == 18.37
    assert event["province"] == "Western Cape"


def test_maps_artists_with_correct_bson_casing():
    event = map_to_envibe_event(SAMPLE_PARSED, GEOCODE_RESULT, "https://howler.co.za/x")
    assert len(event["artists"]) == 1
    artist = event["artists"][0]
    assert artist["_id"] is None
    assert artist["name"] == "DJ Test"
    assert artist["imageUrl"] == ""
    assert artist["Url"] == "https://instagram.com/djtest"  # Capital U
    assert artist["Genres"] == []  # Capital G
    assert artist["follows"] == 0


def test_maps_ticket_categories_with_correct_bson_casing():
    event = map_to_envibe_event(SAMPLE_PARSED, GEOCODE_RESULT, "https://howler.co.za/x")
    assert len(event["ticketCategories"]) == 2
    cat = event["ticketCategories"][0]
    assert cat["Name"] == "Early Bird"  # Capital N
    assert cat["Price"] == 150.0        # Capital P
    assert cat["isSoldOut"] is False


def test_maps_single_offer_as_general_admission():
    parsed = {**SAMPLE_PARSED, "offers": [{"name": "", "price": "200.00", "currency": "ZAR", "availability": ""}]}
    event = map_to_envibe_event(parsed, GEOCODE_RESULT, "https://howler.co.za/x")
    assert event["ticketCategories"][0]["Name"] == "General Admission"
    assert event["ticketCategories"][0]["Price"] == 200.0


def test_maps_empty_list_fields():
    event = map_to_envibe_event(SAMPLE_PARSED, GEOCODE_RESULT, "https://howler.co.za/x")
    assert event["reelIds"] == []
    assert event["images"] == []
    assert event["follows"] == []
    assert event["specialInstructions"] == []
    assert event["reels"] == []


def test_maps_multi_day_dates():
    parsed = {
        **SAMPLE_PARSED,
        "start_date": "2026-07-10T10:00:00+02:00",
        "end_date": "2026-07-12T22:00:00+02:00",
    }
    event = map_to_envibe_event(parsed, GEOCODE_RESULT, "https://howler.co.za/x")
    assert len(event["dates"]) == 3  # July 10, 11, 12
    assert event["dates"][0] == datetime(2026, 7, 10, 0, 0, 0, tzinfo=timezone.utc)
    assert event["dates"][2] == datetime(2026, 7, 12, 0, 0, 0, tzinfo=timezone.utc)


def test_maps_image_path_fallback_to_url():
    event = map_to_envibe_event(SAMPLE_PARSED, GEOCODE_RESULT, "https://howler.co.za/x")
    assert event["imgPath"] == "https://cdn.howler.co.za/poster.jpg"


def test_maps_image_path_uses_uploaded_filename():
    event = map_to_envibe_event(SAMPLE_PARSED, GEOCODE_RESULT, "https://howler.co.za/x", img_filename="aBcD3f5gHi.png")
    assert event["imgPath"] == "aBcD3f5gHi.png"


def test_maps_sold_out_from_availability():
    parsed = {
        **SAMPLE_PARSED,
        "offers": [
            {"name": "Early Bird", "price": "150.00", "currency": "ZAR", "availability": "https://schema.org/SoldOut"},
            {"name": "General", "price": "300.00", "currency": "ZAR", "availability": "https://schema.org/InStock"},
        ],
    }
    event = map_to_envibe_event(parsed, GEOCODE_RESULT, "https://howler.co.za/x")
    assert event["ticketCategories"][0]["isSoldOut"] is True
    assert event["ticketCategories"][1]["isSoldOut"] is False
