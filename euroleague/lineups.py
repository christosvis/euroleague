"""What happened with every five on court, packed so the browser can answer "with him, without him"."""
import collections, gzip, json
import pandas as pd
from . import adjust, analyse, shotmaps
from .store import QUARTERS, names

LEAST = 100       # minutes before a group is judged
# Counts for one side, in the order the page reads them: attempts by shot area, then the rest.
SIDE = [f"z{i}" for i in range(len(shotmaps.ZONES))] + ["m2", "m3", "fm", "fa", "orb", "drb", "to"]
WHAT = {"2FGM": ["m2"], "3FGM": ["m3"], "FTM": ["fm", "fa"], "FTA": ["fa"], "O": ["orb"], "D": ["drb"], "TO": ["to"]}

def areas(con, season):
    """{(game, event number): shot area}. Joined on the play number both feeds carry; the tables only keep each feed's own order."""
    s = pd.read_sql("select game,seq,value,x,y from shots where season=? order by game,seq", con, params=(season,)); zone = dict(zip(zip(s.game, s.seq), shotmaps.zone(s))); out = {}; lost = 0
    body = lambda g, part: json.loads(gzip.decompress(con.execute("select body from raw where season=? and game=? and part=?", (season, g, part)).fetchone()[0]))
    for g in s.game.unique().tolist():
        plays = [r for q in QUARTERS for r in body(g, "PlaybyPlay").get(q) or []]; at = {r["NUMBEROFPLAY"]: i for i, r in enumerate(plays)}
        shots = [r for r in body(g, "Points")["Rows"] if r["ID_ACTION"].strip()[:3] in ("2FG", "3FG")]
        for i, r in enumerate(shots):
            k = at.get(r["NUM_ANOT"])
            if k is not None and plays[k]["PLAYER_ID"].strip() == r["ID_PLAYER"].strip(): out[g, k] = int(zone[g, i])
            else: lost += 1
    if lost: print(f"  CHECK: {lost} shots have no matching play; left out of the shot mix")
    return out

def tally(con, season):
    """{(team, game, five): [seconds, own counts..., opponents' counts...]}"""
    area = areas(con, season); at = {k: i for i, k in enumerate(SIDE)}; k = len(SIDE); rows = collections.defaultdict(lambda: [0] * (1 + 2 * k))
    for g, seq, typ, tm, _, a, b, _, _, five in analyse.walk(con, season):
        got = [at[w] for w in WHAT.get(typ, ())] if tm in five else []
        if (g["game"], seq) in area: got.append(area[g["game"], seq])
        if b == a and not got: continue
        for t, ps in five.items():
            r = rows[t, g["game"], frozenset(ps)]; r[0] += b - a
            for i in got: r[1 + i + (0 if t == tm else k)] += 1
    return rows

def poss(r):
    k = len(SIDE); one = lambda c: sum(c[:5]) - c[9] + c[11] + .44 * c[8]
    return (one(r[1:1 + k]) + one(r[1 + k:])) / 2

def margin(r):
    k = len(SIDE); pts = lambda c: 2 * c[5] + 3 * c[6] + c[7]
    return pts(r[1:1 + k]) - pts(r[1 + k:])

def report(con, season):
    rows = tally(con, season); against = adjust.report(con, season); who = names(con); name = {}
    for g in con.execute("select home,away,home_name,away_name from games where season=?", (season,)): name[g["home"]] = g["home_name"]; name[g["away"]] = g["away_name"]
    # How far luck moves a margin: its spread per possession between short stretches, home and away counted once each.
    noise = (sum(margin(r) ** 2 for r in rows.values()) / sum(poss(r) for r in rows.values())) ** .5
    sec = collections.Counter(); games = collections.defaultdict(dict); teams = {t: [] for t in sorted({k[0] for k in rows}, key=lambda t: name[t])}
    for (t, g, five), r in rows.items():
        for p in five: sec[t, p] += r[0]
        games[t].setdefault(g, len(games[t]))
    squad = {t: sorted((p for q, p in sec if q == t), key=lambda p: (-sec[t, p], p)) for t in teams}; bit = {(t, p): 1 << i for t in teams for i, p in enumerate(squad[t])}
    for (t, g, five), r in rows.items(): teams[t] += [games[t][g], sum(bit[t, p] for p in five), *r, *(round(100 * x) for x in against.get((t, g, five), (0, 0, 0, 0))[2:])]
    return dict(season=season, round=con.execute("select max(round) from games where season=? and played=1", (season,)).fetchone()[0], least=LEAST, noise=noise, zones=[z[0] for z in shotmaps.ZONES], seasons=len(adjust.before(con, season)), wide=5 + 2 * len(SIDE),
        teams=[[t, name[t], [[p, who[p]] for p in squad[t]], v] for t, v in teams.items()])
