"""One page per player: every game, how the season compares, shots, teammates, similar players and the next game.
Shots, lineups, similar players and predictions come from the reports of the other pages, so a number is the same wherever it is shown."""
import gzip, json, sys
import numpy as np, pandas as pd
from . import analyse, store
from .moving import beside

PAST = 3              # earlier seasons in the season table
RANKED = 20           # a rank below this is not shown
SHARE = .5            # share of the club's games a player needs to be ranked
FIELDS = dict(pts="Points", m2="FieldGoalsMade2", a2="FieldGoalsAttempted2", m3="FieldGoalsMade3", a3="FieldGoalsAttempted3", mf="FreeThrowsMade", af="FreeThrowsAttempted", reb="TotalRebounds",
              ast="Assistances", stl="Steals", blk="BlocksFavour", to="Turnovers", pir="Valuation", pm="Plusminus", start="IsStarter")
SENT = "min pts m2 a2 m3 a3 mf af reb ast stl blk to pir pm start".split()          # the order the page reads
RANKS = "pts reb ast stl blk pir".split()
KEPT = {}             # reading a season takes a second, and both competitions need all of them

def lines(con, season):
    """One row per player and game they played in."""
    file = con.execute("pragma database_list").fetchone()[2]; n = con.execute("select count(*) from raw where season=? and part='Boxscore'", (season,)).fetchone()[0]; key = (file, con.cup, season, n)
    if key in KEPT and file: return KEPT[key]
    G = {g["game"]: g for g in con.execute("select * from games where season=? and played=1", (season,))}; R = []
    for g, body in con.execute("select game,body from raw where season=? and part='Boxscore'", (season,)):
        if g not in G: continue
        for t in json.loads(gzip.decompress(body))["Stats"]:
            for p in t["PlayersStats"]:
                m = p.get("Minutes") or ""
                if ":" not in m or m in ("00:00", "0:00"): continue
                a, b = m.split(":"); R.append(dict(game=g, tip=G[g]["tip"], round=G[g]["round"], team=p["Team"].strip(), player=p["Player_ID"].strip(), min=int(a) + int(b) / 60, **{k: int(p.get(v) or 0) for k, v in FIELDS.items()}))
    KEPT[key] = pd.DataFrame(R, columns=["game", "tip", "round", "team", "player", "min", *FIELDS]).sort_values(["tip", "game"]).reset_index(drop=True); return KEPT[key]

def listed(con, season):
    """[(player, name, club)] for everyone who has played this season, by name."""
    B = lines(con, season); who = store.names(con); club = clubs(con, season); last = B.groupby("player").team.last()
    return sorted(((p, who.get(p, p), club[t]) for p, t in last.items()), key=lambda r: (r[1], r[0]))

def clubs(con, season):
    out = {}
    for g in con.execute("select home,away,home_name,away_name from games where season=?", (season,)):
        for s in ("home", "away"): out[g[s]] = g[s + "_name"] or g[s]
    return out

def ranks(B):
    """{stat: {player: place}} for averages per game, among players in at least half of their club's games. Equal averages share a place."""
    games = B.groupby("player").game.nunique(); last = B.groupby("player").team.last(); need = last.map(B.groupby("team").game.nunique()) * SHARE
    A = B.groupby("player")[RANKS].mean()[games >= need]; return {k: A[k].rank(ascending=False, method="min").astype(int).to_dict() for k in RANKS}, len(A)

def seasons(con, season):
    """{player: [[competition, season, club, games, totals in the order of SENT without starts]]}, newest first, from both competitions."""
    out = {}
    for c in (con, beside(con, "U" if con.cup == "E" else "E")):
        if c is None: continue
        for (y,) in c.execute("select distinct season from raw where part='Boxscore' and season between ? and ? order by 1", (season - PAST, season)).fetchall():
            B = lines(c, y); name = clubs(c, y)
            for (p, t), d in B.groupby(["player", "team"], sort=False): out.setdefault(p, []).append([c.cup, y, name[t], len(d), *(round(float(v), 1) for v in d[SENT[:-1]].sum())])
    return {p: sorted(v, key=lambda r: (-r[1], r[0] != con.cup)) for p, v in out.items()}

