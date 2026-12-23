"""The flags Lutris knows about: data.json, corrected and extended by curated.py."""

import json
import os
import re
from dataclasses import dataclass, field

from lutris.util import cache_single
from lutris.util.flags import curated

Version = tuple[int, ...]


def parse_version(text: str) -> Version:
    """Turn a tag or version into something comparable: 'v3.2.1' or 'GE-Proton11-19'. The
    'commits since' part of 'v3.1.1-97-ga78a467' is dropped."""
    text = re.sub(r"-\d+-g[0-9a-f]+.*$", "", text)
    return tuple(int(number) for number in re.findall(r"\d+", text))


@dataclass(frozen=True)
class Span:
    """The versions that have a flag; None means unlimited."""

    first: str | None = None
    last: str | None = None

    def contains(self, version: Version | None) -> bool:
        """True if the version is inside the span. An unknown version counts as the newest."""
        if not version:
            return self.last is None
        if self.first and version < parse_version(self.first):
            return False
        return not (self.last and version > parse_version(self.last))

    def __str__(self) -> str:
        if self.first and self.last:
            return f"{self.first} to {self.last}"
        if self.first:
            return f"{self.first} and newer"
        if self.last:
            return f"up to {self.last}"
        return "all known versions"


@dataclass(frozen=True)
class Flag:
    layer: str  # the component that reads it: proton, wine, dxvk, vkd3d, nvapi, gamescope...
    target: str  # which of the existing settings holds it; see values.py
    name: str
    type: str = "string"
    help: str = ""
    span: Span = Span()
    # For Proton only: the same variable can mean different things in different families
    family_help: dict[str, str] = field(default_factory=dict)
    family_spans: dict[str, Span | None] = field(default_factory=dict)
    choices: tuple[tuple[str, str], ...] = ()
    replaced_by: str = ""
    probe_as: str = ""
    basic: bool = False

    @property
    def key(self) -> str:
        return f"{self.target}:{self.name}"


def _make_flag(entry: dict) -> Flag:
    name = entry["name"]
    families = entry.get("families") or {}
    return Flag(
        layer=curated.LAYER_OF.get(name, entry["layer"]),
        target=entry["target"],
        name=name,
        type=curated.TYPES.get(name, entry["type"]),
        help=curated.HELP.get(name) or entry["help"],
        span=Span(entry.get("first"), entry.get("last")),
        family_help={family: details["help"] for family, details in families.items() if details["help"]},
        family_spans={
            family: Span(**details["span"]) if details["span"] else None for family, details in families.items()
        },
        choices=curated.CHOICES.get(name) or tuple((choice, choice) for choice in entry.get("choices", ())),
        replaced_by=curated.REPLACED_BY.get(name, ""),
        probe_as=entry.get("probe_as", ""),
        basic=name in curated.BASIC,
    )


@cache_single
def get_catalog() -> dict[str, Flag]:
    """All known flags by key."""
    with open(os.path.join(os.path.dirname(__file__), "data.json"), encoding="utf-8") as data_file:
        entries = json.load(data_file)
    known = {(entry["target"], entry["name"]) for entry in entries}
    entries += [entry for entry in curated.EXTRA if (entry["target"], entry["name"]) not in known]
    flags = [_make_flag(entry) for entry in entries if entry["name"] not in curated.HIDDEN]
    return {flag.key: flag for flag in flags}
