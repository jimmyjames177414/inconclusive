"""A small, fully documented glob dialect.

`fnmatch` is not used because its ``*`` crosses ``/``, which makes ``/etc/*`` and
``/etc/**`` mean the same thing. For a predicate whose whole job is to say "was anything
under /etc written", that difference matters, so the dialect is spelled out here and
tested directly.

Dialect (this is the whole thing):

===========  ==========================================================
``*``        any run of characters, **not** crossing ``/``
``**``       any run of characters, including ``/``
``?``        exactly one character, not ``/``
``[abc]``    one character from the set (``[!abc]`` negates)
anything     matches itself literally
===========  ==========================================================

Matching is against the whole string: ``/etc/*`` does not match ``/etc/a/b``.
"""

from __future__ import annotations

import re
from functools import lru_cache


@lru_cache(maxsize=512)
def compile_glob(pattern: str) -> re.Pattern[str]:
    """Translate a glob in this dialect to an anchored regular expression."""
    out: list[str] = ["\\A"]
    i = 0
    n = len(pattern)
    while i < n:
        ch = pattern[i]
        if ch == "*":
            if i + 1 < n and pattern[i + 1] == "*":
                out.append(".*")
                i += 2
                continue
            out.append("[^/]*")
            i += 1
        elif ch == "?":
            out.append("[^/]")
            i += 1
        elif ch == "[":
            close = pattern.find("]", i + 1)
            if close == -1:
                out.append(re.escape(ch))
                i += 1
                continue
            body = pattern[i + 1 : close]
            if body.startswith("!"):
                body = "^" + body[1:]
            out.append("[" + body.replace("\\", "\\\\") + "]")
            i = close + 1
        else:
            out.append(re.escape(ch))
            i += 1
    out.append("\\Z")
    return re.compile("".join(out))


def glob_match(pattern: str, value: str) -> bool:
    """True when ``value`` matches ``pattern`` under this dialect."""
    return compile_glob(pattern).match(value) is not None
