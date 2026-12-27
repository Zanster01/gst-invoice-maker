import unittest
from datetime import date
from decimal import Decimal

from gst_invoice import Invoice, LineItem, amount_in_words, validate_gstin
from gst_invoice.core import gstin_checksum_ok

SELLER = "09ABCDE1234F1ZY"      # Uttar Pradesh (09), checksum-valid sample
BUYER_UP = "09PQRST6789K1ZU"    # same state
BUYER_DL = "07LMNOP4321Q1Z6"    # Delhi (07)


def make_invoice(**overrides):
    data = dict(number="INV-001", seller_name="Demo Services",
                seller_gstin=SELLER, buyer_name="Demo Buyer",
                items=[LineItem("Consulting", 2, 1000, 18, hsn="998314")],
                issue_date=date(2026, 12, 27))
    data.update(overrides)
    return Invoice(**data)


class GstinTests(unittest.TestCase):
    def test_valid_gstin(self):
        self.assertEqual(validate_gstin(SELLER), SELLER)

    def test_lowercase_normalised(self):
        self.assertEqual(validate_gstin(SELLER.lower()), SELLER)

    def test_bad_format_rejected(self):
        with self.assertRaises(ValueError):
            validate_gstin("ABC123")

    def test_bad_checksum_rejected(self):
        self.assertFalse(gstin_checksum_ok("09ABCDE1234F1ZZ"))
        with self.assertRaises(ValueError):
            validate_gstin("09ABCDE1234F1ZZ")

    def test_known_public_example(self):
        self.assertTrue(gstin_checksum_ok("27AAPFU0939F1ZV"))


class WordsTests(unittest.TestCase):
    def test_zero(self):
        self.assertEqual(amount_in_words(0), "Zero Rupees Only")

    def test_hundreds(self):
        self.assertEqual(amount_in_words(2360),
                         "Two Thousand Three Hundred Sixty Rupees Only")

    def test_lakh(self):
        self.assertIn("One Lakh", amount_in_words(100000))

    def test_crore(self):
        self.assertIn("One Crore", amount_in_words(10000000))

    def test_paise(self):
        self.assertIn("Fifty Paise", amount_in_words("10.50"))

    def test_negative_rejected(self):
        with self.assertRaises(ValueError):
            amount_in_words(-5)


class LineItemTests(unittest.TestCase):
    def test_taxable_and_tax(self):
        item = LineItem("Work", 2, 1000, 18)
        self.assertEqual(item.taxable_value, Decimal("2000.00"))
        self.assertEqual(item.tax_amount, Decimal("360.00"))
        self.assertEqual(item.line_total, Decimal("2360.00"))

    def test_discount(self):
        item = LineItem("Work", 1, 1000, 18, discount_percent=10)
        self.assertEqual(item.taxable_value, Decimal("900.00"))

    def test_zero_rate(self):
        self.assertEqual(LineItem("Exempt", 1, 500, 0).tax_amount,
                         Decimal("0.00"))

    def test_bad_rate_rejected(self):
        with self.assertRaises(ValueError):
            LineItem("Work", 1, 100, 17)

    def test_bad_quantity_rejected(self):
        with self.assertRaises(ValueError):
            LineItem("Work", 0, 100, 18)

    def test_bad_hsn_rejected(self):
        with self.assertRaises(ValueError):
            LineItem("Work", 1, 100, 18, hsn="12AB")

    def test_fractional_quantity(self):
        item = LineItem("Hours", "2.5", 400, 18)
        self.assertEqual(item.taxable_value, Decimal("1000.00"))


class InvoiceTests(unittest.TestCase):
    def test_intra_state_split(self):
        inv = make_invoice(buyer_gstin=BUYER_UP)
        self.assertFalse(inv.is_inter_state)
        self.assertEqual(inv.cgst, Decimal("180.00"))
        self.assertEqual(inv.sgst, Decimal("180.00"))
        self.assertEqual(inv.igst, Decimal("0.00"))

    def test_inter_state_igst(self):
        inv = make_invoice(buyer_gstin=BUYER_DL)
        self.assertTrue(inv.is_inter_state)
        self.assertEqual(inv.igst, Decimal("360.00"))
        self.assertEqual(inv.cgst, Decimal("0.00"))

    def test_no_buyer_gstin_defaults_intra(self):
        self.assertFalse(make_invoice().is_inter_state)

    def test_buyer_state_code_only(self):
        self.assertTrue(make_invoice(buyer_state_code="07").is_inter_state)

    def test_grand_total(self):
        self.assertEqual(make_invoice().grand_total, Decimal("2360.00"))

    def test_round_off(self):
        inv = make_invoice(items=[LineItem("Item", 1, "99.60", 0)])
        self.assertEqual(inv.rounded_total, Decimal("100"))
        self.assertEqual(inv.round_off, Decimal("0.40"))

    def test_due_date(self):
        self.assertEqual(make_invoice(due_days=15).due_date, date(2027, 1, 11))

    def test_overdue(self):
        inv = make_invoice(due_days=15)
        self.assertTrue(inv.is_overdue(today=date(2027, 1, 12)))
        self.assertFalse(inv.is_overdue(today=date(2027, 1, 12), paid=True))
        self.assertFalse(inv.is_overdue(today=date(2027, 1, 11)))

    def test_empty_items_rejected(self):
        with self.assertRaises(ValueError):
            make_invoice(items=[])

    def test_dict_items_accepted(self):
        inv = make_invoice(items=[{"description": "Work", "quantity": 1,
                                   "rate": 100, "gst_rate": 5}])
        self.assertEqual(inv.tax_total, Decimal("5.00"))

    def test_summary_fields(self):
        summary = make_invoice(buyer_gstin=BUYER_DL).summary()
        self.assertEqual(summary["supply_type"], "inter-state (IGST)")
        self.assertEqual(summary["amount_in_words"],
                         "Two Thousand Three Hundred Sixty Rupees Only")

    def test_html_escapes_and_contains_totals(self):
        inv = make_invoice(buyer_name="<script>alert(1)</script>")
        page = inv.to_html()
        self.assertNotIn("<script>alert", page)
        self.assertIn("2360", page)
        self.assertIn("Tax Invoice", page)


if __name__ == "__main__":
    unittest.main()
