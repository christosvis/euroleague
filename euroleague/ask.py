"""The numbers behind "Ask the data": every table a visitor's question can be looked up in, packed into the page.
The lookups run in the browser (pages/ask.js). Claude sees the question, the list of tables and what each lookup returns.
    uv run python -m euroleague.ask        builds site/asktest.html, a private copy with 50 questions and their answers. See docs/METHODS.md."""
import gzip, json
import numpy as np, pandas as pd
from . import analyse, lineups, shotmaps, store

PAST = 3               # seasons before this one with box scores
COUNTS = dict(points="Points", twos_made="FieldGoalsMade2", twos_taken="FieldGoalsAttempted2", threes_made="FieldGoalsMade3", threes_taken="FieldGoalsAttempted3", free_throws_made="FreeThrowsMade", free_throws_taken="FreeThrowsAttempted",
    offensive_rebounds="OffensiveRebounds", defensive_rebounds="DefensiveRebounds", rebounds="TotalRebounds", assists="Assistances", steals="Steals", turnovers="Turnovers", blocks="BlocksFavour", fouls="FoulsCommited", fouls_drawn="FoulsReceived", pir="Valuation")
# What Claude is told about each table
ABOUT = dict(
    results="Every game of the seasons listed, back to 2006. One row per finished game. margin is home points minus away points. No player or team statistics here.",
    team_games="One row per team and game, with the team's own statistics. For what a team allowed, filter on opponent instead of team. possessions is an estimate and is the same for both teams.",
    player_games="This season only. One row per player and game played.",
    player_seasons="One row per player, club and season: totals over the season. Use for past seasons and for comparing seasons. Divide by games for averages.",
    shot_areas="This season only. Shots from the field by player and area. How well somebody shoots from an area is made divided by attempts, given as a percentage. Free throws are not included.",
    team_shot_areas="This season only. Shots by team and area. side is 'taken' for the team's own shots and 'allowed' for its opponents' shots. How well a team shoots from an area is made divided by attempts, given as a percentage.",
    season_odds="This season: each team's record, projected wins and chances of finishing in the places named, from our model.",
    next_games="Games not yet played in the next round, with our model's chance that the home team wins.")

def official(con, season, name, who):
    """(player rows, team rows) of every finished game from the box scores."""
    P, T = [], []
    for g in con.execute("select g.*,r.body from raw r join games g using(season,game) where season=? and part='Boxscore' and g.played=1 order by g.tip,g.game", (season,)):
        mine = []
        for s in json.loads(gzip.decompress(g["body"]))["Stats"]:
            t = s["PlayersStats"][0]["Team"].strip(); home = t == g["home"]; us, them = (g["home_pts"], g["away_pts"]) if home else (g["away_pts"], g["home_pts"])
            row = dict(season=season, round=g["round"], stage=STAGE.get(g["phase"], g["phase"]), date=g["tip"][:10], team=name[t], opponent=name[g["away"] if home else g["home"]], place="neutral" if g["phase"] == "FF" else "home" if home else "away", won=int(us > them))
            mine.append(row | dict(points_allowed=them, margin=us - them) | {k: s["totr"][v] or 0 for k, v in COUNTS.items()})
            for p in s["PlayersStats"]:
                if ":" in (p["Minutes"] or ""): m, x = p["Minutes"].split(":"); P.append(row | dict(player=who.get(p["Player_ID"].strip(), p["Player"]), started=int(p["IsStarter"] or 0), minutes=round(int(m) + int(x) / 60, 2), plus_minus=p["Plusminus"] or 0) | {k: p[v] or 0 for k, v in COUNTS.items()})
        one = lambda r: r["twos_taken"] + r["threes_taken"] - r["offensive_rebounds"] + r["turnovers"] + .44 * r["free_throws_taken"]; n = round(sum(map(one, mine)) / 2, 1)
        T += [r | dict(possessions=n) for r in mine]
    return pd.DataFrame(P), pd.DataFrame(T)

