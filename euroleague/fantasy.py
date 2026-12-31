"""Fantasy picks: the ten players expected to have the best PIR in the next round, and how earlier picks did.
Picks are saved in the database at every build until the round starts, and never after. The site also publishes them in picks.json,
so the record survives if the database is lost. Rounds without saved picks are worked out afterwards, from what was known before them, and are marked as a test."""
import collections, gzip, json, sys, urllib.error
import numpy as np, pandas as pd
from sklearn.linear_model import Ridge
from . import store

NEED = (("Guard", 4), ("Forward", 4), ("Center", 2))
SHOWN = 10                 # players listed for each position
FIRST = 6                  # first round with enough games behind it
RECENT = 3                 # a player unused in this many team games is not a candidate
PULL = 50.0                # ridge penalty
AROUND = pd.Timedelta(days=4)          # games moved further than this from the rest of their round do not count for it
X = "shrunk avg last5 mavg m3 m1 away start home edge allow n".split()
SAVED = "https://christosvis.github.io/euroleague/%spicks.json"

def tables(con):
    con.executescript("""create table if not exists roster(season int, player text, team text, position text, active int, primary key(season,player,team));
        create table if not exists picks(season int, round int, starts text, made text, body text, primary key(season,round));""")

def refresh(con, season, get=store.fetch):
    """Positions and current clubs from the API, and any saved picks the live site has and we lack. Returns warnings."""
    tables(con); warn = []
    try:
        rows = [(season, "P" + p["person"]["code"].strip(), p["club"]["code"], p["positionName"], int(p["active"])) for p in get(store.api(con.cup, season, "people?personType=J&limit=1000"))["data"] if p.get("club") and p.get("positionName")]
        if rows:
            with con: con.execute("delete from roster where season=?", (season,)); con.executemany("insert or replace into roster values(?,?,?,?,?)", rows)
    except (RuntimeError, urllib.error.HTTPError, KeyError) as e: warn.append(f"no player positions this time: {e}")
    try: restore(con, get(SAVED % store.FOLDER[con.cup]))
    except urllib.error.HTTPError as e:
        if e.code != 404: warn.append(f"could not read the saved picks: {e}")
    except (RuntimeError, KeyError, TypeError) as e: warn.append(f"could not read the saved picks: {e}")
    return warn

def restore(con, saved):
    """Keep whichever version was made last before the round started."""
    for p in saved["picks"]:
        old = con.execute("select made from picks where season=? and round=?", (p["season"], p["round"])).fetchone()
        if store.when(p["made"]) < store.when(p["starts"]) and (not old or store.when(old["made"]) < store.when(p["made"])):
            with con: con.execute("insert or replace into picks values(?,?,?,?,?)", (p["season"], p["round"], p["starts"], p["made"], json.dumps(p["players"])))

def export(con):
    tables(con); return dict(picks=[dict(season=r["season"], round=r["round"], starts=r["starts"], made=r["made"], players=json.loads(r["body"])) for r in con.execute("select * from picks order by season,round")])

def boxes(con, first, last):
    """One row per player and game: minutes, PIR and whether they started. Listed players who did not play have no minutes."""
    G = {(g["season"], g["game"]): g for g in con.execute("select * from games where played=1 and season between ? and ?", (first, last))}; R = []
    for s, g, body in con.execute("select season,game,body from raw where part='Boxscore' and season between ? and ?", (first, last)):
        i = G.get((s, g))
        if i is None: continue
        d = i["home_pts"] - i["away_pts"]
        for t in json.loads(gzip.decompress(body))["Stats"]:
            for p in t["PlayersStats"]:
                m = p["Minutes"] or ""; tm = p["Team"].strip(); home = tm == i["home"]
                R.append((s, g, i["round"], pd.Timestamp(i["tip"]), tm, i["away"] if home else i["home"], int(home), p["Player_ID"].strip(), int(m.split(":")[0]) + int(m.split(":")[1]) / 60 if ":" in m else 0.0, p["Valuation"] or 0, int(p["IsStarter"] or 0), d if home else -d))
    B = pd.DataFrame(R, columns="season game round tip team opp home player min pir start margin".split()); B["tip"] = pd.to_datetime(B.tip, utc=True)
    return B.sort_values(["season", "tip", "game"]).reset_index(drop=True)

