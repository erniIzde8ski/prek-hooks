### GEN-INIT: IGNORE ###

from re import Pattern
from typing import Any
from typing import TypeGuard

import pytest

from mkpyinit.patterns import pattern_literals
from mkpyinit.patterns import patterns


def is_str_pattern(pattern: Pattern[Any]) -> TypeGuard[Pattern[str]]:  # pyright: ignore[reportExplicitAny]
    return isinstance(getattr(pattern, "pattern", None), str)


@pytest.mark.parametrize(
    "literal_name", (key for key in pattern_literals.__dict__ if key[0] != "_")
)
def test_pattern_literals_str_and_match_pattern(literal_name: str) -> None:
    literal = getattr(pattern_literals, literal_name, None)
    pattern = getattr(patterns, literal_name, None)
    assert isinstance(literal, str)
    assert isinstance(pattern, Pattern)
    assert is_str_pattern(pattern)
    assert pattern.match(literal) is not None