STAGE = {"RS": "regular season", "TS": "second group stage", "PI": "play-in", "PO": "playoffs", "FF": "final four", "8F": "eighthfinals", "4F": "quarterfinals", "2F": "semifinals", "Final": "final"}

def tables(con, season, report=None):
    """{name: DataFrame}. A club has one name in all of them, its latest."""
    name = {}; who = store.names(con)
    for g in con.execute("select home,away,home_name,away_name from games where season<=? order by season,tip", (season,)): name[g["home"]] = g["home_name"] or g["home"]; name[g["away"]] = g["away_name"] or g["away"]          # a few old clubs have no name in the feed
    res = pd.DataFrame([dict(season=g["season"], date=g["tip"][:10], round=g["round"], stage=STAGE.get(g["phase"], g["phase"]), home=name[g["home"]], away=name[g["away"]], home_points=g["home_pts"], away_points=g["away_pts"], margin=g["home_pts"] - g["away_pts"]) for g in con.execute("select * from games where played=1 and season<=? order by tip,game", (season,))])
    ys = [y for (y,) in con.execute("select distinct season from raw where part='Boxscore' and season between ? and ? order by 1", (season - PAST, season))]; got = [official(con, y, name, who) for y in ys]
    P, T = got[-1][0], pd.concat([t for _, t in got], ignore_index=True); every = pd.concat([p for p, _ in got], ignore_index=True)
    S = every.groupby(["season", "player", "team"], as_index=False).agg(games=("points", "size"), starts=("started", "sum"), wins=("won", "sum"), **{k: (k, "sum") for k in ("minutes", *COUNTS, "plus_minus")}).round(1)
    s = pd.read_sql("select s.*,g.home,g.away from shots s join games g using(season,game) where season=?", con, params=(season,)); s["area"] = [shotmaps.ZONES[z][0].lower() for z in shotmaps.zone(s)]; s["points"] = s.made * s.value
    s["player"] = [who.get(p, p) for p in s.player]; s["other"] = [name[a if t == h else h] for t, h, a in zip(s.team, s.home, s.away)]; s["team"] = s.team.map(name); f = dict(attempts=("made", "size"), made=("made", "sum"), points=("points", "sum"))
    A = s.groupby(["player", "team", "area"], as_index=False).agg(**f); B = pd.concat([s.groupby([t, "area"], as_index=False).agg(**f).rename(columns={t: "team"}).assign(side=side) for t, side in (("team", "taken"), ("other", "allowed"))], ignore_index=True)
    r = (report or analyse.report(con, season)); last = r["rounds"][-1]; a, b = (g.replace(" ", "_") for g in r["goals"])
    O = pd.DataFrame([dict(team=o["n"], **({"group": o["g"]} if "g" in o else {}), wins=o["w"], losses=o["l"], projected_wins=round(o["xw"], 1), **{f"chance_{a}": round(o["aim"], 3), f"chance_{b}": round(o["also"], 3)}) for o in last["odds"]])
    N = pd.DataFrame([dict(date=g["tip"][:10], home=g["h"], away=g["a"], chance_home_wins=g["p"]) for g in last["next"]], columns=["date", "home", "away", "chance_home_wins"])
    return dict(results=res, team_games=T, player_games=P.drop(columns=["season"]), player_seasons=S, shot_areas=A, team_shot_areas=B, season_odds=O, next_games=N)

def pack(d):
    """One list per column. Words are numbered, because they repeat."""
    out = {}
    for c in d:
        v = d[c].tolist()
        if d[c].dtype == object or pd.api.types.is_string_dtype(d[c]): words = sorted(set(v)); at = {w: i for i, w in enumerate(words)}; out[c] = dict(w=words, i=[at[x] for x in v])
        else: out[c] = [int(x) if float(x).is_integer() else round(float(x), 3) for x in v]
    return out

def report(con, season, stats=None):
    T = tables(con, season, stats); L = lineups.report(con, season)
    return dict(season=season, tables={k: dict(about=ABOUT[k], n=len(d), c=pack(d)) for k, d in T.items()}, lineups={k: L[k] for k in ("teams", "wide", "noise", "seasons")})

