"""The links a person puts on a page other people see (REQ-055 §9.2, F-39).

The application never calls such a link, so this is not about SSRF (``url_safety``). It is about the reader: the
address that was checked must be the address the browser opens. A parser that skips a line break or reads ``\\`` as
``/`` would make two of one, so an address with such a character is refused instead of repaired. An address inside
somebody's own network leads the reader to a device of theirs and is refused too.
"""

from __future__ import annotations

import re
import unicodedata
from urllib.parse import urlsplit

import idna

#: No character of an address; a browser drops them, reads them as another one or ends the attribute there.
_NEVER = frozenset('\\"<>')
_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
#: A browser reads a host that ends in a number as an IPv4 address, however it is written.
_TOP_LEVEL = re.compile(r"[a-z][a-z0-9-]*[a-z0-9]")
#: Names of a local network: reserved (RFC 6761, 6762, 8375, ICANN ``internal``) or in common use on routers.
_LOCAL_NAMES = (
    "localhost",
    "localdomain",
    "local",
    "internal",
    "intranet",
    "private",
    "corp",
    "lan",
    "home",
    "home.arpa",
    "fritz.box",
)

#: Control and format characters, and every kind of space.
_HIDDEN_CATEGORIES = ("Cc", "Cf", "Zl", "Zp", "Zs")


def link_url_error(url: str) -> str | None:
    """Why ``url`` is no link for a public page, or ``None``."""
    if any(char in _NEVER or unicodedata.category(char) in _HIDDEN_CATEGORIES for char in url):
        return "A link holds no spaces, control characters, quotes, angle brackets or backslashes."
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return "This is not a valid address."
    if parts.scheme != "https" or not parts.hostname:
        return "A link must start with https://."
    if "@" in parts.netloc:
        return "A link must not contain a user name."
    if port == 0:
        return "This is not a valid address."
    host = _ascii_host(parts.hostname)
    labels = host.split(".") if host else []
    if len(labels) < 2 or not all(map(_LABEL.fullmatch, labels)) or not _TOP_LEVEL.fullmatch(labels[-1]):
        return "A link needs the full name of a website, not an IP address or the name of a device."
    if any(f".{host}".endswith(f".{name}") for name in _LOCAL_NAMES):
        return "A link must lead to a website, not into a local network."
    return None


def _ascii_host(host: str) -> str | None:
    """The name as a browser looks it up; a name with letters beyond ASCII is allowed (IDN).

    Browsers fold a host by UTS 46, which turns many characters into ASCII: a segmented digit one, letters in boxes.
    Python's own ``idna`` codec knows those of Unicode 3.2 only. The package comes with ``httpx``.
    """
    try:
        return idna.encode(host, uts46=True, std3_rules=True).decode("ascii").lower()
    except UnicodeError:
        return None
