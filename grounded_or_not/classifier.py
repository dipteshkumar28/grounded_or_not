"""Compare policy assertions, quantities, and conditions with explicit rules."""

from dataclasses import dataclass
from decimal import Decimal
import re
import unicodedata
from typing import Literal

from .evidence import PolicyPassage, PolicySentence
from .text import normalize_text, words

Verdict = Literal["supported", "partially_supported", "unsupported"]

_CONDITION_MARKER = (
    r"if and only if|only (?:if|when|for|with)|even if|regardless of|subject to|"
    r"provided(?: that)?|as long as|if|when|unless|except(?: for)?|"
    r"with (?=(?:a |the |your )?receipt\b)"
)
_CONDITION = re.compile(rf"\b(?P<marker>{_CONDITION_MARKER})\b\s*")
_ACTOR = re.compile(r"^(?:(?:the )?customer(?:s)?|you)\s+")
_ARTICLES = {"a", "an", "the"}
_MODAL = re.compile(
    r"\b(?:(?:is|are) (?:(?:not|never) )?(?:allowed|permitted|eligible)(?: to| for)?|"
    r"(?:is|are) (?:(?:not|never) )?required(?: to)?|"
    r"(?:is|are) (?:prohibited|forbidden)(?: from)?|"
    r"(?:can|may|must|will|should)(?: not| never)?)\b"
)
_NEGATION = re.compile(r"\b(?:not|never|no)\b(?!\s+(?:all|every|each|always|only)\b)")
_OBJECT_SCOPE = re.compile(
    r"^(?P<action>return|exchange)\s+(?:a |an |the )?"
    r"(?P<modifiers>(?:(?:used|unused|opened|unopened|damaged|undamaged|"
    r"defective|worn|unworn|final-sale) )+)"
    r"(?P<object>products?|items?)\b"
)
_COMPARATORS = {
    "within": "maximum",
    "up to": "maximum",
    "at most": "maximum",
    "no more than": "maximum",
    "at least": "minimum",
    "no fewer than": "minimum",
    "less than": "exclusive maximum",
    "more than": "exclusive minimum",
    "exactly": "exact",
}
_NUMBER_WORDS = {
    word: value
    for value, word in enumerate(
        "zero one two three four five six seven eight nine ten eleven twelve "
        "thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
    )
}
_TENS = {
    "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
    "seventy": 70, "eighty": 80, "ninety": 90,
}
_ONES = "|".join(word for word, value in _NUMBER_WORDS.items() if 1 <= value <= 9)
_NUMBER_WORD = rf"(?:{'|'.join(_TENS)})(?:[- ](?:{_ONES}))?|{'|'.join(_NUMBER_WORDS)}"
_QUANTITY_MARKER = "\ufffc"
_TIME_UNIT = r"(?:(?:business|working|calendar) )?(?:minute|hour|day|week|month|year)s?"
_CURRENCY_SYMBOL = r"[$€£¥₹₩₽₺₪₫₱₦₴₿]"
_UNIT = rf"{_CURRENCY_SYMBOL}|{_TIME_UNIT}|percent|%|usd|dollar(?:s)?|gb|kg|item(?:s)?|attempt(?:s)?|time(?:s)?"
_QUANTITY = re.compile(
    rf"(?<![\w.])(?:(?P<comparison>{'|'.join(_COMPARATORS)})\s+)?"
    rf"(?P<currency>{_CURRENCY_SYMBOL})?\s*"
    rf"(?P<number>-?\d{{1,3}}(?:,\d{{3}})+(?:\.\d+)?|-?\d+(?:\.\d+)?|"
    rf"(?:{_NUMBER_WORD})(?=\s+(?:{_UNIT})(?!\w)))(?!\w)"
    rf"(?P<unit>\s*(?:{_UNIT})(?!\w))?"
)
_TIME_ANCHOR = re.compile(
    r"\s+(?P<relation>after|before|of|from)\s+"
    r"(?:(?:the|your) )?(?P<event>purchase|delivery|receipt|shipment|approval)\b"
)


@dataclass(frozen=True)
class Quantity:
    value: Decimal
    unit: str
    comparator: str
    anchor: str
    text: str


@dataclass(frozen=True)
class Condition:
    kind: str
    terms: tuple[str, ...]
    text: str


@dataclass(frozen=True)
class Assertion:
    terms: tuple[str, ...]
    template: tuple[str, ...]
    mode: str
    negated: bool
    quantities: tuple[Quantity, ...]
    conditions: tuple[Condition, ...]


@dataclass(frozen=True)
class Classification:
    verdict: Verdict
    evidence: tuple[PolicySentence, ...]
    explanation: str


def _number(value: str) -> Decimal:
    if value[0].isalpha():
        return Decimal(sum(
            _NUMBER_WORDS.get(word, _TENS.get(word, 0))
            for word in value.replace("-", " ").split()
        ))
    return Decimal(value.replace(",", ""))


