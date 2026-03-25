from datetime import datetime, timedelta, timezone
from dateutil import parser as dateutil_parser


def map_to_envibe_event(parsed: dict, geocode: dict, howler_url: str, img_filename: str = "") -> dict:
    """Map parsed Howler JSON-LD data to an Envibe Event MongoDB document."""
    start_dt = dateutil_parser.isoparse(parsed["start_date"])
    end_dt = dateutil_parser.isoparse(parsed["end_date"]) if parsed.get("end_date") else start_dt

    start_date_utc = datetime(start_dt.year, start_dt.month, start_dt.day, tzinfo=timezone.utc)
    end_date_utc = datetime(end_dt.year, end_dt.month, end_dt.day, tzinfo=timezone.utc)

    dates = []
    current = start_date_utc
    while current <= end_date_utc:
        dates.append(current)
        current += timedelta(days=1)

    start_time = start_dt.strftime("%H:%M:%S")
    end_time = end_dt.strftime("%H:%M:%S")

    prices = []
    for o in parsed.get("offers", []):
        try:
            prices.append(float(o["price"]))
        except (ValueError, TypeError):
            pass
    price = min(prices) if prices else 0.0

    artists = []
    for p in parsed.get("performers", []):
        artists.append({
            "_id": None,
            "name": p.get("name", ""),
            "imageUrl": "",
            "Url": p.get("url", ""),
            "Genres": [],
            "follows": 0,
        })

    ticket_categories = []
    for o in parsed.get("offers", []):
        name = o.get("name", "").strip()
        if not name:
            name = "General Admission"
        try:
            cat_price = float(o["price"])
        except (ValueError, TypeError):
            cat_price = 0.0
        is_sold_out = "SoldOut" in o.get("availability", "")
        ticket_categories.append({
            "Name": name,
            "Price": cat_price,
            "isSoldOut": is_sold_out,
        })

    return {
        "name": parsed.get("name", ""),
        "address": parsed.get("address", ""),
        "phoneNumber": "",
        "type": "main",
        "price": price,
        "imgPath": img_filename if img_filename else parsed.get("image", ""),
        "province": geocode.get("province", ""),
        "url": howler_url,
        "lat": geocode.get("lat", 0.0),
        "lon": geocode.get("lon", 0.0),
        "description": parsed.get("description", ""),
        "startTime": start_time,
        "endTime": end_time,
        "date": start_date_utc,
        "dates": dates,
        "reelIds": [],
        "follows": [],
        "artists": artists,
        "images": [],
        "specialInstructions": [],
        "reels": [],
        "ticketCategories": ticket_categories,
    }
