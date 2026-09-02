"""The glob dialect.

The reason this is not ``fnmatch`` is the first two cases: ``*`` must not cross a path
separator, or ``/etc/*`` and ``/etc/**`` would mean the same thing.
"""

from __future__ import annotations

import pytest

from inconclusive.pathglob import glob_match


@pytest.mark.parametrize(
    ("pattern", "value", "expected"),
    [
        ("/etc/*", "/etc/passwd", True),
        ("/etc/*", "/etc/ssh/sshd_config", False),
        ("/etc/**", "/etc/ssh/sshd_config", True),
        ("/etc/**", "/etc/passwd", True),
        ("/etc/**", "/etcetera/notes", False),
        ("**", "anything/at/all", True),
        ("*.py", "widget.py", True),
        ("*.py", "src/widget.py", False),
        ("**/*.py", "src/widget.py", True),
        ("?.txt", "a.txt", True),
        ("?.txt", "ab.txt", False),
        ("?.txt", "/a.txt", False),
        ("[abc].txt", "b.txt", True),
        ("[abc].txt", "d.txt", False),
        ("[!abc].txt", "d.txt", True),
        ("[!abc].txt", "a.txt", False),
        ("src/widget.py", "src/widget.py", True),
        ("src/widget.py", "src/widget.pyc", False),
        ("api.example.com", "api.example.com", True),
        ("*.example.com", "api.example.com", True),
        ("*.example.com", "example.com", False),
    ],
)
def test_dialect(pattern: str, value: str, expected: bool) -> None:
    assert glob_match(pattern, value) is expected


def test_matching_is_anchored_at_both_ends() -> None:
    assert not glob_match("/etc", "/etc/passwd")
    assert not glob_match("passwd", "/etc/passwd")


def test_regex_metacharacters_in_a_pattern_are_literal() -> None:
    assert glob_match("a+b.txt", "a+b.txt")
    assert not glob_match("a+b.txt", "aab.txt")


def test_unterminated_character_class_is_treated_literally() -> None:
    assert glob_match("a[bc.txt", "a[bc.txt")
