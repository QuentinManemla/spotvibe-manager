import json
import re
from bs4 import BeautifulSoup
from urllib.parse import urljoin

_EXCLUDE_PATTERNS = re.compile(
    r"^/(categories|about|contact|terms|privacy|login|signup|register|organisers|how-it-works|#)"
)


def parse_listing_page(html: str, base_url: str) -> tuple[list[str], str | None]:
    """Extract event detail URLs and next page URL from a listing page."""
    soup = BeautifulSoup(html, "lxml")
    event_links = []
    next_page = None

    for a_tag in soup.find_all("a", href=True):
        href = a_tag["href"]

        if "page=" in href and "/categories/" in href:
            next_page = urljoin(base_url, href)
            continue

        if href.startswith(("http", "mailto:", "tel:", "#")):
            continue
        if _EXCLUDE_PATTERNS.match(href):
            continue
        if href.startswith("/") and href.count("/") == 1 and len(href) > 1:
            event_links.append(urljoin(base_url, href))

    return list(dict.fromkeys(event_links)), next_page


def parse_event_detail(html: str) -> dict | None:
    """Extract event data from JSON-LD structured data on a detail page."""
    soup = BeautifulSoup(html, "lxml")

    for script in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(script.string)
        except (json.JSONDecodeError, TypeError):
            continue

        if data.get("@type") != "Event":
            continue

        location = data.get("location", {})
        offers_raw = data.get("offers", [])
        performers_raw = data.get("performer", [])

        if isinstance(offers_raw, dict):
            offers_raw = [offers_raw]

        offers = []
        for o in offers_raw:
            offers.append({
                "name": o.get("name", ""),
                "price": o.get("price", "0"),
                "currency": o.get("priceCurrency", "ZAR"),
                "availability": o.get("availability", ""),
            })

        if isinstance(performers_raw, dict):
            performers_raw = [performers_raw]

        performers = []
        for p in performers_raw:
            if isinstance(p, dict) and p.get("name"):
                performers.append({
                    "name": p.get("name", ""),
                    "url": p.get("url", ""),
                })

        return {
            "name": data.get("name", ""),
            "description": data.get("description", ""),
            "start_date": data.get("startDate", ""),
            "end_date": data.get("endDate", ""),
            "address": location.get("address", ""),
            "venue_name": location.get("name", ""),
            "image": data.get("image", ""),
            "offers": offers,
            "performers": performers,
        }

    return None
