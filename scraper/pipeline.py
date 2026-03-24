import logging
from dataclasses import dataclass, field
from scraper.client import HowlerClient
from scraper.parser import parse_listing_page, parse_event_detail
from scraper.geocoder import Geocoder
from scraper.mapper import map_to_envibe_event
from scraper.store import EventStore
from scraper.config import HOWLER_BASE_URL

logger = logging.getLogger("howler-scraper")


@dataclass
class ScrapeResult:
    category: str = ""
    events_found: int = 0
    inserted: int = 0
    duplicates: int = 0
    failures: int = 0
    details: list = field(default_factory=list)


def run_pipeline(
    client: HowlerClient,
    geocoder: Geocoder,
    store: EventStore,
    category_url: str,
    category_name: str,
    dry_run: bool = False,
    progress_callback=None,
) -> ScrapeResult:
    result = ScrapeResult(category=category_name)

    if not dry_run:
        run_id = store.create_run_record(category_name)

    logger.info(f"Scraping {category_name} ({category_url})...")
    event_urls = []
    current_url = category_url
    page = 1

    while current_url:
        logger.info(f"  Fetching page {page}...")
        try:
            html = client.fetch_page(current_url)
        except Exception as e:
            logger.error(f"  Failed to fetch listing page {page}: {e}")
            break
        links, next_page = parse_listing_page(html, HOWLER_BASE_URL)
        event_urls.extend(links)
        current_url = next_page
        page += 1

    result.events_found = len(event_urls)
    logger.info(f"  Found {result.events_found} events across {page - 1} pages")

    for i, url in enumerate(event_urls):
        if progress_callback:
            progress_callback(i + 1, result.events_found, f"Processing: {url}")

        try:
            detail_html = client.fetch_page(url)
        except Exception as e:
            logger.error(f"  Failed to fetch {url}: {e}")
            result.failures += 1
            result.details.append({"url": url, "status": "fetch_failed", "error": str(e)})
            continue

        parsed = parse_event_detail(detail_html)
        if parsed is None:
            logger.warning(f"  No JSON-LD found: {url}")
            result.failures += 1
            result.details.append({"url": url, "status": "parse_failed"})
            continue

        geocode_result = geocoder.geocode(parsed.get("address", ""))
        event_doc = map_to_envibe_event(parsed, geocode_result, url)

        if dry_run:
            logger.info(f"  [DRY RUN] Would insert: {event_doc['name']} ({event_doc['date'].date()})")
            result.details.append({"url": url, "status": "dry_run", "name": event_doc["name"]})
            continue

        if store.is_duplicate(event_doc["name"], event_doc["date"], url):
            existing_id = store.get_existing_event_id(event_doc["name"], event_doc["date"], url)
            store.flag_for_review(event_doc, str(existing_id), "duplicate: name + date or URL match")
            result.duplicates += 1
            logger.info(f"  Duplicate: {event_doc['name']} ({event_doc['date'].date()}) -> flagged for review")
            result.details.append({"url": url, "status": "duplicate", "name": event_doc["name"]})
            continue

        store.insert_event(event_doc)
        result.inserted += 1
        logger.info(f"  Inserted: {event_doc['name']} ({event_doc['date'].date()})")
        result.details.append({"url": url, "status": "inserted", "name": event_doc["name"]})

    if not dry_run:
        store.update_run_record(run_id, result.events_found, result.inserted, result.duplicates, result.failures)

    logger.info(f"\n  Summary: {result.inserted} inserted, {result.duplicates} duplicates flagged, {result.failures} failures")
    return result
