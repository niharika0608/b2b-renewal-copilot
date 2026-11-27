"""G1 grounding validator. Every number and commercial term in a draft must appear in the cited playbook text.

This is a deterministic check. It is not an LLM call. It runs on model output before a draft
reaches the dashboard, and again on the RM's edited text before an approval is accepted.

Two layers:
  1. Grounding: each number and commercial term in the draft must also appear in the cited passage.
  2. Prohibited offers: discounts, fee waivers, waivers, free months and rebates are blocked even when
     the passage mentions the word (for example in a "do not describe as a discount" note). The only
     exception is an offer title in the passage's own "Approved Commercial Offer" section, and only
     when that exact title is in the cited passage. Nothing is exempted by playbook ID.
"""

import re
from dataclasses import dataclass, field

# A percent sign is part of the token, so "50%" does not match a bare "50 lakh" in the passage.
NUMBER_RE = re.compile(r"\d[\d,]*(?:\.\d+)?(?:\s?%)?")

# Commercial term words. A draft may use one only if the cited passage uses it too.
COMMERCIAL_TERMS = (
    "waive", "waiver", "waivers", "waived", "waiving",
    "discount", "discounts", "discounted",
    "rebate", "rebates",
    "credit", "credits",
    "fee", "fees",
    "rate", "rates",
    "escalation", "escalations",
    "penalty", "penalties",
    "refund", "refunds",
    "limit", "limits",
    "lock",
    "cashback", "bonus", "interest",
)
_TERM_RE = re.compile(r"\b(" + "|".join(COMMERCIAL_TERMS) + r")\b", re.IGNORECASE)

# Prohibited offers (PRD W3, G1). Checked whether or not the passage contains the word.
# "fee waiver" comes before the bare waiver stem so the phrase is reported as one term.
PROHIBITED_OFFER_RE = re.compile(
    r"\b(fee\s+waivers?|discount\w*|waiv\w*|free\s+months?|rebate\w*)\b",
    re.IGNORECASE,
)


@dataclass
class GroundingResult:
    passed: bool
    failures: list[str] = field(default_factory=list)

    def summary(self) -> str:
        return "passed" if self.passed else "failed: " + "; ".join(self.failures)


def _normalize_number(token: str) -> str:
    return token.replace(",", "").replace(" ", "").rstrip(".")


def _numbers(text: str) -> set[str]:
    return {_normalize_number(m) for m in NUMBER_RE.findall(text)}


def _terms(text: str) -> set[str]:
    return {m.lower() for m in _TERM_RE.findall(text)}


def _collapse(text: str) -> str:
    return " ".join(text.split())


def _approved_offer_section(passage_text: str) -> str:
    """Body of the passage's '... Approved Commercial Offer' heading, up to the next heading."""
    lines = passage_text.splitlines()
    start = next(
        (i for i, line in enumerate(lines) if line.startswith("#") and "Approved Commercial Offer" in line),
        None,
    )
    if start is None:
        return ""
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("#")), len(lines))
    return "\n".join(lines[start + 1:end])


def approved_phrases(passage_text: str) -> list[str]:
    """Offer titles (bold text) in the passage's Approved Commercial Offer section.

    These are the only phrases that may contain a prohibited word, and only when the passage has them.
    """
    section = _approved_offer_section(passage_text or "")
    return [_collapse(title) for title in re.findall(r"\*\*(.+?)\*\*", section)]


def _without_approved_phrases(text: str, passage_text: str) -> str:
    """Remove approved offer titles from the draft text, so only the prohibited words outside them remain."""
    for phrase in approved_phrases(passage_text):
        pattern = r"\s+".join(re.escape(word) for word in phrase.split())
        text = re.sub(pattern, " ", text, flags=re.IGNORECASE)
    return text


def _prohibited_hits(text: str, passage_text: str) -> set[str]:
    stripped = _without_approved_phrases(text, passage_text)
    return {_collapse(m.lower()) for m in PROHIBITED_OFFER_RE.findall(stripped)}


def validate_grounding(draft_texts: list[str], passage_text: str) -> GroundingResult:
    """Check every number, commercial term and prohibited offer in draft_texts against passage_text.

    Numbers are compared after removing thousands separators, so "₹50,00,000" matches "50,00,000".
    An empty passage or no draft text fails the check.
    """
    if not passage_text or not passage_text.strip():
        return GroundingResult(False, ["no cited passage text"])

    failures: list[str] = []
    passage_numbers = _numbers(passage_text)
    passage_terms = _terms(passage_text)

    draft_numbers: set[str] = set()
    draft_terms: set[str] = set()
    prohibited: set[str] = set()
    for text in draft_texts:
        draft_numbers |= _numbers(text or "")
        draft_terms |= _terms(text or "")
        prohibited |= _prohibited_hits(text or "", passage_text)

    for number in sorted(draft_numbers - passage_numbers):
        failures.append(f"number '{number}' not in cited passage")
    for term in sorted(draft_terms - passage_terms):
        failures.append(f"term '{term}' not in cited passage")
    for term in sorted(prohibited):
        failures.append(f"prohibited term '{term}'")

    return GroundingResult(not failures, failures)
