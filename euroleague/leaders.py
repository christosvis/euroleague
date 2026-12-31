"""League leaders: the top players per game, in total and in one game, and the best shooters."""
from . import playoffs, players, store

TOP = 10
STATS = dict(pts="Points", pir="PIR", reb="Rebounds", ast="Assists", stl="Steals", blk="Blocks", m3="Threes made", mf="Free throws made", min="Minutes")
AIM = dict(m2=("a2", "Twos", 3), m3=("a3", "Threes", 2), mf=("af", "Free throws", 1.5))          # attempts per game of the club that a shooter needs

def top(S, k=TOP):
    """([[place, key, value]], how many more share the last value) of the k highest. Equal values share a place."""
    S = S[S > 0].sort_values(ascending=False, kind="stable"); place = S.rank(ascending=False, method="min").astype(int); more = int((S == S.iloc[k - 1]).sum() - (S[:k] == S.iloc[k - 1]).sum()) if len(S) > k else 0
    return [[int(place.iloc[i]), S.index[i], float(S.iloc[i])] for i in range(min(k, len(S)))], more

def report(con, season):
    B = players.lines(con, season); who = store.names(con); club = players.clubs(con, season)
    if not len(B): return dict(boards={}, aim=[], clubs={}, share=players.SHARE)
    P = B.groupby("player"); games = P.game.nunique(); last = P.team.last(); theirs = last.map(B.groupby("team").game.nunique()); reg = games >= theirs * players.SHARE; T = P[[*STATS, "m2", "a2", "a3", "af"]].sum()
    G = {g["game"]: g for g in con.execute("select game,round,tip,home,away from games where season=?", (season,))}; called = playoffs.rounds([dict(g) for g in con.execute("select phase,round from games where season=?", (season,))], con.cup, season)
    row = lambda place, p, v, *more: [place, p, who.get(p, p), last[p], v, *more]; boards = dict(mean=[], total=[], game=[])
    for k, name in STATS.items():
        a, more = top((T[k] / games)[reg]); boards["mean"].append(dict(name=name, rows=[row(i, p, round(v, 1), int(games[p])) for i, p, v in a], more=more))
        a, more = top(T[k]); boards["total"].append(dict(name=name, rows=[row(i, p, round(v), int(games[p])) for i, p, v in a], more=more))
        if k == "min": continue          # overtime decides that list
        a, more = top(B[k]); rows = []
        for i, n, v in a: b = B.loc[n]; g = G[b.game]; rows.append([i, b.player, who.get(b.player, b.player), b.team, round(v), g["away"] if g["home"] == b.team else g["home"], int(g["home"] == b.team), called[g["round"]]])
        boards["game"].append(dict(name=name, rows=rows, more=more))
    aim = []
    for m, (a, name, least) in AIM.items():
        ok = T[a] >= least * theirs; r, more = top((T[m] / T[a])[ok]); aim.append(dict(name=name, least=least, rows=[row(i, p, round(100 * v, 1), int(T[m][p]), int(T[a][p])) for i, p, v in r], more=more))
    return dict(boards=boards, aim=aim, clubs={t: club[t] for t in sorted(set(B.team))}, share=players.SHARE, count=int(reg.sum()))
