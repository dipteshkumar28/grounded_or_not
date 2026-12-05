import unittest

from grounded_or_not.checker import verify_answer


class CheckerTests(unittest.TestCase):
    def check_claim(self, policy, answer, verdict):
        result, = verify_answer(policy, answer)
        self.assertEqual(result["verdict"], verdict, result)
        self.assertEqual(result["claim"], answer)
        self.assertTrue(result["explanation"])
        return result

    def test_matches_actor_modality_word_number_and_policy_paraphrases(self):
        self.check_claim(
            "Customers may request a refund within 30 days of purchase, provided the item is unopened.",
            "You can request a refund up to thirty days after purchase if the item is unopened.",
            "supported",
        )

    def test_high_word_overlap_with_different_action_is_unrelated(self):
        result = self.check_claim(
            "Requests for refunds are processed within 30 days.",
            "Customers may request refunds within 30 days.",
            "unsupported",
        )
        self.assertEqual(result["evidence"], [])

    def test_missing_condition_quotes_policy(self):
        policy = "Shipping is free.\nYou can return items only if you have a receipt."
        result = self.check_claim(policy, "You can return items.", "partially_supported")
        self.assertEqual(result["evidence"][0]["line"], 2)
        self.assertIn("receipt", result["explanation"])

    def test_missing_numeric_limit_and_explicit_start_event(self):
        policy = "You can return items within 30 days of delivery."
        for answer, detail in (
            ("You can return items.", "within 30 days"),
            ("You can return items within 30 days.", "after delivery"),
        ):
            with self.subTest(answer=answer):
                result = self.check_claim(policy, answer, "partially_supported")
                self.assertIn(detail, result["explanation"])

    def test_numeric_mismatches_quote_policy(self):
        policy = "You may request a refund within 30 business days of purchase."
        for value in ("60 business days of purchase", "30 calendar days of purchase",
                      "30 business days of delivery", "30 hours of purchase"):
            with self.subTest(value=value):
                result = self.check_claim(
                    policy, f"You may request a refund within {value}.", "unsupported",
                )
                self.assertEqual(result["evidence"][0]["text"], policy)
                self.assertIn(value, result["explanation"])

    def test_comparator_and_decimal_amounts(self):
        for policy, answer, verdict in (
            ("The fee is $4.25.", "The fee is $4.52.", "unsupported"),
            ("The fee is $4.25.", "The fee is 4.25 USD.", "supported"),
            ("Refunds take at least 5 days.", "Refunds take at most 5 days.", "unsupported"),
            ("Customers may return no more than 1 item.",
             "You can return up to one item.", "supported"),
        ):
            with self.subTest(answer=answer):
                self.check_claim(policy, answer, verdict)

    def test_quantities_stay_with_their_units_and_actions(self):
        result = self.check_claim(
            "Shipping costs $5 per order and takes 10 days.",
            "Shipping costs $10 per order and takes 5 days.",
            "unsupported",
        )
        self.assertIn('$10', result["explanation"])
        self.assertIn('$5', result["explanation"])

    def test_direct_negation_and_contractions(self):
        for policy, answer in (
            ("You cannot return clearance items.", "You may return clearance items."),
            ("You can return clearance items.", "You can't return clearance items."),
            ("Refunds are not allowed.", "Refunds are allowed."),
            ("No fees apply.", "Fees apply."),
        ):
            with self.subTest(answer=answer):
                result = self.check_claim(policy, answer, "unsupported")
                self.assertIn("opposite", result["explanation"])
                self.assertEqual(result["evidence"][0]["text"], policy)

    def test_followup_exception_is_evidence(self):
        result = self.check_claim(
            "You can return items. This does not apply to final-sale items.",
            "You can return items.",
            "partially_supported",
        )
        self.assertEqual(result["evidence"][1]["text"], "This does not apply to final-sale items.")
        self.assertIn("final-sale items", result["explanation"])

    def test_stated_condition_can_select_an_applicable_rule(self):
        self.check_claim(
            "You can return items within 30 days if they are unopened. "
            "You can return items within 15 days if they are defective.",
            "You can return items within 30 days if they are unopened.",
            "supported",
        )

    def test_new_condition_and_stronger_promise_are_unsupported(self):
        for answer in ("You may receive a refund only when you pay a fee.",
                       "You will receive a refund."):
            with self.subTest(answer=answer):
                self.check_claim("Customers may receive a refund.", answer, "unsupported")

    def test_conflicting_policy_cites_both_rules(self):
        result = self.check_claim(
            "You can return items.\nYou cannot return items.",
            "You may return items.",
            "unsupported",
        )
        self.assertEqual(len(result["evidence"]), 2)

    def test_no_claims_and_whitespace_inputs(self):
        self.assertEqual(verify_answer("Returns are free.", "Hello! Can I help?"), [])
        for policy, answer, label in (
            (" \n ", "Returns are free.", "Policy"),
            ("Returns are free.", "\t\n", "Answer"),
        ):
            with self.subTest(label=label):
                with self.assertRaisesRegex(ValueError, rf"{label} text is empty"):
                    verify_answer(policy, answer)
