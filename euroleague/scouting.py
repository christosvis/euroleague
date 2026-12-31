"""One scouting sheet per team: how it plays, where it shoots from, who matters and who finishes games."""
import collections, gzip, json
import pandas as pd
from . import analyse, shotmaps
from .store import names, nice

CLOSE, LATE = 5, 2100      # close game: margin of 5 or less in the last 5 minutes or overtime
MIN_SHOTS = 60             # attempts before a player's shooting is judged
ROTATION = 10

STATS = dict(m2="FieldGoalsMade2", a2="FieldGoalsAttempted2", m3="FieldGoalsMade3", a3="FieldGoalsAttempted3", fm="FreeThrowsMade", fa="FreeThrowsAttempted",
             orb="OffensiveRebounds", drb="DefensiveRebounds", reb="TotalRebounds", ast="Assistances", to="Turnovers", pts="Points")

# key, name, is a high number good for the team with the ball
FACTORS = [("ppp", "Points per 100 possessions", 1), ("efg", "Shooting", 1), ("tov", "Turnovers", 0), ("orb", "Offensive rebounds", 1), ("ftr", "Free throws", 1)]

def official(con, season):
    """Team and player totals straight from the official box scores."""
    teams, players, coach = [], [], {}
    for game, body in con.execute("select r.game,r.body from raw r join games g using(season,game) where season=? and part='Boxscore' and g.played=1 order by g.tip", (season,)):
        for side in json.loads(gzip.decompress(body))["Stats"]:
            tm = side["PlayersStats"][0]["Team"].strip(); coach[tm] = nice(side["Coach"] or "")
            teams.append(dict(game=game, team=tm, **{k: side["totr"][v] or 0 for k, v in STATS.items()}))
            for p in side["PlayersStats"]:
                if ":" in (p["Minutes"] or ""):
                    m, s = p["Minutes"].split(":"); players.append(dict(game=game, team=tm, player=p["Player_ID"].strip(), sec=int(m) * 60 + int(s), **{k: p[v] or 0 for k, v in STATS.items()}))
    return pd.DataFrame(teams), pd.DataFrame(players), coach

def possessions(t): return t.a2 + t.a3 - t.orb + t.to + .44 * t.fa

def factors(t):
    """Rates from summed totals. t has one team's totals, the other side's with _o, and shared possessions."""
    fga = t.a2 + t.a3
    return dict(ppp=100 * t.pts / t.poss, efg=(t.m2 + 1.5 * t.m3) / fga, tov=t.to / t.poss, orb=t.orb / (t.orb + t.drb_o), ftr=t.fm / fga)

def team_rates(teams, minutes):
    """Every team with the ball ('off') and its opponents against it ('def'), plus pace and the league's own rates."""
    g = teams.merge(teams, on="game", suffixes=("", "_o")); g = g[g.team != g.team_o].copy()
    g["poss"] = (possessions(g) + possessions(g[[c + "_o" for c in STATS]].rename(columns=lambda c: c[:-2]))) / 2      # both teams get the same number, as in the game
    g["min"] = g.game.map(minutes); s = g.groupby("team").sum(numeric_only=True)
    flip = s.rename(columns=lambda c: c[:-2] if c.endswith("_o") else c + "_o" if c in STATS else c)
    off, dfn, league = pd.DataFrame(factors(s)), pd.DataFrame(factors(flip)), factors(s.sum())
    return off, dfn, 40 * s.poss / s["min"], league, 40 * s.poss.sum() / s["min"].sum()

def closing(con, season):
    """Seconds, margin and shots in close games: per (team, player), per team, and which games had any."""
    who, team = collections.defaultdict(lambda: [0, 0]), collections.defaultdict(lambda: [0, 0]); games = collections.defaultdict(set)
    for g, a, b, m, d, five in analyse.stints(con, season):
        if abs(m) > CLOSE or b < LATE: continue
        sec = b - max(a, LATE)
        for tm, ps in five.items():
            team[tm][0] += sec; team[tm][1] += d if tm == g["home"] else -d
            if sec: games[tm].add(g["game"])
            for p in ps: who[tm, p][0] += sec
    e = pd.DataFrame([(g, t, typ, tm, pl, h - a) for g, rows in analyse.plays(con, season).items() for _, t, typ, tm, pl, h, a in rows], columns="game t type team player m".split())
    e["before"] = e.groupby("game").m.shift(fill_value=0)
    for r in e[(e.t >= LATE) & (e.before.abs() <= CLOSE) & e.type.isin(["2FGM", "2FGA", "3FGM", "3FGA"])].itertuples(): who[r.team, r.player][1] += 1
    return who, team, games

PAST = 3               # earlier seasons on a sheet

