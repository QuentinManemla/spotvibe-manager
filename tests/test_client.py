import responses
import pytest
from scraper.client import HowlerClient


@responses.activate
def test_fetch_page_returns_html():
    responses.add(responses.GET, "https://www.howler.co.za/categories/51",
                  body="<html><body>events</body></html>", status=200)
    client = HowlerClient(delay_seconds=0)
    html = client.fetch_page("https://www.howler.co.za/categories/51")
    assert "events" in html


@responses.activate
def test_fetch_page_retries_on_failure():
    responses.add(responses.GET, "https://www.howler.co.za/test", status=500)
    responses.add(responses.GET, "https://www.howler.co.za/test", status=500)
    responses.add(responses.GET, "https://www.howler.co.za/test",
                  body="<html>ok</html>", status=200)
    client = HowlerClient(delay_seconds=0)
    html = client.fetch_page("https://www.howler.co.za/test")
    assert "ok" in html


@responses.activate
def test_fetch_page_raises_after_max_retries():
    responses.add(responses.GET, "https://www.howler.co.za/fail", status=500)
    responses.add(responses.GET, "https://www.howler.co.za/fail", status=500)
    responses.add(responses.GET, "https://www.howler.co.za/fail", status=500)
    client = HowlerClient(delay_seconds=0, max_retries=3)
    with pytest.raises(Exception, match="Failed to fetch"):
        client.fetch_page("https://www.howler.co.za/fail")
