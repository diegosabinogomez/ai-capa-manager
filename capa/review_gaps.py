"""Versioned review-gap catalogue."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
from pathlib import Path
import re
import tomllib
from types import MappingProxyType
from collections.abc import Mapping


GAP_CATALOGUE_VERSION = "1"
GAP_CATALOGUE_PATH = Path(__file__).resolve().with_name("review_gaps_v1.toml")
SEVERITIES = ("critical", "major", "minor")
GAP_SCOPES = ("problem_risk", "containment", "investigation", "action_plan", "implementation", "effectiveness", "file")


class GapCatalogueError(ValueError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class GapType:
    code: str
    scope: str
    sop: str
    default_severity: str
    critical_if_high: bool
    device_knowledge: bool
    title: str


@dataclass(frozen=True)
class GapCatalogue:
    version: str
    sha256: str
    gaps: Mapping[str, GapType]


def load_gap_catalogue(path: Path = GAP_CATALOGUE_PATH) -> GapCatalogue:
    try:
        raw = Path(path).read_bytes()
        parsed = tomllib.loads(raw.decode("utf-8"))
        if not isinstance(parsed, dict) or set(parsed) != {"version", "gap"}:
            raise ValueError
        if parsed["version"] != GAP_CATALOGUE_VERSION or not isinstance(parsed["version"], str):
            raise ValueError
        values = parsed["gap"]
        if not isinstance(values, list) or not values:
            raise ValueError
        result: dict[str, GapType] = {}
        keys = {"code", "scope", "sop", "default_severity", "critical_if_high", "device_knowledge", "title"}
        for item in values:
            if not isinstance(item, dict) or set(item) != keys:
                raise ValueError
            if (not all(isinstance(item[name], str) for name in keys - {"critical_if_high", "device_knowledge"})
                    or not isinstance(item["critical_if_high"], bool) or not isinstance(item["device_knowledge"], bool)):
                raise ValueError
            code = item["code"]
            title = item["title"]
            if (re.fullmatch(r"[A-Z]{2}-[0-9]{1,2}", code) is None or code in result
                    or item["scope"] not in GAP_SCOPES or item["default_severity"] not in SEVERITIES
                    or re.fullmatch(r"[0-9]+(?:\.[0-9]+)*", item["sop"]) is None
                    or not title.strip() or "\n" in title or re.search(r"\biso\b", title, re.IGNORECASE) is not None or "13485" in title):
                raise ValueError
            result[code] = GapType(code, item["scope"], item["sop"], item["default_severity"], item["critical_if_high"], item["device_knowledge"], title)
        return GapCatalogue(parsed["version"], hashlib.sha256(raw).hexdigest(), MappingProxyType(result))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError, TypeError, ValueError):
        raise GapCatalogueError("bad_catalogue") from None
