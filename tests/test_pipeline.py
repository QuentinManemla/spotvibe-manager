from unittest.mock import MagicMock, patch
from scraper.pipeline import ScrapeResult, run_pipeline


def test_run_pipeline_returns_result():
    """Integration-style test: mock external calls, verify pipeline flow."""
    mock_client = MagicMock()
    mock_client.fetch_page.side_effect = [
        '<html><body><a href="/test-event-123">Test Event</a></body></html>',
        """<html><head><script type="application/ld+json">
        {"@type": "Event", "name": "Test Event", "description": "Desc",
         "startDate": "2026-06-15T14:00:00+02:00", "endDate": "2026-06-15T23:00:00+02:00",
         "location": {"@type": "Place", "name": "Venue", "address": "123 St"},
         "image": "https://img.jpg",
         "offers": {"@type": "Offer", "price": "100.00", "priceCurrency": "ZAR"}}
        </script></head><body></body></html>""",
    ]

    mock_geocoder = MagicMock()
    mock_geocoder.geocode.return_value = {"lat": -33.0, "lon": 18.0, "province": "Western Cape"}

    mock_store = MagicMock()
    mock_store.find_existing_event.return_value = None
    mock_store.insert_event.return_value = "fake_id"
    mock_store.create_run_record.return_value = "run_id"

    mock_uploader = MagicMock()
    mock_uploader.upload_from_url.return_value = "aBcD3f5gHi.png"

    result = run_pipeline(
        client=mock_client,
        geocoder=mock_geocoder,
        store=mock_store,
        category_url="https://www.howler.co.za/categories/51",
        category_name="festivals",
        dry_run=False,
        uploader=mock_uploader,
    )

    assert isinstance(result, ScrapeResult)
    assert result.events_found == 1
    assert result.inserted == 1
    assert result.duplicates == 0
    mock_store.insert_event.assert_called_once()
    mock_uploader.upload_from_url.assert_called_once_with("https://img.jpg")
    inserted_event = mock_store.insert_event.call_args[0][0]
    assert inserted_event["imgPath"] == "aBcD3f5gHi.png"


def test_run_pipeline_dry_run_does_not_insert():
    mock_client = MagicMock()
    mock_client.fetch_page.side_effect = [
        '<html><body><a href="/ev">E</a></body></html>',
        """<html><head><script type="application/ld+json">
        {"@type": "Event", "name": "E", "description": "D",
         "startDate": "2026-06-15T14:00:00+02:00", "endDate": "2026-06-15T23:00:00+02:00",
         "location": {"@type": "Place", "name": "V", "address": "A"},
         "image": "i.jpg", "offers": {"@type": "Offer", "price": "50", "priceCurrency": "ZAR"}}
        </script></head><body></body></html>""",
    ]

    mock_geocoder = MagicMock()
    mock_geocoder.geocode.return_value = {"lat": 0, "lon": 0, "province": ""}

    mock_store = MagicMock()
    mock_store.create_run_record.return_value = "run_id"

    mock_uploader = MagicMock()

    result = run_pipeline(
        client=mock_client,
        geocoder=mock_geocoder,
        store=mock_store,
        category_url="https://www.howler.co.za/categories/51",
        category_name="festivals",
        dry_run=True,
        uploader=mock_uploader,
    )

    assert result.events_found == 1
    assert result.inserted == 0
    mock_store.insert_event.assert_not_called()
    mock_uploader.upload_from_url.assert_not_called()


def test_run_pipeline_flags_duplicates():
    mock_client = MagicMock()
    mock_client.fetch_page.side_effect = [
        '<html><body><a href="/ev">E</a></body></html>',
        """<html><head><script type="application/ld+json">
        {"@type": "Event", "name": "E", "description": "D",
         "startDate": "2026-06-15T14:00:00+02:00", "endDate": "2026-06-15T23:00:00+02:00",
         "location": {"@type": "Place", "name": "V", "address": "A"},
         "image": "i.jpg", "offers": {"@type": "Offer", "price": "50", "priceCurrency": "ZAR"}}
        </script></head><body></body></html>""",
    ]

    mock_geocoder = MagicMock()
    mock_geocoder.geocode.return_value = {"lat": 0, "lon": 0, "province": ""}

    mock_store = MagicMock()
    mock_store.find_existing_event.return_value = {"_id": "existing_123", "name": "E"}
    mock_store.create_run_record.return_value = "run_id"

    mock_uploader = MagicMock()
    mock_uploader.upload_from_url.return_value = "xYz123AbCd.png"

    result = run_pipeline(
        client=mock_client,
        geocoder=mock_geocoder,
        store=mock_store,
        category_url="https://www.howler.co.za/categories/51",
        category_name="festivals",
        dry_run=False,
        uploader=mock_uploader,
    )

    assert result.duplicates == 1
    assert result.inserted == 0
    mock_store.flag_for_review.assert_called_once()
    mock_store.insert_event.assert_not_called()


def test_process_single_event_stage_only_does_not_insert():
    from scraper.pipeline import process_single_event

    mock_client = MagicMock()
    mock_client.fetch_page.return_value = """<html><head><script type="application/ld+json">
    {"@type": "Event", "name": "Staged Festival", "description": "Desc",
     "startDate": "2026-06-15T14:00:00+02:00", "endDate": "2026-06-15T23:00:00+02:00",
     "location": {"@type": "Place", "name": "Venue", "address": "123 St"},
     "image": "https://img.jpg",
     "offers": {"@type": "Offer", "price": "200.00", "priceCurrency": "ZAR"}}
    </script></head><body></body></html>"""

    mock_geocoder = MagicMock()
    mock_geocoder.geocode.return_value = {"lat": -33.0, "lon": 18.0, "province": "Western Cape"}

    mock_store = MagicMock()
    mock_uploader = MagicMock()
    mock_uploader.upload_from_url.return_value = "test123.png"

    detail = process_single_event(
        url="https://howler.co.za/events/staged-festival",
        client=mock_client,
        geocoder=mock_geocoder,
        store=mock_store,
        dry_run=False,
        uploader=mock_uploader,
        stage_only=True,
    )

    assert detail["status"] == "staged"
    assert detail["name"] == "Staged Festival"
    assert "event_doc" in detail
    assert detail["event_doc"]["name"] == "Staged Festival"
    mock_store.find_existing_event.assert_not_called()
    mock_store.insert_event.assert_not_called()
    mock_uploader.upload_from_url.assert_called_once()
