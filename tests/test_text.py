import unittest

from grounded_or_not.evidence import extract_policy_sentences, rank_evidence
from grounded_or_not.text import extract_claims, normalize_text, split_sentences


class TextTests(unittest.TestCase):
    def test_normalizes_typography_and_negation(self):
        self.assertEqual(normalize_text("  You CAN’T pay £2.50.\n"), "you can not pay £2.50.")

    def test_keeps_abbreviations_decimals_and_wrapped_sentences(self):
        text = "See e.g. shipping fees. The fee is $4.25 and\nit applies to orders."
        self.assertEqual(
            split_sentences(text),
            ["See e.g. shipping fees.", "The fee is $4.25 and\nit applies to orders."],
        )

    def test_extracts_bullets_and_independent_claims_in_order(self):
        text = (
            "# Returns\nHi there!\n1. Returns are free, and refunds take five days.\n"
            "2. You can return items if a receipt is available and the tag is attached.\n"
            "Can I help with anything else?"
        )
        self.assertEqual(extract_claims(text), [
            "Returns are free",
            "refunds take five days.",
            "You can return items if a receipt is available and the tag is attached.",
        ])

    def test_condition_in_second_claim_does_not_prevent_splitting(self):
        self.assertEqual(
            extract_claims("Shipping is free and returns are allowed only if you have a receipt."),
            ["Shipping is free", "returns are allowed only if you have a receipt."],
        )

    def test_keeps_unpunctuated_bullets_separate(self):
        self.assertEqual(extract_claims("- Returns are free\n- Refunds take five days"),
                         ["Returns are free", "Refunds take five days"])


class EvidenceTests(unittest.TestCase):
    def test_quotes_keep_policy_text_and_original_lines(self):
        passages = extract_policy_sentences(
            "Shipping takes two days.\n\n- Returns are accepted.\n"
            "  This applies only if you have a receipt.\n\n"
            "This applies only if your order was placed online."
        )
        self.assertEqual(len(passages), 3)
        self.assertEqual([quote.line for quote in passages[1].quotes], [3, 4])
        self.assertEqual(passages[1].quotes[1].text, "This applies only if you have a receipt.")
        self.assertEqual(passages[1].conditions, ("only if you have a receipt",))

    def test_relevant_passages_rank_first_and_ties_keep_source_order(self):
        passages = extract_policy_sentences("Shipping is free. Returns are free. Returns are quick.")
        ranked = rank_evidence("Returns are available.", passages)
        self.assertEqual(ranked, [passages[1], passages[2], passages[0]])
