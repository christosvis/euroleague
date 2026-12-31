"""How strong is each group? Groups do not meet before the playoffs, so results alone cannot say. Clubs' past seasons can: a group full of clubs that did well before is probably stronger.

uv run python -m euroleague.groups 2026      tests this on every season since 2009-10, and says how even groups have been. Needs only results, which the database has for all seasons."""
import sys
import numpy as np
from . import analyse, store
from .moving import beside

BACK = 3               # seasons looked back
FADE = .5              # each season further back counts this much of the one after it
FIRST = 2009           # first season with two before it to look back on
UNSURE = 1.            # groups differ from what the past suggests by about this many points, judged by the games between groups

def ratings(con, season, phase=False):
    """{team: points better than the average team}, from one season's results. phase=True: the regular season only."""
    G = [dict(r) for r in con.execute(f"select * from games where season=? and played=1 {'and phase=' + repr('RS') if phase else ''}", (season,))]
    if not G: return {}
    T = sorted({g[s] for g in G for s in ("home", "away")}); return dict(zip(T, analyse.rate(G, T, analyse.usual_home(con, season))[0][:-1]))

def history(con, other, season, teams):
    """One row per club: played here before, how well, played in the Euroleague before, how well."""
    out = np.zeros((len(teams), 4))
    for j, c in enumerate((con, other)):
        if c is None: continue
        past = [(FADE ** b, ratings(c, season - 1 - b)) for b in range(BACK)]
        for i, t in enumerate(teams):
            v = [(w, r[t]) for w, r in past if t in r]
            if v: out[i, 2 * j] = 1; out[i, 2 * j + 1] = sum(w * x for w, x in v) / sum(w for w, _ in v)
    return out

def rows(con, other, season, groups=None):
    """(teams, groups, history, rating), the last two with each group's average taken out."""
    g = groups or dict(con.execute("select team,grp from groups where season=?", (season,))); r = ratings(con, season, True); T = sorted(t for t in r if t in g); H = history(con, other, season, T); y = np.array([r[t] for t in T]); G = np.array([g[t] for t in T]); X = H.copy()
    for x in set(G): m = G == x; X[m] -= X[m].mean(0); y[m] -= y[m].mean()
    return T, G, H, X, y

def fit(data):
    X, y = np.vstack([d[3] for d in data]), np.concatenate([d[4] for d in data]); R = np.diag([4., 40, 4, 40]) * .5; A = np.linalg.inv(X.T @ X + R); b = A @ X.T @ y; return b, A * np.mean((y - X @ b) ** 2)

def lean(con, season):
    """{group: points better than the average group, from its clubs' past seasons}. Zero when there is no past to learn from."""
    now = dict(con.execute("select team,grp from groups where season=?", (season,))); E = beside(con, "E"); D = [d for d in (rows(con, E, s) for s in range(FIRST, season)) if len(d[0])]
    if not now or len(D) < 5: return {g: 0. for g in now.values()}
    b, _ = fit(D); T = sorted(now); H = history(con, E, season, T); G = np.array([now[t] for t in T]); out = {g: float(H[G == g].mean(0) @ b) for g in sorted(set(G))}; m = np.mean(list(out.values())); return {str(g): v - m for g, v in out.items()}

def across(model, teams, groups, off):
    """The same ratings, comparable between groups. Teams of one group move together, so forecasts inside a group do not change."""
    w, cov, sd = model; k = len(teams); G = np.array([groups[t] for t in teams]); w, cov = w.copy(), cov.copy()
    w[:k] += [off[g] for g in G]; cov[:k, :k] += UNSURE ** 2 * (G[:, None] == G); return w, cov, sd

def test(con, E, last):
    """Forecasts of every game between groups, from the regular season alone and with what the past says about the groups."""
    S = range(FIRST, last + 1); D = {s: rows(con, E, s) for s in S}; out = []; ev = []
    for s in S:
        b, _ = fit([D[o] for o in S if o != s]); T, G, H, X, y = D[s]; grp = dict(zip(T, G)); off = {g: float(H[G == g].mean(0) @ b) for g in sorted(set(G))}; games = lambda q: [dict(r) for r in con.execute("select * from games where season=? and played=1 and " + q, (s,))]
        L = [g for g in games("phase!='RS'") if g["home"] in grp and g["away"] in grp and grp[g["home"]] != grp[g["away"]]]; ix = {t: i for i, t in enumerate(T)}; plain = analyse.rate(games("phase='RS'"), T, analyse.usual_home(con, s)); full = across(plain, T, grp, off)
        for g in L: out.append((s, g["home_pts"] > g["away_pts"], analyse.win_prob(*plain, ix, g), analyse.win_prob(*full, ix, g)))
        m = np.mean(list(off.values())); print(f"  {s}: past against present inside groups, correlation {np.corrcoef(X @ b, y)[0, 1]:.2f}. " + ", ".join(f"{g} {v - m:+.1f}" for g, v in off.items()) + f". {len(L)} games between groups")
        if not L: continue
        Z, P, gs = np.zeros((len(L), len(T) + 1)), np.zeros((len(L), len(off))), list(off)
        for i, g in enumerate(L): Z[i, ix[g["home"]]], Z[i, ix[g["away"]]], Z[i, -1] = 1, -1, g["phase"] != "FF"; P[i, gs.index(grp[g["home"]])], P[i, gs.index(grp[g["away"]])] = 1, -1
        ev.append((np.array([g["home_pts"] - g["away_pts"] for g in L]) - Z @ plain[0], P, P @ [off[g] for g in gs], plain[2] ** 2 * np.eye(len(L)) + Z @ plain[1] @ Z.T))
    return np.array(out, float), ev

def fits(ev, weight, spread):
    """Log-likelihood of the games between groups, if the past counts this much and groups differ from it by this many points."""
    t = 0
    for e, P, o, V in ev: C = V + spread ** 2 * P @ P.T; r = e - weight * o; t -= .5 * (np.linalg.slogdet(C)[1] + r @ np.linalg.solve(C, r))
    return t

if __name__ == "__main__":
    con = store.connect("eurocup.db", "U"); t, ev = test(con, store.connect("euroleague.db"), int(sys.argv[1]) if len(sys.argv) > 1 else 2026); won = t[:, 1]; zero = fits(ev, 0, 0)
    for n, k in (("all", t[:, 0] > 0), ("since 2016", t[:, 0] >= 2016)): a, b = ((t[k, i] - won[k]) ** 2 for i in (2, 3)); print(f"{n}: {k.sum()} games, error {a.mean():.4f} without the past, {b.mean():.4f} with it, change {(b - a).mean():+.4f} (±{1.96 * (b - a).std() / k.sum() ** .5:.4f})")
    print("log-likelihood against groups that are all equal; columns: groups differ from what the past says by 0 to 5 points"); [print(f"  past counts {w}:", *(f"{fits(ev, w, s) - zero:+.1f}" for s in range(6))) for w in (0, 1, 2)]
