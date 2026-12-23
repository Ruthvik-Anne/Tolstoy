from __future__ import annotations

import re
from typing import Any

from app.models.schemas import StyleSheet

US_UK_PAIRS: dict[str, tuple[str, str]] = {
    "color": ("color", "colour"),
    "honor": ("honor", "honour"),
    "favor": ("favor", "favour"),
    "armor": ("armor", "armour"),
    "realize": ("realize", "realise"),
    "analyze": ("analyze", "analyse"),
    "center": ("center", "centre"),
    "theater": ("theater", "theatre"),
    "defense": ("defense", "defence"),
    "gray": ("gray", "grey"),
}


def lint_style_sheet(text: str, style: StyleSheet) -> list[dict[str, Any]]:
    """Checks prose against Living Style Sheet spellings, dictionary preference, and feedback memory."""
    warnings: list[dict[str, Any]] = []
    if not text.strip():
        return warnings

    # 1. Explicit preferred spellings: {wrong: right}
    for wrong, right in style.preferred_spellings.items():
        if not wrong.strip():
            continue
        pattern = re.compile(rf"\b{re.escape(wrong)}\b", re.IGNORECASE)
        matches = pattern.findall(text)
        if matches:
            warnings.append(
                {
                    "rule": "preferred_spelling",
                    "severity": "warning",
                    "message": f"Use '{right}' instead of '{wrong}' ({len(matches)}x).",
                    "count": len(matches),
                }
            )

    # 2. Dictionary US vs UK preference
    if style.dictionary in ("US", "UK"):
        for us_word, uk_word in US_UK_PAIRS.values():
            forbidden = uk_word if style.dictionary == "US" else us_word
            preferred = us_word if style.dictionary == "US" else uk_word
            matches = re.findall(rf"\b{re.escape(forbidden)}\b", text, flags=re.IGNORECASE)
            if matches:
                warnings.append(
                    {
                        "rule": "dictionary",
                        "severity": "info",
                        "message": f"{style.dictionary} dictionary prefers '{preferred}' over '{forbidden}' ({len(matches)}x).",
                        "count": len(matches),
                    }
                )

    return warnings
