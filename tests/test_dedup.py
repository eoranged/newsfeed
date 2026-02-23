from newsfeed.models import NewsItem
from newsfeed.processor.dedup import _normalize_url, _titles_similar, deduplicate


def _make_item(id, title, url, score=0, processed=False):
    item = NewsItem(
        source_type="test",
        external_id=f"test:{id}",
        title=title,
        url=url,
        score=score,
        processed=processed,
    )
    item.id = id
    return item


def test_normalize_url():
    assert _normalize_url("https://www.example.com/path/") == "example.com/path"
    assert _normalize_url("http://example.com/path") == "example.com/path"
    assert _normalize_url("https://example.com/path#anchor") == "example.com/path"


def test_titles_similar():
    assert _titles_similar("Hello World", "Hello World")
    assert _titles_similar("Hello World", "hello world")
    assert not _titles_similar("Hello World", "Goodbye Moon")
    assert not _titles_similar("", "test")


def test_deduplicate_by_url():
    existing = _make_item(1, "Original Title", "https://example.com/article", score=100, processed=True)
    duplicate = _make_item(2, "Different Title", "https://www.example.com/article/", score=50)

    to_remove = deduplicate([duplicate], [existing, duplicate])
    assert duplicate in to_remove


def test_deduplicate_by_title():
    existing = _make_item(1, "Breaking: Major Tech Company Launches New Product", "https://a.com/1", score=100, processed=True)
    duplicate = _make_item(2, "Breaking: Major Tech Company Launches New Product", "https://b.com/2", score=50)

    to_remove = deduplicate([duplicate], [existing, duplicate])
    assert duplicate in to_remove


def test_no_false_dedup():
    item1 = _make_item(1, "Python 3.13 Released", "https://a.com/1", score=100, processed=True)
    item2 = _make_item(2, "Rust 2.0 Announced", "https://b.com/2", score=50)

    to_remove = deduplicate([item2], [item1, item2])
    assert len(to_remove) == 0
