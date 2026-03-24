import responses
import mongomock
from scraper.geocoder import Geocoder


def _make_geocoder():
    client = mongomock.MongoClient()
    db = client["Envibe-prod"]
    return Geocoder(db=db, api_key="fake-key")


@responses.activate
def test_geocode_returns_lat_lon_province():
    responses.add(
        responses.GET,
        "https://maps.googleapis.com/maps/api/geocode/json",
        json={
            "status": "OK",
            "results": [{
                "geometry": {"location": {"lat": -33.93, "lng": 18.37}},
                "address_components": [
                    {"long_name": "Western Cape", "types": ["administrative_area_level_1"]}
                ],
            }],
        },
    )
    geocoder = _make_geocoder()
    result = geocoder.geocode("123 Main St, Cape Town")
    assert result["lat"] == -33.93
    assert result["lon"] == 18.37
    assert result["province"] == "Western Cape"


@responses.activate
def test_geocode_caches_result():
    responses.add(
        responses.GET,
        "https://maps.googleapis.com/maps/api/geocode/json",
        json={
            "status": "OK",
            "results": [{
                "geometry": {"location": {"lat": -26.2, "lng": 28.0}},
                "address_components": [
                    {"long_name": "Gauteng", "types": ["administrative_area_level_1"]}
                ],
            }],
        },
    )
    geocoder = _make_geocoder()

    result1 = geocoder.geocode("456 Test Rd, Johannesburg")
    assert result1["province"] == "Gauteng"

    result2 = geocoder.geocode("456 Test Rd, Johannesburg")
    assert result2["lat"] == -26.2
    assert len(responses.calls) == 1  # Only one API call was made


@responses.activate
def test_geocode_returns_zeros_on_failure():
    responses.add(
        responses.GET,
        "https://maps.googleapis.com/maps/api/geocode/json",
        json={"status": "ZERO_RESULTS", "results": []},
    )
    geocoder = _make_geocoder()
    result = geocoder.geocode("TBA")
    assert result["lat"] == 0.0
    assert result["lon"] == 0.0
    assert result["province"] == ""
