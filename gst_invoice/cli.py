"""CLI: python -m gst_invoice.cli invoice.json --html out.html"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from .core import Invoice


def load_invoice(path: str) -> Invoice:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(data.get("issue_date"), str):
        data["issue_date"] = date.fromisoformat(data["issue_date"])
    return Invoice(**data)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Make a GST invoice from JSON")
    parser.add_argument("input", help="Invoice JSON file")
    parser.add_argument("--html", help="Write printable HTML invoice here")
    args = parser.parse_args(argv)
    try:
        invoice = load_invoice(args.input)
    except (OSError, ValueError, TypeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    if args.html:
        Path(args.html).write_text(invoice.to_html(), encoding="utf-8")
    print(json.dumps(invoice.summary(), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
