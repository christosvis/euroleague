"""The round recaps as an RSS feed, for feed readers."""
import datetime as dt
from email.utils import format_datetime
from xml.sax.saxutils import escape
from . import recap, store
from .clock import SITE

KEEP = 15              # newest rounds in the feed

def title(r):
    g = recap.headline([g for g in r["games"] if "hs" in g])
    return r["name"] + (f": {recap.sides(g)[0]} beat {recap.sides(g)[1]} {recap.score(g)}" if g else "")

def write(con, season, report):
    """The feed's XML. A round goes in once all its games are played, so an entry never changes afterwards."""
    home = SITE.split("%s")[0] + store.FOLDER[con.cup]; cup = store.CUPS[con.cup][1]; out = []
    for r in report["rounds"]:
        if not r["recap"] or sum("hs" in g for g in r["games"]) < r["total"]: continue
        text = [p for p in r["recap"] if p != recap.ahead(r)]; when = store.when(max(g["tip"] for g in r["games"])) + dt.timedelta(hours=3)
        out.append(f"<item><title>{escape(title(r))}</title><link>{home}#round-{r['n']}</link><guid isPermaLink=\"false\">{con.cup}{season}-round-{r['n']}</guid><pubDate>{format_datetime(when)}</pubDate><description>{escape(''.join(f'<p>{escape(p)}</p>' for p in text))}</description></item>")
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel><title>{cup} matchday</title><link>{home}</link><atom:link href="{home}feed.xml" rel="self" type="application/rss+xml"/><description>A short recap of every {cup} round.</description><language>en</language>' + "\n".join(out[::-1][:KEEP]) + "</channel></rss>\n"
