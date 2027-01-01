"""Turns data into pages. To add a page, write pages/<name>.html and a function here, then list it in PAGES."""
import functools, json, os, pathlib
from html import escape
from . import playoffs, store

ROOT = pathlib.Path(__file__).resolve().parent.parent
SITE = ROOT / "site"

@functools.lru_cache(maxsize=2)
def _report(con, season):        # two pages need it, and it takes seconds
    from . import analyse
    return analyse.report(con, season)

def matchday(con, season): return {k: v for k, v in _report(con, season).items() if k not in ("forecast", "coef")}

def beat(con, season):
    from . import beat
    return beat.report(con, season, _report(con, season)["forecast"]) | dict(codes={n: t for t, n in clubs(con, season).items()})

def live(con, season):
    from . import live
    return live.report(con, season, _report(con, season)) | dict(clubs=list(clubs(con, season)))

@functools.lru_cache(maxsize=2)
def shots(con, season):
    from . import shotmaps
    return shotmaps.report(con, season)

def leaders(con, season):
    from . import leaders
    return leaders.report(con, season)

def posters(con, season):
    from . import posters
    return posters.report(con, season)

@functools.lru_cache(maxsize=2)
def scout(con, season):
    from . import scouting
    return scouting.report(con, season)

@functools.lru_cache(maxsize=2)
def lineups(con, season):
    from . import lineups
    return lineups.report(con, season)

@functools.lru_cache(maxsize=2)
def similar(con, season):
    from . import similar
    return similar.report(con, season)

def carry(con, season):
    from . import moving
    return moving.carry(con, season)

def lift(con, season):
    from . import articles
    return articles.lift(con, season)

def feeds(con, season):
    from . import articles
    return articles.feeds(con, season)

def fouls(con, season):
    from . import articles
    return articles.fouls(con, season)

def tired(con, season):
    from . import articles
    return articles.tired(con, season)

def midrange(con, season):
    from . import articles
    return articles.midrange(con, season)

def timeouts(con, season):
    from . import articles
    return articles.timeouts(con, season)

def clutch(con, season):
    from . import articles
    return articles.clutch(con, season)

@functools.lru_cache(maxsize=2)
def _picks(con, season):
    from . import fantasy
    return fantasy.report(con, season)

def asked(con, season):
    from . import ask
    return ask.report(con, season, _report(con, season))

def picks(con, season): return {k: v for k, v in _picks(con, season).items() if k != "everyone"}       # predictions for all players are for their own pages

def homecourt(con, season):
    from . import homecourt
    return homecourt.report(con, season)

# file in site/, name in the menu, template in pages/, function(con, season) -> dict
PAGES = [("index.html", "Matchday", "matchday.html", matchday),
         ("live.html", "Live", "live.html", live),
         ("shots.html", "Shot maps", "shots.html", shots),
         ("scout.html", "Scouting", "scout.html", scout),
         ("lineups.html", "Lineups", "lineups.html", lineups),
         ("similar.html", "Similar players", "similar.html", similar),
         ("fantasy.html", "Fantasy", "fantasy.html", picks),
         ("beat.html", "Beat the model", "beat.html", beat),
         ("ask.html", "Ask", "ask.html", asked)]
# Built for both competitions too, but reached from the page named last instead of the menu.
INNER = [("posters.html", "Shot map posters", "posters.html", posters, "shots.html"), ("leaders.html", "Leaders", "leaders.html", leaders, "index.html")]
# Newest first: file, question, template, function, day published. The function's dict needs an "answer" of a few sentences.
ARTICLES = [("eurocup-form.html", "Does EuroCup form carry over?", "article.html", carry, "2026-12-30"),
            ("impact.html", "Which players make their team better?", "article.html", lift, "2026-12-30"),
            ("passing.html", "Who feeds whom?", "article.html", feeds, "2026-12-30"),
            ("foul-trouble.html", "Should a player in foul trouble sit?", "article.html", fouls, "2026-12-30"),
            ("rest.html", "Do tired teams fade?", "article.html", tired, "2026-12-30"),
            ("clutch.html", "Is anyone really clutch?", "article.html", clutch, "2026-12-30"),
            ("timeouts.html", "Do timeouts stop a run?", "article.html", timeouts, "2026-12-30"),
            ("mid-range.html", "Is the mid-range shot dying?", "article.html", midrange, "2026-12-30"),
            ("home-court.html", "Is home court worth less this season?", "home-court.html", homecourt, "2026-12-30")]
