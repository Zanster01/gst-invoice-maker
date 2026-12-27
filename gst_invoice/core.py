"""Core GST invoice calculations (India). Standard library only."""
from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

GSTIN_RE = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
STATE_CODES = {f"{i:02d}" for i in range(1, 39)} | {"97", "99"}
ALLOWED_RATES = {Decimal("0"), Decimal("0.25"), Decimal("3"), Decimal("5"),
                 Decimal("12"), Decimal("18"), Decimal("28")}


def D(value) -> Decimal:
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"Not a number: {value!r}") from exc


def money(value) -> Decimal:
    return D(value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def gstin_checksum_ok(gstin: str) -> bool:
    """Verify the GSTIN check digit (mod-36 algorithm)."""
    if not GSTIN_RE.match(gstin or ""):
        return False
    chars = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    total = 0
    for i, ch in enumerate(gstin[:14]):
        product = chars.index(ch) * (1 if i % 2 == 0 else 2)
        total += product // 36 + product % 36
    check = chars[(36 - total % 36) % 36]
    return check == gstin[14]


def validate_gstin(gstin: str) -> str:
    gstin = (gstin or "").strip().upper()
    if not GSTIN_RE.match(gstin):
        raise ValueError(f"Invalid GSTIN format: {gstin!r}")
    if gstin[:2] not in STATE_CODES:
        raise ValueError(f"Unknown state code in GSTIN: {gstin[:2]}")
    if not gstin_checksum_ok(gstin):
        raise ValueError("GSTIN checksum does not match")
    return gstin


def state_from_gstin(gstin: str) -> str:
    return validate_gstin(gstin)[:2]


_ONES = ["", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight",
         "Nine", "Ten", "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen",
         "Sixteen", "Seventeen", "Eighteen", "Nineteen"]
_TENS = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy",
         "Eighty", "Ninety"]


