"""Builds the profile: a status page for one Software Engineer III.

  python .github/gen.py            uses data/calendar.json + data/commits.tsv
  python .github/gen.py --fetch    refreshes them first (needs GH_TOKEN with repo scope)

Writes assets/*.svg and README.md. Needs Pillow (for the avatar).
"""
import base64
import collections
import datetime as dt
import html
import io
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

USER = os.environ.get("PROFILE_USER", "devops-riku")
ROOT = Path(__file__).resolve().parent.parent
DATA, OUT = ROOT / "data", ROOT / "assets"
TZ = dt.timezone(dt.timedelta(hours=8))  # Manila
SANS = "-apple-system,BlinkMacSystemFont,&quot;Segoe UI&quot;,&quot;Noto Sans&quot;,Helvetica,Arial,sans-serif"
MONO = "ui-monospace,SFMono-Regular,Menlo,Consolas,monospace"

THEME = {
    "dark": dict(bg="#0d1117", panel="#151b23", line="#2a313c", fg="#f0f6fc", mut="#9198a1",
                 pink="#ff8fb8", green="#3fb950", gold="#d29922", red="#f85149", blue="#4493f8",
                 quiet="#262c36", soft="#1f6f3a"),
    "light": dict(bg="#ffffff", panel="#f6f8fa", line="#d1d9e0", fg="#1f2328", mut="#59636e",
                  pink="#bf2f6b", green="#1a7f37", gold="#9a6700", red="#cf222e", blue="#0969da",
                  quiet="#e3e8ee", soft="#8fd19e"),
}


def esc(s):
    return html.escape(str(s), quote=True)


def n(x):
    return f"{x:,}"


