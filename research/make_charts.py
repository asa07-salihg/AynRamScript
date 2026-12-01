"""Draws the charts in research/charts/ from the real logs in research/data/.

    python3 research/make_charts.py

Needs nothing but Python 3. Every number in a session chart is read from the log:

  in use      MemTotal - free - file cache, so everything that is neither free nor file cache
  file cache  what the script itself counts as cache: Active(file) + Inactive(file)
  drops       one tick per "drop(...)" line

The "hb" lines give one point a minute. A drop line gives two more, the values just
before and just after the drop, which is why the cache line looks like a saw.

The charts count a GB as 1000^3 bytes, the way the "16 GB" on the box does, so the RAM
of the Thor Max comes out as 16.0 GB. The tables in FINDINGS.md are in MB of 1024 kB.
"""
import html
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import analyze_logs  # noqa: E402

OUT = os.path.join(HERE, "charts")
GB = 1e9 / 1024          # kB in a GB of 1000^3 bytes (/proc/meminfo's kB are 1024 bytes)
TOTAL_KB = 15621188       # MemTotal of the Thor Max, from the "ram" line of the 8.0 log

# Without the script the game was closed when the RAM display in AYN's own panel showed
# about 11 GB in use. That is a reading by eye on the device, not a value from a log.
STOCK_CLOSED_GB = 11

# The session logs to draw: file, output name, title.
SESSIONS = [
    ("real_v7plus_1107.txt", "session_1128_v7", "AYN Thor Max 16 GB, 28 November, version 7 with plus"),
    ("real_v72_1201.txt", "session_1201_v72", "AYN Thor Max 16 GB, 1 December, version 7.2 with plus"),
    ("real_v80_1201.txt", "session_1201_v80", "AYN Thor Max 16 GB, 1 December, version 8.0 with plus and both options on"),
]

# Memory at a loading screen, in GB, as measured on the device (see REPORT.md, "Calibration").
LOADING_SCREEN = [("Shown as available", 6.7, False), ("File cache", 6.3, False), ("Actually free", 0.2, True)]

HB = re.compile(r"\d\d-\d\d (\d\d):(\d\d):(\d\d) hb free (\d+)kB filecache (\d+)kB")
DROP = re.compile(r"\d\d-\d\d (\d\d):(\d\d):(\d\d) drop\(\w+\): free (\d+)kB -> (\d+)kB\s+filecache (\d+)kB -> (\d+)kB")
BREAK = re.compile(r"\d\d-\d\d \d\d:\d\d:\d\d (start v|stopped|\S+ started \()")
GAP = 90                  # seconds without a line = the app was closed in between

STYLE = """
  text { font-family: system-ui, -apple-system, "Segoe UI", sans-serif; }
  .bg { fill: #ffffff; stroke: rgba(11,11,11,0.10); }
  .ink { fill: #191919; }
  .ink2 { fill: #666666; }
  .grid { stroke: #e7e7e7; }
  .axis { stroke: #c2c2c2; }
  .tick { stroke: #666666; }
  .use { stroke: #257de0; }
  .usefill { fill: #257de0; }
  .cache { stroke: #f47230; }
  .ring { stroke: #ffffff; }
  .quiet { fill: #c2c2c2; }
  @media (prefers-color-scheme: dark) {
    .bg { fill: #191919; stroke: rgba(255,255,255,0.10); }
    .ink { fill: #efefef; }
    .ink2 { fill: #9c9c9c; }
    .grid { stroke: #303030; }
    .axis { stroke: #474747; }
    .tick { stroke: #9c9c9c; }
    .use { stroke: #338ced; }
    .usefill { fill: #338ced; }
    .cache { stroke: #e76624; }
    .ring { stroke: #191919; }
    .quiet { fill: #5c5c5c; }
  }
"""