def _two_digits(n: int) -> str:
    if n < 20:
        return _ONES[n]
    return (_TENS[n // 10] + (" " + _ONES[n % 10] if n % 10 else "")).strip()


def _three_digits(n: int) -> str:
    parts = []
    if n >= 100:
        parts.append(_ONES[n // 100] + " Hundred")
    if n % 100:
        parts.append(_two_digits(n % 100))
    return " ".join(parts)


def amount_in_words(amount) -> str:
    """Indian numbering system: thousand, lakh, crore."""
    value = money(amount)
    if value < 0:
        raise ValueError("Amount cannot be negative")
    rupees = int(value)
    paise = int((value - rupees) * 100)
    if rupees == 0:
        words = "Zero"
    else:
        parts = []
        crore, rupees = divmod(rupees, 10_000_000)
        lakh, rupees = divmod(rupees, 100_000)
        thousand, rupees = divmod(rupees, 1_000)
        if crore:
            parts.append(_three_digits(crore) + " Crore")
        if lakh:
            parts.append(_two_digits(lakh) + " Lakh")
        if thousand:
            parts.append(_two_digits(thousand) + " Thousand")
        if rupees:
            parts.append(_three_digits(rupees))
        words = " ".join(parts)
    result = f"{words} Rupees"
    if paise:
        result += f" and {_two_digits(paise)} Paise"
    return result + " Only"


@dataclass
class LineItem:
    description: str
    quantity: Decimal
    rate: Decimal
    gst_rate: Decimal = Decimal("18")
    hsn: str = ""
    discount_percent: Decimal = Decimal("0")

    def __post_init__(self):
        self.quantity, self.rate = D(self.quantity), D(self.rate)
        self.gst_rate, self.discount_percent = D(self.gst_rate), D(self.discount_percent)
        if not self.description.strip():
            raise ValueError("Line item description is required")
        if self.quantity <= 0:
            raise ValueError("Quantity must be positive")
        if self.rate < 0:
            raise ValueError("Rate cannot be negative")
        if self.gst_rate not in ALLOWED_RATES:
            raise ValueError(f"Unsupported GST rate: {self.gst_rate}")
        if not (Decimal("0") <= self.discount_percent <= Decimal("100")):
            raise ValueError("Discount must be between 0 and 100 percent")
        if self.hsn and not re.fullmatch(r"\d{4}(\d{2}(\d{2})?)?", self.hsn.strip()):
            raise ValueError("HSN/SAC must be 4, 6 or 8 digits")

    @property
    def taxable_value(self) -> Decimal:
        gross = self.quantity * self.rate
        return money(gross * (Decimal("100") - self.discount_percent) / 100)

    @property
    def tax_amount(self) -> Decimal:
        return money(self.taxable_value * self.gst_rate / 100)

    @property
    def line_total(self) -> Decimal:
        return money(self.taxable_value + self.tax_amount)


@dataclass
class Invoice:
    number: str
    seller_name: str
    seller_gstin: str
    buyer_name: str
    items: list
    buyer_gstin: str = ""
    buyer_state_code: str = ""
    issue_date: date = field(default_factory=date.today)
    due_days: int = 15
    notes: str = ""

    def __post_init__(self):
        if not self.number.strip():
            raise ValueError("Invoice number is required")
        if not self.seller_name.strip() or not self.buyer_name.strip():
            raise ValueError("Seller and buyer names are required")
        if not self.items:
            raise ValueError("Invoice needs at least one line item")
        self.seller_gstin = validate_gstin(self.seller_gstin)
        if self.buyer_gstin:
            self.buyer_gstin = validate_gstin(self.buyer_gstin)
            self.buyer_state_code = self.buyer_gstin[:2]
        if self.buyer_state_code and self.buyer_state_code not in STATE_CODES:
            raise ValueError(f"Unknown buyer state code: {self.buyer_state_code}")
        if self.due_days < 0:
            raise ValueError("Due days cannot be negative")
        self.items = [i if isinstance(i, LineItem) else LineItem(**i)
                      for i in self.items]

    @property
    def seller_state_code(self) -> str:
        return self.seller_gstin[:2]

    @property
    def is_inter_state(self) -> bool:
        """IGST applies when buyer state differs; unknown buyer state = intra."""
        return bool(self.buyer_state_code) and \
            self.buyer_state_code != self.seller_state_code

    @property
    def taxable_total(self) -> Decimal:
        return money(sum(i.taxable_value for i in self.items))

    @property
    def tax_total(self) -> Decimal:
        return money(sum(i.tax_amount for i in self.items))

    @property
    def cgst(self) -> Decimal:
        return Decimal("0.00") if self.is_inter_state else money(self.tax_total / 2)

    @property
    def sgst(self) -> Decimal:
        if self.is_inter_state:
            return Decimal("0.00")
        return money(self.tax_total - self.cgst)

    @property
    def igst(self) -> Decimal:
        return self.tax_total if self.is_inter_state else Decimal("0.00")

    @property
    def grand_total(self) -> Decimal:
        return money(self.taxable_total + self.tax_total)

    @property
    def rounded_total(self) -> Decimal:
        return self.grand_total.quantize(Decimal("1"), rounding=ROUND_HALF_UP)

    @property
    def round_off(self) -> Decimal:
        return money(self.rounded_total - self.grand_total)

    @property
    def due_date(self) -> date:
        return self.issue_date + timedelta(days=self.due_days)

    def is_overdue(self, today: date | None = None, paid: bool = False) -> bool:
        return not paid and (today or date.today()) > self.due_date

    def summary(self) -> dict:
        return {
            "invoice_number": self.number,
            "issue_date": self.issue_date.isoformat(),
            "due_date": self.due_date.isoformat(),
            "seller": self.seller_name, "seller_gstin": self.seller_gstin,
            "buyer": self.buyer_name, "buyer_gstin": self.buyer_gstin or None,
            "supply_type": "inter-state (IGST)" if self.is_inter_state
                           else "intra-state (CGST+SGST)",
            "taxable_total": str(self.taxable_total),
            "cgst": str(self.cgst), "sgst": str(self.sgst),
            "igst": str(self.igst), "tax_total": str(self.tax_total),
            "grand_total": str(self.grand_total),
            "round_off": str(self.round_off),
            "rounded_total": str(self.rounded_total),
            "amount_in_words": amount_in_words(self.rounded_total),
        }

    def to_html(self) -> str:
        e = html.escape
        rows = "".join(
            f"<tr><td>{e(i.description)}</td><td>{e(i.hsn)}</td>"
            f"<td class='n'>{i.quantity}</td><td class='n'>{i.rate}</td>"
            f"<td class='n'>{i.discount_percent}%</td>"
            f"<td class='n'>{i.taxable_value}</td>"
            f"<td class='n'>{i.gst_rate}%</td>"
            f"<td class='n'>{i.line_total}</td></tr>" for i in self.items)
        tax_rows = (f"<tr><td>IGST</td><td class='n'>{self.igst}</td></tr>"
                    if self.is_inter_state else
                    f"<tr><td>CGST</td><td class='n'>{self.cgst}</td></tr>"
                    f"<tr><td>SGST</td><td class='n'>{self.sgst}</td></tr>")
        return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>Invoice {e(self.number)}</title>
<style>body{{font-family:Arial,sans-serif;margin:40px;color:#111}}
table{{width:100%;border-collapse:collapse;margin:16px 0}}
th,td{{border:1px solid #ccc;padding:8px;text-align:left}}.n{{text-align:right}}
.totals{{width:320px;margin-left:auto}}</style></head><body>
<h1>Tax Invoice</h1>
<p><strong>{e(self.seller_name)}</strong><br>GSTIN: {e(self.seller_gstin)}</p>
<p>Invoice No: {e(self.number)}<br>Date: {self.issue_date.isoformat()}<br>
Due: {self.due_date.isoformat()}</p>
<p>Billed to: <strong>{e(self.buyer_name)}</strong>
{('<br>GSTIN: ' + e(self.buyer_gstin)) if self.buyer_gstin else ''}</p>
<table><tr><th>Description</th><th>HSN/SAC</th><th>Qty</th><th>Rate</th>
<th>Discount</th><th>Taxable</th><th>GST</th><th>Total</th></tr>{rows}</table>
<table class="totals">
<tr><td>Taxable total</td><td class="n">{self.taxable_total}</td></tr>
{tax_rows}
<tr><td>Round off</td><td class="n">{self.round_off}</td></tr>
<tr><td><strong>Grand total (INR)</strong></td>
<td class="n"><strong>{self.rounded_total}</strong></td></tr></table>
<p>{e(amount_in_words(self.rounded_total))}</p>
{('<p>' + e(self.notes) + '</p>') if self.notes else ''}
</body></html>"""