def earlier(con, season):
    """{team: [[season, won, lost, difference, its rank, teams, scored, allowed, possessions, shooting, opponents' shooting], ...]}, this season first. All games, playoffs too."""
    out = collections.defaultdict(list)
    for (y,) in con.execute("select distinct season from events where season between ? and ? order by 1 desc", (season - PAST, season)).fetchall():
        teams, _, _ = official(con, y); minutes = {g: t / 60 for g, t in con.execute("select game,max(t) from events where season=? group by 1", (y,))}
        off, dfn, pace, _, _ = team_rates(teams, minutes); net = off.ppp - dfn.ppp; rank = net.rank(ascending=False, method="min"); won = collections.Counter()
        for g in con.execute("select * from games where season=? and played=1", (y,)):
            if g["game"] in minutes: h = g["home_pts"] > g["away_pts"]; won[g["home"], h] += 1; won[g["away"], not h] += 1
        for t in net.index: out[t].append([y, won[t, True], won[t, False], float(net[t]), int(rank[t]), len(net), float(off.ppp[t]), float(dfn.ppp[t]), float(pace[t]), float(off.efg[t]), float(dfn.efg[t])])
    return out

def report(con, season):
    maps = shotmaps.report(con, season); teams, players, coach = official(con, season); who = names(con)
    games = [dict(g) for g in con.execute("select * from games where season=? order by tip,game", (season,))]; info = {g["game"]: g for g in games}
    oc = analyse.on_court(con, season); minutes = (oc.groupby("game").gsec.first() / 60).to_dict()
    off, dfn, pace, league, lpace = team_rates(teams, minutes); net = off.ppp - dfn.ppp
    rank = lambda s, high=True: s.rank(ascending=not high, method="min").astype(int)
    ranks = {k: (rank(off[k], good), rank(dfn[k], not good)) for k, _, good in FACTORS}; net_rank, pace_rank = rank(net), rank(pace)
    tg = oc.groupby(["team", "game"]).agg(round=("round", "first"), gsec=("gsec", "first"), gd=("gd", "first")).reset_index()
    swing = {(r["team"], r["player"]): r["v"] for r in analyse.on_off(oc, tg, maps["round"], len(oc))}
    shots = analyse.shooting(con, season).groupby(["team", "player"]).extra.agg(["size", "sum"])
    who_close, team_close, close_games = closing(con, season); club = players.groupby("player").team.last(); out = {}; history = earlier(con, season)
    won = lambda g, t: (g["home_pts"] > g["away_pts"]) == (g["home"] == t)
    for t, _ in maps["teams"]:
        mine = [g for g in games if t in (g["home"], g["away"])]; done = [g for g in mine if g["game"] in set(teams.game)]; nxt = next((g for g in mine if not g["played"]), None)
        side = lambda g: dict(vs=g["away"] if g["home"] == t else g["home"], home=int(g["home"] == t), tip=g["tip"])
        recent = [g["game"] for g in done[-5:]]; p = players[(players.team == t) & (players.player.map(club) == t)]
        s = p.groupby("player").agg(gp=("game", "nunique"), **{k: (k, "sum") for k in ("sec", "pts", "reb", "ast", "m3", "a3")}); s["recent"] = p[p.game.isin(recent)].groupby("player").game.nunique()
        csec, cdiff = team_close[t]; squad = []
        for k, r in s.sort_values("sec", ascending=False).head(ROTATION).iterrows():
            n, extra = shots.loc[(t, k)] if (t, k) in shots.index else (0, 0)
            squad.append(dict(id=k, n=who[k], gp=int(r.gp), min=r.sec / r.gp / 60, pts=r.pts / r.gp, reb=r.reb / r.gp, ast=r.ast / r.gp, m3=int(r.m3), a3=int(r.a3), recent=int(r.fillna(0).recent),
                extra=float(extra) if n >= MIN_SHOTS else None, swing=swing.get((t, k))))
        last = sorted(((v, k[1]) for k, v in who_close.items() if k[0] == t and club.get(k[1]) == t), reverse=True)[:5]
        out[t] = dict(past=history[t], w=sum(won(g, t) for g in done), l=sum(not won(g, t) for g in done), coach=coach.get(t), net=net[t], net_rank=int(net_rank[t]), pace=pace[t], pace_rank=int(pace_rank[t]),
            off={k: [float(off[k][t]), int(ranks[k][0][t])] for k, _, _ in FACTORS}, dfn={k: [float(dfn[k][t]), int(ranks[k][1][t])] for k, _, _ in FACTORS},
            last=[side(g) | dict(us=g["home_pts"] if g["home"] == t else g["away_pts"], them=g["away_pts"] if g["home"] == t else g["home_pts"]) for g in done[-5:]][::-1], next=nxt and side(nxt), squad=squad,
            close=dict(games=len(close_games[t]), w=sum(won(info[g], t) for g in close_games[t]), min=csec / 60, diff=int(cdiff), who=[dict(id=k, n=who[k], min=v[0] / 60, share=v[0] / csec, shots=v[1]) for v, k in last] if csec else []))
    fixtures = [[g["home"], g["away"], g["tip"], *((g["home_pts"], g["away_pts"]) if g["played"] else ())] for g in games]
    return maps | dict(groups=bool(con.execute("select 1 from groups where season=?", (season,)).fetchone()), sheets=out, fixtures=fixtures, factors=[list(f) for f in FACTORS], league=league, lpace=lpace)
