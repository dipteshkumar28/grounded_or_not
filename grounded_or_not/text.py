"""Sentence boundaries, original claim text, and normalized comparison words."""

import re
import unicodedata

_BULLET = r"(?:[-*•]|\d+[.)])[ \t]+"
_BOUNDARY = re.compile(
    r"[.!?]+[\u201d\"')\]]*(?=\s|$)|\n",
)
_ABBREVIATION = re.compile(r"\b(?:e\.g|i\.e|etc|mr|mrs|ms|dr|vs)\.$", re.I)
_INDEPENDENT_CLAUSE = re.compile(
    r"(?:;\s*|,?\s+(?:and|but)\s+)"
    r"(?=(?:[\w'-]+[ \t]+){1,5}"
    r"(?:can|cannot|may|must|will|should|are|is|take|takes|cost|costs|"
    r"include|includes|ship|ships|require|requires)\b)",
    re.I,
)
_CONDITION = re.compile(
    r"\b(?:if|unless|except|provided|as long as|only (?:when|for|with)|"
    r"subject to|with (?:a|your|the) receipt)\b",
    re.I,
)
_COURTESY = re.compile(
    r"(?:hi(?: there)?|hello(?: there)?|thanks(?: for (?:reaching out|contacting us))?|"
    r"thank you(?: for (?:reaching out|contacting us))?|"
    r"(?:please )?let (?:me|us) know(?: if .*)?|hope this helps)",
    re.I,
)

_ALIASES = {
    "applies": "apply",
    "cancellations": "cancellation",
    "charges": "charge",
    "costs": "cost",
    "customers": "customer",
    "fees": "fee",
    "items": "item",
    "orders": "order",
    "purchased": "purchase",
    "receipts": "receipt",
    "refundable": "refund eligible",
    "refunded": "refund",
    "refunds": "refund",
    "replacements": "replacement",
    "requested": "request",
    "requests": "request",
    "required": "require",
    "requires": "require",
    "returns": "return",
    "shipped": "ship",
    "ships": "ship",
    "takes": "take",
}


def normalize_text(text: str) -> str:
    """Normalize typography without dropping negation, units, or comparators."""
    text = unicodedata.normalize("NFKC", text).casefold().replace("’", "'")
    text = text.translate(str.maketrans({"‐": "-", "‑": "-", "–": "-", "−": "-"}))
    text = re.sub(r"\b(?:can't|cannot)\b", "can not", text)
    text = re.sub(r"\bwon't\b", "will not", text)
    text = re.sub(r"\b(\w+)n't\b", r"\1 not", text)
    return " ".join(text.split())


def words(text: str) -> tuple[str, ...]:
    """Return ordered words with a small, explicit set of wording equivalents."""
    tokens = re.findall(
        r"\d+(?:\.\d+)?|[^\W\d_]+(?:-[^\W\d_]+)*|[^\w\s]",
        normalize_text(text),
    )
    # Keep currency signs and combining marks even when they stand outside a word.
    return tuple(
        word
        for token in tokens
        if token[0].isalnum() or unicodedata.category(token[0]) in {"Sc", "Mc", "Me", "Mn"}
        for word in _ALIASES.get(token, token).split()
    )


def _trim_span(text: str, start: int, end: int) -> tuple[int, int]:
    leading = re.match(rf"\s*(?:{_BULLET})?", text[start:end])
    start += leading.end()
    end = start + len(text[start:end].rstrip())
    return start, end


def sentence_spans(text: str) -> list[tuple[int, int]]:
    """Return source offsets for sentences and bullets, including wrapped lines."""
    spans = []
    start = 0
    for boundary in _BOUNDARY.finditer(text):
        if boundary.group() == "\n":
            line_end = text.find("\n", boundary.end())
            if line_end == -1:
                line_end = len(text)
            next_line = text[boundary.end():line_end].lstrip()
            current = text[start:boundary.start()].lstrip()
            starts_block = re.match(rf"(?:{_BULLET}|#)", next_line)
            if next_line and current and not starts_block and not current.startswith("#"):
                continue
        if boundary.group() == "." and re.fullmatch(r"\s*\d+\.", text[start:boundary.end()]):
            continue
        if boundary.group() == "." and _ABBREVIATION.search(text[start:boundary.end()]):
            continue
        sentence_start, end = _trim_span(text, start, boundary.end())
        if sentence_start < end:
            spans.append((sentence_start, end))
        start = boundary.end()
    sentence_start, end = _trim_span(text, start, len(text))
    if sentence_start < end:
        spans.append((sentence_start, end))
    return spans


def split_sentences(text: str) -> list[str]:
    """Split sentences while preserving their original wording."""
    return [text[start:end] for start, end in sentence_spans(text)]


def extract_claims(answer: str) -> list[str]:
    """Pull out assertions, keeping conditional language with its assertion."""
    claims = []
    for sentence in split_sentences(answer):
        if (
            sentence.rstrip('\"”\'').endswith(("?", ":"))
            or sentence.startswith("#")
            or _COURTESY.fullmatch(sentence.strip(" \t.!"))
        ):
            continue
        # A conjunction inside a condition can change who qualifies.
        for part in _split_independent_clauses(sentence):
            claim = part.strip()
            if claim and not _COURTESY.fullmatch(claim.strip(" \t.!")):
                claims.append(claim)
    return claims


def _split_independent_clauses(sentence: str) -> list[str]:
    parts = []
    start = 0
    for separator in _INDEPENDENT_CLAUSE.finditer(sentence):
        preceding = sentence[start:separator.start()]
        if _CONDITION.search(preceding) and not separator.group().startswith(";"):
            continue
        parts.append(preceding)
        start = separator.end()
    parts.append(sentence[start:])
    return parts
