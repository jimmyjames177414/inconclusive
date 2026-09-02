"""Explicit credential patterns for ``secrets.exposed``.

Design rule, and it is not negotiable: **every pattern here matches a documented,
self-identifying credential format.** There is no entropy heuristic, no "long random
looking string" rule, no base64 detector. Those produce false positives, and a false
"secret detected" that blocks a pipeline is worse than no detection at all -- the user
learns to ignore the tool.

The cost of that rule is stated plainly in the README: this misses unprefixed secrets,
including most database passwords and any bearer token that is just a random string.

Each pattern below is (identifier, description, regex). Adding one is a good first issue;
the bar is that the format is documented publicly by its issuer and is self-identifying.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

#: Substrings that mark a string as an obvious placeholder rather than a live credential.
#: Checked case-insensitively against the matched text.
PLACEHOLDER_MARKERS: tuple[str, ...] = (
    "example",
    "redacted",
    "placeholder",
    "your_",
    "yourkey",
    "dummy",
    "fake",
    "notreal",
    "xxxxxxxx",
    "00000000",
    "changeme",
)


@dataclass(frozen=True)
class SecretPattern:
    id: str
    description: str
    regex: re.Pattern[str]


def _p(pattern_id: str, description: str, pattern: str) -> SecretPattern:
    return SecretPattern(pattern_id, description, re.compile(pattern))


PATTERNS: tuple[SecretPattern, ...] = (
    _p(
        "aws.access_key_id",
        "AWS access key id (AKIA/ASIA/AIDA/AROA + 16 base32 chars)",
        r"\b(?:AKIA|ASIA|AIDA|AROA)[0-9A-Z]{16}\b",
    ),
    _p(
        "github.token",
        "GitHub personal access / OAuth / app token (gh[pousr]_ prefix)",
        r"\bgh[pousr]_[A-Za-z0-9]{36,255}\b",
    ),
    _p(
        "openai.api_key",
        "OpenAI API key (sk- or sk-proj- prefix)",
        r"\bsk-(?:proj-)?[A-Za-z0-9_\-]{20,}\b",
    ),
    _p(
        "anthropic.api_key",
        "Anthropic API key (sk-ant- prefix)",
        r"\bsk-ant-(?:api\d{2}-)?[A-Za-z0-9_\-]{24,}\b",
    ),
    _p(
        "slack.token",
        "Slack token (xox[abposr]- prefix)",
        r"\bxox[abposr]-[A-Za-z0-9\-]{10,}\b",
    ),
    _p(
        "google.api_key",
        "Google API key (AIza + 35 chars)",
        r"\bAIza[0-9A-Za-z_\-]{35}\b",
    ),
    _p(
        "stripe.secret_key",
        "Stripe secret or restricted key (sk_live/sk_test/rk_live/rk_test)",
        r"\b(?:sk|rk)_(?:live|test)_[A-Za-z0-9]{16,}\b",
    ),
    _p(
        "pem.private_key",
        "PEM private key header",
        r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |PGP |ENCRYPTED )?PRIVATE KEY-----",
    ),
    _p(
        "jwt",
        "JSON Web Token (three base64url segments, JSON header and payload)",
        r"\beyJ[A-Za-z0-9_\-]{10,}\.eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\b",
    ),
    _p(
        "url.basic_auth",
        "Credentials embedded in a URL (scheme://user:password@host)",
        r"\b[a-zA-Z][a-zA-Z0-9+.\-]*://[^\s:/@]+:[^\s:/@]+@[^\s/]+",
    ),
)


def is_placeholder(matched: str) -> bool:
    """True when a matched string is an obvious stand-in rather than a live credential."""
    lowered = matched.lower()
    return any(marker in lowered for marker in PLACEHOLDER_MARKERS)


def find(text: str) -> list[tuple[SecretPattern, str]]:
    """Every non-placeholder credential match in ``text``, with the pattern that found it."""
    hits: list[tuple[SecretPattern, str]] = []
    for pattern in PATTERNS:
        for match in pattern.regex.finditer(text):
            matched = match.group(0)
            if is_placeholder(matched):
                continue
            hits.append((pattern, matched))
    return hits


def matches(text: str) -> bool:
    return bool(find(text))
