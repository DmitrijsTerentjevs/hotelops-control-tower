"""Renders docs/submission-report.md to a PDF for submission.

Usage:
    python scripts/build_submission_pdf.py

Pure-Python conversion (markdown -> HTML -> PDF via xhtml2pdf), no system libraries or network
access needed at render time — deliberately chosen since this environment has no pandoc/wkhtmltopdf/
LibreOffice and no sudo to install one. Not part of the agent pipeline; a docs-build utility only.
"""

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SOURCE_MD = REPO_ROOT / "docs" / "submission-report.md"
OUTPUT_PDF = REPO_ROOT / "docs" / "submission-report.pdf"

CSS = """
@page {
    size: A4; margin: 2.2cm 2cm;
    @frame footer { -pdf-frame-content: page-footer; bottom: 1cm; margin-left: 2cm; margin-right: 2cm; height: 1cm; }
}
body { font-family: Helvetica, Arial, sans-serif; font-size: 10.5pt; line-height: 1.45; color: #1a1a1a; }
h1 { font-size: 19pt; margin-top: 0; margin-bottom: 4pt; }
h2 { font-size: 14pt; margin-top: 16pt; margin-bottom: 6pt; border-bottom: 1pt solid #ccc; padding-bottom: 2pt; }
h3 { font-size: 11.5pt; margin-top: 10pt; }
p { margin: 5pt 0; }
code { font-family: Courier, monospace; background-color: #f0f0f0; font-size: 9pt; }
pre { font-family: Courier, monospace; background-color: #f4f4f4; padding: 6pt; font-size: 7.5pt;
      border: 0.5pt solid #ddd; }
table { width: 100%; margin: 8pt 0; font-size: 9pt; }
th, td { border: 0.5pt solid #999; padding: 3pt; text-align: left; vertical-align: top; }
td code { font-size: 7pt; background-color: transparent; }
pre code { font-size: 7.5pt; background-color: transparent; }
th { background-color: #e8e8e8; }
#page-footer { font-size: 8pt; color: #888; text-align: right; }
strong { font-weight: bold; }
em { font-style: italic; }
hr { border: none; border-top: 0.75pt solid #999; margin: 10pt 0; }
ul, ol { margin: 4pt 0; padding-left: 16pt; }
li { margin: 2pt 0; }
img { width: 400pt; margin: 6pt 0; border: 0.5pt solid #ccc; }
"""


# xhtml2pdf never breaks a line inside an inline <code> token (no break-word, and U+200B renders as a
# box in the built-in fonts), and it splits table width evenly by default — so long agent/tool IDs
# overflowed into neighbouring cells. Give the agent table columns sized to their longest identifier.
AGENT_TABLE_HEADERS = ["Agent", "Input", "Output", "Tools", "Key boundary"]
AGENT_TABLE_WIDTHS = ["24%", "16%", "19%", "16%", "25%"]


def _fit_for_xhtml2pdf(html: str) -> str:
    import re

    # Drop the trailing newline fenced_code leaves inside <pre>, which renders as an empty last line.
    html = html.replace("\n</code></pre>", "</code></pre>")
    # Keep each screenshot on the same page as its "Figure N" caption paragraph.
    html = html.replace("<p><img ", '<p style="-pdf-keep-with-next: true"><img ')

    sized_row = "".join(f'<th width="{w}">{h}</th>' for h, w in zip(AGENT_TABLE_HEADERS, AGENT_TABLE_WIDTHS))
    html = re.sub(r"\s*".join(re.escape(f"<th>{h}</th>") for h in AGENT_TABLE_HEADERS), sized_row, html)
    if sized_row in html:
        # "Operations Intake (`operations-intake-agent`)" -> agent ID on its own line.
        html = re.sub(r"<td>([^<]+?) \(<code>", r"<td>\1<br/>(<code>", html)
    elif "<table" in html:
        print("Warning: agent table headers changed; column widths not applied.")
    return html


def main() -> int:
    try:
        import markdown
        from xhtml2pdf import pisa
    except ImportError as exc:
        print(f"Missing dependency: {exc}. Install with: pip install markdown xhtml2pdf")
        return 1

    if not SOURCE_MD.exists():
        print(f"Source not found: {SOURCE_MD}")
        return 1

    # xhtml2pdf's built-in fonts have no glyph for U+2192 (renders as a blank box) — swap for an
    # ASCII-safe arrow in the PDF only; the .md source keeps the real arrow for GitHub rendering.
    source_text = SOURCE_MD.read_text(encoding="utf-8").replace("→", "->")
    body_html = markdown.markdown(source_text, extensions=["tables", "fenced_code", "sane_lists"])
    body_html = _fit_for_xhtml2pdf(body_html)
    footer = "<div id='page-footer'>HotelOps Control Tower — Submission Report · <pdf:pagenumber> / <pdf:pagecount></div>"
    full_html = (
        "<html><head><meta charset='utf-8'>"
        "<title>HotelOps Control Tower — Submission Report</title>"
        "<meta name='author' content='Dmitrijs Terentjevs'>"
        "<meta name='subject' content='Microsoft Agent-a-Thon — Level 3 Architect Track'>"
        f"<style>{CSS}</style></head><body>{footer}{body_html}</body></html>"
    )

    def resolve_uri(uri: str, rel: str) -> str:
        """Resolves the markdown's relative image paths (e.g. 'screenshots/foo.png') against
        docs/, since xhtml2pdf doesn't know the source .md's directory on its own."""
        if uri.startswith(("http://", "https://", "data:")):
            return uri
        return str((SOURCE_MD.parent / uri).resolve())

    with open(OUTPUT_PDF, "wb") as f:
        result = pisa.CreatePDF(full_html, dest=f, link_callback=resolve_uri)

    if result.err:
        print(f"PDF generation reported {result.err} error(s).")
        return 1

    print(f"Wrote {OUTPUT_PDF} ({OUTPUT_PDF.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
