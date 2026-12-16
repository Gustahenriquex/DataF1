"""Numeric grounding verification to prevent LLM or synthesis hallucination."""

from __future__ import annotations

import json
import re

from f1_intelligence.ai.tools import ToolExecutionRecord

_NUMBER_RE = re.compile(r"(?<![A-Za-z0-9_])-?\d+(?:\.\d+)?(?![A-Za-z0-9_])")


def _extract_numbers(text: str) -> list[str]:
    return _NUMBER_RE.findall(text)


def verify_numeric_grounding(
    answer: str,
    tool_records: list[ToolExecutionRecord],
    user_question: str,
) -> tuple[bool, list[str]]:
    """Verify every numeric token in `answer` is present in tool outputs or the user question."""
    corpus = user_question + "\n" + json.dumps([r.model_dump() for r in tool_records])
    allowed = set(_extract_numbers(corpus))
    # Also allow integer/float equivalents (e.g., 10 vs 10.0)
    allowed_floats: set[float] = set()
    for tok in allowed:
        try:
            allowed_floats.add(round(float(tok), 4))
        except ValueError:
            continue

    ungrounded: list[str] = []
    for tok in _extract_numbers(answer):
        if tok in allowed:
            continue
        try:
            if round(float(tok), 4) in allowed_floats:
                continue
        except ValueError:
            pass
        ungrounded.append(tok)

    return len(ungrounded) == 0, ungrounded
