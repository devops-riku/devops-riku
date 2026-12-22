"""Draws every SVG on the profile README.

  python .github/gen.py            uses data/calendar.json + data/commits.tsv
  python .github/gen.py --fetch    refreshes them first (needs GH_TOKEN with repo scope)

Needs Pillow only for the avatar ASCII art (assets/anya.png).
"""
import collections
import datetime as dt
import html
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
F = 'ui-monospace,SFMono-Regular,Menlo,Consolas,&quot;Liberation Mono&quot;,monospace'

THEME = {
    "dark": dict(bg="#0d1117", panel="#11161d", line="#30363d", fg="#e6edf3", mut="#8b949e",
                 pink="#ff8fb8", green="#7ee2a8", gold="#f2cc60", red="#ff7b72",
                 ramp=["#1c222b", "#5a2f43", "#94496a", "#cc6a93", "#ff8fb8"]),
    "light": dict(bg="#ffffff", panel="#fbfcfd", line="#d1d9e0", fg="#1f2328", mut="#59636e",
                  pink="#bf2f6b", green="#1a7f4b", gold="#9a6700", red="#cf222e",
                  ramp=["#ebeef1", "#f6c6d9", "#e88db2", "#d4588b", "#a81f58"]),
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


def when(commits, msg):
    for _, t, m in commits:
        if m == msg:
            return t.strftime("%I:%M %p").lstrip("0")
    return ""


# ---------------------------------------------------------------- svg bits
def svg(w, h, body, style=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
            f'font-family="{F}"><style>{style}@media(prefers-reduced-motion:reduce){{*{{animation:none!important}}}}'
            f'</style>{body}</svg>').replace("animation:", "x:" if os.environ.get("PREVIEW") else "animation:")


def window(w, h, title, p, body):
    dots = "".join(f'<circle cx="{20 + i * 18}" cy="18.5" r="5.5" fill="{c}"/>'
                   for i, c in enumerate(["#ff5f57", "#febc2e", "#28c840"]))
    return (f'<rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="10" fill="{p["panel"]}" stroke="{p["line"]}"/>'
            f'<path d="M1 36.5H{w - 1}" stroke="{p["line"]}"/>{dots}'
            f'<text x="{w / 2}" y="23" text-anchor="middle" fill="{p["mut"]}" font-size="12.5">{esc(title)}</text>{body}')


def seg(x, y, parts, size=15, cls="", delay=None):
    """parts: [(text, color)] on one line."""
    spans = "".join(f'<tspan fill="{c}">{esc(t)}</tspan>' for t, c in parts)
    st = f' class="s" style="animation-delay:{delay:.2f}s"' if delay is not None else ""
    return f'<text x="{x}" y="{y}" font-size="{size}" xml:space="preserve"{st}>{spans}</text>'


def prompt(cmd, p, path="~"):
    return [("riku", p["pink"]), ("@", p["mut"]), ("prod", p["green"]), (f":{path}$ ", p["mut"]), (cmd, p["fg"])]


# ---------------------------------------------------------------- banner
def banner(p, s, phone=False):
    w, h = (420, 250) if phone else (846, 220)
    ticker = ["Up", "Update", "Ud", f"Update docker-compose.yml (x{s['compose']})",
              f"Update vite.config.ts (x{s['vite']})", "Add files via upload", "Revert",
              "works on staging", "LGTM (didn't read)", "it's DNS", "hotfix of the hotfix"]
    tape = "  ✦  ".join(ticker) + "  ✦  "
    tw = len(tape) * 8.4
    big = 30 if phone else 52
    b = f'<rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="12" fill="{p["panel"]}" stroke="{p["line"]}"/>'
    # scan grid
    b += f'<g stroke="{p["line"]}" stroke-width=".5" opacity=".45">'
    b += "".join(f'<path d="M{x} 1V{h - 44}"/>' for x in range(24, w, 24))
    b += "".join(f'<path d="M1 {y}H{w - 1}"/>' for y in range(24, h - 44, 24)) + "</g>"
    cx = w / 2
    b += seg(cx, 44 if phone else 50, prompt("cat /etc/role", p), size=13 if phone else 14).replace("<text", '<text text-anchor="middle"', 1)
    if phone:
        b += (f'<text x="{cx}" y="98" text-anchor="middle" font-size="{big}" font-weight="800" fill="{p["fg"]}" letter-spacing="1">SOFTWARE</text>'
              f'<text x="{cx}" y="134" text-anchor="middle" font-size="{big}" font-weight="800" fill="{p["fg"]}" letter-spacing="1">ENGINEER <tspan fill="{p["pink"]}">III</tspan></text>')
        sub_y = 164
    else:
        b += (f'<text x="{cx}" y="116" text-anchor="middle" font-size="{big}" font-weight="800" fill="{p["fg"]}" letter-spacing="2">'
              f'SOFTWARE ENGINEER <tspan fill="{p["pink"]}">III</tspan><tspan class="c" fill="{p["pink"]}">_</tspan></text>')
        sub_y = 150
    sub = "DevSecOps · Full-stack · AI tooling" if phone else "DevSecOps · Full-stack · AI tooling · ships to prod, sleeps in staging"
    b += f'<text x="{cx}" y="{sub_y}" text-anchor="middle" font-size="{12.5 if phone else 14}" fill="{p["mut"]}">{esc(sub)}</text>'
    if phone:
        b += f'<text x="{cx}" y="{sub_y + 22}" text-anchor="middle" font-size="12.5" fill="{p["mut"]}">ships to prod, sleeps in staging</text>'
    # ticker
    ty = h - 44
    b += (f'<clipPath id="k"><rect x="1" y="{ty}" width="{w - 2}" height="43" rx="0"/></clipPath>'
          f'<rect x="1" y="{ty}" width="{w - 2}" height="43" fill="{p["pink"]}" opacity=".12"/>'
          f'<path d="M1 {ty}H{w - 1}" stroke="{p["line"]}"/>'
          f'<g clip-path="url(#k)"><g class="m"><text y="{ty + 27}" font-size="14" fill="{p["pink"]}" xml:space="preserve">'
          f'<tspan x="16">{esc(tape)}</tspan><tspan x="{16 + tw:.1f}">{esc(tape)}</tspan></text></g></g>')
    style = (f".m{{animation:m {len(ticker) * 3.2:.0f}s linear infinite}}@keyframes m{{to{{transform:translateX(-{tw:.1f}px)}}}}"
             ".c{animation:b 1.1s steps(1) infinite}@keyframes b{50%{opacity:0}}")
    return svg(w, h, b, style)


# ---------------------------------------------------------------- project cards
PROJECTS = [
    dict(key="taskqueue", repo="task-queue", name="Task Queue", link="https://github.com/devops-riku/task-queue-mcp",
         tag="Tasks, SLAs and reports, with an API for AI agents.",
         rows=[("does", "workspaces, SLAs, live workload"), ("agents", "MCP server + Claude Code plugin"),
               ("stack", "FastAPI · React · Postgres")],
         foot="MCP + plugin: public →"),
    dict(key="prism", repo="PRISM", name="PRISM", link="https://github.com/devops-riku/PRISM",
         tag="Project Requirements & Intelligent Solution Mgmt.",
         rows=[("does", "requirements in, solution plan out"), ("vibe", "indigo and sand"),
               ("stack", "Python")],
         foot="public repo · click to open →"),
    dict(key="photobooth", repo="web-photobooth", name="Wuby Photobooth", link="https://github.com/devops-riku/web-photobooth",
         tag="Event photobooth in the browser. Smile, it's prod.",
         rows=[("captures", "countdown sequences, 2-4 photo strips"), ("edits", "filters, color wheel, 10+ fonts"),
               ("stack", "Svelte · glfx.js")],
         foot="public repo · click to open →"),
    dict(key="kawaiiqr", repo="web-qr-generator", name="Kawaii QR", link=None,
         tag="QR codes, short links and scan analytics.",
         rows=[("makes", "static + dynamic QR, GIF, halftone"), ("tracks", "scans, short links, custom domains"),
               ("stack", "FastAPI · React 19 · Celery")],
         foot="private repo · scan responsibly"),
    dict(key="superuser", repo="super-user", name="Super User", link=None,
         tag="One admin console for many apps. sudo, but a UI.",
         rows=[("manages", "settings, secrets, users, tenants"), ("safety", "preview, history, one-click rollback"),
               ("stack", "TypeScript · Postgres · OIDC")],
         foot="private repo · holds zero tokens"),
    dict(key="pomi", repo="pomi", name="Pomi", link=None,
         tag="Pocket Money Intelligence. Finance, with feelings.",
         rows=[("tracks", "budgets, spending, savings"), ("chat", "her face follows her mood"),
               ("stack", "Flutter · Dart · iOS + Android")],
         foot="private repo · v1.1.0 shipped"),
]


# Pixel icons, one per card. Keys: p pink, g green, y gold, f text, m muted, r/o/b rainbow,
# a = animated (blinks), s = scanline row that sweeps down.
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


def icon(p, key, right, top, cell=5.2):
    grid = ICONS.get(key)
    if not grid:
        return ""
    col = dict(p=p["pink"], g=p["green"], y=p["gold"], f=p["fg"], m=p["mut"], a=p["pink"],
               r=p["red"], o=p["gold"], b="#58a6ff" if p["bg"] == "#0d1117" else "#0969da")
    cols = max(len(r) for r in grid)
    x0 = right - cols * cell
    out, blink = "", ""
    for ry, row in enumerate(grid):
        for cx, ch in enumerate(row):
            if ch == ".":
                continue
            r = f'<rect x="{x0 + cx * cell:.1f}" y="{top + ry * cell:.1f}" width="{cell - .8:.1f}" height="{cell - .8:.1f}" fill="{col[ch]}"/>'
            if ch == "a":
                blink += r
            else:
                out += r
    if blink:
        out += f'<g class="k">{blink}</g>'
    if key == "kawaiiqr":
        out += (f'<rect class="q" x="{x0 - 2:.1f}" y="{top:.1f}" width="{cols * cell + 4:.1f}" height="1.6" '
                f'fill="{p["green"]}" opacity=".9"/>')
    return out


def card(p, s, pr):
    w, h = 415, 214
    b = f'<rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="10" fill="{p["panel"]}" stroke="{p["line"]}"/>'
    b += f'<rect x="1" y="1" width="5" height="{h - 2}" rx="2" fill="{p["pink"]}"/>'
    b += f'<text x="24" y="42" font-size="21" font-weight="800" fill="{p["fg"]}">{esc(pr["name"])}</text>'
    b += icon(p, pr["key"], w - 20, 14)
    cnt = s["repo"].get(pr["repo"], 0)
    label = f"{n(cnt)} commits" if cnt >= 10 else "fresh build"
    b += f'<text x="24" y="80" font-size="13" fill="{p["mut"]}">{esc(pr["tag"])}</text>'
    for i, (k, v) in enumerate(pr["rows"]):
        y = 114 + i * 24
        b += seg(24, y, [(f"{k:<10}", p["pink"]), (v, p["fg"])], size=13.5)
    b += f'<path d="M20 {h - 36.5}H{w - 20}" stroke="{p["line"]}" stroke-dasharray="3 4"/>'
    b += f'<text x="24" y="{h - 14}" font-size="12.5" fill="{p["green"] if pr["link"] else p["mut"]}">{esc(pr["foot"])}</text>'
    b += f'<text x="{w - 20}" y="{h - 14}" text-anchor="end" font-size="12.5" fill="{p["mut"]}">{label}</text>'
    style = (".k{animation:k 1.6s steps(1) infinite}@keyframes k{50%{opacity:.15}}"
             ".q{animation:q 2.4s ease-in-out infinite alternate}@keyframes q{to{transform:translateY(45px)}}")
    return svg(w, h, b, style)


# ---------------------------------------------------------------- contribution graph
def graph(p, s, days, phone=False):
    w = 420 if phone else 846
    step = 14 if phone else 15.2
    weeks = [days[i:i + 7] for i in range(0, len(days), 7)]
    M = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
    b, y = seg(20, 64, prompt("kubectl get contributions --since=1y", p) if not phone
               else prompt("kubectl get contribs", p), size=14 if phone else 15), 102

    def grid(ws, y0):
        out, last = "", -9
        for c, wk in enumerate(ws):
            x = 20 + c * step
            first = next((d for d in wk if d["date"].endswith("-01")), None)
            if first and c - last > 2:
                out += f'<text x="{x}" y="{y0 - 8}" fill="{p["mut"]}" font-size="11.5">{M[int(first["date"][5:7]) - 1]}</text>'
                last = c
            for r, d in enumerate(wk):
                out += (f'<rect x="{x:.1f}" y="{y0 + r * step:.1f}" width="{step - 3:.1f}" height="{step - 3:.1f}" rx="2.5" '
                        f'fill="{p["ramp"][d["level"]]}"><title>{d["date"]}: {d["count"]}</title></rect>')
        return out

    if phone:
        half = (len(weeks) + 1) // 2
        b += grid(weeks[:half], y)
        y += 7 * step + 30
        b += grid(weeks[half:], y)
    else:
        b += grid(weeks, y)
    y += 7 * step + 30
    bd = s["best_day"]
    st = [("contributions", n(s["total"])), ("longest streak", f"{s['streak']} days"),
          ("offline", f"{s['offline']} days (planned downtime)"),
          ("busiest day", f"{dt.date.fromisoformat(bd['date']):%b %d} · {bd['count']} (send help)")]
    for i, (k, v) in enumerate(st):
        if phone:
            sx, sy = 20, y + i * 23
        else:
            sx, sy = 20 + (i % 2) * 420, y + (i // 2) * 25
        b += seg(sx, sy, [(f"{k:<15}", p["pink"]), (v, p["fg"])], size=13.5 if phone else 14.5)
    y += (len(st) * 23 if phone else 50)
    h = int(y + 6)
    return svg(w, h, window(w, h, "riku@prod: ~/activity", p, b))


# ---------------------------------------------------------------- ascii avatar
RAMP = " .:-=+*#%@"


def ascii_art(p, mode, x0, y0, cols, size=6.4):
    from PIL import Image
    im = Image.open(ROOT / "assets" / "anya.png").convert("RGB")
    cw, lh = size * 0.6, size * 1.06
    rows = round(cols * cw / lh)
    im = im.resize((cols, rows), Image.LANCZOS)
    px = im.load()
    out = []
    for r in range(rows):
        y = y0 + r * lh
        spans, cur, xs, chars = [], None, [], ""
        for c in range(cols):
            R, G, B = px[c, r]
            lum = (0.299 * R + 0.587 * G + 0.114 * B) / 255
            k = lum
            ch = RAMP[min(len(RAMP) - 1, int(k * len(RAMP)))]
            if ch == " ":
                continue
            q = "#%02x%02x%02x" % tuple(min(255, (v // 12) * 12 + 6) for v in (R, G, B))
            if q != cur and chars:
                spans.append((xs, chars, cur))
                xs, chars = [], ""
            cur = q
            xs.append(f"{x0 + c * cw:.1f}")
            chars += ch
        if chars:
            spans.append((xs, chars, cur))
        body = "".join(f'<tspan x="{" ".join(a)}" fill="{col}">{esc(t)}</tspan>' for a, t, col in spans)
        out.append(f'<text y="{y:.1f}" font-size="{size}" font-weight="700">{body}</text>')
    tile = ""
    if mode == "light":
        tile = (f'<rect x="{x0 - 6}" y="{y0 - size - 5}" width="{cols * cw + 12:.1f}" height="{rows * lh + 12:.1f}" '
                f'rx="6" fill="#11161d"/>')
    return f'<g class="s" style="animation-delay:.25s">{tile}{"".join(out)}</g>', rows * lh


# ---------------------------------------------------------------- terminal
def terminal(p, mode, s, commits, phone=False):
    w = 420 if phone else 846
    fs = 13 if phone else 15
    lh = 21 if phone else 25
    b, y, d = "", 66, 0.0

    def line(parts, x=20, size=None, gap=None):
        nonlocal b, y, d
        b += seg(x, y, parts, size=size or fs, delay=d)
        y += gap or lh
        d += 0.12

    line(prompt("whoami", p))
    who = [("name", "Riku"), ("title", "Software Engineer III"), ("focus", "DevSecOps · Full-stack · AI tools"),
           ("stack", s["langs"] if not phone else "Python · TS · Dart · Rust"), ("infra", "Docker · CI/CD · Linux · nginx"),
           ("based", "Philippines (UTC+8)"), ("uptime", "on GitHub since Apr 2024"),
           ("status", "probably deploying")]
    if phone:
        art, ah = ascii_art(p, mode, 20, y - 6, 140, size=2.7)
        b += art
        y += ah + 8
        for k, v in who:
            line([(f"{k:<8}", p["pink"]), (v, p["fg"])])
    else:
        art, ah = ascii_art(p, mode, 22, y - 4, 104, size=4.2)
        b += art
        ty = y + 14
        for i, (k, v) in enumerate(who):
            b += seg(320, ty + i * 30, [(f"{k:<9}", p["pink"]), (v, p["fg"])], size=15, delay=0.3 + i * 0.08)
        y += max(ah, len(who) * 30) + 22
        d = 1.0
    y += 8
    line(prompt("git log --author=riku --since=2026 | stats", p) if not phone else prompt("git log | stats", p))
    st = [("commits", f"{n(s['commits'])} this year · {s['prs']} PRs merged"),
          ("night shift", f"{s['night']}% after 8 PM · peak hour {hour12(s['peak'])}"),
          ("favorite day", f"{s['day']}, unironically"),
          ("descriptive", f'{s["lazy"]} commits named "Update", "Up" or "Ud"'),
          ("yaml", f"docker-compose.yml edited {s['compose']}x. it's fine."),
          ("vite.config", f"{s['vite']} edits in 30 minutes. it's fine."), ]
    for k, v in st:
        if phone:
            line([(k, p["pink"])], gap=18)
            line([("  " + v, p["fg"])], size=12.5)
        else:
            line([(f"  {k:<14}", p["pink"]), (v, p["fg"])])
    y += 8
    line(prompt("./pentest --scope=authorized --report", p) if not phone else prompt("./pentest --report", p))
    findings = [("CRIT", p["red"], "admin panel at /admin, login admin:admin", "fixed"),
                ("HIGH", p["red"], "JWT signed with the secret 'secret'", "fixed"),
                ("MED", p["gold"], "CORS: * (we trust everyone here)", "fixed"),
                ("LOW", p["gold"], "stack trace leaks my sleep schedule", "wontfix"),
                ("INFO", p["mut"], "port 22 open. so is my calendar.", "accepted"),
                ("PASS", p["green"], "rules of engagement: signed before scan", "always")]
    for sev, c, msg, status in findings:
        if phone:
            line([(f"  [{sev:<4}] ", c), (status, p["mut"])], size=12, gap=17)
            line([("    " + msg, p["fg"])], size=12, gap=21)
        else:
            line([(f"  [{sev:<4}] ", c), (msg.ljust(56), p["fg"]), (status.rjust(10), p["mut"])], size=14)
    y += 8
    line(prompt("./healthcheck --prod", p))
    hc = [("api", "200 OK", p["green"]), ("tests", "passing (the ones that exist)", p["green"]),
          ("on-call", "me", p["gold"]), ("sleep", "scheduled maintenance", p["gold"]),
          ("coffee", "critical", p["red"])]
    for k, v, c in hc:
        line([("  ● ", c), (f"{k:<9}", p["mut"]), (v, p["fg"])], size=fs - (0.5 if phone else 0))
    y += 8
    line(prompt("sudo rm -rf bugs/", p))
    line([("  rm: cannot remove 'bugs/': promoted to features in v3", p["mut"])], size=fs - 1 if phone else fs)
    y += 6
    b += seg(20, y, prompt("", p), size=fs, delay=d)[:-7] + f'<tspan class="c" fill="{p["pink"]}">█</tspan></text>'
    h = int(y + 22)
    style = ".s{animation:r .3s ease-out both}@keyframes r{from{opacity:0}}.c{animation:b 1.1s steps(1) infinite}@keyframes b{50%{opacity:0}}"
    return svg(w, h, window(w, h, "riku@prod: ~ — zsh", p, b), style)


# ---------------------------------------------------------------- main
def main():
    if "--fetch" in sys.argv:
        fetch()
    total, days, commits = load()
    s = stats(total, days, commits)
    OUT.mkdir(exist_ok=True)
    for mode, p in THEME.items():
        (OUT / f"banner-{mode}.svg").write_text(banner(p, s), encoding="utf8")
        (OUT / f"graph-{mode}.svg").write_text(graph(p, s, days), encoding="utf8")
        (OUT / f"terminal-{mode}.svg").write_text(terminal(p, mode, s, commits), encoding="utf8")
        (OUT / f"banner-{mode}-phone.svg").write_text(banner(p, s, True), encoding="utf8")
        (OUT / f"graph-{mode}-phone.svg").write_text(graph(p, s, days, True), encoding="utf8")
        (OUT / f"terminal-{mode}-phone.svg").write_text(terminal(p, mode, s, commits, True), encoding="utf8")
        for pr in PROJECTS:
            (OUT / f"{pr['key']}-{mode}.svg").write_text(card(p, s, pr), encoding="utf8")
    print({k: v for k, v in s.items() if k not in ("repo", "best_day")})


if __name__ == "__main__":
    main()
