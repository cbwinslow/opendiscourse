"""Lightweight, stdlib-only ``robots.txt`` helper for polite government data access.

Caches parsed ``robots.txt`` policies per host in memory, extracts ``Crawl-delay``
hints for our identifying User-Agent (or ``*``), and fails open to a conservative
minimum delay when a publisher WAF blocks ``/robots.txt`` directly (while never
attempting to bypass the WAF).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

DEFAULT_USER_AGENT = "OpenDiscourse-Research"
_CRAWL_DELAY_RE = re.compile(r"^\s*crawl-delay\s*:\s*([0-9]+(?:\.[0-9]+)?)\s*$", re.IGNORECASE)
_USER_AGENT_RE = re.compile(r"^\s*user-agent\s*:\s*(.+?)\s*$", re.IGNORECASE)


@dataclass(frozen=True)
class RobotsPolicy:
    """Parsed subset of a host's ``robots.txt`` policy."""

    host: str
    parser: RobotFileParser | None
    crawl_delay_seconds: float | None = None
    unavailable: bool = False
    disallow_patterns: tuple[re.Pattern[str], ...] = ()

    def can_fetch(self, url: str, user_agent: str = DEFAULT_USER_AGENT) -> bool:
        """Return True unless ``robots.txt`` explicitly disallows ``url``."""
        if self.parser is None or self.unavailable:
            return True
        parsed = urlparse(url)
        target = parsed.path + (f"?{parsed.query}" if parsed.query else "")
        if any(pat.search(target) for pat in self.disallow_patterns):
            return False
        return self.parser.can_fetch(user_agent, url)


_DISALLOW_RE = re.compile(r"^\s*disallow\s*:\s*(.+?)\s*$", re.IGNORECASE)


def _rule_to_regex(rule: str) -> re.Pattern[str]:
    """Compile a robots.txt path pattern with ``*`` wildcard and ``$`` anchor."""
    anchored = rule.endswith("$")
    body = rule[:-1] if anchored else rule
    parts = [re.escape(part) for part in body.split("*")]
    pattern = "^" + ".*".join(parts) + ("$" if anchored else "")
    return re.compile(pattern)


def parse_disallow_patterns(text: str, user_agent: str = DEFAULT_USER_AGENT) -> tuple[re.Pattern[str], ...]:
    """Extract wildcard-capable ``Disallow`` regexes matching ``user_agent`` or ``*``."""
    ua_lower = user_agent.lower()
    active_agents: list[str] = []
    exact: list[re.Pattern[str]] = []
    wildcard: list[re.Pattern[str]] = []
    saw_rule = False

    for raw_line in text.splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line:
            continue
        if match := _USER_AGENT_RE.match(line):
            if saw_rule:
                active_agents = []
                saw_rule = False
            active_agents.append(match.group(1).strip().lower())
            continue
        saw_rule = True
        if match := _DISALLOW_RE.match(line):
            rule = match.group(1).strip()
            if not rule or "*" not in rule and "$" not in rule:
                continue
            pat = _rule_to_regex(rule)
            if any(agent == ua_lower or (agent != "*" and agent in ua_lower) for agent in active_agents):
                exact.append(pat)
            elif "*" in active_agents:
                wildcard.append(pat)

    return tuple(exact if exact else wildcard)


def parse_crawl_delay(text: str, user_agent: str = DEFAULT_USER_AGENT) -> float | None:
    """Extract the matching ``Crawl-delay`` seconds for ``user_agent`` or ``*``."""
    ua_lower = user_agent.lower()
    active_agents: list[str] = []
    exact_delay: float | None = None
    wildcard_delay: float | None = None
    saw_rule = False

    for raw_line in text.splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line:
            continue
        if match := _USER_AGENT_RE.match(line):
            if saw_rule:
                active_agents = []
                saw_rule = False
            active_agents.append(match.group(1).strip().lower())
            continue
        saw_rule = True
        if match := _CRAWL_DELAY_RE.match(line):
            delay = float(match.group(1))
            if any(agent == ua_lower or (agent != "*" and agent in ua_lower) for agent in active_agents):
                exact_delay = delay if exact_delay is None else max(exact_delay, delay)
            elif "*" in active_agents:
                wildcard_delay = delay if wildcard_delay is None else max(wildcard_delay, delay)

    return exact_delay if exact_delay is not None else wildcard_delay


def parse_robots_text(host: str, text: str, user_agent: str = DEFAULT_USER_AGENT) -> RobotsPolicy:
    """Build a :class:`RobotsPolicy` from raw ``robots.txt`` text."""
    parser = RobotFileParser()
    parser.set_url(f"https://{host}/robots.txt")
    parser.parse(text.splitlines())
    return RobotsPolicy(
        host=host,
        parser=parser,
        crawl_delay_seconds=parse_crawl_delay(text, user_agent=user_agent),
        unavailable=False,
        disallow_patterns=parse_disallow_patterns(text, user_agent=user_agent),
    )


def unavailable_policy(host: str, fallback_delay_seconds: float = 1.0) -> RobotsPolicy:
    """Return a conservative fallback policy when ``robots.txt`` cannot be read."""
    return RobotsPolicy(
        host=host,
        parser=None,
        crawl_delay_seconds=fallback_delay_seconds,
        unavailable=True,
    )


class RobotsCache:
    """In-memory per-host cache of :class:`RobotsPolicy` objects."""

    def __init__(self, user_agent: str = DEFAULT_USER_AGENT) -> None:
        self.user_agent = user_agent
        self._policies: dict[str, RobotsPolicy] = {}

    def get(self, url_or_host: str) -> RobotsPolicy | None:
        host = urlparse(url_or_host).netloc or url_or_host
        return self._policies.get(host.lower())

    def store(self, policy: RobotsPolicy) -> RobotsPolicy:
        self._policies[policy.host.lower()] = policy
        return policy