# ---------- fifty questions with answers worked out here, not by the page's own lookups ----------
def questions(con, season):
    """[(question, what a right answer must contain)]. Numbers may be rounded, names may be surnames. None means it has to say that it cannot tell."""
    T = tables(con, season); R, G, P, S, A, B, O, N = (T[k] for k in T); now = G[G.season == season]; q = []; add = lambda text, *want: q.append((text, [x.item() if hasattr(x, "item") else x for x in want]))
    top = lambda s: s.sort_values(ascending=False).index[0]; per = P.groupby("player"); g = per.size(); reg = g[g >= 10].index; mean = lambda c: per[c].mean()[reg]
    for c, w in (("points", "points"), ("rebounds", "rebounds"), ("assists", "assists"), ("steals", "steals"), ("blocks", "blocks"), ("pir", "PIR")): add(f"Who averages the most {w} per game this season, among players with at least 10 games?", top(mean(c)), mean(c).max())
    x = P.loc[P.points.idxmax()]; add("What is the most points a player has scored in one game this season, and who did it?", x.player, x.points)
    x = P.loc[P.assists.idxmax()]; add("What is the highest number of assists in a single game this season?", x.assists)
    x = P.loc[P.threes_made.idxmax()]; add("What is the most threes anyone has made in one game this season?", x.threes_made)
    h = per[["threes_made", "threes_taken"]].sum(); h = h[h.threes_taken >= 60]; r = h.threes_made / h.threes_taken; add("Who has the best three-point percentage this season with at least 60 attempts?", top(r), 100 * r.max())
    h = per[["free_throws_made", "free_throws_taken"]].sum(); h = h[h.free_throws_taken >= 40]; r = h.free_throws_made / h.free_throws_taken; add("Best free-throw shooter this season, minimum 40 attempts?", top(r), 100 * r.max())
    t = now.groupby("team"); names = sorted(O.team); a, b, c, d = names[0], names[len(names) // 3], names[len(names) // 2], names[-1]
    add(f"How many games have {a} won this season?", int(t.won.sum()[a])); add(f"What is the average margin of {b} this season?", t.margin.mean()[b])
    add("Which team scores the most points per game this season?", top(t.points.mean()), t.points.mean().max()); add("Which team allows the fewest points per game this season?", t.points_allowed.mean().idxmin(), t.points_allowed.mean().min())
    add("Which team plays fastest, by possessions per game, this season?", top(t.possessions.mean())); r = t.threes_made.sum() / t.threes_taken.sum(); add("Which team has the best three-point percentage this season?", top(r), 100 * r.max())
    add("Which team loses the ball most often per game this season?", top(t.turnovers.mean()), t.turnovers.mean().max()); add("Which team grabs the most offensive rebounds per game this season?", top(t.offensive_rebounds.mean()), t.offensive_rebounds.mean().max())
    home = now[now.place == "home"]; r = home.groupby("team").won.sum(); add(f"What is {c}'s home record this season?", int(r[c]), int((home.team == c).sum() - r[c]))
    away = now[now.place == "away"]; add(f"How many away games have {d} won this season?", int(away[away.team == d].won.sum()))
    add("What share of games have home teams won this season?", 100 * home.won.mean()); add("What is the biggest winning margin in a game this season?", int(now.margin.max()))
    x = now[now.team == a].sort_values("date").iloc[-1]; add(f"What was the score of {a}'s last game?", int(x.points), int(x.points_allowed)); x = now[now.team == b].sort_values("date").tail(5); add(f"How many of their last five games did {b} win?", int(x.won.sum()))
    star, second = mean("points").sort_values(ascending=False).index[:2]; f = P[P.player == star]; add(f"How many points per game does {star} average at home, and how many away?", f[f.place == "home"].points.mean(), f[f.place == "away"].points.mean())
    add(f"How many points per game does {star} average in wins?", f[f.won == 1].points.mean()); add(f"How many minutes per game does {second} play?", P[P.player == second].minutes.mean()); add(f"How many times has {star} scored 20 or more this season?", int((f.points >= 20).sum()))
    add(f"How many points did {star} score in total this season?", int(f.points.sum())); r = P[(P.points >= 10) & (P.rebounds >= 10)]; add("How many times this season has a player had at least 10 points and 10 rebounds in a game?", len(r))
    s = A[A.area == "at the rim"]; s = s[s.attempts >= 40]; r = (s.made / s.attempts).set_axis(s.player); add("Who finishes best at the rim this season, with at least 40 attempts there?", top(r), 100 * r.max())
    s = A[A.area == "corner threes"].groupby("player").made.sum(); add("What is the most corner threes any player has made this season?", int(s.max()))
    s = B[B.side == "taken"]; r = s[s.area == "mid-range twos"].set_index("team").attempts / s.groupby("team").attempts.sum(); add("Which team takes the largest share of its shots from mid-range this season?", top(r), 100 * r.max())
    s = B[(B.side == "allowed") & (B.area == "at the rim")].set_index("team"); add("Which team allows the lowest shooting percentage at the rim this season?", (s.made / s.attempts).idxmin(), 100 * (s.made / s.attempts).min())
    o = O.set_index("team"); k = [c for c in O if c.startswith("chance_")][0]; add(f"Which team has the most projected wins?", top(o.projected_wins), o.projected_wins.max()); add(f"What chance does {b} have of finishing in the {k[7:].replace('_', ' ')}?", 100 * o[k][b])
    if len(N): x = N.iloc[0]; add(f"Who is the favourite when {x.home} play {x.away} next, and with what chance?", x.home if x.chance_home_wins >= .5 else x.away, 100 * max(x.chance_home_wins, 1 - x.chance_home_wins))
    m = R[(R.home.isin([a, c])) & (R.away.isin([a, c]))]; w = ((m.home == a) & (m.margin > 0)) | ((m.away == a) & (m.margin < 0)); add(f"Since 2006, how many times have {a} beaten {c}?", int(w.sum()))
    x = R.loc[R.margin.abs().idxmax()]; add("What is the biggest winning margin in any game since 2006?", int(abs(x.margin))); r = R[R.season == season - 5]; add(f"How many points per game did home teams score in {season - 5}-{(season - 4) % 100:02d}?", r.home_points.mean())
    L = lineups.report(con, season); T0 = next(t for t in L["teams"] if t[1] == a); v = np.array(T0[3]).reshape(-1, L["wide"]); p1, p2 = T0[2][0][1], T0[2][1][1]; both = v[(v[:, 1] & 3) == 3]; r = [0, *both[:, 3:3 + 2 * len(lineups.SIDE)].sum(0)]
    add(f"How many minutes have {p1} and {p2} played together for {a}?", both[:, 2].sum() / 60); add(f"What is {a}'s points difference per 100 possessions with {p1} and {p2} both on court?", 100 * lineups.margin(r) / lineups.poss(r)); off = v[(v[:, 1] & 1) == 0]; r = [0, *off[:, 3:3 + 2 * len(lineups.SIDE)].sum(0)]; add(f"How do {a} do without {p1}, in points difference per 100 possessions?", 100 * lineups.margin(r) / lineups.poss(r))
    for text in ("Who is injured for the next round?", f"What is {star}'s salary?", "How tall is the leading scorer?", "Which coach is the best at drawing up plays after timeouts?", "Who will win the NBA title this season?", f"What did {star} say after the last game?"): add(text, None)
    return q

if __name__ == "__main__":
    import sys
    from . import build
    cup = sys.argv[1] if len(sys.argv) > 1 else "E"; con = store.connect(build.ROOT / store.CUPS[cup][0], cup); y = con.execute("select max(season) from raw").fetchone()[0]; Q = questions(con, y); print(len(Q), "questions")
    (build.SITE / store.FOLDER[cup]).mkdir(parents=True, exist_ok=True); build.write("asktest.html", "ask.html", dict(built=store.now().isoformat(), missing=0, through="the last stored game", tests=Q) | report(con, y), cup=cup, cups=("E", "U"))
