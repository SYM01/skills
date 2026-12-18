#!/usr/bin/env python3
"""timeline_svg.py - build the "requests per hour" timeline figure of the
incident-report template from hourly counts.

USAGE
  python3 timeline_svg.py INPUT.json > timeline.html

INPUT.json
  {
    "days":   ["11-07", "11-08", ...],          # one label per day
    "counts": [0, 12, 3400, ...],               # 24 values per day, in order
    "events": [                                 # optional markers
      {"hour": 2,  "label": "1"},               # numbered = kill-chain step (filled)
      {"hour": 50, "label": "A", "other": true} # lettered = other event (outlined)
    ],
    "caption": {"en": "...", "zh": "..."},
    "legend": [{"label": "1", "when": "11-07 02:30", "en": "Reconnaissance", "zh": "侦察"},
               {"label": "A", "when": "11-09 10:00", "en": "...", "zh": "...", "other": true}]
  }

OUTPUT
  A <figure data-fig="timeline"> block (with Copy/Download buttons, legend)
  followed by <script>window.TL=...</script>. Paste both into the report in
  place of the <!--TIMELINE--> marker; the template's scripts already handle
  the hover read-out (ids tl, tl-hit, tl-x) and the PNG export. Only one
  timeline per document (the ids are fixed).
"""
import html
import json
import math
import sys

W, L, R, TOP, BASE = 1060, 46, 1050, 140, 322  # geometry used by the template's CSS/JS


def nice_step(mx, ticks=4):
    raw = max(mx, 1) / ticks
    p = 10 ** math.floor(math.log10(raw))
    for m in (1, 2, 2.5, 5, 10):
        if m * p >= raw:
            return m * p
    return 10 * p


def fmt(v):
    return "%gk" % (v / 1000) if v >= 1000 or v == 0 else "%g" % v


def bi(d, cls=""):
    c = (' class="%s"' % cls) if cls else ""
    return '<span class="en"%s>%s</span><span class="zh"%s>%s</span>' % (
        c, html.escape(d.get("en", "")), c, html.escape(d.get("zh", d.get("en", ""))))


def build(spec):
    days, v = spec["days"], spec["counts"]
    if len(v) != 24 * len(days):
        raise SystemExit("counts must hold 24 values per day (%d days -> %d values, got %d)"
                         % (len(days), 24 * len(days), len(v)))
    n = len(v)
    bw = (R - L) / n
    step = nice_step(max(v))
    top = step * 4
    h = BASE - TOP
    o = ['<svg id="tl" viewBox="0 0 %d 356" role="img" aria-label="Requests per hour">' % W]
    for k in range(5):
        y = BASE - h * k / 4
        o.append('<line class="grid" x1="%d" x2="%d" y1="%.1f" y2="%.1f"/>' % (L, R, y, y))
        o.append('<text class="ax" x="40" y="%.1f" text-anchor="end">%s</text>' % (y + 4, fmt(step * k)))
    for i, d in enumerate(days):
        x = L + i * 24 * bw
        o.append('<line class="grid" x1="%.1f" x2="%.1f" y1="%d" y2="%d"/>' % (x, x, TOP, BASE))
        o.append('<text class="ax" x="%.1f" y="344" text-anchor="middle">%s</text>' % (x + 12 * bw, html.escape(d)))
    for i, c in enumerate(v):
        if c <= 0:
            continue
        bh = max(1.5, h * min(c, top) / top)
        o.append('<rect class="bar" x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="1.5" data-i="%d"/>'
                 % (L + i * bw + bw * 0.1, BASE - bh, bw * 0.8, bh, i))
    stack = {}
    for ev in spec.get("events", []):
        hr = int(ev["hour"])
        x = L + hr * bw + bw / 2
        lvl = max([stack.get(k, -1) for k in (hr - 1, hr, hr + 1)]) + 1
        stack[hr] = lvl
        cy = 126 - 24 * lvl
        other = ev.get("other")
        o.append('<line class="ev" x1="%.1f" x2="%.1f" y1="%d" y2="%d"/>' % (x, x, cy + 10, BASE))
        o.append('<circle class="%s" cx="%.1f" cy="%d" r="10"/>' % ("evo" if other else "evc", x, cy))
        o.append('<text class="%s" x="%.1f" y="%d" text-anchor="middle">%s</text>'
                 % ("evl" if other else "evn", x, cy + 4, html.escape(str(ev["label"]))))
    o.append('<line class="base" x1="%d" x2="%d" y1="%d" y2="%d"/>' % (L, R, BASE, BASE))
    o.append('<rect id="tl-hit" x="%d" y="%d" width="%d" height="%d" fill="transparent"/>' % (L, TOP, R - L, h))
    o.append('<line id="tl-x" class="cross" y1="%d" y2="%d" x1="0" x2="0" style="display:none"/></svg>' % (TOP, BASE))
    fig = ['<figure data-fig="timeline"><div class="figbtns"><span class="fb" role="status"></span>'
           '<button type="button" class="fcp"><span class="en">Copy as image</span><span class="zh">复制为图片</span></button>'
           '<button type="button" class="fdl"><span class="en">Download PNG</span><span class="zh">下载 PNG</span></button></div>',
           "".join(o)]
    if spec.get("caption"):
        fig.append("<figcaption>%s</figcaption>" % bi(spec["caption"]))
    if spec.get("legend"):
        lis = []
        for it in spec["legend"]:
            lis.append('<li><i%s>%s</i><span><b class="lg-d">%s</b> %s</span></li>' % (
                ' class="ol"' if it.get("other") else "", html.escape(str(it["label"])),
                html.escape(it.get("when", "")), bi(it)))
        fig.append('<ul class="legend">%s</ul>' % "".join(lis))
    fig.append("</figure>")
    tl = {"L": L, "bw": bw, "W": W, "v": v, "days": days}
    js = "<script>window.TL=%s;</script>" % json.dumps(tl, separators=(",", ":"))
    return "".join(fig) + "\n" + js


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    with open(sys.argv[1], encoding="utf-8") as f:
        print(build(json.load(f)))
