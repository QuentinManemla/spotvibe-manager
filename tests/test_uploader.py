import re
from unittest.mock import MagicMock, patch

from scraper.uploader import ImageUploader, _generate_filename


def test_generate_filename_format():
    filename = _generate_filename()
    assert re.match(r"^[A-Za-z0-9]{10}\.png$", filename)


def test_generate_filename_is_random():
    names = {_generate_filename() for _ in range(50)}
    assert len(names) > 1


@patch("scraper.uploader.requests.get")
@patch("scraper.uploader.GCSClient")
def test_upload_from_url_success(mock_gcs_class, mock_get):
    mock_response = MagicMock()
    mock_response.content = b"fake-image-bytes"
    mock_response.raise_for_status = MagicMock()
    mock_get.return_value = mock_response

    mock_bucket = MagicMock()
    mock_blob = MagicMock()
    mock_bucket.blob.return_value = mock_blob
    mock_client = MagicMock()
    mock_client.bucket.return_value = mock_bucket
    mock_gcs_class.from_service_account_json.return_value = mock_client

    uploader = ImageUploader("fake-sa.json", "envibe")
    result = uploader.upload_from_url("https://cdn.howler.co.za/poster.jpg")

    assert re.match(r"^[A-Za-z0-9]{10}\.png$", result)
    mock_get.assert_called_once_with("https://cdn.howler.co.za/poster.jpg", timeout=30)
    mock_bucket.blob.assert_called_once()
    blob_path = mock_bucket.blob.call_args[0][0]
    assert blob_path == f"images/{result}"
    mock_blob.upload_from_string.assert_called_once_with(b"fake-image-bytes", content_type="image/png")


@patch("scraper.uploader.requests.get")
@patch("scraper.uploader.GCSClient")
def test_upload_from_url_download_fails(mock_gcs_class, mock_get):
    mock_get.side_effect = Exception("Connection error")

    mock_client = MagicMock()
    mock_client.bucket.return_value = MagicMock()
    mock_gcs_class.from_service_account_json.return_value = mock_client

    uploader = ImageUploader("fake-sa.json", "envibe")
    result = uploader.upload_from_url("https://cdn.howler.co.za/poster.jpg")

    assert result == ""


@patch("scraper.uploader.requests.get")
@patch("scraper.uploader.GCSClient")
def test_upload_from_url_gcs_upload_fails(mock_gcs_class, mock_get):
    mock_response = MagicMock()
    mock_response.content = b"fake-image-bytes"
    mock_response.raise_for_status = MagicMock()
    mock_get.return_value = mock_response

    mock_bucket = MagicMock()
    mock_blob = MagicMock()
    mock_blob.upload_from_string.side_effect = Exception("GCS error")
    mock_bucket.blob.return_value = mock_blob
    mock_client = MagicMock()
    mock_client.bucket.return_value = mock_bucket
    mock_gcs_class.from_service_account_json.return_value = mock_client

    uploader = ImageUploader("fake-sa.json", "envibe")
    result = uploader.upload_from_url("https://cdn.howler.co.za/poster.jpg")

    assert result == ""
