import json
import re
from bs4 import BeautifulSoup, Tag
from urllib.parse import urljoin, urlparse


def _clean_html(text: str) -> str:
    """Strip HTML tags from text, preserving readable whitespace."""
    if not text:
        return ""
    soup = BeautifulSoup(text, "lxml")
    return re.sub(r"\s+", " ", soup.get_text(separator=" ")).strip()

# Non-event paths to exclude (relative paths)
_EXCLUDE_PATHS = {
    "categories", "about", "contact", "contact_us", "terms", "terms_and_conditions",
    "privacy", "privacy_policy", "legal", "login", "signup", "sign_up", "sign_in",
    "register", "organisers", "how-it-works", "users", "help",
}


def _is_event_link(href: str, base_url: str) -> str | None:
    """Check if a href is an event link. Returns the clean URL or None."""
    parsed_base = urlparse(base_url)

    # Handle full URLs (e.g., https://www.howler.co.za/event-slug?utm_...)
    if href.startswith(("http://", "https://")):
        parsed = urlparse(href)
        # Must be same host as Howler
        if parsed.hostname != parsed_base.hostname:
            return None
        path = parsed.path
    elif href.startswith("/"):
        path = href
    else:
        return None

    # Skip anchors, mailto, tel
    if href.startswith(("mailto:", "tel:", "#")):
        return None

    # Must be a top-level path like /event-slug (no nested paths)
    path = path.rstrip("/")
    if not path or path.count("/") != 1:
        return None

    # Extract the slug (everything after /)
    slug = path.lstrip("/").split("?")[0]
    if not slug:
        return None

    # Exclude known non-event paths
    if slug.lower() in _EXCLUDE_PATHS:
        return None

    # Return clean URL without UTM params
    return f"{base_url.rstrip('/')}/{slug}"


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

        event_url = _is_event_link(href, base_url)
        if event_url:
            event_links.append(event_url)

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
        # Handle address as either a string or a PostalAddress object
        address_raw = location.get("address", "")
        if isinstance(address_raw, dict):
            address = address_raw.get("streetAddress", "")
        else:
            address = address_raw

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
            "description": _clean_html(data.get("description", "")),
            "start_date": data.get("startDate", ""),
            "end_date": data.get("endDate", ""),
            "address": address,
            "venue_name": location.get("name", ""),
            "image": data.get("image", [""])[0] if isinstance(data.get("image"), list) else data.get("image", ""),
            "offers": offers,
            "performers": performers,
        }

    return None