def _quantities(text: str) -> tuple[str, tuple[Quantity, ...]]:
    quantities = []
    text = text.replace(_QUANTITY_MARKER, " ")
    chunks = []
    end = 0
    for match in _QUANTITY.finditer(text):
        start = match.start()
        if start < end:
            continue
        unit = (match["unit"] or "").strip()
        anchor = _TIME_ANCHOR.match(text, match.end()) if re.fullmatch(_TIME_UNIT, unit) else None
        chunks.extend((text[end:start], _QUANTITY_MARKER))
        end = anchor.end() if anchor else match.end()
        unit = unit.replace("working ", "business ").removesuffix("s")
        unit = {"usd": "$", "dollar": "$", "percent": "%"}.get(unit, unit)
        relation = anchor["relation"] if anchor else ""
        if relation in {"of", "from"}:
            relation = "after"
        quantities.append(Quantity(
            _number(match["number"]),
            match["currency"] or unit,
            _COMPARATORS.get(match["comparison"], "exact"),
            f'{relation} {anchor["event"]}' if anchor else "",
            text[start:end].strip(),
        ))
    chunks.append(text[end:])
    return "".join(chunks), tuple(quantities)


def _condition(marker: str, body: str) -> list[Condition]:
    if marker == "unless" or marker.startswith("except"):
        kind = "exception"
    elif marker == "if and only if":
        kind = "equivalence"
    elif marker.startswith("only "):
        kind = "prerequisite"
    elif marker in {"even if", "regardless of"}:
        kind = "override"
    else:
        kind = "requirement"
    # A disjunction stays together so "A or B" cannot match only "A".
    parts = [body] if re.search(r"\bor\b", body) else re.split(r"\s+and\s+", body)
    return [
        Condition(kind, tuple(token for token in words(part) if token not in _ARTICLES),
                  f"{marker} {part.strip(' ,.;')}")
        for part in parts if words(part)
    ]


def _split_conditions(text: str) -> tuple[str, tuple[Condition, ...]]:
    first = _CONDITION.search(text)
    if first and first.start() == 0 and "," in text:
        prefix, core = text.split(",", 1)
        tail, conditions = _split_conditions(core.strip())
        return tail, (*_condition(first["marker"].strip(), prefix[first.end():]), *conditions)

    matches = list(_CONDITION.finditer(text))
    if not matches:
        return text, ()
    conditions = []
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        conditions.extend(_condition(match["marker"].strip(), text[match.end():end]))
    return text[:matches[0].start()], tuple(conditions)


def _modality(text: str) -> str:
    tokens = set(text.split())
    if tokens & {"prohibited", "forbidden"}:
        return "prohibition"
    if "required" in tokens and tokens & {"not", "never"}:
        return "absence of an obligation"
    if "must" in tokens and tokens & {"not", "never"}:
        return "prohibition"
    if tokens & {"must", "required"}:
        return "obligation"
    if "should" in tokens:
        return "recommendation"
    if "will" in tokens:
        return "promise"
    return "permission"


def _parse_assertion(text: str, followups: tuple[str, ...] = ()) -> Assertion:
    core, conditions = _split_conditions(normalize_text(text))
    for followup in followups:
        _, additional = _split_conditions(followup)
        conditions += additional
    core, quantities = _quantities(core)
    core = _ACTOR.sub("", core.strip(" ,"))
    core = re.sub(r"\b(?:do|does|did) (?=not\b)", "", core)
    modal = _MODAL.search(core)
    if modal:
        mode = _modality(modal.group())
        negated = bool(_NEGATION.search(modal.group())) or mode == "prohibition"
        # Leave other negation in place. It may modify the object or a qualifier.
        core = core[:modal.start()] + " " + core[modal.end():]
    else:
        mode = "statement"
        negated = bool(_NEGATION.search(core))
        core = _NEGATION.sub("", core)
    # An adjective on the direct object can limit who qualifies for the action.
    scope = _OBJECT_SCOPE.match(core.strip())
    if scope:
        core = core.strip()
        conditions += tuple(
            Condition("object restriction", (modifier,), f"only {modifier} {scope['object']}")
            for modifier in scope["modifiers"].split()
        )
        core = f"{scope['action']} {scope['object']}{core[scope.end():]}"
    # The marker preserves where each quantity appeared in the assertion.
    template = tuple(
        token
        for part in core.split(_QUANTITY_MARKER)
        for token in (*words(part), _QUANTITY_MARKER)
        if token not in _ARTICLES
    )[:-1]
    terms = tuple(token for token in template if token != _QUANTITY_MARKER)
    return Assertion(terms, template, mode, negated, quantities, conditions)


def _quantity_key(quantity: Quantity) -> tuple[Decimal, str, str]:
    return quantity.value, quantity.unit, quantity.comparator


def _condition_keys(conditions: tuple[Condition, ...]) -> set[tuple[str, tuple[str, ...]]]:
    return {(condition.kind, condition.terms) for condition in conditions}