def measure(r, noise):
    """[minutes, points difference per 100 possessions, the same against average opponents, luck] of summed rows from lineups.report. Same sums as the lineup page."""
    from .lineups import SIDE, margin, poss
    n = 1 + 2 * len(SIDE); p = poss(r[:n]); m = 100 * margin(r[:n])
    return [round(r[0] / 60), *([round(m / p, 1), round((m - r[n]) / p, 1), round(196 * noise / p ** .5)] if p > 0 else [None] * 3)]

def teammates(L, k=6):
    """{(team, player): dict} from lineups.report: the team with and without the player, and the teammates most often beside them. Same sums as the lineup page."""
    wide = L["wide"]; out = {}; show = lambda r: measure(r, L["noise"])
    for code, _, squad, flat in L["teams"]:
        A = np.array(flat, float).reshape(-1, wide); mask = A[:, 1].astype(np.int64); V = A[:, 2:]; on = [(mask >> i) & 1 == 1 for i in range(len(squad))]
        for i, (p, _) in enumerate(squad):
            mates = sorted(((V[on[i] & on[j], 0].sum(), j) for j in range(len(squad)) if j != i), reverse=True)[:k]
            out[code, p] = dict(on=show(V[on[i]].sum(0)), off=show(V[~on[i]].sum(0)), mates=[[*squad[j], *show(V[on[i] & on[j]].sum(0))] for s, j in mates if s >= 60 * L["least"]])
    return out

def alike(S, cup, season, k=5):
    """{player: [[id, name, club, season, competition, how close 0 to 2]]} from similar.report: the same list its page shows, each player once."""
    R = S["rows"]; out = {}
    if not R: return out
    Z = np.array([r[6] for r in R]) / 100 * np.array(S["weight"])
    for i, r in enumerate(R):
        if (r[8], r[2]) != (cup, season): continue
        d = np.sqrt(((Z - Z[i]) ** 2).sum(1)); seen = {r[0]}; best = []
        for j in np.argsort(d, kind="stable"):
            if R[j][0] in seen: continue
            seen.add(R[j][0]); best.append([*R[j][:2], R[j][3], R[j][2], R[j][8], None if S["own"] is None else int(d[j] > S["own"][0]) + int(d[j] > S["own"][1])])
            if len(best) == k: break
        out[r[0]] = best
    return out

def shots(M):
    """({player: [[round, opponent, where, what]]}, league totals by area) from shotmaps.report."""
    out = {}; league = [[0, 0] for _ in M["zones"]]
    for rnd, h, a, v in M["games"]:
        for i in range(0, len(v), 3):
            w = v[i + 1]; z = w >> 2; league[z][0] += 1; league[z][1] += (w & 1) * M["zones"][z][1]; out.setdefault(M["players"][v[i + 2]][0], []).append([rnd, M["teams"][a if w & 2 else h][0], v[i], w])
    return out, league

