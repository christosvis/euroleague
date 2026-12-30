"""Turns data into pages. To add a page, write pages/<name>.html and a function here, then list it in PAGES."""
import json, os, pathlib
from . import store

ROOT = pathlib.Path(__file__).resolve().parent.parent
SITE = ROOT / "site"

def matchday(con, season):
    from . import analyse
    return analyse.report(con, season)

def shots(con, season):
    from . import shotmaps
    return shotmaps.report(con, season)

def scout(con, season):
    from . import scouting
    return scouting.report(con, season)

def lineups(con, season):
    from . import lineups
    return lineups.report(con, season)

def similar(con, season):
    from . import similar
    return similar.report(con, season)

def homecourt(con, season):
    from . import homecourt
    return homecourt.report(con, season)

# file in site/, name in the menu, template in pages/, function(con, season) -> dict
PAGES = [("index.html", "Matchday", "matchday.html", matchday),
         ("shots.html", "Shot maps", "shots.html", shots),
         ("scout.html", "Scouting", "scout.html", scout),
         ("lineups.html", "Lineups", "lineups.html", lineups),
         ("similar.html", "Similar players", "similar.html", similar)]
# Newest first: file, question, template, function, day published. The function's dict needs an "answer" of a few sentences.
ARTICLES = [("home-court.html", "Is home court worth less this season?", "home-court.html", homecourt, "2026-12-30")]
LIST = ("articles.html", "Articles", "articles.html")

def nav(current):
    here = LIST[0] if current in [a[0] for a in ARTICLES] else current      # inside an article, Articles is marked but still a way back
    links = [f'<a href="{"./" if f == "index.html" else f}"{"" if f != here else " aria-current=page" if f == current else " aria-current=true"}>{t}</a>' for f, t in [p[:2] for p in PAGES] + [LIST[:2]]]
    return "<nav>" + "".join(links) + "</nav>"

def write(file, template, data):
    html = (ROOT / "pages" / template).read_text(encoding="utf-8").replace("/*COURT*/", (ROOT / "pages" / "court.js").read_text(encoding="utf-8"))
    for mark in ("/*DATA*/null", "<!--NAV-->"):
        if html.count(mark) != 1: raise ValueError(f"pages/{template} needs exactly one {mark}")
    body = json.dumps(data, separators=(",", ":"), ensure_ascii=False, default=lambda x: round(float(x), 3)).replace("</", "<\\/")
    tmp = SITE / (file + ".tmp"); tmp.write_text(html.replace("<!--NAV-->", nav(file)).replace("/*DATA*/null", body), encoding="utf-8"); os.replace(tmp, SITE / file)
    print(f"Built site/{file}")

def build(con, season):
    SITE.mkdir(exist_ok=True); common = dict(built=store.now().isoformat(), missing=len(store.missing(con, season)),
        games=con.execute("select count(distinct game) from raw where season=?", (season,)).fetchone()[0]); listed = []
    for file, title, template, data, day in ARTICLES:
        d = data(con, season); write(file, template, common | d); listed.append(dict(file=file, title=title, answer=d["answer"], day=day))
    write(LIST[0], LIST[2], common | dict(articles=listed))
    for file, _, template, data in PAGES: write(file, template, common | data(con, season) | (dict(article=listed[0]) if file == "index.html" and listed else {}))
    loaded = [r[0] for r in con.execute("select distinct game from raw where season=? order by game", (season,))]
    (SITE / "loaded.json").write_text(json.dumps(dict(season=season, built=common["built"], games=loaded)), encoding="utf-8")     # for clock.py