def _compare_quantities(claim: Assertion, policy: Assertion) -> str | None:
    if not claim.quantities:
        return None
    if claim.template != policy.template:
        return "The policy does not state the claim's quantities in the same context."
    for actual, expected in zip(claim.quantities, policy.quantities, strict=True):
        same_amount = _quantity_key(actual) == _quantity_key(expected)
        same_anchor = not actual.anchor or actual.anchor == expected.anchor
        if actual.unit != expected.unit and any(
            len(unit) == 1 and unicodedata.category(unit) == "Sc"
            for unit in (actual.unit, expected.unit)
        ):
            return (
                f'The claim says "{actual.text}", while the policy specifies '
                f'"{expected.text}" as the amount and currency.'
            )
        if not (same_amount and same_anchor):
            return f'The claim says "{actual.text}", but the policy says "{expected.text}".'
    return None


def _compare(claim: Assertion, policy: Assertion, passage: PolicyPassage) -> Classification:
    evidence = passage.quotes
    claim_conditions = _condition_keys(claim.conditions)
    policy_conditions = _condition_keys(policy.conditions)

    if claim.negated != policy.negated:
        return Classification(
            "unsupported", evidence, "The policy states the opposite for this action in the quoted scope.",
        )
    if claim.mode != policy.mode:
        return Classification(
            "unsupported", evidence,
            f"The claim expresses a {claim.mode}, while the policy expresses a {policy.mode}.",
        )

    mismatch = _compare_quantities(claim, policy)
    if mismatch:
        return Classification("unsupported", evidence, mismatch)
    added = [condition.text for condition in claim.conditions
             if (condition.kind, condition.terms) not in policy_conditions]
    if added:
        if any(condition.kind == "override" for condition in claim.conditions):
            return Classification("unsupported", evidence, "The claim overrides a condition without policy support.")
        return Classification("unsupported", evidence, "The policy does not establish the claim's condition: " + ", ".join(added) + ".")

    missing = [condition.text for condition in policy.conditions
               if (condition.kind, condition.terms) not in claim_conditions]
    if policy.quantities and not claim.quantities:
        missing.extend(quantity.text for quantity in policy.quantities)
    if claim.quantities:
        missing.extend(
            f"the timing starts or ends {expected.anchor}"
            for actual, expected in zip(claim.quantities, policy.quantities, strict=True)
            if expected.anchor and not actual.anchor
        )
    if missing:
        return Classification(
            "partially_supported", evidence,
            "The policy supports the main claim with these qualifiers: " + ", ".join(missing) + ".",
        )
    return Classification("supported", evidence, "The policy states the same assertion with the same qualifiers.")


def _condition_scope_explanation(claim: Assertion, policy: Assertion) -> str:
    claim_keys = _condition_keys(claim.conditions)
    if any(
        condition.kind == "prerequisite"
        and ("requirement", condition.terms) in claim_keys
        for condition in policy.conditions
    ):
        return "The policy makes this condition necessary and leaves open whether it is sufficient."
    return "The policy discusses this action under different conditions."


def _different_qualifier(claim: Assertion, policy: Assertion) -> str | None:
    # Quote near-matches for the same assertion with a different trailing qualifier.
    # This path can explain a rejection but cannot establish support.
    claim_core, _, claim_tail = " ".join(claim.terms).rpartition(" in ")
    policy_core, _, policy_tail = " ".join(policy.terms).rpartition(" in ")
    if claim_core and claim_core == policy_core and claim_tail and policy_tail:
        return f'The policy specifies "{policy_tail}" after "in", while the claim says "{claim_tail}".'
    return None


def classify_claim(claim_text: str, candidates: list[PolicyPassage]) -> Classification:
    """Require a matching ordered assertion before comparing its qualifiers."""
    claim = _parse_assertion(claim_text)
    applicable = []
    different_scope = []
    different_qualifier = []
    claim_conditions = _condition_keys(claim.conditions)
    for passage in candidates:
        policy = _parse_assertion(passage.sentence.text, passage.conditions)
        if not claim.terms:
            continue
        if claim.terms != policy.terms:
            mismatch = _different_qualifier(claim, policy)
            if mismatch:
                different_qualifier.append(Classification("unsupported", passage.quotes, mismatch))
            continue
        policy_conditions = _condition_keys(policy.conditions)
        # Prefer rules whose prerequisites are compatible with the stated scope.
        if claim_conditions <= policy_conditions or policy_conditions <= claim_conditions:
            applicable.append(_compare(claim, policy, passage))
        else:
            explanation = _condition_scope_explanation(claim, policy)
            mismatch = _compare_quantities(claim, policy)
            if mismatch:
                explanation += f" {mismatch}"
            different_scope.append(Classification("unsupported", passage.quotes, explanation))

    matches = applicable or different_scope or different_qualifier
    if not matches:
        return Classification("unsupported", (), "No policy passage establishes this assertion.")

    supporting = next((match for match in matches if match.verdict != "unsupported"), None)
    conflicting = next((match for match in matches if match.verdict == "unsupported"), None)
    if supporting and conflicting:
        evidence = tuple(dict.fromkeys((*supporting.evidence, *conflicting.evidence)))
        return Classification(
            "unsupported", evidence,
            "The applicable passages differ on this assertion, so support could not be established.",
        )

    # A condition on a matching rule takes precedence over a bare restatement.
    return next((match for match in matches if match.verdict == "partially_supported"), matches[0])
