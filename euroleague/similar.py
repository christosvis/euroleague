"""Which players play alike, in this season and earlier ones, in both competitions. Style only: where the shots come from and what a player does, not how well.

uv run python -m euroleague.similar 2026      checks the measure: does a player's own last season come out near the top? Prints only."""
import collections, sys
import numpy as np, pandas as pd
from . import analyse, moving, shotmaps, store

LEAST = 200           # minutes in a season before a player is compared
Z = [f"z{i}" for i in range(len(shotmaps.ZONES))]
OWN = {"2FGM": ["fga", "fgm"], "2FGA": ["fga"], "3FGM": ["fga", "fgm"], "3FGA": ["fga"], "FTM": ["fta"], "FTA": ["fta"], "O": ["orb"], "D": ["drb"], "TO": ["to"], "AS": ["ast"], "ST": ["stl"], "FV": ["blk"]}

# key, counted, out of. "on_" counts are the whole team's, "op_" the opponents', while the player is on court.
TRAITS = [("rim", "z0", "fga"), ("short", "z1", "fga"), ("mid", "z2", "fga"), ("corner", "z3", "fga"), ("three", "z4", "fga"),
          ("use", "used", "on_poss"), ("fed", "fed", "fgm"), ("ft", "fta", "fga"), ("ast", "ast", "mates_fgm"), ("to", "to", "used"),
          ("orb", "orb", "orb_chances"), ("drb", "drb", "drb_chances"), ("stl", "stl", "op_poss"), ("blk", "blk", "op_two")]

def totals(con, season, keep=lambda game: True):
    """One row per player: seconds, own counts and what both teams did while he was on court."""
    own = collections.defaultdict(collections.Counter); court = {}; games = collections.defaultdict(set); club = {}; last = None
    team = collections.defaultdict(collections.Counter)           # (game, five on court) -> counts, spread over its players at the end
    for g, _, typ, tm, pl, a, b, _, _, five in analyse.walk(con, season):
        if not keep(g["game"]): continue
        got = OWN.get(typ, ())
        if pl and tm in five:
            for k in got: own[pl][k] += 1
            club[pl] = tm; games[pl].add(g["game"])
        # An assist is credited after its basket; free throws can carry one too, and those are not counted as fed baskets.
        if typ == "AS" and last and last[0] == (g["game"], tm) and last[1] != pl: own[last[1]]["fed"] += 1; last = None
        elif typ in ("2FGM", "3FGM"): last = ((g["game"], tm), pl)
        elif typ in ("2FGA", "3FGA", "FTM", "FTA", "TO", "D", "O"): last = None
        if b > a or (got and tm in five):
            for t, ps in five.items():
                c = team[frozenset(ps)]; c["sec"] += b - a
                for k in got: c[("on_" if t == tm else "op_") + k] += 1
                if typ[:3] == "2FG": c[("on_" if t == tm else "op_") + "two"] += 1
    on = collections.defaultdict(collections.Counter)
    for ps, c in team.items():
        for p in ps: on[p].update(c)
    d = pd.DataFrame({p: {**own[p], **on[p]} for p in sorted(on)}).T.fillna(0)
    for k in set(sum(OWN.values(), [])) | {"two", "fed"}:
        for c in ((k, "on_" + k, "op_" + k) if k != "fed" else (k,)):
            if c not in d: d[c] = 0
    s = pd.read_sql("select game,player,value,x,y from shots where season=?", con, params=(season,)); s = s[s.game.map(keep)]
    zones = pd.crosstab(s.player, shotmaps.zone(s)).reindex(columns=range(len(Z)), fill_value=0).set_axis(Z, axis=1)
    d = d.join(zones).fillna(0)
    poss = lambda k: d[k + "fga"] - d[k + "orb"] + d[k + "to"] + .44 * d[k + "fta"]
    d["used"] = d.fga + .44 * d.fta + d.to; d["on_poss"] = d["op_poss"] = (poss("on_") + poss("op_")) / 2; d["mates_fgm"] = d.on_fgm - d.fgm
    d["orb_chances"] = d.on_orb + d.op_drb; d["drb_chances"] = d.on_drb + d.op_orb
    d["min"] = d.sec / 60; d["games"] = pd.Series({p: len(g) for p, g in games.items()}); d["team"] = pd.Series(club); d["season"] = season
    return d.rename_axis("player").reset_index()

