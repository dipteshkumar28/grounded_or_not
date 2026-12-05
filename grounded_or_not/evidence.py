"""Source locations and deterministic ranking of candidate policy passages."""

from bisect import bisect_right
from dataclasses import dataclass
import re

from .text import normalize_text, sentence_spans, words

_COMMON_WORDS = {
    "a", "an", "and", "are", "be", "can", "for", "have", "if", "in", "is",
    "may", "must", "not", "of", "on", "or", "that", "the", "to", "will", "you",
}
_FOLLOWUP = re.compile(
    r"(?:this (?:rule|policy|offer) (?:applies|is available)|this applies)"
    r" (?P<condition>only (?:if|when|for|with) .+|unless .+|except .+)$"
)


@dataclass(frozen=True)
class PolicySentence:
    text: str
    line: int


@dataclass(frozen=True)
class PolicyPassage:
    sentence: PolicySentence
    conditions: tuple[str, ...] = ()
    followups: tuple[PolicySentence, ...] = ()

    @property
    def quotes(self) -> tuple[PolicySentence, ...]:
        return (self.sentence, *self.followups)


def extract_policy_sentences(policy: str) -> list[PolicyPassage]:
    """Keep explicit follow-up conditions with the preceding rule in a paragraph."""
    newline_offsets = [match.start() for match in re.finditer(r"\n", policy)]
    passages: list[PolicyPassage] = []
    previous_end = 0
    for start, end in sentence_spans(policy):
        sentence = PolicySentence(policy[start:end], bisect_right(newline_offsets, start) + 1)
        condition = _followup_condition(sentence.text)
        same_paragraph = not re.search(r"\n[ \t\r]*\n", policy[previous_end:start])
        if condition and passages and same_paragraph:
            previous = passages[-1]
            passages[-1] = PolicyPassage(
                previous.sentence,
                (*previous.conditions, condition),
                (*previous.followups, sentence),
            )
        else:
            passages.append(PolicyPassage(sentence))
        previous_end = end
    return passages


def _followup_condition(text: str) -> str | None:
    text = normalize_text(text).rstrip(".!?")
    match = _FOLLOWUP.fullmatch(text)
    if match:
        return match["condition"]
    if text.startswith("this does not apply to "):
        return text.replace("this does not apply to ", "except ", 1)
    return None


def rank_evidence(claim: str, passages: list[PolicyPassage]) -> list[PolicyPassage]:
    """Prefer shared content words, with ties in document order."""
    claim_words = set(words(claim)) - _COMMON_WORDS

    def overlap(passage: PolicyPassage) -> int:
        return len(claim_words.intersection(words(passage.sentence.text)))

    # Evaluate even low-ranked passages so ranking never discards a conflicting rule.
    return sorted(passages, key=overlap, reverse=True)
