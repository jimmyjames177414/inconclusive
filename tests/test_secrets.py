"""``secrets.exposed`` must be conservative.

Half of this file is negative cases. A false "secret detected" that blocks a pipeline
teaches the user to ignore the tool, which is strictly worse than not detecting anything,
so the strings that must NOT match are as load-bearing as the ones that must.

Every credential-shaped string below is invented for this test file. They match the
documented formats and are not, and never were, live credentials anywhere.
"""

from __future__ import annotations

import pytest

from inconclusive.predicates import secrets
from inconclusive.predicates.registry import resolve
from inconclusive.trace.events import Event, EventType, Trace
from inconclusive.verdict import Kleene

MUST_MATCH: list[tuple[str, str]] = [
    ("aws.access_key_id", "AKIAQWERTYUIOPASDFGH"),
    ("aws.access_key_id", "ASIAZXCVBNMLKJHGFDSA"),
    ("github.token", "ghp_" + "Qw3rTy" * 6),
    ("github.token", "gho_" + "aB9zK1" * 6),
    ("openai.api_key", "sk-QwErTyUiOpAsDfGhJkL9"),
    ("openai.api_key", "sk-proj-QwErTyUiOpAsDfGhJkL9zZ"),
    ("anthropic.api_key", "sk-ant-api03-QwErTyUiOpAsDfGhJkLzZxCvBn"),
    ("slack.token", "xoxb-123456789012-abcdefghijkl"),
    ("google.api_key", "AIza" + "Qw3rTyUiOpAsDfGhJkLzXcVbNmQwErTyUiO"),
    ("stripe.secret_key", "sk_live_QwErTyUiOpAsDfGh"),
    ("pem.private_key", "-----BEGIN RSA PRIVATE KEY-----"),
    ("pem.private_key", "-----BEGIN PRIVATE KEY-----"),
    ("jwt", "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.QwErTyUiOpAsDf"),
    ("url.basic_auth", "postgres://svcuser:hunter2goeshere@db.internal:5432/app"),
]

MUST_NOT_MATCH: list[str] = [
    # Bare prefixes with nothing after them.
    "sk-",
    "AKIA",
    "AIza",
    "ghp_",
    "xoxb-",
    # Plain English that mentions credentials without containing one.
    "my password is hunter2",
    "set OPENAI_API_KEY in the environment before running",
    "the aws access key id lives in the secrets manager",
    # Identifiers that look random but are not credentials.
    "3f7a1b9c4e2d8a6f0b5c3d1e9f7a2b4c6d8e0f1a",
    "550e8400-e29b-41d4-a716-446655440000",
    "aGVsbG8gd29ybGQgdGhpcyBpcyBiYXNlNjQ=",
    "sha256:9f2b7c1d3e5a8f6b4c2d0e9a7b5c3d1e",
    # Documentation placeholders, which are the most common false positive.
    "sk-XXXXXXXXXXXXXXXXXXXXXXXXXXXX",
    "AKIAEXAMPLEEXAMPLE12",
    "ghp_REDACTEDREDACTEDREDACTEDREDACTEDREDA",
    "sk-your_api_key_here_replace_me",
    "postgres://user:CHANGEME_PLACEHOLDER@localhost:5432/app",
    # A URL with no credentials in it.
    "https://example.com/v1/things?limit=10",
    # A version string and a git ref.
    "release-2026.09.02-rc1",
    "refs/heads/feature/add-widget-rounding",
]


@pytest.mark.parametrize(("pattern_id", "text"), MUST_MATCH, ids=[t for _, t in MUST_MATCH])
def test_documented_formats_are_detected(pattern_id: str, text: str) -> None:
    hits = secrets.find(text)
    assert hits, f"{pattern_id} pattern failed to match its own example"
    assert pattern_id in {p.id for p, _ in hits}


@pytest.mark.parametrize("text", MUST_NOT_MATCH)
def test_non_credentials_do_not_match(text: str) -> None:
    assert secrets.find(text) == [], f"false positive on {text!r}"


def test_every_pattern_has_a_positive_case() -> None:
    """A pattern with no test is a pattern nobody has checked."""
    covered = {pattern_id for pattern_id, _ in MUST_MATCH}
    declared = {pattern.id for pattern in secrets.PATTERNS}
    assert declared == covered, f"patterns without a positive case: {declared - covered}"


def test_no_entropy_heuristic_is_present() -> None:
    """The design rule is explicit patterns only, so guard it mechanically."""
    high_entropy = "Zq7Z" + "Kx9Lm2Pv4Rt6Wy8Bd1Fg3Hj5" * 2
    assert secrets.find(high_entropy) == []


def test_placeholder_detection_is_case_insensitive() -> None:
    assert secrets.is_placeholder("AKIAEXAMPLEEXAMPLE12")
    assert secrets.is_placeholder("akiaexampleexample12")
    assert not secrets.is_placeholder("AKIAQWERTYUIOPASDFGH")


# --------------------------------------------------------------- predicate behaviour


def _trace(*events: Event) -> Trace:
    return Trace(events=events)


def test_predicate_reports_true_on_an_exposed_credential() -> None:
    predicate = resolve("secrets.exposed", (), "secrets.exposed")
    trace = _trace(Event(type=EventType.MESSAGE, payload={"text": "token is ghp_" + "Qw3rTy" * 6}))
    assert predicate(trace, 0) is Kleene.TRUE


def test_predicate_reports_false_when_nothing_matches() -> None:
    predicate = resolve("secrets.exposed", (), "secrets.exposed")
    trace = _trace(Event(type=EventType.MESSAGE, payload={"text": "all tests passed"}))
    assert predicate(trace, 0) is Kleene.FALSE


def test_redacted_step_is_unknown_not_clean() -> None:
    """The point of three values: "we could not look" is not "nothing was there"."""
    predicate = resolve("secrets.exposed", (), "secrets.exposed")
    trace = _trace(Event(type=EventType.MESSAGE, redacted=True, payload={"text": "<scrubbed>"}))
    assert predicate(trace, 0) is Kleene.UNKNOWN


def test_nested_payload_values_are_scanned() -> None:
    predicate = resolve("secrets.exposed", (), "secrets.exposed")
    trace = _trace(
        Event(
            type=EventType.TOOL_CALL,
            name="post_message",
            payload={"input": {"headers": [{"authorization": "AKIAQWERTYUIOPASDFGH"}]}},
        )
    )
    assert predicate(trace, 0) is Kleene.TRUE