def style(d):
    """Traits as standard scores. Each rate is first pulled toward the average, more when it rests on few chances."""
    out, rates = {}, {}
    for key, a, b in TRAITS:
        n = d[b].clip(lower=1).to_numpy(float); r = d[a].to_numpy(float) / n; m = d[a].sum() / d[b].sum()
        true = max(np.average((r - m) ** 2, weights=n) - m * (1 - m) * len(n) / n.sum(), 1e-6); k = m * (1 - m) / true       # spread left after luck
        s = (d[a] + k * m) / (n + k); rates[key] = r; out[key] = (s - s.mean()) / s.std()
    return pd.DataFrame(out).to_numpy(float), pd.DataFrame(rates)

KEPT = {}               # counting a season takes seconds, and the pages of both competitions need all of them

def load(con, test):
    """{(competition, season): (players over the minutes line, standard scores, rates)} for every season with play-by-play up to this one. Players are scored against their own season and competition."""
    out = {}; file = con.execute("pragma database_list").fetchone()[2]
    for s, n in con.execute("select season,count(*) from events where season<=? group by 1 order by 1", (test,)).fetchall():
        if (k := (file, con.cup, s, n)) not in KEPT or not file: d = totals(con, s); KEPT[k] = d[d["min"] >= LEAST].reset_index(drop=True)
        if len(KEPT[k]) > 1: out[con.cup, s] = (KEPT[k], *style(KEPT[k]))          # nobody has enough minutes in the first weeks of a season
    return out

def both(con, season):
    """load() for this competition and the other, names for all, and the other's database (None if it is not there)."""
    o = moving.beside(con, "U" if con.cup == "E" else "E"); return (load(con, season) | load(o, season), store.names(o) | store.names(con), o) if o else (load(con, season), store.names(con), None)

def next_to(S, cross=False):
    """Pairs of seasons that follow each other, in one competition or from one to the other."""
    return [(a, b) for a in S for b in S if b[1] == a[1] + 1 and (a[0] != b[0]) == cross]

def pairs(S, a, b):
    """Row numbers of the players in both seasons, with whether they stayed at the same club."""
    A, B = S[a][0], S[b][0]; at = {p: i for i, p in enumerate(A.player)}
    return [(at[p], j, A.team[at[p]] == B.team[j]) for j, p in enumerate(B.player) if p in at]

def own_rank(S, a, b, W):
    """Where a player's season a stands among everyone's season a, seen from his season b. W turns standard scores into distances."""
    k = pairs(S, a, b); D = (((S[b][1][[j for _, j, _ in k]] @ W)[:, None] - (S[a][1] @ W)[None]) ** 2).sum(2); i = np.array([i for i, _, _ in k])
    own = D[np.arange(len(k)), i]; return (D < own[:, None]).sum(1) + 1, np.array([s for _, _, s in k]), own ** .5

def learned(S, years, full):
    """Weights that shrink traits which wander from one season to the next for the same player."""
    d = np.vstack([S[b][1][j] - S[a][1][i] for a, b in years for i, j, _ in pairs(S, a, b)]); C = d.T @ d / len(d)
    if not full: C = np.diag(np.diag(C))
    else: C = .8 * C + .2 * np.diag(np.diag(C))
    v, U = np.linalg.eigh(C); return U / np.sqrt(v)

