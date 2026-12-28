from __future__ import annotations

import re
import statistics
from collections import Counter
from typing import Literal

from app.models.schemas import AiTellFinding

DEFAULT_BUZZWORDS = [
    "delve",
    "testament",
    "tapestry",
    "beacon",
    "shadows danced",
    "heart skipped a beat",
    "shiver down",
    "breath she didn't know",
    "breath he didn't know",
    "couldn't help but",
    "symphony of",
    "kaleidoscope",
    "unspoken understanding",
    "palpable tension",
    "etched into",
    "moth to a flame",
    "a mix of",
]

CONTRAST_TEMPLATE_RE = re.compile(
    r"\b(?:it|that|this|he|she|they)\s+wasn['’]t\s+(?:just\s+)?[^.!?\n]{2,60}[,;—-]\s*(?:it|that|this|he|she|they)\s+was\b",
    re.IGNORECASE,
)

EMOTION_TELL_RE = re.compile(
    r"\b(?:he|she|they|i)\s+felt\s+(?:a\s+surge\s+of\s+|a\s+wave\s+of\s+)?(?:angry|sad|afraid|scared|terrified|happy|anxious|nervous|relieved|guilty|furious|empty)\b",
    re.IGNORECASE,
)


_COMMON = frozenset(
    "a an and are as at be but by for from had has have he her his i in is it its of on or she "  # noqa: SIM905
    "that the their them then there they this to was were with you".split()
)


def repeated_phrases(texts: list[str], min_count: int = 3, size: int = 4, ignore: frozenset[str] = frozenset()) -> list[str]:
    """Phrases of `size` words used at least `min_count` times, ignoring stock grammar and names."""
    counts: Counter[str] = Counter()
    for text in texts:
        for sentence in re.split(r"[.!?\n\"“”]+", text.lower().replace("’", "'")):
            words = re.findall(r"[\w']+", sentence)
            for i in range(len(words) - size + 1):
                gram = words[i : i + size]
                if sum(w not in _COMMON and w not in ignore for w in gram) >= 2:
                    counts[" ".join(gram)] += 1
    out: list[str] = []
    seen: list[set[str]] = []
    for phrase, n in counts.most_common():
        if n < min_count:
            break
        words_set = set(phrase.split())  # noqa: SIM905
        # Sliding windows over one long repeat would otherwise be listed several times.
        if any(len(words_set & s) >= size - 1 for s in seen):
            continue
        seen.append(words_set)
        out.append(phrase)
    return out


def detect_ai_tells(
    text: str,
    custom_buzzwords: list[str] | None = None,
    max_em_dashes_per_1000: int = 8,
) -> dict:
    """Zero-token structural AI-Tell detector returning findings and a 0-100 AI-tell risk score."""
    if not text.strip():
        return {"score": 0, "word_count": 0, "findings": []}

    words = text.split()
    word_count = len(words)
    findings: list[AiTellFinding] = []
    lower = text.lower()
    lines = text.splitlines()

    # 1. "It wasn't X, it was Y" contrast template density
    contrasts = list(CONTRAST_TEMPLATE_RE.finditer(text))
    if contrasts:
        density = len(contrasts) / max(1, word_count / 1000)
        sev: Literal["error", "warning", "info"] = "error" if len(contrasts) >= 3 or density > 4 else "warning"
        findings.append(
            AiTellFinding(
                rule="contrast_template",
                severity=sev,
                message=f"Found {len(contrasts)} 'It wasn't X, it was Y' contrast template(s) ({density:.1f}/1k words).",
                excerpt=contrasts[0].group(0)[:120],
                count=len(contrasts),
            )
        )

    # 2. Excessive em-dash chains
    em_dash_count = text.count("—") + text.count("--")
    per_1k = (em_dash_count / max(1, word_count)) * 1000
    if per_1k > max_em_dashes_per_1000 and em_dash_count >= 3:
        findings.append(
            AiTellFinding(
                rule="em_dash_density",
                severity="warning",
                message=f"High em-dash density: {em_dash_count} total ({per_1k:.1f}/1k words, limit {max_em_dashes_per_1000}).",
                count=em_dash_count,
            )
        )

    # 3. Buzzword / cliché hits
    # A novel's own banned list adds to the built-in one; it used to replace it.
    buzzwords = list(dict.fromkeys([*DEFAULT_BUZZWORDS, *(custom_buzzwords or [])]))
    for bw in buzzwords:
        bw_l = bw.lower().strip()
        if not bw_l:
            continue
        cnt = lower.count(bw_l)
        if cnt > 0:
            line_no = next((idx + 1 for idx, ln in enumerate(lines) if bw_l in ln.lower()), None)
            findings.append(
                AiTellFinding(
                    rule="buzzword",
                    severity="warning" if cnt == 1 else "error",
                    message=f"AI cliché / buzzword '{bw}' appears {cnt} time(s).",
                    excerpt=lines[line_no - 1][:120] if line_no else "",
                    line_number=line_no,
                    count=cnt,
                )
            )

    # 4. Unattributed floating dialogue chains (4+ consecutive dialogue-only lines)
    run = 0
    for idx, ln in enumerate(lines, start=1):
        stripped = ln.strip()
        if not stripped:
            continue
        starts_quote = stripped.startswith(('"', "“"))
        has_tag = bool(re.search(r'["”]\s+[A-Za-z]', stripped))
        if starts_quote and not has_tag:
            run += 1
            if run == 4:
                findings.append(
                    AiTellFinding(
                        rule="floating_dialogue",
                        severity="warning",
                        message="4+ consecutive unattributed dialogue lines (floating heads risk).",
                        excerpt=stripped[:120],
                        line_number=idx,
                        count=1,
                    )
                )
        else:
            run = 0

    # 5. Direct emotion-telling warnings
    tells = list(EMOTION_TELL_RE.finditer(text))
    if tells:
        findings.append(
            AiTellFinding(
                rule="emotion_telling",
                severity="info",
                message=f"Found {len(tells)} direct emotion-telling phrase(s) ('felt angry/sad/...'). Consider physical subtext.",
                excerpt=tells[0].group(0)[:120],
                count=len(tells),
            )
        )

    # 6. Symmetrical sentence cadence check
    sentences = [s.strip() for s in re.split(r"[.!?]+", text) if len(s.strip().split()) >= 3]
    if len(sentences) >= 8:
        lengths = [len(s.split()) for s in sentences]
        mean = statistics.mean(lengths)
        stdev = statistics.pstdev(lengths)
        cv = stdev / mean if mean > 0 else 0
        if cv < 0.28:
            findings.append(
                AiTellFinding(
                    rule="cadence_symmetry",
                    severity="warning",
                    message=f"Overly uniform sentence rhythm (CV={cv:.2f}, avg {mean:.1f} words). Vary short punches with longer beats.",
                    count=1,
                )
            )

    # 7. Verbatim self-repetition, the usual failure of long generations
    repeated = repeated_phrases([text], min_count=3, size=5)
    if repeated:
        findings.append(
            AiTellFinding(
                rule="repeated_phrase",
                severity="warning",
                message="Repeated wording: " + "; ".join(f"'{p}'" for p in repeated[:4]),
                excerpt=repeated[0],
                count=len(repeated),
            )
        )

    # Score calculation (0 = crisp human-feeling, 100 = heavily AI-tell laden)
    penalty = 0
    for f in findings:
        weight = 14 if f.severity == "error" else 7 if f.severity == "warning" else 3
        penalty += weight * min(f.count, 3)
    score = min(100, penalty)

    return {
        "score": score,
        "word_count": word_count,
        "findings": [f.model_dump() for f in findings],
    }