LIST = ("articles.html", "Articles", "articles.html")

FIND_CSS = "#seek{position:relative;max-width:420px}#seek label{display:block;font-size:14px;font-weight:600}#seek input{display:block;width:100%;font:600 16px Archivo,Arial,sans-serif;min-height:44px;border:2px solid currentColor;background:transparent;color:inherit;border-radius:4px;padding:0 10px;margin-top:4px}#seek input::placeholder{color:inherit;opacity:.75}#seekl{position:absolute;z-index:8;left:0;right:0;background:var(--bg);color:var(--ink);border-radius:0 0 4px 4px;box-shadow:0 6px 20px rgb(0 0 0/.3)}#seekl a{display:block;padding:8px 12px;min-height:44px;text-decoration:none;color:inherit;border-bottom:1px solid var(--line);line-height:1.4}#seekl a:hover,#seekl a:focus{background:var(--soft)}#seekl span{color:var(--mut);font-size:14px;margin-left:6px}#seeks{font-size:14px;min-height:0}"

def mentions(con, season, d):
    """[[page, name]] of the players and clubs of this season that an article names, longest first. Names shared by two players are left out."""
    from . import players as p
    text = json.dumps(d, ensure_ascii=False, default=str); known = [n for n in store.names(con).values()]; L = [[f"player-{i}.html", n] for i, n, _ in p.listed(con, season) if known.count(n) == 1] + [[f"team-{t}.html", n] for t, n in clubs(con, season).items()]
    return sorted((x for x in L if json.dumps(x[1], ensure_ascii=False)[1:-1] in text), key=lambda x: -len(x[1]))

def players(con, season, cups, common, logo):
    """A page for every player of the season, the list of them all, and players.js, which the search box reads."""
    from . import players as p
    from .moving import beside
    out = SITE / store.FOLDER[con.cup]; now = {q: beside(con, q) if q != con.cup else con for q in cups}; now = {q: c for q, c in now.items() if c}; ways = {q: up(con.cup, q) for q in now}
    names = [[*r, store.CUPS[q][1], ways[q]] for q in sorted(now, key=lambda q: q != con.cup) for r in p.listed(now[q], season)]
    teams = [[t, n, store.CUPS[q][1], ways[q]] for q in sorted(now, key=lambda q: q != con.cup) for t, n in sorted(clubs(now[q], season).items(), key=lambda x: x[1])]
    (out / "players.js").write_text("".join(f"window.{k}=" + json.dumps(v, separators=(",", ":"), ensure_ascii=False).replace("</", "<\\/") + ";" for k, v in (("PLAYERS", names), ("TEAMS", teams))), encoding="utf-8")
    for f in out.glob("player-*.html"): f.unlink()          # someone whose games were removed must not keep a page
    R = p.report(con, season, shots(con, season), lineups(con, season), similar(con, season), _picks(con, season), _report(con, season)["forecast"])
    for d in R.values():
        need = {d["team"], *d["names"]}; write(f"player-{d['id']}.html", "player.html", common | dict(season=season, cup=con.cup, ways=ways) | d, {k: v for k, v in logo.items() if k in need}, d["name"], con.cup, cups, quiet=True)
    squads = {}
    for d in sorted(R.values(), key=lambda d: -sum(g[5] for g in d["log"])): g = [x for x in d["log"] if x[5]]; squads.setdefault((d["club"], d["team"]), []).append([d["id"], d["name"], round(sum(x[6] for x in g) / len(g), 1)])
    write("players.html", "players.html", common | dict(count=len(R), clubs=[[t, n, l] for (n, t), l in sorted(squads.items())]), logo, cup=con.cup, cups=cups); print(f"Built {len(R)} player pages in site/{store.FOLDER[con.cup]}"); return R

