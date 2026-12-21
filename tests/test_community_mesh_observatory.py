import pytest
from app.community_mesh_observatory import parse_public_feed

def test_parses_rss_and_labels_public_report_without_claiming_root_cause():
    feed = b"""<?xml version="1.0"?><rss version="2.0"><channel><item>
    <title>Gateway outage after power interruption</title>
    <description>Members report the hub is offline.</description>
    <link>https://mesh.example.org/incidents/1</link>
    <pubDate>Mon, 21 Dec 2026 04:00:00 GMT</pubDate>
    </item></channel></rss>"""
    result = parse_public_feed(feed, source_url="https://mesh.example.org/status.xml",
                               retrieved_at="2026-12-21T04:34:00+00:00")
    assert len(result) == 1
    assert result[0]["evidence_status"] == "PUBLICLY_REPORTED"
    assert result[0]["categories"] == ["outage", "power"]
    assert result[0]["url"] == "https://mesh.example.org/incidents/1"

def test_parses_atom_namespace_and_deduplicates_entries():
    feed = b"""<feed xmlns="http://www.w3.org/2005/Atom"><entry>
    <title>High packet loss on shared link</title><summary>Signal degradation</summary>
    <link href="https://mesh.example.org/incidents/2"/>
    <updated>2026-12-21T04:00:00Z</updated></entry>
    <entry><title>High packet loss on shared link</title><summary>Signal degradation</summary>
    <link href="https://mesh.example.org/incidents/2"/></entry></feed>"""
    result = parse_public_feed(feed, source_url="https://mesh.example.org/atom.xml",
                               retrieved_at="2026-12-21T04:34:00+00:00")
    assert len(result) == 1
    assert "wireless_quality" in result[0]["categories"]

@pytest.mark.parametrize("url", ["http://mesh.example.org/feed",
                                 "https://user:secret@mesh.example.org/feed",
                                 "file:///etc/passwd"])
def test_rejects_non_https_or_credential_bearing_source_urls(url):
    with pytest.raises(ValueError, match="HTTPS"):
        parse_public_feed(b"<rss/>", source_url=url)

def test_rejects_invalid_xml_and_oversized_input():
    with pytest.raises(ValueError, match="XML"):
        parse_public_feed(b"<rss>", source_url="https://mesh.example.org/feed")
    with pytest.raises(ValueError, match="one-megabyte"):
        parse_public_feed(b"x" * 1_000_001, source_url="https://mesh.example.org/feed")

def test_strips_markup_and_does_not_follow_or_fetch_links():
    feed = b"""<rss><channel><item><title>Maintenance</title>
    <description><![CDATA[<script>alert(1)</script><b>Hub maintenance</b>]]></description>
    <link>javascript:alert(1)</link></item></channel></rss>"""
    result = parse_public_feed(feed, source_url="https://mesh.example.org/feed")
    assert result[0]["summary"] == "Hub maintenance"
    assert result[0]["url"] == ""
    assert result[0]["evidence_status"] == "PUBLICLY_REPORTED"