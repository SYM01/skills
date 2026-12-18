#!/usr/bin/env python3
"""embed_pdfs.py - print the Briefing deck of an incident-report HTML to PDF
(English and Chinese, one 16:9 page per slide) with headless Chrome and embed
both PDFs in the report, so its "Download as PDF" button works offline.

USAGE
  python3 embed_pdfs.py REPORT.html [-o OUT.html] [--chrome PATH] [--keep-pdfs DIR]

  Without -o the report is rewritten in place (a .bak copy is kept).
  Re-running replaces the PDFs already embedded.

  Needs Google Chrome / Chromium. Found automatically on macOS and in PATH
  (google-chrome, chromium, chromium-browser), or pass --chrome.

NOTE  The embedded PDFs roughly double the file size and hold the briefing in
      clear text. pack_report.py strips them by default; remove them (or skip
      this step) for any copy that goes through redaction.
"""
import argparse
import base64
import os
import re
import shutil
import subprocess
import sys
import tempfile

BLOCK = re.compile(r'(<script type="application/pdf;base64" id="pdf-(en|zh)">)(.*?)(</script>)', re.S)
CANDIDATES = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "google-chrome", "google-chrome-stable", "chromium", "chromium-browser",
]


def find_chrome(explicit):
    for c in ([explicit] if explicit else CANDIDATES):
        p = c if os.path.isabs(c) else shutil.which(c)
        if p and os.path.exists(p):
            return p
    sys.exit("embed_pdfs: Chrome not found; pass --chrome PATH")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("report")
    ap.add_argument("-o", "--output")
    ap.add_argument("--chrome")
    ap.add_argument("--keep-pdfs", metavar="DIR", help="also write the two PDFs to DIR")
    a = ap.parse_args()

    src = os.path.abspath(a.report)
    html = open(src, encoding="utf-8").read()
    if len(BLOCK.findall(html)) != 2:
        sys.exit('embed_pdfs: expected <script type="application/pdf;base64" id="pdf-en"> and id="pdf-zh" in the report')
    chrome = find_chrome(a.chrome)

    # Print copy: PDF blocks emptied, light theme, every slide visible.
    printable = BLOCK.sub(lambda m: m.group(1) + m.group(4), html)
    printable = re.sub(r"<html\b", '<html class="printing" data-theme="light"', printable, count=1)
    pdfs = {}
    with tempfile.TemporaryDirectory() as tmp:
        page = os.path.join(tmp, "print.html")
        open(page, "w", encoding="utf-8").write(printable)
        for lang in ("en", "zh"):
            out = os.path.join(tmp, "brief-%s.pdf" % lang)
            cmd = [chrome, "--headless=new", "--disable-gpu", "--no-first-run",
                   "--user-data-dir=" + os.path.join(tmp, "profile"),
                   "--no-pdf-header-footer", "--virtual-time-budget=5000",
                   "--print-to-pdf=" + out, "file://%s?lang=%s#brief" % (page, lang)]
            subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=180)
            if not os.path.exists(out) or os.path.getsize(out) < 1000:
                sys.exit("embed_pdfs: Chrome produced no PDF for %s" % lang)
            pdfs[lang] = open(out, "rb").read()
            if a.keep_pdfs:
                os.makedirs(a.keep_pdfs, exist_ok=True)
                shutil.copy(out, os.path.join(a.keep_pdfs, "briefing-%s.pdf" % lang))

    def fill(m):
        b = base64.b64encode(pdfs[m.group(2)]).decode()
        return m.group(1) + "\n".join(b[i:i + 128] for i in range(0, len(b), 128)) + m.group(4)

    result = BLOCK.sub(fill, html)
    dst = os.path.abspath(a.output) if a.output else src
    if dst == src:
        shutil.copy(src, src + ".bak")
    open(dst, "w", encoding="utf-8").write(result)
    pages = {k: len(re.findall(rb"/Type\s*/Page[^s]", v)) for k, v in pdfs.items()}
    print("embedded: en %d KB (%d pages), zh %d KB (%d pages) -> %s" % (
        len(pdfs["en"]) // 1024, pages["en"], len(pdfs["zh"]) // 1024, pages["zh"], dst))


if __name__ == "__main__":
    main()
