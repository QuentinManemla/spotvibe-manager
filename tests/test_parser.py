from scraper.parser import parse_listing_page, parse_event_detail


LISTING_HTML = """
<html><body>
<a href="/event-one-123">Event One</a>
<a href="/event-two-456">Event Two</a>
<a href="https://www.howler.co.za/full-url-event?utm_campaign=Test&utm_medium=Web">Full URL Event</a>
<a href="/categories/51?page=2">Load More</a>
<a href="/about">About</a>
<a href="/legal">Legal</a>
<a href="/users/sign_in">Sign In</a>
<a href="https://help.howler.co.za">Help</a>
</body></html>
"""


def test_parse_listing_extracts_event_links():
    links, next_page = parse_listing_page(LISTING_HTML, "https://www.howler.co.za")
    assert len(links) == 3
    assert "https://www.howler.co.za/event-one-123" in links
    assert "https://www.howler.co.za/event-two-456" in links
    assert "https://www.howler.co.za/full-url-event" in links


def test_parse_listing_excludes_non_event_links():
    links, _ = parse_listing_page(LISTING_HTML, "https://www.howler.co.za")
    urls_str = " ".join(links)
    assert "legal" not in urls_str
    assert "about" not in urls_str
    assert "sign_in" not in urls_str
    assert "help.howler" not in urls_str


def test_parse_listing_detects_next_page():
    links, next_page = parse_listing_page(LISTING_HTML, "https://www.howler.co.za")
    assert next_page == "https://www.howler.co.za/categories/51?page=2"


def test_parse_listing_no_next_page():
    html = "<html><body><a href='/event-one'>E1</a></body></html>"
    links, next_page = parse_listing_page(html, "https://www.howler.co.za")
    assert next_page is None


DETAIL_HTML = """
<html><head>
<script type="application/ld+json">
{
  "@context": "https://schema.org",
  "@type": "Event",
  "name": "Test Festival 2026",
  "description": "A great festival",
  "startDate": "2026-06-15T14:00:00+02:00",
  "endDate": "2026-06-15T23:00:00+02:00",
  "location": {
    "@type": "Place",
    "name": "Cool Venue",
    "address": "123 Main St, Cape Town"
  },
  "image": "https://cdn.howler.co.za/poster.jpg",
  "offers": [
    {
      "@type": "Offer",
      "name": "Early Bird",
      "price": "150.00",
      "priceCurrency": "ZAR",
      "availability": "https://schema.org/InStock"
    },
    {
      "@type": "Offer",
      "name": "General",
      "price": "300.00",
      "priceCurrency": "ZAR",
      "availability": "https://schema.org/InStock"
    }
  ],
  "performer": [
    {"@type": "Person", "name": "DJ Test", "url": "https://instagram.com/djtest"}
  ]
}
</script>
</head><body></body></html>
"""


def test_parse_event_detail_extracts_json_ld():
    data = parse_event_detail(DETAIL_HTML)
    assert data is not None
    assert data["name"] == "Test Festival 2026"
    assert data["description"] == "A great festival"


def test_parse_event_detail_strips_html_from_description():
    html = DETAIL_HTML.replace(
        '"description": "A great festival"',
        '"description": "<p>A <strong>great</strong> festival</p><br><p>Come join us!</p>"',
    )
    data = parse_event_detail(html)
    assert data["description"] == "A great festival Come join us!"


def test_parse_event_detail_extracts_dates():
    data = parse_event_detail(DETAIL_HTML)
    assert data["start_date"] == "2026-06-15T14:00:00+02:00"
    assert data["end_date"] == "2026-06-15T23:00:00+02:00"


def test_parse_event_detail_extracts_location():
    data = parse_event_detail(DETAIL_HTML)
    assert data["address"] == "123 Main St, Cape Town"
    assert data["venue_name"] == "Cool Venue"


def test_parse_event_detail_extracts_offers():
    data = parse_event_detail(DETAIL_HTML)
    assert len(data["offers"]) == 2
    assert data["offers"][0]["name"] == "Early Bird"
    assert data["offers"][0]["price"] == "150.00"


def test_parse_event_detail_extracts_performers():
    data = parse_event_detail(DETAIL_HTML)
    assert len(data["performers"]) == 1
    assert data["performers"][0]["name"] == "DJ Test"
    assert data["performers"][0]["url"] == "https://instagram.com/djtest"


def test_parse_event_detail_extracts_image():
    data = parse_event_detail(DETAIL_HTML)
    assert data["image"] == "https://cdn.howler.co.za/poster.jpg"


def test_parse_event_detail_extracts_image_from_list():
    html = DETAIL_HTML.replace(
        '"image": "https://cdn.howler.co.za/poster.jpg"',
        '"image": ["https://cdn.howler.co.za/poster.jpg"]',
    )
    data = parse_event_detail(html)
    assert data["image"] == "https://cdn.howler.co.za/poster.jpg"


def test_parse_event_detail_returns_none_for_no_json_ld():
    html = "<html><body>No structured data</body></html>"
    data = parse_event_detail(html)
    assert data is None


MULTI_DAY_HTML = """
<html><head>
<script type="application/ld+json">
{
  "@context": "https://schema.org",
  "@type": "Event",
  "name": "Weekend Fest",
  "description": "Two day event",
  "startDate": "2026-07-10T10:00:00+02:00",
  "endDate": "2026-07-12T22:00:00+02:00",
  "location": {"@type": "Place", "name": "Park", "address": "Park Rd"},
  "image": "https://cdn.howler.co.za/img.jpg",
  "offers": {"@type": "Offer", "price": "200.00", "priceCurrency": "ZAR"}
}
</script>
</head><body></body></html>
"""


def test_parse_event_detail_handles_single_offer_object():
    data = parse_event_detail(MULTI_DAY_HTML)
    assert len(data["offers"]) == 1
    assert data["offers"][0]["price"] == "200.00"


def test_parse_event_detail_handles_no_performers():
    data = parse_event_detail(MULTI_DAY_HTML)
    assert data["performers"] == []


POSTAL_ADDRESS_HTML = """
<html><head>
<script type="application/ld+json">
{
  "@context": "https://schema.org",
  "@type": "Event",
  "name": "Postal Test",
  "description": "Test",
  "startDate": "2026-06-15T14:00:00+02:00",
  "endDate": "2026-06-15T23:00:00+02:00",
  "location": {
    "@type": "Place",
    "name": "Venue",
    "address": {"@type": "PostalAddress", "streetAddress": "6 Aasvoel Street Meredale"}
  },
  "image": "img.jpg",
  "offers": {"@type": "Offer", "price": "50", "priceCurrency": "ZAR"}
}
</script>
</head><body></body></html>
"""


def test_parse_event_detail_handles_postal_address_object():
    data = parse_event_detail(POSTAL_ADDRESS_HTML)
    assert data["address"] == "6 Aasvoel Street Meredale"
