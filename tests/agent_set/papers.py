"""Prints made-up statements as PDF, the way a bank's website does: with columns, boxes and its own fonts."""

import subprocess
from html import escape
from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "web"
PRINT = """
const { chromium } = require('@playwright/test')
const html = require('fs').readFileSync(0, 'utf8')
;(async () => {
  const browser = await chromium.launch()
  const page = await browser.newPage()
  await page.setContent(html)
  await page.pdf({ path: process.argv[1], format: 'Letter', printBackground: true })
  await browser.close()
})()
"""
STYLE = """
@page { margin: 14mm } body { font: 9pt sans-serif } h1 { font-size: 15pt }
table { width: 100%; border-collapse: collapse; margin: 5mm 0 } td, th { padding: 1.2mm; text-align: left }
th { background: #e8edf2 } td.n, th.n { text-align: right } .box { float: right; border: 1px solid #888; padding: 3mm }
small { color: #555 } .new { break-before: page }
"""


def table(head: list[str], rows: list[list[str]], numbers: int) -> str:
    """The last columns, as many as `numbers`, are amounts."""

    def line(cells: list[str], tag: str) -> str:
        first = len(cells) - numbers
        parts = (
            f"<{tag}{' class=n' if at >= first else ''}>{escape(cell).replace(chr(10), '<br>')}</{tag}>"
            for at, cell in enumerate(cells)
        )
        return f"<tr>{''.join(parts)}</tr>"

    return f"<table>{line(head, 'th')}{''.join(line(row, 'td') for row in rows)}</table>"


def paper(title: str, box: str, body: str) -> str:
    top = f"<div class=box>{escape(box).replace(chr(10), '<br>')}</div><h1>{escape(title)}</h1>"
    end = "<small>Made-up statement for a test. Please check it and tell us within 30 days.</small>"
    return f"<!doctype html><meta charset=utf-8><style>{STYLE}</style>{top}{body}{end}"


def print_pdf(html: str, path: Path) -> None:
    """Needs the browser of `scripts/journeys`."""
    command = ["node", "--input-type=commonjs", "-e", PRINT, str(path)]
    subprocess.run(command, cwd=WEB, input=html, text=True, check=True, timeout=60)