def read_log(path):
    """-> (segments, drop_times). A segment is a list of (seconds, free_kb, cache_kb) while the app was open."""
    segments, current, drops, last = [], [], [], None
    for line in open(path):
        hb, drop = HB.match(line), DROP.match(line)
        if not hb and not drop:
            if BREAK.match(line) and current:
                segments.append(current)
                current = []
            continue
        m = hb or drop
        t = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
        if current and last is not None and t - last > GAP:
            segments.append(current)
            current = []
        if hb:
            current.append((t, int(m.group(4)), int(m.group(5))))
        else:
            current.append((t, int(m.group(4)), int(m.group(6))))    # just before the drop
            current.append((t, int(m.group(5)), int(m.group(7))))    # just after
            drops.append(t)
        last = t
    if current:
        segments.append(current)
    return [s for s in segments if len(s) > 1], drops


def svg_page(width, height, label, body):
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" role="img" aria-label="%s">\n'
            '<style>%s</style>\n'
            '<rect class="bg" x="0.5" y="0.5" width="%d" height="%d" rx="10"/>\n%s</svg>\n'
            % (width, height, html.escape(label, quote=True), STYLE, width - 1, height - 1, body))


def text(x, y, content, cls="ink2", size=13, anchor="start", weight=None):
    extra = ' font-weight="%s"' % weight if weight else ""
    return '<text class="%s" x="%.1f" y="%.1f" font-size="%d" text-anchor="%s"%s>%s</text>\n' % (
        cls, x, y, size, anchor, extra, html.escape(content))


def session_chart(log, title):
    segments, drops = read_log(log)
    minutes = sum(len(s["hb"]) for s in analyze_logs.load(log))    # counted the way FINDINGS.md does
    width, height = 1000, 452
    left, right, top, bottom = 70, 968, 124, 372
    t0, t1 = segments[0][0][0], segments[-1][-1][0]

    def px(t):
        return left + (t - t0) / float(t1 - t0) * (right - left)

    def py(kb):
        return bottom - kb / float(TOTAL_KB) * (bottom - top)

    peak_t, peak_kb = max(((t, TOTAL_KB - free - cache) for s in segments for (t, free, cache) in s),
                          key=lambda p: p[1])

    out = text(32, 42, title, "ink", 19, weight=600)
    out += text(32, 66, "About %d min of play, %d cache drops, Android closed nothing for low memory."
                % (minutes, len(drops)), "ink2", 14)

    # legend
    out += '<line class="use" x1="32" x2="56" y1="92" y2="92" stroke-width="2" stroke-linecap="round"/>\n'
    out += text(64, 96.5, "in use (neither free nor file cache)", "ink", 13)
    out += '<line class="cache" x1="318" x2="342" y1="92" y2="92" stroke-width="2" stroke-linecap="round"/>\n'
    out += text(350, 96.5, "file cache", "ink", 13)
    out += '<line class="tick" x1="452" x2="452" y1="87" y2="97" stroke-width="1"/>\n'
    out += text(462, 96.5, "cache drop", "ink", 13)
    out += '<line class="tick" x1="566" x2="590" y1="92" y2="92" stroke-width="1.5" stroke-dasharray="6 5"/>\n'
    out += text(598, 96.5, "without the script: closed at about %d GB" % STOCK_CLOSED_GB, "ink", 13)

    # grid: every 4 GB, and the top edge is all the RAM there is
    for gb in (4, 8, 12):
        y = py(gb * GB)
        out += '<line class="grid" x1="%d" x2="%d" y1="%.1f" y2="%.1f" stroke-width="1"/>\n' % (left, right, y, y)
        out += text(left - 10, y + 4.5, "%d GB" % gb, "ink2", 13, "end")
    out += text(left - 10, bottom + 4.5, "0", "ink2", 13, "end")
    out += '<line class="axis" x1="%d" x2="%d" y1="%d" y2="%d" stroke-width="1"/>\n' % (left, right, top, top)
    out += text(right, top - 8, "all the RAM in the device, %.1f GB" % (TOTAL_KB / GB), "ink2", 12, "end")
    out += '<line class="axis" x1="%d" x2="%d" y1="%d" y2="%d" stroke-width="1"/>\n' % (left, right, bottom, bottom)

    # minutes since the first line of the log along the bottom
    span = (t1 - t0) / 60.0
    step = next(s for s in (1, 2, 5, 10, 20, 30, 60) if span / s <= 9)
    out += text(left - 10, bottom + 21, "min", "ink2", 12, "end")
    for minute in range(0, int(span) + 1, step):
        x = px(t0 + minute * 60)
        out += '<line class="axis" x1="%.1f" x2="%.1f" y1="%d" y2="%d" stroke-width="1"/>\n' % (x, x, bottom, bottom + 5)
        out += text(x, bottom + 21, "%d" % minute, "ink2", 13, "middle")

    # one tick per drop
    out += text(left - 10, bottom + 46, "drops", "ink2", 12, "end")
    for t in drops:
        out += '<line class="tick" x1="%.1f" x2="%.1f" y1="%d" y2="%d" stroke-width="1"/>\n' % (px(t), px(t), bottom + 36, bottom + 48)

    # the two lines, one piece per stretch the app was open
    for seg in segments:
        use = " ".join("%.1f,%.1f" % (px(t), py(TOTAL_KB - free - cache)) for (t, free, cache) in seg)
        cache_line = " ".join("%.1f,%.1f" % (px(t), py(cache)) for (t, free, cache) in seg)
        out += '<polygon class="usefill" opacity="0.10" points="%.1f,%d %s %.1f,%d"/>\n' % (
            px(seg[0][0]), bottom, use, px(seg[-1][0]), bottom)
        out += '<polyline class="cache" fill="none" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" points="%s"/>\n' % cache_line
        out += '<polyline class="use" fill="none" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" points="%s"/>\n' % use

    # where it ended without the script
    y = py(STOCK_CLOSED_GB * GB)
    out += '<line class="tick" x1="%d" x2="%d" y1="%.1f" y2="%.1f" stroke-width="1.5" stroke-dasharray="6 5"/>\n' % (left, right, y, y)

    # the highest point
    x, y = px(peak_t), py(peak_kb)
    out += '<circle class="usefill ring" cx="%.1f" cy="%.1f" r="5" stroke-width="2"/>\n' % (x, y)
    on_right = x > (left + right) / 2
    out += text(x - 12 if on_right else x + 12, y + 27, "highest: %.1f GB" % (peak_kb / GB), "ink", 13,
                "end" if on_right else "start", 600)
    label = "%s. Memory in use and file cache over time, %d cache drops." % (title, len(drops))
    return svg_page(width, height, label, out)


