# Component reference: `assets/report-template.html`

Each block below is already in the template, filled with placeholder text. Copy the block you need and keep the class names: the CSS (about 55 KB, inline) and the scripts depend on them.

## Global rules

- **Bilingual pairs.** Every visible string is `<span class="en">…</span><span class="zh">…</span>`. `html[data-lang]` hides one of them. Wrap whole sentences, not single words. The pair can sit inside an element (`<h3><span class="en">…</span><span class="zh">…</span></h3>`) or wrap mixed content. Inside SVG, put the classes on the `<text>` itself (`<text class="kc-t en">`).
- **Language and theme** are saved in `localStorage` (`ir-lang`, `ir-theme`). `?lang=en|zh` in the URL overrides the saved language (`embed_pdfs.py` uses this).
- **Pages** are `#pg-brief`, `#pg-report` and `#pg-trace`, routed by the hash (`#brief`, `#report`, `#trace`). A hash naming any element id opens the page that holds it and scrolls to it, so `<a href="#f-one">` works across pages. To drop a page, delete its `<div class="page">`, its `nav.pgs` link and its name in `P=['brief','report','trace']` in the last script.
- **Colour tokens:** `--crit` (red: confirmed, hot), `--warn` (amber: likely, partly done), `--ok` (green: fixed, not affected), `--s1` (blue: neutral data), `--mute`. Use the tokens, never hex values, so dark mode and print keep working.
- **Self-contained.** No external fonts, scripts or images. Embed images as `data:` URIs.

## Briefing deck (`#pg-brief`)

| Block | Markup | Use |
|---|---|---|
| Slide | `section.slide[data-i] > .sl-in > .sl-k + .sl-t + .sl-b`, then `.sl-f` | `.sl-k` is the kicker (part · section). `.sl-t` is the title, written as the claim. `.sl-f` is the footer with `N / TOTAL`. |
| Cover | `.slide.cover.on > … .sl-cover > .sl-k .sl-ct .sl-cs .sl-cm` | Kicker, title, subtitle, meta line. |
| Outline | `.ol-g > a.ol-c[data-go=i] > b.ol-n .ol-t .ol-l .ol-r` | `data-go` is the 0-based slide index. |
| KPI tiles | `.rs-tiles > .sl-kpi > b + span(+ i)` | Big number, label, optional sub-note in `<i>`. |
| Weakness number | `<span class="sl-no">I</span>` inside `.sl-t` | Roman numeral badge. |
| Caption, highlight | `p.sl-cap`, `mark.sl-hl` | One highlight per slide. |
| Three-column facts | `.w2s > div > .w2l + content`; `.od-r` rows with `.sl-pill.yes/.ok/.nc` | Other deployments · why it was missed · status now. |
| Remediation grid | `.rs > .rs-tiles + .rs-body > .rs-leg + .rs-row > .pri.pri-U/P0/P1 + .rs-cells > .rs-c.d/.p + .rs-tot` | `.d` done ✓, `.p` partly ◐. |
| Lists | `ol.sl-ul.sl-num`, `ul.sl-ul`, `.sl-h` heading, `.sl-ask` box with a red top rule | Decisions and asks. |
| Hover popover | trigger `<span class="tlh" tabindex="0" aria-describedby="ID">`, content `<div class="sr-tip" role="tooltip" id="ID">` with `.tp-h`, `<p>`, `.tp-e` | The content is hidden; the script shows it as a popover inside the slide. Use for counts and caveats that would crowd the slide. |
| Evidence image | `<button class="ev-thumb" data-self><img src="data:…"></button>` | Click opens the `#lbx` lightbox. |

Slides are a 1600-px-wide 16:9 canvas sized in `cqw`. Inside a slide, size anything new in `cqw` (1 cqw = 16 px at full size) so it scales in the rail thumbnails, in Present mode and in the PDF. Keep `data-i`, the footers' `N / TOTAL`, `#dk-n` and the outline's `data-go` in step when you add or remove slides.

## Detailed report (`#pg-report`)

| Block | Markup | Use |
|---|---|---|
| Section | `section#p1 > h2` … `#app` | Ids must match the `nav.sec` links in the header. |
| Sub-heading | `h3.sh#id` | Gives an anchor others can link to. |
| Banner | `.banner` | The one-paragraph summary, on a red background. |
| KPIs | `.kpis > .kpi > b + span` | 4 to 6 numbers. |
| Cards | `.card`, `.card.stat-ok` (green rule), `.card.stat-open` (red rule), `.two` for two columns | Closed so far / not fixed yet / what to do first / key points. |
| Timeline figure | made by `scripts/timeline_svg.py` | Hourly bars, numbered markers (kill-chain steps, filled) and lettered markers (other events, outlined), legend, and a hover read-out. |
| Kill chain | `figure[data-fig] > svg > a[href=#kN] > g.kc(.kc-hot/.kc-warm) > rect circle text.kc-n text.kc-t text.kc-d` | Each stage links to its `.step`. |
| Steps | `.step(.hot)#kN > .when(.num + time) + div(h3 + .tag + p)` | One per kill-chain stage. |
| Evidence tags | `.tag.t-bad` Confirmed · `.tag.t-warn` Likely · `.tag.t-mute` Unconfirmed · `.tag.t-ok` Not affected/Done | Always one per finding or step. |
| Findings | `.finds > .find(.wide)#f-x > .find-h(.tag + h3) + p + p.src` | `.wide` spans both columns. Optional `<details><summary>…<div class="det"><div class="mono">` holds raw requests. |
| Impact tiles | `.imps > .imp.imp-c / .imp-l / .imp-f` | Confirmed / likely / not affected. |
| Table | `.wrap(.tall) > table` with `th`, `td.n` (numbers, right-aligned), `td.nw` (no wrap) | `.tall` scrolls past 460 px. |
| Table filter | `<input class="flt" data-target="TABLE_ID">` | Filters the rows of `#TABLE_ID tbody`. |
| Horizontal bars | `.hb > .hb-r > .hb-l + .hb-t > i[style=width:%;background:var(--crit)] + .hb-v` | Top-N breakdowns without SVG. |
| Actions | `.act > .pri.pri-P0/P1/P2 + div(h3 + .tag + p)` | The remediation list. |
| Copy button | `<button class="cpy" data-cp="ELEMENT_ID">` | Copies that element's text (indicator lists). |
| Notes | `p.note`, `.sub`, `.lead`, `ul.plain` / `ol.plain` | |

## Figures: Copy as image / Download PNG

Any `<figure data-fig="NAME">` with a `.figbtns` block (`.fb` status, `.fcp` copy, `.fdl` download) and an inline `<svg viewBox=…>` gets both buttons. The export renders the SVG in the light theme at 2×, and adds the `figcaption` and the `.legend` items under it in the current language. The file name is `NAME-en.png` / `NAME-zh.png`. Use these buttons to paste figures into a Google Doc or a slide deck: the PNG matches the report exactly.

## Print and PDF

- Printing `#brief` gives one 13.333 × 7.5 in page per slide. Printing `#report` gives A4 portrait with the header, filters and figure buttons hidden.
- `scripts/embed_pdfs.py` prints the deck in both languages with headless Chrome and fills `#pdf-en` / `#pdf-zh`. With those blocks empty, "Download as PDF" falls back to `window.print()`.
