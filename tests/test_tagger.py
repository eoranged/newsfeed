from newsfeed.models import NewsItem
from newsfeed.processor.tagger import _fallback_summary, _parse_response


def test_parse_valid_json():
    response = '{"summary": "A test summary", "tags": ["python", "ai"]}'
    summary, tags = _parse_response(response, "Default")
    assert summary == "A test summary"
    assert tags == ["python", "ai"]


def test_parse_json_in_markdown():
    response = '```json\n{"summary": "Test", "tags": ["rust"]}\n```'
    summary, tags = _parse_response(response, "Default")
    assert summary == "Test"
    assert tags == ["rust"]


def test_parse_invalid_json():
    response = "This is not JSON"
    summary, tags = _parse_response(response, "Default Title")
    assert "This is not JSON" in summary
    assert tags == []


def test_fallback_summary():
    item = NewsItem(
        source_type="test",
        external_id="1",
        title="New Python AI Framework Released",
        url="https://example.com",
        content="Some content here about the framework...",
    )
    summary, tags = _fallback_summary(item)
    assert "python" in tags or "ai" in tags


def test_fallback_summary_no_keywords():
    item = NewsItem(
        source_type="test",
        external_id="2",
        title="Daily Weather Report",
        url="https://example.com",
        content=None,
    )
    summary, tags = _fallback_summary(item)
    assert summary == "Daily Weather Report"
    assert tags == []
