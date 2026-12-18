---
name: incident-report
description: Build a self-contained, bilingual (English / 中文) HTML security incident or intrusion investigation report from a proven template (briefing slide deck, detailed report, attacker-tracing page, timeline / kill-chain figures, copy-as-image, dark mode, print-to-PDF), then optionally make a redacted copy and a password-protected, watermarked per-recipient copy. Use when the user asks to "write an incident report", "intrusion report", "investigation report", "security incident briefing", "post-mortem for a breach", "turn these findings / logs into a report", "make a briefing deck for the incident", "安全事件报告", "入侵报告", "事件复盘", or to "redact the report", "lock / encrypt / password-protect the report", "watermark the report for <person>", "pack the report for <recipient>", "send the report to <recipient> safely".
---

# incident-report

The template has three pages in one HTML file:

1. **Briefing** (`#brief`): a 16:9 slide deck with a thumbnail rail, Present mode, arrow-key navigation and "Download as PDF".
2. **Detailed report** (`#report`): Overview → Attack path and findings → Impact scope → Issues and why they were missed → Improvement plan → Appendix.
3. **Attacker tracing** (`#trace`): optional.

Files in this skill:

| Path | What it is |
|---|---|
| `assets/report-template.html` | The starting file. All CSS and JS inline, placeholder content in `[brackets]`, every string in EN + ZH. |
| `references/components.md` | Every component's markup and when to use it. **Read it before you edit the template.** |
| `references/redaction.md` | How to produce and verify a redacted copy for a wider audience. |
| `scripts/timeline_svg.py` | Hourly counts plus events → the timeline figure (bars, step markers, legend, hover). |
| `scripts/embed_pdfs.py` | Prints the deck to PDF (EN and ZH) with headless Chrome and embeds both PDFs. |
| `scripts/pack_report.py` | Wraps a report in an AES-256-GCM, password-locked, watermarked, single-file copy for one recipient. |

Run the scripts from this skill's directory with `python3 -I <script>` (standard library only; Chrome is needed for `embed_pdfs.py`).

## When this skill applies

- An investigation has findings (logs, timelines, affected hosts, credentials, remediation status) and the user wants a report or a briefing.
- The user wants to update an existing report built from this template (same class names: `slide`, `sl-t`, `find`, `kpi`, …).
- The user wants to share a report: redact it, or pack it for a named recipient.

## What to do

### 1. Start the report

- Copy `assets/report-template.html` to the working folder as `<incident>-report.html`. Never edit the skill's asset itself.
- Set `<title>`, the header label, the cover slide and the slide footers (`Confidential · [Incident name]`).
- Fill the **detailed report first**, then distil the deck from it. The deck repeats the report's numbers and adds none of its own.
- Keep a revision number on the cover and in the report subtitle ("Revision N · prepared <date>"). Bump it on every substantive change.

### 2. Writing rules

- **Evidence level on every claim:** Confirmed (a log shows the effect) · Likely (the response differs from the error response) · Unconfirmed (status code only). Use `.tag.t-bad` / `.t-warn` / `.t-mute`.
- **Say what the logs cannot show** (for example, response bodies not logged) in Appendix A, and next to any count that is a lower bound.
- **Times:** one time zone, stated once in the subtitle and on the cover ("all times UTC+8"), written `MM-DD HH:MM`.
- **Status claims cite their source** ("per the remediation sheet, 18 Nov") when the logs do not confirm them.
- **Slide titles are conclusions,** not topics ("We took over the attacker's two console servers", not "Tracing").
- **Numbers:** use thousands separators. Give the denominator where there is one ("85 of the 91 tokens"). Do not round in one place and not in another.
- **Write EN and ZH together** in the same edit. Before you finish, check that `grep -c 'class="en"'` equals `grep -c 'class="zh"'`, counting SVG `text` elements with `class="… en"` as well.
- Hosts, paths, headers and parameters go in `<code>`.

### 3. Figures

- Timeline: write `{days, counts (24 per day), events, caption, legend}` to JSON, run `python3 -I scripts/timeline_svg.py t.json`, and put the output where the template has its timeline figure (replace that `<figure data-fig="timeline">` and its `window.TL` script).
- Kill chain, attack path, other diagrams: write inline SVG with the `.kc` / `.ap` classes (see components.md) and CSS tokens. Never use fixed colours: the figures must work in dark mode and in the PNG export.
- Every `<figure data-fig>` gets "Copy as image" and "Download PNG" buttons. When the user maintains a Google Doc of the incident, they paste figures from these buttons: tell them which figure changed rather than uploading images yourself.

### 4. Check it

Open it in headless Chrome and look at the screenshots: `#brief`, `#report` and `?lang=zh#brief`, plus each slide you changed. Confirm that there are no console errors, that no text overflows a slide, that both languages read naturally, and that the outline's `data-go` targets and the `N / TOTAL` counts are right.

### 5. PDFs (optional)

`python3 -I scripts/embed_pdfs.py <report>.html` embeds the EN and ZH briefing PDFs, so "Download as PDF" works offline. It adds about 1 MB. Skip it for copies that will be redacted or packed: `pack_report.py` strips these PDFs by default.

### 6. Sharing

- **Wider audience:** follow `references/redaction.md`. Agree on the profile with the user, script the redaction, verify it to 0 remaining matches, and keep a manifest. The manifest itself is sensitive.
- **Named recipient:** one packed copy per person.

  ```bash
  python3 -I scripts/pack_report.py <report>.html --recipient "Name <team>" [--title "..."] [--lang zh]
  ```

  The password is asked at a hidden prompt, or read from `REPORT_PASSWORD` for automation. The user types it. The output is `<stem>.locked.<recipient-slug>.html`, mode 0600. Tell the user to send the password over a different channel than the file. Tell them plainly what packing does and does not protect (`--help` explains): the recipient's name, the creation time and the `--title` are readable without the password, and anyone who has the password can extract a clean copy.

## What not to do

- Do not invent numbers, times or statuses to fill placeholders. Leave `[N]` and ask, or derive the value from the evidence files and say which file it came from.
- Do not load fonts, scripts or images from the network: the report must open offline, and the packed copy's CSP blocks network requests anyway.
- Do not put secrets in `--title` or `--recipient`, or in a filename.
- Do not pass the packing password on the command line or write it to a file. Do not choose it for the user.
- Do not send the unredacted master, the redaction manifest or the embedded PDFs to a wider audience.
- Do not remove the class hooks that `pack_report.py` hides (`#dk-pr`, `.fcp`, `.fdl`, `.cpy`). If you rename them, update `HIDE_HOOKS` in the script.
