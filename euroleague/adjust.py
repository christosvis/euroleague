"""How strong the players on court are, and what that says about a lineup's score. Not a ranking of players."""
import collections, sys
import numpy as np
from scipy import sparse
from . import analyse, store

PULL = 16              # strength of the pull to average, in games
PAST = 3               # seasons before this one that help to judge a player
KEPT = {}              # reading a season takes seconds, and several pages need it

def stretches(con, ys):
    """Play cut where the score stops being about the same ten players: [(season, game, home five, away five, seconds, home margin, home team, away team)]"""
    out = []; file = con.execute("pragma database_list").fetchone()[2]
    for y in ys:
        key = (file, y, con.execute("select count(*) from events where season=?", (y,)).fetchone()[0])
        if key not in KEPT or not file:
            L = []; prev = None
            for g, a, b, _, d, five in analyse.stints(con, y):
                k = (y, g["game"], frozenset(five[g["home"]]), frozenset(five[g["away"]]))
                if prev and tuple(prev[:4]) == k: prev[4] += b - a; prev[5] += d
                else: prev = [*k, b - a, d, g["home"], g["away"]]; L.append(prev)
            KEPT[key] = L
        out += KEPT[key]
    return out

def impact(L):
    """Adjusted plus-minus: each player's effect on the score per 40 minutes, given everyone else on court. ({player: (effect, standard error, minutes)}, home court)"""
    ids = {p: i for i, p in enumerate(sorted({p for x in L for p in x[2] | x[3]}))}; n = len(ids); r, c, v = [], [], []
    for i, x in enumerate(L):
        for five, s in ((x[2], 1), (x[3], -1)):
            for p in five: r.append(i); c.append(ids[p]); v.append(s)
        r.append(i); c.append(n); v.append(1)
    X = sparse.csr_matrix((v, (r, c)), shape=(len(L), n + 1)); s = np.array([max(x[4], 1) for x in L]) / 2400; d = np.array([x[5] for x in L], float)
    C = np.linalg.inv((X.T @ sparse.diags(s) @ X).toarray() + np.diag([PULL] * n + [1e-6])); w = C @ (X.T @ d); s2 = ((d - s * (X @ w)) ** 2).sum() / s.sum(); m = np.asarray(abs(X).T @ s).ravel() * 40
    return {p: (float(w[i]), float((C[i, i] * s2) ** .5), float(m[i])) for p, i in ids.items()}, float(w[n])

def faced(L, who, edge):
    """{(team, game, five): [seconds, margin, margin an average five would have had against those opponents in that place, margin the five's own players add]}"""
    out = collections.defaultdict(lambda: [0., 0., 0., 0.]); raw = lambda five: sum(who[p][0] for p in five if p in who)
    usual = sum(x[4] * (raw(x[2]) + raw(x[3])) for x in L) / max(2 * sum(x[4] for x in L), 1); add = lambda five: raw(five) - usual          # zero is the average five on court, not the average name on a list
    for _, g, h, a, sec, d, home, away in L:
        s = sec / 2400; H, A = add(h), add(a)
        for t, five, sign, opp, own in ((home, h, 1, A, H), (away, a, -1, H, A)):
            r = out[t, g, five]; r[0] += sec; r[1] += sign * d; r[2] += s * (sign * edge - opp); r[3] += s * own
    return out

def before(con, season): return [y for (y,) in con.execute("select distinct season from events where season between ? and ? order by 1", (season - PAST, season))]

def report(con, season):
    """What each five of this season was up against."""
    who, edge = impact(stretches(con, before(con, season))); return faced(stretches(con, [season]), who, edge)

def check(con, season, least=100, splits=4):
    """Learn from half the games and the seasons before, then look at the other half: which number says most about the same group there?"""
    ys = before(con, season); now = stretches(con, [season]); past = stretches(con, ys[:-1]); games = sorted({x[1] for x in now}); rng = np.random.default_rng(1); sums = []
    for k, side in [(k, set(rng.permutation(games)[:len(games) // 2].tolist())) for k in range(splits)]:
        half = lambda k: [x for x in now if (x[1] in side) == (k == 0)]; k = 0
        who, edge = impact(past + half(k)); blind, e2 = impact(past + half(1 - k)); T = {}
        for name, rows in (("a", faced(half(k), who, edge)), ("b", faced(half(1 - k), blind, e2))):
            for (t, g, five), r in rows.items():
                five = sorted(five); keys = [(p,) for p in five] + [(p, q) for i, p in enumerate(five) for q in five[i + 1:]]
                for q in keys: T.setdefault((t, q), {}).setdefault(name, np.zeros(4)); T[t, q][name] += r
        for (t, q), v in T.items():
            if len(v) == 2 and min(v["a"][0], v["b"][0]) >= 60 * least: a, b = (v[i][1:] / v[i][0] * 2400 for i in "ab"); sums.append((len(q), t, *a, *b))
    S = np.array([(x[0], *x[2:]) for x in sums]); team = np.array([x[1] for x in sums]); teams = np.unique(team)
    for size, label in ((1, "players"), (2, "pairs")):
        if len(teams) < 5 or (S[:, 0] == size).sum() < 20 * splits: print(f"  {season} {label}: too few with {least} minutes in both halves"); continue
        D = S[S[:, 0] == size]; tm = team[S[:, 0] == size]; at = {t: np.flatnonzero(tm == t) for t in teams}; a, b = D[:, 1:4], D[:, 4:]; goal = b[:, 0] - b[:, 1]
        P = {"as it happened": a[:, 0], "opponents and home court": a[:, 0] - a[:, 1], "their own players' numbers": a[:, 2], "half and half": (a[:, 0] - a[:, 1] + a[:, 2]) / 2}; c = lambda x, i: np.corrcoef(x[i], goal[i])[0, 1]
        draws = [np.concatenate([at[t] for t in rng.choice(teams, len(teams))]) for _ in range(400)]; base = np.array([c(P["as it happened"], i) for i in draws])
        print(f"  {season} {label}: {len(D) / splits:.0f} in each of {splits} random splits; the adjustment moves a number by {np.mean(abs(a[:, 1])):.1f} on average, {np.quantile(abs(a[:, 1]), .95):.1f} for one in twenty")
        for n, x in P.items(): q = np.quantile(np.array([c(x, i) for i in draws]) - base, [.025, .975]); print(f"    {n:28s} correlation with the other half {c(x, slice(None)):.2f}   (gain {q[0]:+.2f} to {q[1]:+.2f})")
        extra = np.corrcoef(a[:, 0] - a[:, 1] - a[:, 2], b[:, 0] - b[:, 1] - b[:, 2])[0, 1]; print(f"    left over after opponents and own players: correlation between halves {extra:.2f}")

if __name__ == "__main__":
    last = int(sys.argv[1]) if len(sys.argv) > 1 else 2026
    for cup, (file, name) in store.CUPS.items():
        con = store.connect(file, cup); print(name)
        for (y,) in con.execute("select distinct season from events where season<=? order by 1", (last,)).fetchall(): check(con, y)