# ---------------------------------------------------------------- data
def gh(url, body=None):
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body else None,
                                 headers={"Authorization": f"bearer {os.environ['GH_TOKEN']}",
                                          "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req) as r:
        return json.load(r), r.headers.get("Link", "")


def fetch():
    q = ('query($u:String!){user(login:$u){contributionsCollection{contributionCalendar'
         '{totalContributions weeks{contributionDays{date contributionCount contributionLevel}}}}}}')
    cal, _ = gh("https://api.github.com/graphql", {"query": q, "variables": {"u": USER}})
    (DATA / "calendar.json").write_text(json.dumps(cal))
    repos, rows, page = [], [], 1
    while True:
        r, _ = gh(f"https://api.github.com/user/repos?affiliation=owner&per_page=100&page={page}")
        repos += [x["name"] for x in r]
        if len(r) < 100:
            break
        page += 1
    for name in repos:
        url = f"https://api.github.com/repos/{USER}/{name}/commits?author={USER}&per_page=100"
        while url:
            try:
                r, link = gh(url)
            except Exception:
                break
            for c in r:
                msg = c["commit"]["message"].split("\n")[0].replace("\t", " ")
                rows.append(f"{name}\t{c['commit']['author']['date']}\t{msg}")
            m = re.search(r'<([^>]+)>;\s*rel="next"', link)
            url = m.group(1) if m else None
    (DATA / "commits.tsv").write_text("\n".join(rows) + "\n", encoding="utf8")


def load():
    cal = json.loads((DATA / "calendar.json").read_text())["data"]["user"]
    c = cal["contributionsCollection"]["contributionCalendar"]
    lv = dict(NONE=0, FIRST_QUARTILE=1, SECOND_QUARTILE=2, THIRD_QUARTILE=3, FOURTH_QUARTILE=4)
    days = [dict(date=d["date"], level=lv[d["contributionLevel"]], count=d["contributionCount"])
            for w in c["weeks"] for d in w["contributionDays"]]
    commits = []
    for line in (DATA / "commits.tsv").read_text(encoding="utf8").splitlines():
        if line.count("\t") >= 2:
            repo, d, msg = line.split("\t", 2)
            t = dt.datetime.fromisoformat(d.replace("Z", "+00:00")).astimezone(TZ)
            commits.append((repo, t, msg))
    return c["totalContributions"], days, commits


def stats(total, days, commits):
    s = dict(total=total)
    run = best = 0
    for d in days:
        run = run + 1 if d["count"] else 0
        best = max(best, run)
    s["streak"] = best
    s["offline"] = sum(1 for d in days if not d["count"])
    s["best_day"] = max(days, key=lambda d: d["count"])
    year = [c for c in commits if c[1].year == dt.datetime.now(TZ).year] or commits
    s["commits"] = len(year)
    hours = collections.Counter(c[1].hour for c in year)
    s["peak"] = hours.most_common(1)[0][0]
    s["night"] = round(100 * sum(v for h, v in hours.items() if h >= 20 or h < 6) / len(year))
    s["day"] = collections.Counter(c[1].strftime("%A") for c in year).most_common(1)[0][0]
    s["lazy"] = sum(1 for c in commits if re.fullmatch(r"(?i)(updated?s?|up|ud)", c[2]))
    s["compose"] = sum(1 for c in commits if c[2] == "Update docker-compose.yml")
    s["vite"] = sum(1 for c in commits if c[2] == "Update vite.config.ts")
    s["prs"] = sum(1 for c in commits if c[2].startswith("Merge pull request"))
    s["repo"] = collections.Counter(c[0] for c in commits)
    s["langs"] = "Python · TypeScript · Dart · Svelte · Rust"
    return s


def hour12(h):
    return f"{(h % 12) or 12} {'AM' if h < 12 else 'PM'}"


# ---------------------------------------------------------------- pixel icons
ICONS = {
    "taskqueue": ["gg.fffffffff",
                  "gg.fffffffff",
                  "............",
                  "gg.ffffff...",
                  "gg.ffffff...",
                  "............",
                  "aa.fffffffff",
                  "aa.fffffffff"],
    "prism": [".......p..........",
             "......ppp.........",
             ".....ppppp.....rrr",
             "fff.ppppppp.rrr...",
             "...ppppppppprooooo",
             "..ppppppppppp.bbb.",
             ".ppppppppppppp..bb",
             "ppppppppppppppp..."],
    "photobooth": ["...ffff.....a",
                   "mmmffffmmmm.a",
                   "m.........m..",
                   "m...ppp...m..",
                   "m..p...p..m..",
                   "m..p.g.p..m..",
                   "m..p...p..m..",
                   "m...ppp...m..",
                   "mmmmmmmmmmm.."],
    "pomi": ["..yyyyy....a.",
             ".y.....y..aaa",
             "y...gg..y..a.",
             "y..ggg..y....",
             "y..gg...y....",
             "y..g....y....",
             ".y.....y.....",
             "..yyyyy......"],
    "kawaiiqr": ["ppp.g.ppp",
                 "p.p.g.p.p",
                 "ppp.g.ppp",
                 "..g.gg.g.",
                 "g.gg..g.g",
                 ".g..g.gg.",
                 "ppp.gg.g.",
                 "p.p.g..gg",
                 "ppp..g.g."],
    "superuser": ["a.....a.....a",
                 "p.....p.....p",
                 "pp...ppp...pp",
                 "ppp.ppppp.ppp",
                 "ppppppppppppp",
                 "ppgpppyppgppp",
                 "ppppppppppppp",
                 ".............",
                 "fffffffffffff"],
}


def icon(p, key, x0, top, cell):
    grid = ICONS.get(key)
    if not grid:
        return ""
    col = dict(p=p["pink"], g=p["green"], y=p["gold"], f=p["fg"], m=p["mut"], a=p["pink"],
               r=p["red"], o=p["gold"], b=p["blue"])
    out, blink = "", ""
    for ry, row in enumerate(grid):
        for cx, ch in enumerate(row):
            if ch == ".":
                continue
            r = (f'<rect x="{x0 + cx * cell:.1f}" y="{top + ry * cell:.1f}" width="{cell - .6:.1f}" '
                 f'height="{cell - .6:.1f}" fill="{col[ch]}"/>')
            if ch == "a":
                blink += r
            else:
                out += r
    if blink:
        out += f'<g class="k">{blink}</g>'
    return out


def svg(w, h, body, style=""):
    out = (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
           f'viewBox="0 0 {w} {h}" width="{w}" height="{h}" font-family="{SANS}"><style>{style}'
           f'.k{{animation:k 1.6s steps(1) infinite}}@keyframes k{{50%{{opacity:.15}}}}'
           f'.pulse{{animation:pu 2s ease-out infinite;transform-box:fill-box;transform-origin:center}}'
           f'@keyframes pu{{0%{{opacity:.7;transform:scale(1)}}100%{{opacity:0;transform:scale(2.6)}}}}'
           f'@media(prefers-reduced-motion:reduce){{*{{animation:none!important}}}}</style>{body}</svg>')
    return out.replace("animation:", "x:") if os.environ.get("PREVIEW") else out


def text(x, y, s, fill, size=14, weight=400, anchor="start", mono=False, extra=""):
    ff = f' font-family="{MONO}"' if mono else ""
    return (f'<text x="{x}" y="{y}" fill="{fill}" font-size="{size}" font-weight="{weight}" '
            f'text-anchor="{anchor}"{ff}{extra}>{esc(s)}</text>')


def avatar_uri():
    from PIL import Image
    im = Image.open(ROOT / "assets" / "anya.png").convert("RGB").resize((240, 240), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=82, optimize=True)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


# ---------------------------------------------------------------- hero
def hero(p, s, phone=False):
    w = 420 if phone else 846
    h = 330 if phone else 236
    b = f'<rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="12" fill="{p["panel"]}" stroke="{p["line"]}"/>'
    av, ax, ay = 112 if phone else 132, (w / 2 if phone else 92), (80 if phone else 92)
    r = av / 2
    b += (f'<clipPath id="av"><circle cx="{ax}" cy="{ay}" r="{r}"/></clipPath>'
          f'<circle cx="{ax}" cy="{ay}" r="{r + 4}" fill="none" stroke="{p["pink"]}" stroke-width="2.5"/>'
          f'<image href="{avatar_uri()}" x="{ax - r}" y="{ay - r}" width="{av}" height="{av}" clip-path="url(#av)"/>')
    dx, dy = ax + r * .72, ay + r * .72
    b += (f'<circle class="pulse" cx="{dx}" cy="{dy}" r="9" fill="{p["green"]}"/>'
          f'<circle cx="{dx}" cy="{dy}" r="10" fill="{p["green"]}" stroke="{p["panel"]}" stroke-width="4"/>')
    if phone:
        tx, anc, y0 = w / 2, "middle", 172
    else:
        tx, anc, y0 = 190, "start", 62
    b += text(tx, y0, "Riku", p["fg"], 34, 700, anc)
    b += text(tx, y0 + 30, "Software Engineer III", p["pink"], 19, 600, anc)
    b += text(tx, y0 + 56, "DevSecOps · Full-stack · AI tooling", p["mut"], 14.5, 400, anc)
    b += text(tx, y0 + 78, "Philippines · UTC+8 · on call, apparently", p["mut"], 14.5, 400, anc)
    if not phone:  # mini SLO stack on the right
        rows = [("uptime", "99.9%"), ("MTTR", "1 coffee"), ("on-call", "me")]
        for i, (k, v) in enumerate(rows):
            yy = 50 + i * 30
            b += text(w - 150, yy, k, p["mut"], 13, 400) + text(w - 24, yy, v, p["fg"], 13.5, 600, "end", True)
    # status bar
    by, bh = h - 56, 40
    b += (f'<rect x="16" y="{by}" width="{w - 32}" height="{bh}" rx="8" fill="{p["green"]}"/>'
          f'<circle cx="38" cy="{by + bh / 2}" r="5" fill="#fff"/>')
    b += text(54, by + 26, "All systems operational", "#fff", 15.5, 700)
    b += text(w - 30, by + 26, "*except sleep", "#ffffffcc", 13.5, 500, "end")
    return svg(w, h, b)


# ---------------------------------------------------------------- metrics
def metrics(p, s, phone=False):
    w = 420 if phone else 846
    bd = s["best_day"]
    tiles = [(n(s["total"]), "contributions", "past 12 months"),
             (f"{s['streak']}d", "longest streak", "no days off"),
             (f"{s['night']}%", "commits after 8 PM", f"peak: {hour12(s['peak'])}"),
             (str(bd["count"]), "busiest day", f"{dt.date.fromisoformat(bd['date']):%b %d}, send help")]
    cols = 2 if phone else 4
    gap, tw, th = 10, None, 104
    tw = (w - gap * (cols - 1)) / cols
    rows = (len(tiles) + cols - 1) // cols
    h = rows * th + (rows - 1) * gap
    b = ""
    for i, (big, label, sub) in enumerate(tiles):
        x, y = (i % cols) * (tw + gap), (i // cols) * (th + gap)
        b += f'<rect x="{x + .5:.1f}" y="{y + .5}" width="{tw - 1:.1f}" height="{th - 1}" rx="10" fill="{p["panel"]}" stroke="{p["line"]}"/>'
        b += text(x + 18, y + 30, label.upper(), p["mut"], 11, 600, extra=' letter-spacing="1"')
        b += text(x + 18, y + 66, big, p["fg"], 30, 700)
        b += text(x + 18, y + 88, sub, p["mut"], 12.5)
    return svg(w, int(h), b)


# ---------------------------------------------------------------- services
SERVICES = [
    dict(key="taskqueue", repos=("task-queue", "task-queue-mcp", "task-queue-plugin"), name="Task Queue",
         desc="Tasks, SLAs and reports, with an API for AI agents"),
    dict(key="kawaiiqr", repos=("web-qr-generator",), name="Kawaii QR",
         desc="Dynamic QR codes, short links, scan analytics"),
    dict(key="pomi", repos=("pomi",), name="Pomi", desc="Pocket Money Intelligence. Finance, with feelings"),
    dict(key="superuser", repos=("super-user",), name="Super User", desc="One admin console for many apps"),
    dict(key="prism", repos=("PRISM",), name="PRISM", desc="Project requirements in, solution plan out"),
    dict(key="photobooth", repos=("web-photobooth",), name="Wuby Photobooth", desc="Event photobooth in the browser"),
]


def services(p, commits, phone=False):
    w = 420 if phone else 846
    days = 45 if phone else 90
    today = dt.datetime.now(TZ).date()
    rh = 98 if phone else 100
    top = 58
    h = top + rh * len(SERVICES) + 44
    b = f'<rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="12" fill="{p["panel"]}" stroke="{p["line"]}"/>'
    b += text(20, 34, "Services", p["fg"], 17, 700)
    b += text(w - 20, 34, f"activity · last {days} days", p["mut"], 13, 400, "end")
    for i, sv in enumerate(SERVICES):
        y = top + i * rh
        b += f'<path d="M1 {y + .5}H{w - 1}" stroke="{p["line"]}"/>'
        per = collections.Counter(t.date() for r, t, _ in commits if r in sv["repos"])
        last = max(per) if per else None
        age = (today - last).days if last else 999
        if sum(per.values()) < 5:
            st, sc = "fresh build", p["blue"]
        elif age <= 14:
            st, sc = "operational", p["green"]
        else:
            st, sc = "stable", p["mut"]
        b += icon(p, sv["key"], 20, y + 20, 2.4 if phone else 2.6)
        nx = 74 if not phone else 68
        b += text(nx, y + 32, sv["name"], p["fg"], 15.5, 600)
        if not phone:
            b += text(nx, y + 53, sv["desc"], p["mut"], 13)
        b += f'<circle cx="{w - 20 - len(st) * 7.2 - 12:.1f}" cy="{y + 27}" r="4.5" fill="{sc}"/>'
        b += text(w - 20, y + 32, st, sc, 13.5, 600, "end")
        # bars
        bx0 = nx if not phone else 20
        by = y + (80 if phone else 82)
        avail = w - 20 - bx0
        step = avail / days
        active = 0
        for d in range(days):
            day = today - dt.timedelta(days=days - 1 - d)
            c = per.get(day, 0)
            active += c > 0
            fill = p["quiet"] if c == 0 else p["gold"] if c >= 15 else p["green"] if c >= 3 else p["soft"]
            b += (f'<rect x="{bx0 + d * step:.1f}" y="{by - 16}" width="{step * .62:.1f}" height="16" rx="1.2" '
                  f'fill="{fill}"><title>{day:%b %d}: {c} commits</title></rect>')
        if phone:
            b += text(nx, y + 50, f"active {active}/{days} days", p["mut"], 12.5)
        else:
            b += text(w - 20, y + 53, f"active {active}/{days} days", p["mut"], 12.5, 400, "end")
    ly = h - 18
    leg = [(p["green"], "shipped"), (p["soft"], "a little"), (p["gold"], "big day (or panic)"), (p["quiet"], "quiet")]
    x = 20
    for c, t in leg:
        b += f'<rect x="{x}" y="{ly - 10}" width="10" height="10" rx="2" fill="{c}"/>' + text(x + 16, ly, t, p["mut"], 12)
        x += 16 + len(t) * 6.6 + 18
    return svg(w, h, b)


# ---------------------------------------------------------------- commit hours
def hours_chart(p, commits, phone=False):
    year = dt.datetime.now(TZ).year
    ys = [c for c in commits if c[1].year == year] or commits
    hc = collections.Counter(c[1].hour for c in ys)
    vals = [hc.get(h, 0) for h in range(24)]
    total = sum(vals) or 1
    peak = max(range(24), key=lambda h: vals[h])
    w = 420 if phone else 846
    pad = 16 if phone else 24
    top, plot_h = (118 if phone else 112), (150 if phone else 170)
    h = top + plot_h + (58 if phone else 62)
    b = f'<rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="12" fill="{p["panel"]}" stroke="{p["line"]}"/>'
    b += text(pad, 34, "When I commit", p["fg"], 17, 700)
    b += text(w - pad, 34, f"{year} · UTC+8 · {n(total)} commits", p["mut"], 12 if phone else 13, 400, "end")
    zones = [("should be asleep", "asleep?"), ("coffee loading", "coffee"), ("meetings", "meetings"), ("actual work", "work")]
    cw = (w - 2 * pad) / 24
    base = top + plot_h
    vmax = max(vals) or 1
    for z, (long, short) in enumerate(zones):
        zx = pad + z * 6 * cw
        zs = sum(vals[z * 6:z * 6 + 6])
        if z % 2 == 0:
            b += f'<rect x="{zx:.1f}" y="{top - 58}" width="{6 * cw:.1f}" height="{plot_h + 58}" rx="6" fill="{p["quiet"]}" opacity=".45"/>'
        b += text(zx + 8, top - 36, short if phone else long, p["fg"], 12.5 if phone else 14, 600)
        b += text(zx + 8, top - 17, f"{round(100 * zs / total)}% · {n(zs)}", p["mut"], 11.5 if phone else 12.5)
    # gridline at the peak value for scale
    b += f'<path d="M{pad} {base + .5}H{w - pad}" stroke="{p["line"]}"/>'
    for hr, v in enumerate(vals):
        bh = max(2, plot_h * .86 * v / vmax)
        x = pad + hr * cw + 1.5
        bw = cw - 3
        r = min(4, bw / 2)
        y = base - bh
        fill = p["pink"]
        op = "1" if hr == peak else ".72"
        b += (f'<path d="M{x:.1f} {base}V{y + r:.1f}Q{x:.1f} {y:.1f} {x + r:.1f} {y:.1f}H{x + bw - r:.1f}'
              f'Q{x + bw:.1f} {y:.1f} {x + bw:.1f} {y + r:.1f}V{base}Z" fill="{fill}" opacity="{op}">'
              f'<title>{hour12(hr)}: {v} commits</title></path>')
        if hr == peak:
            b += text(x + bw / 2, y - 8, f"{v}", p["fg"], 12.5, 700, "middle")
    for hr in range(0, 24, 3 if not phone else 6):
        lab = hour12(hr).replace(" AM", "a").replace(" PM", "p") if phone else hour12(hr)
        b += text(pad + hr * cw + cw / 2, base + 20, lab, p["mut"], 11.5 if phone else 12, 400, "middle")
    note = f"peak: {hour12(peak)}. the bugs are quieter then." if not phone else f"peak: {hour12(peak)}"
    b += text(pad, h - 16, note, p["mut"], 12.5)
    return svg(w, h, b)


# ---------------------------------------------------------------- security report
FINDINGS = [
    ("CRITICAL", "red", "Admin panel at /admin, login admin:admin", "fixed"),
    ("HIGH", "orange", "JWT signed with the secret 'secret'", "fixed"),
    ("MEDIUM", "gold", "Access-Control-Allow-Origin: * (we trust everyone)", "fixed"),
    ("LOW", "blue", "Stack trace leaks my sleep schedule", "won't fix"),
    ("INFO", "mut", "Port 22 open. So is my calendar.", "accepted"),
]


def security(p, phone=False):
    w = 420 if phone else 846
    pad = 16 if phone else 24
    rh = 62 if phone else 46
    top = 60
    h = top + rh * len(FINDINGS) + 48
    orange = "#db6d28" if p["bg"] == "#0d1117" else "#bc4c00"
    col = dict(red=p["red"], orange=orange, gold=p["gold"], blue=p["blue"], mut=p["mut"])
    b = f'<rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="12" fill="{p["panel"]}" stroke="{p["line"]}"/>'
    b += text(pad, 34, "Security posture", p["fg"], 17, 700)
    b += text(w - pad, 34, "authorized test · my own app", p["mut"], 12 if phone else 13, 400, "end")
    fixed = sum(1 for f in FINDINGS if f[3] == "fixed")
    for i, (sev, c, msg, st) in enumerate(FINDINGS):
        y = top + i * rh
        b += f'<path d="M1 {y + .5}H{w - 1}" stroke="{p["line"]}"/>'
        cc = col[c]
        pw = len(sev) * 8.2 + 28
        py = y + (12 if phone else 13)
        b += (f'<rect x="{pad}" y="{py}" width="{pw:.1f}" height="21" rx="10.5" fill="{cc}" fill-opacity=".16" stroke="{cc}" stroke-opacity=".6"/>'
              f'<circle cx="{pad + 10}" cy="{py + 10.5}" r="3" fill="{cc}"/>')
        b += text(pad + 18, py + 15, sev, cc, 11, 700, extra=' letter-spacing=".6"')
        sc = p["green"] if st == "fixed" else p["mut"]
        mark = "✓ " if st == "fixed" else "– "
        b += text(w - pad, py + 15, mark + st, sc, 13, 600, "end")
        if phone:
            b += text(pad, y + 52, msg if len(msg) <= 50 else msg[:47] + "...", p["fg"], 12.5, 400, mono=True)
        else:
            b += text(pad + 112, py + 15, msg, p["fg"], 13.5, 400, mono=True)
    b += text(pad, h - 18, f"{fixed}/{len(FINDINGS)} fixed · 0 open criticals · scope signed before every scan",
              p["mut"], 11.5 if phone else 12.5)
    return svg(w, h, b)


# ---------------------------------------------------------------- dependencies
DEPS = [
    ("languages", [("Python", "^3.12"), ("TypeScript", "^5"), ("Dart", "^3"), ("Rust", "^1"), ("SQL", "*")]),
    ("backend", [("FastAPI", "*"), ("Celery", "*"), ("PostgreSQL", "^17"), ("Redis", "^8")]),
    ("frontend", [("React", "^19"), ("Svelte", "*"), ("Vite", "*"), ("Tailwind", "^4")]),
    ("mobile", [("Flutter", "*"), ("Capacitor", "*")]),
    ("infra", [("Docker", "*"), ("GitHub Actions", "*"), ("nginx", "*"), ("Caddy", "*"), ("Linux", "*")]),
    ("security", [("OIDC", "*"), ("ZITADEL", "*"), ("Burp Suite", "*"), ("TLS", "1.3")]),
    ("ai", [("Claude Code", "*"), ("MCP", "*")]),
]


def name_w(t):
    return sum(9.0 if c.isupper() else 4.0 if c in " il.|" else 7.2 for c in t)


def chip(p, x, y, name, ver, stroke=None, dashed=False, strike=False, vcol=None):
    nw, vw = name_w(name), len(ver) * 7.3
    w = nw + vw + 30
    dash = ' stroke-dasharray="4 3"' if dashed else ""
    out = (f'<rect x="{x:.1f}" y="{y}" width="{w:.1f}" height="28" rx="7" fill="{p["bg"]}" '
           f'stroke="{stroke or p["line"]}"{dash}/>')
    out += text(x + 11, y + 19, name, p["mut"] if strike else p["fg"], 13, 600)
    if strike:
        out += f'<path d="M{x + 9:.1f} {y + 14.5}H{x + 13 + nw:.1f}" stroke="{p["mut"]}" stroke-width="1.3"/>'
    out += f'<path d="M{x + nw + 17:.1f} {y + 7}V{y + 21}" stroke="{p["line"]}"/>'
    out += text(x + nw + 23, y + 19, ver, vcol or p["mut"], 12, 500, mono=True)
    return out, w


def dependencies(p, s, phone=False):
    w = 420 if phone else 846
    pad = 16 if phone else 24
    lab_w = 0 if phone else 100
    b, y = "", 66
    for cat, items in DEPS:
        x0 = pad + lab_w
        if phone:
            b += text(pad, y + 4, cat.upper(), p["mut"], 10.5, 700, extra=' letter-spacing="1"')
            y += 12
        else:
            b += text(pad, y + 19, cat, p["mut"], 13, 600)
        x = x0
        for name, ver in items:
            nw = name_w(name) + len(ver) * 7.3 + 30
            if x + nw > w - pad:
                x, y = x0, y + 36
            c, cw = chip(p, x, y, name, ver)
            b += c
            x += cw + 8
        y += 44 if not phone else 46
    # devDependencies
    b += f'<path d="M{pad} {y + .5}H{w - pad}" stroke="{p["line"]}" stroke-dasharray="3 4"/>'
    y += 20
    if phone:
        b += text(pad, y + 4, "DEVDEPENDENCIES", p["mut"], 10.5, 700, extra=' letter-spacing="1"')
        y += 12
    else:
        b += text(pad, y + 19, "dev", p["mut"], 13, 600)
    x = pad + lab_w
    c, cw = chip(p, x, y, "coffee", "critical", stroke=p["red"], vcol=p["red"])
    b += c
    x += cw + 8
    if phone:
        x, y = pad, y + 36
    c, cw = chip(p, x, y, "sleep", "optional, never installed", dashed=True, strike=True)
    b += c
    y += 58
    cmd = "git commit -m 'Up' && git push"
    if phone:
        b += text(pad, y, "$ npm run deploy", p["mut"], 12, 500, mono=True)
        b += text(pad, y + 20, cmd, p["fg"], 12, 500, mono=True)
        b += text(pad, y + 40, f"# {s['lazy']} commits named Update, Up or Ud", p["mut"], 11.5, 400, mono=True)
        y += 56
    else:
        b += text(pad, y, "deploy", p["mut"], 13, 600)
        b += (f'<text x="{pad + lab_w}" y="{y}" font-size="13" font-family="{MONO}" xml:space="preserve">'
              f'<tspan fill="{p["pink"]}">$ </tspan><tspan fill="{p["fg"]}">{esc(cmd)}</tspan>'
              f'<tspan fill="{p["mut"]}">   # {s["lazy"]} commits named Update, Up or Ud</tspan></text>')
        y += 22
    h = int(y + 14)
    head = (f'<rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="12" fill="{p["panel"]}" stroke="{p["line"]}"/>'
            + text(pad, 34, "Dependencies", p["fg"], 17, 700)
            + text(w - pad, 34, "riku@3.0.0 · 0 vulnerabilities", p["mut"], 12 if phone else 13, 400, "end"))
    return svg(w, h, head + b)


# ---------------------------------------------------------------- README
def readme(s, commits):
    year = [c for c in commits if c[1].year == dt.datetime.now(TZ).year] or commits
    hc = collections.Counter(c[1].hour for c in year)
    v = "?v=" + dt.datetime.now(TZ).strftime("%y%m%d%H")

    def pic(name, width, alt, phone=True):
        ph = f'<source media="(max-width: 600px)" srcset="./assets/{name}-dark-phone.svg{v}">' if phone else ""
        return (f'<picture>{ph}<source media="(prefers-color-scheme: dark)" srcset="./assets/{name}-dark.svg{v}">'
                f'<img src="./assets/{name}-light.svg{v}" width="{width}" alt="{esc(alt)}"></picture>')

    today = dt.datetime.now(TZ)
    return f"""{pic("hero", 846, "Riku, Software Engineer III. DevSecOps, full-stack, AI tooling. Philippines, UTC+8. Status: all systems operational, except sleep.")}

{pic("metrics", 846, f"{n(s['total'])} contributions in the past year. Longest streak {s['streak']} days. {s['night']}% of commits after 8 PM. Busiest day: {s['best_day']['count']} contributions.")}

> [!NOTE]
> **Scheduled maintenance:** this engineer goes offline roughly 6 AM to 1 PM (UTC+8). Deploys may continue anyway.

### Services

{pic("services", 846, "Status of my projects with 90 days of activity bars: Task Queue, Kawaii QR, Pomi, Super User, PRISM and Wuby Photobooth.")}

<sub>Public: [PRISM](https://github.com/devops-riku/PRISM) · [Wuby Photobooth](https://github.com/devops-riku/web-photobooth) · [Task Queue MCP](https://github.com/devops-riku/task-queue-mcp) · [Task Queue plugin](https://github.com/devops-riku/task-queue-plugin). The rest live behind a VPN and a strongly worded README.</sub>

{pic("hours", 846, "Commits by hour of day, " + str(today.year) + ". Most land between midnight and 6 AM, peak at " + hour12(max(range(24), key=lambda h: hc.get(h, 0))) + ". Quietest: 6 AM to noon.")}

{pic("security", 846, "Security posture from an authorized test of my own app. Critical: admin panel with admin:admin, fixed. High: JWT signed with secret, fixed. Medium: CORS star, fixed. Low: stack trace leaks my sleep schedule, won't fix. Info: port 22 open, accepted.")}

> [!IMPORTANT]
> Every scan runs with written authorization and a signed scope. Pentesting without permission is just a crime with extra steps.

{pic("deps", 846, "Dependencies. Languages: Python, TypeScript, Dart, Rust, SQL. Backend: FastAPI, Celery, PostgreSQL, Redis. Frontend: React, Svelte, Vite, Tailwind. Mobile: Flutter, Capacitor. Infra: Docker, GitHub Actions, nginx, Caddy, Linux. Security: OIDC, ZITADEL, Burp Suite, TLS. AI: Claude Code, MCP. Dev dependencies: coffee (critical), sleep (optional, never installed).")}

### Changelog

```diff
+ added    Kawaii QR: dynamic QR codes, scan analytics, custom domains
+ added    Super User: one admin console for every app
+ added    Task Queue MCP server and Claude Code plugin, open source
+ promoted Software Engineer III
- removed  sleep schedule (deprecated, no replacement planned)
- removed  fear of editing docker-compose.yml ({s['compose']} edits and counting)
```

<div align="center"><sub>Status page generated by <a href=".github/gen.py">.github/gen.py</a> · last checked {today:%b %d, %Y} · Anya approves.</sub></div>
"""


# ---------------------------------------------------------------- main
def main():
    if "--fetch" in sys.argv:
        fetch()
    total, days, commits = load()
    s = stats(total, days, commits)
    OUT.mkdir(exist_ok=True)
    for old in OUT.glob("*.svg"):
        old.unlink()
    for mode, p in THEME.items():
        for phone in (False, True):
            sfx = f"{mode}{'-phone' if phone else ''}"
            (OUT / f"hero-{sfx}.svg").write_text(hero(p, s, phone), encoding="utf8")
            (OUT / f"metrics-{sfx}.svg").write_text(metrics(p, s, phone), encoding="utf8")
            (OUT / f"services-{sfx}.svg").write_text(services(p, commits, phone), encoding="utf8")
            (OUT / f"security-{sfx}.svg").write_text(security(p, phone), encoding="utf8")
            (OUT / f"deps-{sfx}.svg").write_text(dependencies(p, s, phone), encoding="utf8")
            (OUT / f"hours-{sfx}.svg").write_text(hours_chart(p, commits, phone), encoding="utf8")
    (ROOT / "README.md").write_text(readme(s, commits), encoding="utf8")
    print({k: v for k, v in s.items() if k not in ("repo", "best_day")})


if __name__ == "__main__":
    main()