def loading_screen_chart():
    width, height = 1000, 236
    x0, per_gb, thick = 232, 86.0, 22
    out = text(32, 42, 'What "available" means at a loading screen', "ink", 19, weight=600)
    out += text(32, 66, "AYN Thor Max 16 GB, measured at a loading screen. The memory shown as available is"
                " almost all file cache.", "ink2", 14)
    for row, (name, gb, strong) in enumerate(LOADING_SCREEN):
        y = 100 + row * 42
        w = max(gb * per_gb, 5)
        r = 4 if w > 8 else 2
        out += text(x0 - 12, y + 16, name, "ink", 14, "end")
        out += '<path class="%s" d="M%d,%d h%.1f a%d,%d 0 0 1 %d,%d v%d a%d,%d 0 0 1 -%d,%d h-%.1f z"/>\n' % (
            "usefill" if strong else "quiet", x0, y, w - r, r, r, r, r, thick - 2 * r, r, r, r, r, w - r)
        out += text(x0 + w + 10, y + 16, "%.1f GB" % gb, "ink", 14, weight=600)
    out += '<line class="axis" x1="%d" x2="%d" y1="92" y2="%d" stroke-width="1"/>\n' % (x0, x0, 100 + 2 * 42 + thick + 8)
    return svg_page(width, height, "Memory at a loading screen: 6.7 GB shown as available, 6.3 GB file cache, 0.2 GB free.", out)


def main():
    if not os.path.isdir(OUT):
        os.makedirs(OUT)
    charts = [("loading_screen", loading_screen_chart())]
    for log, name, title in SESSIONS:
        charts.append((name, session_chart(os.path.join(HERE, "data", log), title)))
    for name, svg in charts:
        with open(os.path.join(OUT, name + ".svg"), "w", newline="\n") as f:
            f.write(svg)
        print("wrote research/charts/%s.svg" % name)


if __name__ == "__main__":
    main()
