"""Fixed simulated users for the Streamlit demonstration."""

from __future__ import annotations

from types import MappingProxyType
from typing import Mapping

from capa.model import Role, User


DEMO_USERS: Mapping[str, User] = MappingProxyType({
    "U01": User("U01", "Ana Ruiz", frozenset({Role.QAM})),
    "U02": User("U02", "Ben Okafor", frozenset({Role.SECTION_AUTHOR})),
    "U03": User("U03", "Carmen Vidal", frozenset({Role.HOQ})),
    "U04": User("U04", "David Chen", frozenset({Role.SECTION_AUTHOR})),
    "U05": User("U05", "Elena Rossi", frozenset({Role.VIEWER})),
})
