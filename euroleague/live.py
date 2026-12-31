"""The live page: what the browser cannot get from the live feed. Upcoming games, names, and the in-game win-chance model's three numbers.
Scores, plays and shots are read by the visitor's browser, straight from the API. See pages/live.html."""
import datetime as dt
from . import analyse, playoffs, store

BACK, AHEAD = 2, 21            # days of games to include. The page picks the right evening from the visitor's clock

def report(con, season):
    t = store.now(); every = [r for r in con.execute("select * from games where season=? and tip is not null order by tip,game", (season,))]; spare = playoffs.unneeded(every, con.cup, season)      # a series can end before its last games
    games = [r for r in every if r["game"] not in spare and -BACK <= (store.when(r["tip"]) - t) / dt.timedelta(days=1) <= AHEAD]
    later = min((r["tip"] for r in every if not r["played"] and r["game"] not in spare and r["tip"] > t.strftime("%Y-%m-%dT%H:%M:%SZ")), default=None)
    done = [r for r in con.execute("select g.* from games g where season=? and played=1 and exists(select 1 from events e where e.season=g.season and e.game=g.game)", (season,))]; ids = {r[0] for r in con.execute("select distinct player from box where season=?", (season,))}; who = store.names(con)
    return dict(code=f"{con.cup}{season}", coef=analyse.in_game(con, season, done) if len(done) >= 30 else None, later=later, names={p: n for p, n in who.items() if p in ids},
        games=[dict(id=r["game"], round=r["round"], tip=r["tip"], h=r["home"], a=r["away"], hn=r["home_name"], an=r["away_name"]) for r in games])