class Known:
    """What is known about players and teams in one season, up to some moment."""
    def __init__(s, before): s.before = before; s.hist = collections.defaultdict(list); s.form = collections.defaultdict(list); s.allow = collections.defaultdict(list); s.seen = collections.defaultdict(dict)
    def rows(s, team, opp, home):
        k = len(s.form[team]); f = lambda t: sum(s.form[t]) / (len(s.form[t]) + 6); edge = f(team) - f(opp); allow = (sum(s.allow[opp]) + 6 * 85) / (len(s.allow[opp]) + 6)
        for p, last in s.seen[team].items():
            if k - last > RECENT: continue
            h = s.hist[p]; n = len(h); q = [x[0] for x in h]; m = [x[1] for x in h]
            yield p, ((sum(q) + 4 * s.before.get(p, 6.0)) / (n + 4), np.mean(q), np.mean(q[-5:]), np.mean(m), np.mean(m[-3:]), m[-1], k - last, np.mean([x[2] for x in h[-5:]]), home, edge, allow, n)
    def add(s, game):
        """game: the box score rows of both teams."""
        for t, e in game.groupby("team"):
            s.form[t].append(e.margin.iloc[0]); s.allow[e.opp.iloc[0]].append(e.pir.sum()); k = len(s.form[t])
            for r in e[e["min"] > 0].itertuples(): s.hist[r.player].append((r.pir, r.min, r.start)); s.seen[t][r.player] = k - 1

def history(B, season):
    """Every candidate before every game, with what happened. Also what is known now."""
    out = []; now = Known({})
    for y, S in B.groupby("season"):
        last = B[(B.season == y - 1) & (B["min"] > 0)].groupby("player").pir.mean().to_dict(); K = Known(last)
        for (tip, g), d in S.groupby(["tip", "game"]):
            act = dict(zip(d.player, zip(d.pir, d["min"])))
            for t, e in d.groupby("team"): out += [(y, int(e["round"].iloc[0]), tip, t, e.opp.iloc[0], p, *act.get(p, (0, 0.0)), *x) for p, x in K.rows(t, e.opp.iloc[0], int(e.home.iloc[0]))]
            K.add(d)
        if y == season: now = K
    return pd.DataFrame(out, columns=["season", "round", "tip", "team", "opp", "player", "pir", "min", *X]), now

def predict(H, D, start):
    """PIR expected for the candidates D, learned from games before start."""
    q = H[H.tip < start]; mu, sd = q[X].mean(), q[X].std().replace(0, 1); return Ridge(PULL).fit((q[X] - mu) / sd, q.pir).predict((D[X] - mu) / sd)

def ten(D, by): return pd.concat([D[D.pos == p].sort_values([by, "player"], ascending=[False, True]).head(k) for p, k in NEED])