def clubs(con, season):
    """{code: name} of the clubs with a page: those with a stored game this season."""
    from . import players as p
    name = p.clubs(con, season); return {t: name[t] for t in sorted(set(p.lines(con, season).team))}

def teams(con, season, cups, common, logo, P):
    """A page for every club and the list of them. P is what players() returned."""
    from . import teams as m
    for f in (SITE / store.FOLDER[con.cup]).glob("team-*.html"): f.unlink()
    R = m.report(con, season, _report(con, season), scout(con, season), shots(con, season), lineups(con, season), P)
    for d in R.values(): write(f"team-{d['id']}.html", "team.html", common | dict(season=season, cup=con.cup) | d, {k: v for k, v in logo.items() if k == d["id"] or k in d["names"]}, d["name"], con.cup, cups, quiet=True)
    rows = [[d["id"], d["name"], d["group"], d["place"], [g[3:5] for g in d["log"] if g[3] is not None], d["net"], *(d["odds"][-1][1:] if d["odds"] else [None, None]), next((g[1:3] + g[5:7] for g in d["log"] if g[3] is None), None)] for d in sorted(R.values(), key=lambda d: (d["group"] or "", d["place"]))]
    write("teams.html", "teams.html", common | dict(rows=rows, goals=_report(con, season)["goals"], over=next(iter(R.values()))["over"]), logo, cup=con.cup, cups=cups); print(f"Built {len(R)} team pages in site/{store.FOLDER[con.cup]}")

# Light or dark: a sun or a moon, whichever the press leads to. Follows the device until someone chooses otherwise, which is remembered in this browser.
# Going back to the device's own setting clears the choice. It sits in the menu so that it runs before the page is drawn.
THEME = """<button id="theme" class="theme" type="button"><svg class="sun" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4.5"/><path d="M12 1.5v3M12 19.5v3M1.5 12h3M19.5 12h3M4.6 4.6l2.1 2.1M17.3 17.3l2.1 2.1M4.6 19.4l2.1-2.1M17.3 6.7l2.1-2.1"/></svg><svg class="moon" viewBox="0 0 24 24" aria-hidden="true"><path d="M15 2.5A10 10 0 1 0 15 21.5A9.8 9.8 0 0 1 15 2.5Z"/></svg></button><script>
{const b=document.getElementById('theme'),r=document.documentElement,m=matchMedia('(prefers-color-scheme:dark)'),own=()=>m.matches?'dark':'light',now=()=>r.dataset.theme||own(),show=()=>{b.dataset.now=now();b.title=now()==='dark'?'Switch to light mode':'Switch to dark mode';b.setAttribute('aria-label',b.title)};let v='';try{v=localStorage.getItem('theme')}catch{}if(v==='light'||v==='dark')r.dataset.theme=v;show();m.addEventListener('change',show);
b.addEventListener('click',()=>{const t=now()==='dark'?'light':'dark',same=t===own();if(same)delete r.dataset.theme;else r.dataset.theme=t;show();try{same?localStorage.removeItem('theme'):localStorage.setItem('theme',t)}catch{}})}
</script>"""
THEME_CSS = ".theme{margin:0 -10px 0 auto;flex:none;width:44px;height:44px;min-height:0;padding:0;display:flex;align-items:center;justify-content:center;background:none;border:0;border-radius:4px;color:inherit;cursor:pointer}.theme:hover{background:var(--soft)}.theme svg{width:24px;height:24px;fill:none;stroke:currentColor;stroke-width:2.2;stroke-linecap:round}.theme .moon{fill:currentColor;stroke:none}.theme[data-now=dark] .moon,.theme[data-now=light] .sun{display:none}@media print{.theme{display:none!important}}"
CUPS_CSS = "nav{column-gap:clamp(12px,1.05vw,18px)}@media(max-width:700px){nav{column-gap:18px}}.cups{display:flex;gap:4px;align-items:center;margin-right:4px}.cups a,.cups a[aria-current]{min-height:32px;padding:0 10px;border:1px solid var(--mut);border-radius:4px;box-shadow:none;font-weight:600;font-size:14px}.cups a[aria-current]{background:var(--ink);color:var(--bg);border-color:var(--ink)}@media(max-width:700px){nav .cups{flex:1 0 calc(100% - 70px);min-height:52px;margin:0 0 -4px}nav .cups~*{order:2}nav .cups~.theme{order:1;align-self:center}nav .cups a,nav .cups a[aria-current]{min-height:40px;flex:1;justify-content:center}}@media print{.cups{display:none!important}}"

