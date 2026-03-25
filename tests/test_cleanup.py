from unittest.mock import MagicMock, patch

from scraper.cleanup import ImageCleanup


def _make_blob(name):
    b = MagicMock()
    b.name = name
    return b


def _make_cleanup(blobs, db_imgpaths):
    with patch("scraper.cleanup.GCSClient") as mock_gcs_class:
        mock_bucket = MagicMock()
        mock_bucket.list_blobs.return_value = [_make_blob(n) for n in blobs]
        mock_client = MagicMock()
        mock_client.bucket.return_value = mock_bucket
        mock_gcs_class.from_service_account_json.return_value = mock_client

        mock_db = MagicMock()
        mock_db["Events"].find.return_value = [{"imgPath": p} for p in db_imgpaths]

        cleanup = ImageCleanup("fake-sa.json", "envibe", mock_db)
        cleanup._bucket = mock_bucket
        return cleanup, mock_bucket


def test_find_orphans_returns_unreferenced_images():
    cleanup, _ = _make_cleanup(
        blobs=["images/aaaBBBccc1.png", "images/orphanXYZ1.png", "images/"],
        db_imgpaths=["aaaBBBccc1.png"],
    )
    orphans = cleanup.find_orphans()
    assert orphans == ["orphanXYZ1.png"]


def test_find_orphans_returns_empty_when_all_referenced():
    cleanup, _ = _make_cleanup(
        blobs=["images/aaaBBBccc1.png"],
        db_imgpaths=["aaaBBBccc1.png"],
    )
    assert cleanup.find_orphans() == []


def test_find_orphans_returns_all_when_none_referenced():
    cleanup, _ = _make_cleanup(
        blobs=["images/img1.png", "images/img2.png"],
        db_imgpaths=[],
    )
    orphans = cleanup.find_orphans()
    assert sorted(orphans) == ["img1.png", "img2.png"]


def test_delete_orphans_deletes_each_blob():
    cleanup, mock_bucket = _make_cleanup(blobs=[], db_imgpaths=[])
    mock_blob = MagicMock()
    mock_bucket.blob.return_value = mock_blob

    result = cleanup.delete_orphans(["img1.png", "img2.png"])

    assert result.deleted == ["img1.png", "img2.png"]
    assert result.errors == []
    assert mock_blob.delete.call_count == 2
    mock_bucket.blob.assert_any_call("images/img1.png")
    mock_bucket.blob.assert_any_call("images/img2.png")


def test_delete_orphans_records_errors_on_failure():
    cleanup, mock_bucket = _make_cleanup(blobs=[], db_imgpaths=[])
    mock_blob = MagicMock()
    mock_blob.delete.side_effect = Exception("GCS error")
    mock_bucket.blob.return_value = mock_blob

    result = cleanup.delete_orphans(["bad.png"])

    assert result.deleted == []
    assert len(result.errors) == 1
    assert "bad.png" in result.errors[0]
