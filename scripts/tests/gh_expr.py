"""A small evaluator for the GitHub Actions expressions our workflows' `if:` conditions use.

Supports property paths (`github.event.comment.user.login`), string, number, boolean
and null literals, `==`, `!=`, `&&`, `||`, `!`, parentheses and `contains()`, with
GitHub's semantics where they matter here: string comparison and `contains` ignore case,
a missing property is null, and `&&` / `||` return one of their operands. Anything else
raises, so a condition using more than this subset can't be "tested" by accident.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Final

_TOKEN: Final = re.compile(
    r"\s*(?:(?P<str>'(?:[^']|'')*')|(?P<num>\d+(?:\.\d+)?)|(?P<op>==|!=|&&|\|\||!|\(|\)|,)"
    r"|(?P<name>[A-Za-z_][A-Za-z0-9_-]*(?:\.[A-Za-z_][A-Za-z0-9_-]*)*))"
)


class ExprError(Exception):
    """The expression uses something this evaluator doesn't support."""


def _tokens(text: str) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    pos = 0
    text = text.strip()
    while pos < len(text):
        match = _TOKEN.match(text, pos)
        if not match or match.end() == pos:
            raise ExprError(f"can't read {text[pos : pos + 20]!r}")
        kind = match.lastgroup or ""
        found.append((kind, match.group(kind)))
        pos = match.end()
        while pos < len(text) and text[pos].isspace():
            pos += 1
    return found


def _truthy(value: object) -> bool:
    return value not in (None, False, 0, "")


def _equal(a: object, b: object) -> bool:
    if isinstance(a, str) and isinstance(b, str):
        return a.casefold() == b.casefold()
    return a == b


class _Parser:
    def __init__(self, text: str, context: Mapping[str, object]) -> None:
        self.tokens = _tokens(text)
        self.pos = 0
        self.context = context

    def peek(self) -> str | None:
        return self.tokens[self.pos][1] if self.pos < len(self.tokens) else None

    def take(self, expected: str | None = None) -> tuple[str, str]:
        if self.pos >= len(self.tokens):
            raise ExprError("unexpected end of expression")
        token = self.tokens[self.pos]
        if expected is not None and token[1] != expected:
            raise ExprError(f"expected {expected!r}, got {token[1]!r}")
        self.pos += 1
        return token

    def parse(self) -> object:
        value = self.or_()
        if self.pos != len(self.tokens):
            raise ExprError(f"unexpected {self.peek()!r}")
        return value

    def or_(self) -> object:
        value = self.and_()
        while self.peek() == "||":
            self.take()
            right = self.and_()
            value = value if _truthy(value) else right
        return value

    def and_(self) -> object:
        value = self.unary()
        while self.peek() == "&&":
            self.take()
            right = self.unary()
            value = right if _truthy(value) else value
        return value

    def unary(self) -> object:
        if self.peek() == "!":
            self.take()
            return not _truthy(self.unary())
        return self.comparison()

    def comparison(self) -> object:
        left = self.primary()
        if self.peek() in ("==", "!="):
            op = self.take()[1]
            right = self.primary()
            return _equal(left, right) if op == "==" else not _equal(left, right)
        return left

    def primary(self) -> object:
        kind, text = self.take()
        if text == "(":
            value = self.or_()
            self.take(")")
            return value
        if kind == "str":
            return text[1:-1].replace("''", "'")
        if kind == "num":
            return float(text)
        if kind != "name":
            raise ExprError(f"unexpected {text!r}")
        if text in ("true", "false"):
            return text == "true"
        if text == "null":
            return None
        if self.peek() == "(":
            return self.call(text)
        return self.lookup(text)

    def call(self, name: str) -> object:
        self.take("(")
        args = [self.or_()]
        while self.peek() == ",":
            self.take()
            args.append(self.or_())
        self.take(")")
        if name == "contains" and len(args) == 2:
            haystack, needle = args
            if isinstance(haystack, list):
                return any(_equal(item, needle) for item in haystack)
            if isinstance(haystack, str) and isinstance(needle, str):
                return needle.casefold() in haystack.casefold()
            return False
        raise ExprError(f"unsupported function {name}()")

    def lookup(self, path: str) -> object:
        value: object = self.context
        for part in path.split("."):
            value = value.get(part) if isinstance(value, Mapping) else None
        return value


def evaluate(expression: str, context: Mapping[str, object]) -> object:
    """The value of a GitHub expression (without `${{ }}`) in `context`."""
    return _Parser(expression, context).parse()


def condition(expression: str, context: Mapping[str, object]) -> bool:
    """How GitHub reads an `if:`: the expression's value, as a boolean."""
    return _truthy(evaluate(expression, context))