def up(cup, other):
    """The way from one competition's pages to the other's: "", "../" or "eurocup/"."""
    return "" if cup == other else "../" if cup != "E" else store.FOLDER[other]

def nav(current, cup="E", cups=("E",)):
    """The menu. With more than one competition built, it starts with a switch that stays on the same page where the other one has it."""
    here = LIST[0] if current in [a[0] for a in ARTICLES] else dict((p[0], p[4]) for p in INNER).get(current, current)      # inside an article, Articles is marked but still a way back
    current = "players.html" if current.startswith("player-") else "teams.html" if current.startswith("team-") else current          # the switch leads to the other competition's list: few players and no clubs are in both
    both = [p[0] for p in PAGES + INNER] + ["players.html", "teams.html"]; url = lambda c, f: ("../" if cup != "E" and c == "E" else "") + (store.FOLDER[c] if c != cup else "") + ("" if f == "index.html" else f) or "./"
    switch = '<div class="cups" role="group" aria-label="Competition">' + "".join(f'<a href="{url(c, current if current in both or c == "E" else "index.html")}"{" aria-current=true" if c == cup else ""}>{store.CUPS[c][1]}</a>' for c in cups) + "</div>" if len(cups) > 1 else ""
    links = [f'<a href="{url(cup if f in both else "E", f)}"{"" if f != here else " aria-current=page" if f == current else " aria-current=true"}>{t}</a>' for f, t in [p[:2] for p in PAGES] + [LIST[:2]]]
    return "<nav>" + switch + "".join(links) + THEME + "</nav>"

# Team logos: pages call logo(code or name) in front of a team's name. Clubs without one just get no picture.
LOGO_CSS = ".to{color:inherit;text-decoration:underline 1px color-mix(in srgb,currentColor 35%,transparent);text-underline-offset:3px}.to:hover{text-decoration-color:currentColor}@media print{.to{text-decoration:none}}.logo{height:1.25em;width:1.25em;object-fit:contain;vertical-align:-.28em;margin-right:.4em;display:inline-block;background:#fff;border-radius:4px;padding:1px;box-sizing:border-box}.gap .logo{margin-left:.25em}h1 .logo{height:1em;width:1em;vertical-align:-.14em;margin-right:.3em}"
LOGO_JS = "const LOGO=%s,logo=t=>LOGO[t]?`<img class=\"logo\" src=\"logos/${LOGO[t]}.png\" alt=\"\">`:'';"

def logos(con, season):
    """Write the logo files and return {code or name: code}."""
    out_dir = SITE / store.FOLDER[con.cup] / "logos"; out_dir.mkdir(parents=True, exist_ok=True); png = dict(con.execute("select team,png from logos")); out = {}
    for t, b in png.items(): (out_dir / f"{t}.png").write_bytes(b)
    for s in ("home", "away"):
        for t, n in con.execute(f"select distinct {s},{s}_name from games where season between ? and ? order by season", (season - 3, season)):
            if t in png: out[t] = out[n] = t
    return out

def away(con, cup, season):
    """{code or name: way to the picture} for the clubs of the other competition, whose build writes the files."""
    from .moving import beside
    o = beside(con, cup); return {k: f"../{up(con.cup, cup)}logos/{v}" for k, v in logos(o, season).items()} if o else {}

