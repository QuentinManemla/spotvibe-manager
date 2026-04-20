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
    stopped: bool = False
    remaining_urls: list = field(default_factory=list)
    details: list = field(default_factory=list)


def discover_event_urls(client: HowlerClient, category_url: str, page_callback=None) -> list[str]:
    """Fetch all event URLs from paginated listing pages."""
    event_urls = []
    current_url = category_url
    page = 1

    while current_url:
        logger.info(f"  Fetching listing page {page}...")
        if page_callback:
            page_callback(page, len(event_urls))
        try:
            html = client.fetch_page(current_url)
        except Exception as e:
            logger.error(f"  Failed to fetch listing page {page}: {e}")
            break
        links, next_page = parse_listing_page(html, HOWLER_BASE_URL)
        event_urls.extend(links)
        current_url = next_page
        page += 1

    logger.info(f"  Found {len(event_urls)} events across {page - 1} pages")
    return event_urls


def process_single_event(
    url: str,
    client: HowlerClient,
    geocoder: Geocoder,
    store: EventStore,
    dry_run: bool = False,
    uploader=None,
    stage_only: bool = False,
) -> dict:
    """Process a single event URL. Returns a detail dict with status and metadata.

    stage_only: skips duplicate check and DB insert; returns the full event_doc for
        dashboard session state. Image upload still runs. Takes no effect when
        dry_run=True (dry_run takes precedence and skips image upload too).
    """
    try:
        detail_html = client.fetch_page(url)
    except Exception as e:
        logger.error(f"  Failed to fetch {url}: {e}")
        return {"url": url, "status": "fetch_failed", "error": str(e)}

    parsed = parse_event_detail(detail_html)
    if parsed is None:
        logger.warning(f"  No JSON-LD found: {url}")
        return {"url": url, "status": "parse_failed"}

    geocode_result = geocoder.geocode(parsed.get("address", ""))

    img_filename = ""
    if not dry_run and uploader and parsed.get("image"):
        img_filename = uploader.upload_from_url(parsed["image"])

    event_doc = map_to_envibe_event(parsed, geocode_result, url, img_filename=img_filename)

    if dry_run:
        logger.info(f"  [DRY RUN] Would insert: {event_doc['name']} ({event_doc['date'].date()})")
        return {"url": url, "status": "dry_run", "name": event_doc["name"]}

    if stage_only:
        logger.info(f"  Staged: {event_doc['name']} ({event_doc['date'].date()})")
        return {"url": url, "status": "staged", "name": event_doc["name"], "event_doc": event_doc}

    existing = store.find_existing_event(event_doc["name"], event_doc["date"], url)
    if existing:
        store.flag_for_review(event_doc, str(existing["_id"]), "duplicate: name + date or URL match")
        logger.info(f"  Duplicate: {event_doc['name']} ({event_doc['date'].date()}) -> flagged for review")
        return {"url": url, "status": "duplicate", "name": event_doc["name"]}

    store.insert_event(event_doc)
    logger.info(f"  Inserted: {event_doc['name']} ({event_doc['date'].date()})")
    return {"url": url, "status": "inserted", "name": event_doc["name"], "img": img_filename}


def run_pipeline(
    client: HowlerClient,
    geocoder: Geocoder,
    store: EventStore,
    category_url: str,
    category_name: str,
    dry_run: bool = False,
    progress_callback=None,
    uploader=None,
    should_stop=None,
) -> ScrapeResult:
    """Full pipeline for CLI usage. Dashboard uses discover + process_single_event instead."""
    result = ScrapeResult(category=category_name)

    if not dry_run:
        run_id = store.create_run_record(category_name)

    def _notify(current, total, message, level="info", event_name="", status=""):
        if progress_callback:
            progress_callback(current, total, message, level=level, event_name=event_name, status=status)

    event_urls = discover_event_urls(client, category_url)
    result.events_found = len(event_urls)
    _notify(0, result.events_found, f"Found {result.events_found} events", status="found")

    for i, url in enumerate(event_urls):
        if should_stop and should_stop():
            result.remaining_urls = event_urls[i:]
            result.stopped = True
            _notify(i, result.events_found, "Stopped by user", level="warning", status="stopped")
            break

        idx = i + 1
        _notify(idx, result.events_found, f"Processing: {url}", status="fetching")

        detail = process_single_event(url, client, geocoder, store, dry_run, uploader)
        result.details.append(detail)

        if detail["status"] == "inserted":
            result.inserted += 1
            _notify(idx, result.events_found, f"Inserted: {detail.get('name', url)}", level="success", status="inserted")
        elif detail["status"] == "duplicate":
            result.duplicates += 1
            _notify(idx, result.events_found, f"Duplicate: {detail.get('name', url)}", level="warning", status="duplicate")
        elif detail["status"] in ("fetch_failed", "parse_failed"):
            result.failures += 1
            _notify(idx, result.events_found, f"Failed: {url}", level="error", status=detail["status"])
        elif detail["status"] == "dry_run":
            _notify(idx, result.events_found, f"[DRY RUN] {detail.get('name', url)}", status="dry_run")

    if not dry_run:
        store.update_run_record(run_id, result.events_found, result.inserted, result.duplicates, result.failures)

    logger.info(f"\n  Summary: {result.inserted} inserted, {result.duplicates} duplicates, {result.failures} failures")
    return result
