"""Public workflow that turns policy and answer text into JSON-ready results."""

from dataclasses import asdict
from typing import TypedDict

from .classifier import Verdict, classify_claim
from .evidence import extract_policy_sentences, rank_evidence
from .text import extract_claims


class EvidenceQuote(TypedDict):
    text: str
    line: int


class ClaimResult(TypedDict):
    claim: str
    verdict: Verdict
    evidence: list[EvidenceQuote]
    explanation: str


def verify_answer(policy: str, answer: str) -> list[ClaimResult]:
    """Verify claims in answer order and raise ValueError for blank inputs."""
    if not policy.strip():
        raise ValueError("Policy text is empty.")
    if not answer.strip():
        raise ValueError("Answer text is empty.")

    passages = extract_policy_sentences(policy)
    results: list[ClaimResult] = []
    for claim in extract_claims(answer):
        classification = classify_claim(claim, rank_evidence(claim, passages))
        results.append({
            "claim": claim,
            "verdict": classification.verdict,
            "evidence": [asdict(quote) for quote in classification.evidence],
            "explanation": classification.explanation,
        })
    return results