def write(file, template, data, logo={}, title="", cup="E", cups=("E",), quiet=False):
    html = (ROOT / "pages" / template).read_text(encoding="utf-8"); court = (ROOT / "pages" / "court.js").read_text(encoding="utf-8")
    html = html.replace("/*ASK*/", (ROOT / "pages" / "ask.js").read_text(encoding="utf-8")).replace("/*AI*/", (ROOT / "pages" / "ai.js").read_text(encoding="utf-8")).replace("/*COURT*/", court).replace("/*LINES*/", next(l for l in court.splitlines() if l.startswith("const lines=")))      # the whole shot-map kit, or only the lines of the court
    html = html.replace("/*LOGO*/", LOGO_JS % json.dumps(logo, ensure_ascii=False)).replace("</style>", LOGO_CSS + "\n</style>", 1) if "/*LOGO*/" in html else html
    if "/*FIND*/" in html: html = html.replace("/*FIND*/", (ROOT / "pages" / "find.js").read_text(encoding="utf-8")).replace("</style>", FIND_CSS + "\n</style>", 1)
    html = html.replace("<!--TITLE-->", escape(title)).replace("{{CUP}}", store.CUPS[cup][1]).replace("</style>", CUPS_CSS + THEME_CSS + "\n</style>", 1)
    for mark in ("/*DATA*/null", "<!--NAV-->"):
        if html.count(mark) != 1: raise ValueError(f"pages/{template} needs exactly one {mark}")
    body = json.dumps(data, separators=(",", ":"), ensure_ascii=False, default=lambda x: round(float(x), 3)).replace("</", "<\\/")
    out = SITE / store.FOLDER[cup] / file; tmp = out.with_suffix(".tmp"); tmp.write_text(html.replace("<!--NAV-->", nav(file, cup, cups)).replace("/*DATA*/null", body), encoding="utf-8"); os.replace(tmp, out)
    if not quiet: print(f"Built site/{store.FOLDER[cup]}{file}")

def build(con, season, cups=("E",)):
    """Write every page of con's competition. cups lists the competitions being built, for the switch. Articles are about the Euroleague only."""
    for f in (_report, _picks, shots, scout, lineups, similar): f.cache_clear()
    logo = logos(con, season); others = {k: v for c in cups if c != con.cup for k, v in away(con, c, season).items()}; common = dict(built=store.now().isoformat(), missing=len(store.missing(con, season)),
        games=con.execute("select count(distinct game) from raw where season=?", (season,)).fetchone()[0]); listed = []; out = SITE / store.FOLDER[con.cup]
    now = con.execute("select phase,round from games where season=? and played=1 order by round desc limit 1", (season,)).fetchone(); late = {n: x[0].lower() + x[1:] if not x.startswith("Final Four") else x for n, x in playoffs.rounds([dict(g) for g in con.execute("select phase,round from games where season=?", (season,))], con.cup, season).items() if not x.startswith("Round")}
    common |= dict(through=f"the {playoffs.AFTER[now['phase']]}" if now and now["phase"] in playoffs.NAMES else f"round {now['round'] if now else 0}", late=late)       # how other pages say how far the data goes
    if con.cup == "E":
        for file, title, template, data, day in ARTICLES:
            d = data(con, season); write(file, template, common | d | dict(links=mentions(con, season, d)), logo, title, cups=cups)
            if d.get("ready", True): listed.append(dict(file=file, title=title, answer=d["answer"], day=day))
        write(LIST[0], LIST[2], common | dict(articles=listed), cups=cups)
    for file, _, template, data in PAGES: write(file, template, common | data(con, season) | (dict(codes={n: t for t, n in clubs(con, season).items()}) if file == "index.html" else {}) | (dict(article=listed[0]) if file == "index.html" and listed else {}), others | logo if file == "similar.html" else logo, cup=con.cup, cups=cups)
    for file, _, template, data, _ in INNER: write(file, template, common | data(con, season), logo, cup=con.cup, cups=cups)
    teams(con, season, cups, common, logo, players(con, season, cups, common, logo))
    from . import fantasy, feed
    (out / "feed.xml").write_text(feed.write(con, season, _report(con, season)), encoding="utf-8")
    (out / "picks.json").write_text(json.dumps(fantasy.export(con), ensure_ascii=False), encoding="utf-8")     # the public record, and a spare copy for us
    loaded = [r[0] for r in con.execute("select distinct game from raw where season=? order by game", (season,))]
    (out / "loaded.json").write_text(json.dumps(dict(season=season, built=common["built"], games=loaded)), encoding="utf-8")     # for clock.py
