"""Preprocessor evaluator for Unity C# sources.

Decides, for every line of a `.cs` file, whether a player build compiles it,
given the set of symbols that build defines. Used by the Android runtime audit
and by the installer to tell "compiled on Linux but not on Android" apart.

Supports `#if`, `#elif`, `#else`, `#endif` with `!`, `&&`, `||` and parentheses.
Unknown symbols evaluate to false, as in the C# compiler.
"""
from __future__ import annotations

import re
from collections.abc import Iterable, Sequence

# Symbols a Unity 2020.3.9f1 Android IL2CPP arm64 player defines. Version symbols
# are the ones this project's code can reference; add a symbol here only when a
# source file needs it.
ANDROID_DEFINES = frozenset({
    "UNITY_ANDROID", "UNITY_64", "UNITY_POST_PROCESSING_STACK_V2",
    "UNITY_2020_OR_NEWER", "UNITY_2020_3_OR_NEWER", "UNITY_2019_OR_NEWER",
    "UNITY_2018_OR_NEWER", "UNITY_5_6_OR_NEWER", "UNITY_5_3_OR_NEWER",
})

# The Linux player build as built by scripts/build_unity_linux.py (Mono backend,
# DISABLESTEAMWORKS passed as an extra scripting define).
LINUX_PLAYER_DEFINES = frozenset({
    "UNITY_STANDALONE", "UNITY_STANDALONE_LINUX", "UNITY_64", "ENABLE_MONO",
    "DISABLESTEAMWORKS", "UNITY_POST_PROCESSING_STACK_V2",
    "UNITY_2020_OR_NEWER", "UNITY_2020_3_OR_NEWER", "UNITY_2019_OR_NEWER",
    "UNITY_2018_OR_NEWER", "UNITY_5_6_OR_NEWER", "UNITY_5_3_OR_NEWER",
})

DIRECTIVE = re.compile(r"^\s*#\s*(if|elif|else|endif)\b\s*(.*?)\s*$")
_TOKEN = re.compile(r"\s*(\(|\)|!|&&|\|\||[A-Za-z_][A-Za-z0-9_]*)")


class ConditionError(ValueError):
    """Raised when a preprocessor condition or directive nesting is malformed."""


def evaluate_condition(expression: str, defines: Iterable[str]) -> bool:
    """Return the truth value of a `#if` expression under the given defines."""
    body = expression.split("//", 1)[0]
    tokens = _tokenize(body)
    parser = _ConditionParser(tokens, frozenset(defines))
    value = parser.parse_or()
    if parser.position != len(tokens):
        raise ConditionError(f"unexpected token in condition: {expression!r}")
    return value


def _tokenize(text: str) -> list[str]:
    tokens: list[str] = []
    position = 0
    stripped = text.rstrip()
    while position < len(stripped):
        match = _TOKEN.match(stripped, position)
        if match is None:
            raise ConditionError(f"unsupported token in condition: {text!r}")
        tokens.append(match.group(1))
        position = match.end()
    return tokens


class _ConditionParser:
    """Recursive-descent parser for `||` / `&&` / `!` / parentheses / symbols."""

    def __init__(self, tokens: Sequence[str], defines: frozenset[str]) -> None:
        self._tokens = tokens
        self._defines = defines
        self.position = 0

    def _peek(self) -> str | None:
        return self._tokens[self.position] if self.position < len(self._tokens) else None

    def _take(self) -> str:
        token = self._peek()
        if token is None:
            raise ConditionError("condition ended unexpectedly")
        self.position += 1
        return token

    def parse_or(self) -> bool:
        value = self.parse_and()
        while self._peek() == "||":
            self._take()
            value = self.parse_and() or value
        return value

    def parse_and(self) -> bool:
        value = self.parse_unary()
        while self._peek() == "&&":
            self._take()
            value = self.parse_unary() and value
        return value

    def parse_unary(self) -> bool:
        if self._peek() == "!":
            self._take()
            return not self.parse_unary()
        return self.parse_primary()

    def parse_primary(self) -> bool:
        token = self._take()
        if token == "(":
            value = self.parse_or()
            if self._take() != ")":
                raise ConditionError("missing ')' in condition")
            return value
        if token in {")", "&&", "||"}:
            raise ConditionError(f"unexpected {token!r} in condition")
        return token in self._defines


def active_lines(lines: Sequence[str], defines: Iterable[str]) -> list[bool]:
    """Return one flag per line: True when the line is compiled under `defines`.

    Directive lines themselves are reported as False; they are not code.
    """
    symbols = frozenset(defines)
    frames: list[dict[str, bool]] = []
    flags: list[bool] = []
    for number, raw in enumerate(lines, start=1):
        match = DIRECTIVE.match(raw)
        if match is None:
            flags.append(_is_active(frames))
            continue
        flags.append(False)
        _apply_directive(frames, match.group(1), match.group(2), symbols, number)
    if frames:
        raise ConditionError("unterminated #if at end of file")
    return flags


def _is_active(frames: list[dict[str, bool]]) -> bool:
    return all(frame["active"] for frame in frames)


def _apply_directive(frames: list[dict[str, bool]], kind: str, expression: str,
                     defines: frozenset[str], number: int) -> None:
    if kind == "if":
        parent = _is_active(frames)
        cond = parent and evaluate_condition(expression, defines)
        frames.append({"parent": parent, "taken": cond, "active": cond})
        return
    if not frames:
        raise ConditionError(f"#{kind} without #if at line {number}")
    frame = frames[-1]
    if kind == "elif":
        cond = frame["parent"] and not frame["taken"] and evaluate_condition(expression, defines)
        frame["taken"] = frame["taken"] or cond
        frame["active"] = cond
    elif kind == "else":
        frame["active"] = frame["parent"] and not frame["taken"]
        frame["taken"] = True
    else:
        frames.pop()
