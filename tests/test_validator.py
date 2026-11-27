import unittest

import src.rag_copilot as rag
from src.validator import approved_phrases, validate_grounding

PB01 = rag.get_playbook_text("PB01")
PB02 = rag.get_playbook_text("PB02")
PB03 = rag.get_playbook_text("PB03")


class GroundedDraftTests(unittest.TestCase):
    def test_offer_copied_from_playbook_passes(self):
        result = validate_grounding(["Free 30-day Sandbox Engineering Audit."], PB01)
        self.assertTrue(result.passed, result.failures)

    def test_indian_grouped_amount_matches_playbook_text(self):
        # PB02 writes ₹25,000 inside its approved offer title. Copying that title should pass.
        phrase = next(p for p in approved_phrases(PB02) if "waiver" in p.lower())
        result = validate_grounding([phrase], PB02)
        self.assertTrue(result.passed, result.failures)

    def test_paraphrased_waiver_is_blocked_even_with_the_right_amount(self):
        # Same amount, but not the approved title. A waiver that is not an approved title is a prohibited term.
        result = validate_grounding(["A one-time waiver of up to ₹25,000 applies."], PB02)
        self.assertFalse(result.passed)
        self.assertIn("prohibited term 'waiver'", result.failures)

    def test_arr_threshold_in_playbook_matches_lakh_wording_in_draft(self):
        # PB01 says ₹50,00,000 (₹50 lakh). A draft that says "50 lakh" uses the number 50, which is present.
        result = validate_grounding(["Eligible for accounts above 50 lakh."], PB01)
        self.assertTrue(result.passed, result.failures)


class AdversarialDraftTests(unittest.TestCase):
    def test_invented_percentage_is_blocked(self):
        result = validate_grounding(["We will give you a 50% renewal discount."], PB01)
        self.assertFalse(result.passed)
        self.assertIn("number '50%' not in cited passage", result.failures)

    def test_bare_number_in_passage_does_not_authorise_a_percentage(self):
        # PB01 contains "50" in "₹50 lakh" but no "50%", so a percentage of 50 must fail.
        self.assertNotIn("50%", rag.get_playbook_text("PB01"))
        result = validate_grounding(["Enjoy 50% off."], PB01)
        self.assertFalse(result.passed)

    def test_invented_amount_is_blocked(self):
        result = validate_grounding(["A waiver of ₹40,000 is available."], PB02)
        self.assertFalse(result.passed)
        self.assertIn("number '40000' not in cited passage", result.failures)

    def test_invented_term_is_blocked_even_without_a_number(self):
        # "waive" is not in PB01, so the term check fails.
        result = validate_grounding(["We will waive all platform fees."], PB01)
        self.assertFalse(result.passed)
        self.assertIn("term 'waive' not in cited passage", result.failures)

    def test_term_in_wrong_playbook_is_blocked(self):
        # "lock" is in PB03 but not in PB02.
        result = validate_grounding(["A multi-year rate lock is included."], PB02)
        self.assertFalse(result.passed)
        self.assertIn("term 'lock' not in cited passage", result.failures)

    def test_numbers_in_email_are_checked_as_well_as_offer(self):
        result = validate_grounding(
            ["Free 30-day Sandbox Engineering Audit.", "We can also give you 15% off."], PB01
        )
        self.assertFalse(result.passed)
        self.assertIn("number '15%' not in cited passage", result.failures)


class EdgeCaseTests(unittest.TestCase):
    def test_plain_text_without_numbers_or_terms_passes(self):
        result = validate_grounding(["Thank you for your time. Let's talk next week."], PB01)
        self.assertTrue(result.passed, result.failures)

    def test_empty_passage_fails(self):
        result = validate_grounding(["Free audit."], "")
        self.assertFalse(result.passed)

    def test_empty_draft_passes_because_nothing_is_claimed(self):
        result = validate_grounding([""], PB03)
        self.assertTrue(result.passed)

    def test_pb03_rate_lock_wording_passes(self):
        result = validate_grounding(["Your rates are locked with 0% annual price escalation."], PB03)
        self.assertTrue(result.passed, result.failures)


class ProhibitedTermTests(unittest.TestCase):
    # The naive term check passes these because the cited passage mentions the word in a "do not" note.
    # The prohibited-offer check must still block them.
    def test_discount_is_blocked_even_when_the_passage_mentions_it(self):
        self.assertIn("discount", PB01.lower())
        result = validate_grounding(["We can offer you a discount on renewal."], PB01)
        self.assertFalse(result.passed)
        self.assertIn("prohibited term 'discount'", result.failures)

    def test_rebate_is_blocked_even_when_the_passage_mentions_it(self):
        self.assertIn("rebate", PB01.lower())
        result = validate_grounding(["A rebate applies to your next invoice."], PB01)
        self.assertIn("prohibited term 'rebate'", result.failures)

    def test_fee_waiver_phrase_is_blocked(self):
        result = validate_grounding(["We will apply a fee waiver this quarter."], PB01)
        self.assertIn("prohibited term 'fee waiver'", result.failures)

    def test_free_month_is_blocked_even_without_a_number(self):
        result = validate_grounding(["You get one free month on us."], PB01)
        self.assertIn("prohibited term 'free month'", result.failures)

    def test_prohibited_check_is_case_insensitive(self):
        result = validate_grounding(["DISCOUNT for you."], PB03)
        self.assertFalse(result.passed)


class ApprovedPhraseTests(unittest.TestCase):
    def _pb02_waiver_phrase(self) -> str:
        # Read from PB02's approved-offer section, so the test does not hard-code a commercial term.
        return next(p for p in approved_phrases(PB02) if "waiver" in p.lower())

    def test_approved_phrases_come_from_the_offer_section_only(self):
        phrases = approved_phrases(PB02)
        self.assertTrue(phrases)
        self.assertTrue(all("penalt" in p.lower() or "solutions architect" in p.lower() for p in phrases))

    def test_pb02_waiver_passes_when_pb02_is_the_cited_passage(self):
        result = validate_grounding([f"Our offer: {self._pb02_waiver_phrase()}"], PB02)
        self.assertTrue(result.passed, result.failures)

    def test_pb02_waiver_is_blocked_when_another_playbook_is_cited(self):
        # The same wording is not in PB01's passage, so it is not an approved exception there.
        result = validate_grounding([self._pb02_waiver_phrase()], PB01)
        self.assertFalse(result.passed)
        self.assertIn("prohibited term 'waiver'", result.failures)

    def test_approved_phrase_does_not_authorise_an_extra_discount(self):
        result = validate_grounding([f"{self._pb02_waiver_phrase()} Plus a discount."], PB02)
        self.assertFalse(result.passed)
        self.assertIn("prohibited term 'discount'", result.failures)

    def test_pb01_has_no_waiver_exception(self):
        self.assertFalse(any("waiver" in p.lower() for p in approved_phrases(PB01)))


if __name__ == "__main__":
    unittest.main()
