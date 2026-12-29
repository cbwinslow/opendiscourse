"""Unit tests for opendiscourse_research.robots (no network required)."""

from __future__ import annotations

from opendiscourse_research.robots import (
    RobotsCache,
    parse_crawl_delay,
    parse_robots_text,
    unavailable_policy,
)

SAMPLE_CDC_ROBOTS = """
# Socrata robots.txt
User-agent: *
Crawl-delay: 1
Disallow: /browse?*&category=
Allow: /api/
"""

SAMPLE_SPECIFIC_ROBOTS = """
User-agent: Applebot
Crawl-delay: 30

User-agent: *
Crawl-delay: 2
Disallow: /private/
"""


def test_parse_crawl_delay_wildcard() -> None:
    assert parse_crawl_delay(SAMPLE_CDC_ROBOTS) == 1.0


def test_parse_crawl_delay_prefers_specific_agent() -> None:
    assert parse_crawl_delay(SAMPLE_SPECIFIC_ROBOTS, user_agent="Applebot") == 30.0
    assert parse_crawl_delay(SAMPLE_SPECIFIC_ROBOTS, user_agent="OpenDiscourse-Research") == 2.0


def test_parse_robots_text_checks_disallow() -> None:
    policy = parse_robots_text("data.cdc.gov", SAMPLE_CDC_ROBOTS)
    assert policy.can_fetch("https://data.cdc.gov/api/views/abc/rows.csv") is True
    assert policy.can_fetch("https://data.cdc.gov/browse?sort=1&category=health") is False
    assert policy.crawl_delay_seconds == 1.0


def test_unavailable_policy_uses_conservative_delay() -> None:
    policy = unavailable_policy("api.census.gov", fallback_delay_seconds=2.0)
    assert policy.unavailable is True
    assert policy.can_fetch("https://api.census.gov/data") is True
    assert policy.crawl_delay_seconds == 2.0


def test_robots_cache_normalizes_url_and_host() -> None:
    cache = RobotsCache()
    policy = parse_robots_text("www.fec.gov", "User-agent: *\nCrawl-delay: 2\n")
    cache.store(policy)
    assert cache.get("https://www.fec.gov/files/bulk-downloads/") is policy
    assert cache.get("WWW.FEC.GOV") is policy
