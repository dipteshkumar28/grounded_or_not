import unittest

from grounded_or_not.checker import verify_answer


class GroundingRegressions(unittest.TestCase):
    def assert_not_grounded(self, policy, claim, detail):
        row, = verify_answer(policy, claim)
        self.assertEqual(row["claim"], claim)
        self.assertEqual(row["verdict"], "unsupported", row)
        self.assertEqual(row["evidence"], [{"line": 1, "text": policy}])
        self.assertIn(detail, row["explanation"])

    def assert_grounded(self, policy, claim):
        row, = verify_answer(policy, claim)
        self.assertEqual(row["verdict"], "supported", row)
        self.assertEqual(row["evidence"], [{"line": 1, "text": policy}])
        self.assertTrue(row["explanation"])

    def test_absence_of_obligation_is_not_a_prohibition(self):
        self.assert_not_grounded(
            "You are not required to return items.",
            "You must not return items.",
            "obligation",
        )
        for policy, claim, detail in (
            ("You are required to return items.", "You may return items.", "obligation"),
            ("Returns are prohibited.", "Returns are allowed.", "opposite"),
            ("Returns are not allowed.", "Returns are allowed.", "opposite"),
            ("You can return not damaged items.", "You cannot return damaged items.", "No policy passage"),
            ("Not all orders are eligible for refunds.", "All orders are not eligible for refunds.",
             "No policy passage"),
        ):
            with self.subTest(policy=policy, claim=claim):
                row, = verify_answer(policy, claim)
                self.assertEqual(row["verdict"], "unsupported", row)
                self.assertIn(detail, row["explanation"])
        self.assert_grounded("You are required to return items.", "You must return items.")
        self.assert_grounded("You are not required to return items.", "You are not required to return items.")

    def test_necessary_condition_does_not_establish_sufficiency(self):
        self.assert_not_grounded(
            "Returns are allowed only if you have a receipt.",
            "Returns are allowed if you have a receipt.",
            "sufficient",
        )
        self.assert_not_grounded(
            "Returns are allowed if you have a receipt.",
            "Returns are allowed only if you have a receipt.",
            "different conditions",
        )
        self.assert_grounded(
            "Returns are allowed only if you have a receipt.",
            "Returns are allowed only if you have a receipt.",
        )

    def test_equal_amounts_in_different_currencies_conflict(self):
        self.assert_not_grounded(
            "The restocking fee is ¥100.",
            "The restocking fee is ₹100.",
            "currency",
        )
        self.assert_not_grounded("The fee is 100 ¥.", "The fee is 100 ₹.", "currency")
        self.assert_grounded("The fee is ¥100.", "The fee is 100 ¥.")

    def test_different_non_latin_place_names_conflict(self):
        self.assert_not_grounded(
            "Refunds are available in 日本.",
            "Refunds are available in 中国.",
            "日本",
        )
        self.assert_not_grounded(
            "Refunds are available in Japan.",
            "Refunds are available in China.",
            "japan",
        )
        self.assert_grounded("Refunds are available in 日本.", "Refunds are available in 日本.")