def windows(con, season):
    """{round: (start, [games])}, leaving out games moved far from the rest of their round."""
    g = pd.DataFrame([dict(r) for r in con.execute("select game,round,tip,played,home,away from games where season=? and phase='RS'", (season,))]); out = {}
    if not len(g): return out
    g["tip"] = pd.to_datetime(g.tip, utc=True, format="ISO8601")
    for n, d in g.groupby("round"): d = d[(d.tip - d.tip.sort_values().iloc[len(d) // 2]).abs() <= AROUND]; out[int(n)] = (d.tip.min(), d)
    return out

def report(con, season, t=None):
    tables(con); t = pd.Timestamp(t or store.now()); who = store.names(con); pos = {r["player"]: r["position"] for r in con.execute("select player,position from roster where season=? order by active", (season,))}; club = {(r["player"], r["team"]) for r in con.execute("select player,team from roster where season=? and active=1", (season,))}
    B = boxes(con, season - 3, season); W = windows(con, season); empty = dict(season=season, next=None, rounds=[])
    if not pos or not len(B): return empty
    H, now = history(B, season); S = H[H.season == season].assign(pos=lambda d: d.player.map(pos)); done = {(r.round, r.team, r.player): (r.pir, r.min) for r in B[B.season == season].itertuples()}; loaded = set(B[B.season == season].game)
    # ---------- the next round: made again at every build until it starts ----------
    ahead = [n for n, (s, _) in W.items() if s > t and n >= FIRST]; coming = None; everyone = {}
    if ahead:
        n = min(ahead, key=lambda k: W[k][0]); start, games = W[n]
        F = pd.DataFrame([(n, start, a, b, p, *x) for g in games.itertuples() for a, b, h in ((g.home, g.away, 1), (g.away, g.home, 0)) for p, x in now.rows(a, b, h) if (p, a) in club], columns=["round", "tip", "team", "opp", "player", *X])
        if len(F):
            F["pos"] = F.player.map(pos); F["exp"] = predict(H, F, start); everyone = {r.player: round(float(r.exp), 1) for r in F.itertuples()}
            top = pd.concat([F[F.pos == p].sort_values(["exp", "player"], ascending=[False, True]).head(SHOWN) for p, _ in NEED])
            body = [dict(id=r.player, team=r.team, opp=r.opp, home=int(r.home), pos=r.pos, exp=round(r.exp, 1), avg=round(r.avg, 1), last5=round(r.last5, 1), out=int(r.away)) for r in top.itertuples()]
            with con: con.execute("insert or replace into picks values(?,?,?,?,?)", (season, n, start.isoformat(), t.isoformat(), json.dumps(body)))
            coming = dict(n=n, start=start.isoformat(), players=[b | dict(name=who.get(b["id"], b["id"])) for b in body])
    # ---------- rounds that have started ----------
    saved = {r["round"]: r for r in con.execute("select * from picks where season=?", (season,))}; rounds = []; errors = []
    for n, (start, games) in sorted(W.items()):
        if start > t or n < FIRST or not set(games.game) & loaded: continue
        C = S[(S["round"] == n) & S.tip.between(start, start + 2 * AROUND)].copy(); real = n in saved; over = set(games.game) <= loaded; teams = set(B[(B.season == season) & B.game.isin(games.game)].team)
        fixtures = {a: (b, h) for g in games.itertuples() for a, b, h in ((g.home, g.away, 1), (g.away, g.home, 0))}
        if real: ours = pd.DataFrame(json.loads(saved[n]["body"])).rename(columns=dict(id="player")); ours = ten(ours, "exp")
        else:
            C["exp"] = predict(H, C, start); ours = ten(C, "exp"); errors.append(C[["exp", "avg", "pir"]])
        def show(d): return [dict(name=who.get(r.player, r.player), team=r.team, opp=fixtures[r.team][0], home=fixtures[r.team][1], pos=r.pos, exp=round(float(r.exp), 1) if hasattr(r, "exp") else None, pir=(int(done.get((n, r.team, r.player), (0, 0))[0]) if r.team in teams else None), min=round(done.get((n, r.team, r.player), (0, 0))[1])) for r in d.itertuples()]
        played = B[(B.season == season) & B.game.isin(games.game) & (B["min"] > 0)].assign(pos=lambda d: d.player.map(pos)); best, plain = ten(played, "pir"), ten(C, "avg"); score = lambda d: sum(x["pir"] or 0 for x in show(d))
        rounds.append(dict(n=n, start=start.isoformat(), real=real, made=saved[n]["made"] if real else None, over=over, ours=show(ours), best=show(best), total=[score(ours), score(plain), score(best)]))
    E = pd.concat(errors) if errors else None; picks = [x for r in rounds if r["over"] for x in r["ours"]]; full = [r for r in rounds if r["over"]]
    stats = dict(error=[float(((E[c] - E.pir) ** 2).mean() ** .5) for c in ("exp", "avg")] if E is not None else None, out=float(np.mean([x["min"] == 0 for x in picks])) if picks else None, range=[float(np.percentile([x["pir"] for x in picks], q)) for q in (10, 90)] if picks else None,
        mean=[float(np.mean([r["total"][i] for r in full])) for i in range(3)] if full else None, wins=int(sum(r["total"][0] > r["total"][1] for r in full)), rounds=len(full), real=sum(r["real"] for r in full))
    return empty | dict(everyone=everyone, next=coming, rounds=rounds, stats=stats, seasons=int(H.season.nunique()), teams=dict(con.execute("select home,home_name from games where season=?", (season,))))

if __name__ == "__main__":        # used by .github/workflows/past.yml: the same test with every season loaded
    from . import build
    con = store.connect(build.ROOT / "euroleague.db"); season = int(sys.argv[1]); print(refresh(con, season)); d = report(con, season)
    print("seasons learned from:", d.get("seasons")); print(json.dumps(d.get("stats")))
    for r in d["rounds"]: print(r["n"], "saved" if r["real"] else "test", "finished" if r["over"] else "unfinished", r["total"])
    for p in (d["next"] or dict(players=[]))["players"]: print(p["pos"], p["name"], p["team"], p["exp"], p["avg"])
