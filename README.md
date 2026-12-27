# GST Invoice Maker

A small, dependency-free Python tool that creates correct Indian GST
invoices for freelancers and small shops — no spreadsheet formulas, no
manual CGST/SGST/IGST confusion.

## The problem

Small sellers lose time (and sometimes money) on invoice mistakes:
charging CGST+SGST on an inter-state sale instead of IGST, typing a
wrong GSTIN, or writing the amount in words incorrectly. This tool
validates the GSTIN (including its checksum), picks IGST vs CGST+SGST
from the buyer/seller state codes, applies discounts, rounds off, and
renders a clean printable HTML invoice.

## Features

- GSTIN format + checksum validation
- Automatic intra-state (CGST + SGST) vs inter-state (IGST) split
- Line items with quantity, rate, discount, HSN/SAC and GST slab
  (0, 0.25, 3, 5, 12, 18, 28%)
- Amount in words in the Indian system (thousand / lakh / crore)
- Round-off, due date and overdue check
- Printable HTML invoice (open in a browser, print to PDF)
- JSON in, summary JSON out — easy to script

## Quick start

```bash
python3 -m gst_invoice.cli examples/invoice.json --html invoice.html
```

That prints a JSON summary (taxable total, CGST/SGST/IGST, grand total,
amount in words) and writes `invoice.html`.

## Use as a library

```python
from gst_invoice import Invoice, LineItem

invoice = Invoice(
    number="INV-001",
    seller_name="Demo Services",
    seller_gstin="09ABCDE1234F1ZY",   # sample GSTIN
    buyer_name="Demo Buyer",
    buyer_gstin="07LMNOP4321Q1Z6",    # different state -> IGST
    items=[LineItem("Consulting", quantity=2, rate=1000, gst_rate=18)],
)
print(invoice.summary())
open("invoice.html", "w").write(invoice.to_html())
```

## Tests

```bash
python3 -m unittest discover -s tests -v
```

## Notes

Sample GSTINs in the examples are checksum-valid demos, not real
businesses. This tool helps with arithmetic and formatting; it is not
tax advice — confirm rates and rules with your CA for your category.
