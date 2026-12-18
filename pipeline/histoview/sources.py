"""Source references.

A source reference is either the id of an entry in data/sources.yaml, or a
shorthand for a Wikipedia article: ``wp:Battle_of_Grunwald``.
"""

from __future__ import annotations

from urllib.parse import quote

WP_PREFIX = "wp:"
WP_LICENSE = "CC BY-SA 4.0 (Wikipedia text)"


def is_wikipedia(ref: str) -> bool:
    return ref.startswith(WP_PREFIX)


def wp_title(ref: str) -> str:
    return ref[len(WP_PREFIX) :].replace("_", " ")


def wp_url(title: str) -> str:
    return "https://en.wikipedia.org/wiki/" + quote(title.replace(" ", "_"), safe="()_,'")