def check(con, test):
    S, _, _ = both(con, test); ys = sorted(S); years = next_to(S); n = len(TRAITS)
    for s in ys: print(f"  {s}: {len(S[s][0])} players with {LEAST}+ minutes; averages { {k: round(float(S[s][0][a].sum() / S[s][0][b].sum()), 3) for k, a, b in TRAITS} }")
    if len(ys) < 3: return print("Needs at least three seasons.")
    only = lambda keys: np.diag([float(k in keys) for k, _, _ in TRAITS]); shots = ("rim", "short", "mid", "corner", "three")
    print("Season to season, same player:", {k: round(float(np.corrcoef(*np.array([(S[a][1][i, t], S[b][1][j, t]) for a, b in years for i, j, _ in pairs(S, a, b)]).T)[0, 1]), 2) for t, (k, _, _) in enumerate(TRAITS)})
    for a, b in years:
        rest = [y for y in years if y != (a, b) and test not in (y[0][1], y[1][1])]; print(f"  {a} seen from {b}" + (" (the test)" if b[1] == test else ""))
        for name, W in (("all traits alike", np.eye(n)), ("steady traits count more", learned(S, rest, False)), ("and overlap removed", learned(S, rest, True)), ("shots only", only(shots)), ("all but shots", np.eye(n) - only(shots)), ("steals and turnovers out", np.eye(n) - only(("stl", "to")))):
            r, same, own = own_rank(S, a, b, W); m = len(S[a][0])
            print(f"    {name:26s} players {len(r)} of {m}: median rank {np.median(r):.0f}, first {np.mean(r == 1):.0%}, top ten {np.mean(r <= 10):.0%} (chance {10 / m:.0%}); same club {np.mean(r[same] <= 10):.0%}, moved {np.mean(r[~same] <= 10):.0%} of {(~same).sum()}")

    # Players who changed competition. Are they found better when scored against their own competition, or against everybody that season?
    P = {}
    for s in sorted({y for _, y in S}):
        k = [c for c in "EU" if (c, s) in S]; z = style(pd.concat([S[c, s][0] for c in k], ignore_index=True))[0]; at = 0
        for c in k: m = len(S[c, s][0]); P[c, s] = (S[c, s][0], z[at:at + m]); at += m
    W = learned(S, [y for y in years if test not in (y[0][1], y[1][1])], False); print("From one competition to the other, looking through everybody in either the season before")
    for name, Q in (("against their own competition", S), ("against both together", P)):
        r = []; m = []
        for a, b in next_to(S, True):
            at = {p: i for i, p in enumerate(Q[a][0].player)}; pool = np.vstack([Q[q][1] for q in Q if q[1] == a[1]]) @ W
            for j, p in enumerate(Q[b][0].player):
                if p in at: x = Q[b][1][j] @ W; r.append(1 + (((pool - x) ** 2).sum(1) < ((Q[a][1][at[p]] @ W - x) ** 2).sum()).sum()); m.append(len(pool))
        r = np.array(r); print(f"  {name:32s} {len(r)} moves: median rank {np.median(r):.0f} of about {np.mean(m):.0f}, first {np.mean(r == 1):.0%}, top ten {np.mean(r <= 10):.0%}, top twenty {np.mean(r <= 20):.0%}")

def report(con, season):
    from . import build            # it lists this page, so it cannot be imported above
    S, who, other = both(con, season); ys = [y for y in sorted(S, key=lambda y: (y[1], y[0])) if len(S[y][0])]; years = next_to({y: 0 for y in ys}); rows = []
    if len(ys) < 8: print(f"  CHECK: similar players has only {ys}; past seasons are missing from the database")
    W = learned(S, years, False) if years else np.eye(len(TRAITS)); weight = np.sqrt(np.diag(W @ W.T)); weight /= weight.mean(); own = np.concatenate([own_rank(S, a, b, np.diag(weight))[2] for a, b in years]) if years else None
    for y in ys:
        d, z, rates = S[y]; name = {}
        for g in (con if y[0] == con.cup else other).execute("select home,away,home_name,away_name from games where season=?", (y[1],)): name[g["home"]] = g["home_name"]; name[g["away"]] = g["away_name"]
        for i, p in enumerate(d.itertuples()): rows.append([p.player, who[p.player], y[1], name[p.team], round(p.min), int(p.games), [round(100 * float(v)) for v in z[i]], [round(1000 * float(v)) for v in rates.iloc[i]], y[0]])
    return dict(season=season, least=LEAST, cup=con.cup, cups={c: [store.CUPS[c][1], build.up(con.cup, c)] for c in 'EU' if c in {k for k, _ in ys}}, seasons=[[c, y] for c, y in ys], traits=[k for k, _, _ in TRAITS], weight=[round(float(w), 3) for w in weight], own=None if own is None else [round(float(q), 3) for q in np.quantile(own, [.5, .9])], rows=rows)

if __name__ == "__main__":
    check(store.connect("euroleague.db"), int(sys.argv[1]) if len(sys.argv) > 1 else 2026)
