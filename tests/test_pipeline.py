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
    mock_store.is_duplicate.return_value = False
    mock_store.insert_event.return_value = "fake_id"
    mock_store.create_run_record.return_value = "run_id"

    result = run_pipeline(
        client=mock_client,
        geocoder=mock_geocoder,
        store=mock_store,
        category_url="https://www.howler.co.za/categories/51",
        category_name="festivals",
        dry_run=False,
    )

    assert isinstance(result, ScrapeResult)
    assert result.events_found == 1
    assert result.inserted == 1
    assert result.duplicates == 0
    mock_store.insert_event.assert_called_once()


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

    result = run_pipeline(
        client=mock_client,
        geocoder=mock_geocoder,
        store=mock_store,
        category_url="https://www.howler.co.za/categories/51",
        category_name="festivals",
        dry_run=True,
    )

    assert result.events_found == 1
    assert result.inserted == 0
    mock_store.insert_event.assert_not_called()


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
    mock_store.is_duplicate.return_value = True
    mock_store.get_existing_event_id.return_value = "existing_123"
    mock_store.create_run_record.return_value = "run_id"

    result = run_pipeline(
        client=mock_client,
        geocoder=mock_geocoder,
        store=mock_store,
        category_url="https://www.howler.co.za/categories/51",
        category_name="festivals",
        dry_run=False,
    )

    assert result.duplicates == 1
    assert result.inserted == 0
    mock_store.flag_for_review.assert_called_once()
    mock_store.insert_event.assert_not_called()
