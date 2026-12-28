"""Deterministic handling of model replies before they are allowed to touch a manuscript."""

from __future__ import annotations

import re

_THINK_RE = re.compile(r"<(think|thinking|reasoning)>.*?</\1>", re.DOTALL | re.IGNORECASE)
_PREAMBLE_RE = re.compile(r"^(sure|certainly|of course|absolutely|okay|here is|here's)\b[^\n\"“]{0,120}:\s*$", re.IGNORECASE)
_OUTRO_RE = re.compile(r"^(let me know|would you like|i hope this|feel free to)\b[^\n]*$", re.IGNORECASE)


def clean_reply(text: str) -> str:
    """Strips reasoning blocks, code fences and chatty lead-in or sign-off lines."""
    out = _THINK_RE.sub("", text)
    # Some local templates emit only the closing tag.
    out = re.split(r"</(?:think|thinking|reasoning)>", out, flags=re.IGNORECASE)[-1].strip()
    fenced = re.fullmatch(r"```[a-zA-Z]*\n(.*?)\n?```", out, re.DOTALL)
    if fenced:
        out = fenced.group(1).strip()
    lines = out.split("\n")
    if len(lines) > 1 and _PREAMBLE_RE.match(lines[0].strip()):
        lines = lines[1:]
    if len(lines) > 1 and _OUTRO_RE.match(lines[-1].strip()):
        lines = lines[:-1]
    return "\n".join(lines).strip()


def tokens_for_words(words: int) -> int:
    """Output budget for roughly `words` words of English prose, with slack."""
    return int(words * 1.8) + 200


def rewrite_problem(old: str, new: str, locked_spans: list[str], truncated: bool = False) -> str | None:
    """Why a full-chapter rewrite must not replace the current text, or None if it may."""
    if truncated:
        return "the model ran out of output tokens"
    old_words, new_words = len(old.split()), len(new.split())
    if not new_words:
        return "the reply was empty"
    if old_words >= 100 and new_words < old_words * 0.75:
        return f"it would cut the chapter from {old_words} to {new_words} words"
    if old_words >= 100 and new_words > old_words * 1.6:
        return f"it would inflate the chapter from {old_words} to {new_words} words"
    for span in locked_spans:
        if span and span in old and span not in new:
            return f"it changed a locked passage ('{span[:40]}')"
    return None