def report(con, season, M, L, S, F, forecast):
    """{player: data for their page}. M, L, S, F are the reports of the shot map, lineup, similar player and fantasy pages; forecast is {game: home team's chance}."""
    B = lines(con, season); who = store.names(con); name = clubs(con, season); place, many = ranks(B) if len(B) else ({k: {} for k in RANKS}, 0); past = seasons(con, season); pairs = teammates(L); near = alike(S, con.cup, season); shot, league = shots(M); extra = {p[0]: p[3] for p in M["players"]}
    games = {g["game"]: dict(g) for g in con.execute("select * from games where season=? order by tip,game", (season,))}; of = {}
    for g in games.values():
        for t in (g["home"], g["away"]): of.setdefault(t, []).append(g)
    pos, active = {}, set()
    if con.execute("select 1 from sqlite_master where name='roster'").fetchone():
        for r in con.execute("select player,team,position,active from roster where season=? order by active", (season,)): pos[r["player"]] = r["position"]; active |= {(r["player"], r["team"])} if r["active"] else set()
    loaded = set(B.game); expect = F.get("everyone") or {}; soon = (F.get("next") or {}).get("n"); out = {}
    def game(g, t):
        home = g["home"] == t; return [g["round"], g["away"] if home else g["home"], int(home), *((g["home_pts"], g["away_pts"]) if home else (g["away_pts"], g["home_pts"]))]
    for p, d in B.groupby("player", sort=False):
        t = d.team.iloc[-1]; first = d[d.team == t].tip.iloc[0]; mine = {r["game"]: r for r in d.to_dict("records")}
        rows = [(r["tip"], g, r["team"], r) for g, r in mine.items()] + [(g["tip"], g["game"], t, None) for g in of[t] if g["played"] and g["game"] in loaded and g["game"] not in mine and g["tip"] >= first]
        rows.sort(key=lambda r: (r[0], r[1])); log = [[*game(games[g], c), *([max(round(r[k], 1), .1) if k == "min" else r[k] for k in SENT] if r else [0])] for _, g, c, r in rows]; at = {(x[0], x[1]): i for i, x in enumerate(log)}
        missed = next((i for i, x in enumerate(reversed(log)) if x[5]), 0); here = not active or (p, t) in active; ahead = next((g for g in of[t] if not g["played"] and g["tip"]), None) if here else None
        out[p] = dict(id=p, name=who.get(p, p), team=t, club=name[t], pos=pos.get(p), here=here, missed=missed, log=log, rank={k: v[p] for k, v in place.items() if v.get(p, 99) <= RANKED}, ranked=many, past=past.get(p, []),
            shots=[[at[r, o], w, x] for r, o, w, x in shot.get(p, []) if (r, o) in at], extra=extra.get(p), league=league, zones=M["zones"], wide=M["wide"], step=M["step"], mates=pairs.get((t, p)), least=L["least"], alike=near.get(p, []),
            next=ahead and dict(n=ahead["round"], opp=name[ahead["away"] if ahead["home"] == t else ahead["home"]], home=int(ahead["home"] == t), neutral=ahead["neutral"] or 0, tip=ahead["tip"], exp=expect.get(p) if soon == ahead["round"] else None,
                win=None if ahead["game"] not in forecast else round(100 * (forecast[ahead["game"]] if ahead["home"] == t else 1 - forecast[ahead["game"]]))), names={c: name[c] for c in {x[1] for x in log}})
    return out

def check(con, season):
    """Do games and points agree with the stored box scores, and how many earlier seasons does each player have?"""
    for (y,) in con.execute("select distinct season from box where season between ? and ? order by 1", (season - PAST, season)).fetchall():
        a = lines(con, y).groupby("player").agg(n=("game", "size"), pts=("pts", "sum")); b = pd.read_sql("select player,count(*) n,sum(points) pts from box where season=? and seconds>0 group by player", con, params=(y,)).set_index("player"); a, b = a.align(b)
        print(f"{con.cup} {y}: {len(a)} players, {int(((a != b).any(axis=1)).sum())} differ from the box scores")
    past = seasons(con, season); now = set(lines(con, season).player); print("players by number of seasons shown:", pd.Series([len({r[1] for r in past[p]}) for p in now]).value_counts().sort_index().to_dict())
    print("also seen in the other competition:", sum(len({r[0] for r in past[p]}) > 1 for p in now))

if __name__ == "__main__":        # used by .github/workflows/past.yml
    for cup in "EU": check(store.connect(store.CUPS[cup][0], cup), int(sys.argv[1]) if len(sys.argv) > 1 else 2026)
