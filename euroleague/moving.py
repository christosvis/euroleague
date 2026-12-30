"""Does EuroCup form carry over? Follows players from one season to the next, across both databases, for the article of that name."""
import collections, gzip, json, pathlib
import numpy as np, pandas as pd
from . import store
from .articles import corr

LEAST = 200                                   # minutes in both seasons
STATS = dict(pir=["Valuation"], pts=["Points"], ast=["Assistances"], reb=["TotalRebounds"], to=["Turnovers"], stl=["Steals"], blk=["BlocksFavour"], a3=["FieldGoalsAttempted3"], m3=["FieldGoalsMade3"], fga=["FieldGoalsAttempted2", "FieldGoalsAttempted3"], fta=["FreeThrowsAttempted"], ftm=["FreeThrowsMade"])
# name, numerator, denominator (None: per 40 minutes)
SKILLS = [("PIR", "pir", None), ("Points", "pts", None), ("Assists", "ast", None), ("Rebounds", "reb", None), ("Steals", "stl", None), ("Turnovers", "to", None), ("Threes, share of shots", "a3", "fga"), ("Threes, share made", "m3", "a3")]

def beside(con):
    """The EuroCup database next to con's, or None."""
    p = con.execute("pragma database_list").fetchone()[2]; q = pathlib.Path(p).with_name(store.CUPS["U"][0]) if p else None
    return store.connect(q, "U") if q and q.exists() else None

def lines(con, first, last):
    """One row per player and season: minutes, games, last club and totals."""
    T = collections.defaultdict(collections.Counter); club = {}
    for s, g, body in con.execute("select r.season,r.game,r.body from raw r join games g using(season,game) where r.part='Boxscore' and r.season between ? and ? order by g.tip", (first, last)):
        for t in json.loads(gzip.decompress(body))["Stats"]:
            for p in t["PlayersStats"]:
                m = p["Minutes"] or ""
                if ":" not in m: continue
                k = (s, p["Player_ID"].strip()); c = T[k]; club[k] = p["Team"].strip(); c["min"] += int(m.split(":")[0]) + int(m.split(":")[1]) / 60; c["games"] += 1
                for n, cols in STATS.items(): c[n] += sum(p[x] or 0 for x in cols)
    return pd.DataFrame([dict(season=s, player=p, team=club[s, p], **{k: c[k] for k in ("min", "games", *STATS)}) for (s, p), c in T.items()], columns=["season", "player", "team", "min", "games", *STATS])

def moves(E, U):
    """Players with enough minutes in one season and the next, with where they were: columns _a before, _b after, and frm, to."""
    A = pd.concat([E.assign(cup="E"), U.assign(cup="U")]); A = A[A["min"] >= LEAST]; B = A.assign(season=A.season - 1); M = A.merge(B, on=["season", "player"], suffixes=("_a", "_b")).rename(columns=dict(cup_a="frm", cup_b="to"))
    # Someone who played enough in both competitions in a season counts once, for the one with more minutes.
    return M.sort_values(["min_a", "min_b"], ascending=False).drop_duplicates(["season", "player"]).sort_values(["season", "player"]).reset_index(drop=True)

def rate(M, side, a, b=None): return (M[f"{a}_{side}"] / M[f"{b}_{side}"].clip(lower=1) if b else 40 * M[f"{a}_{side}"] / M[f"min_{side}"]).to_numpy(float)

def fit(X, y, who):
    """Least squares with standard errors that allow for the same player appearing more than once."""
    X = np.asarray(X, float); C = np.linalg.inv(X.T @ X); w = C @ X.T @ y; e = y - X @ w; S = pd.DataFrame(X * e[:, None]).groupby(np.asarray(who)).sum().to_numpy(); n, k, g = *X.shape, len(S)
    V = C @ (S.T @ S) @ C * g / (g - 1) * (n - 1) / (n - k); s = 1.96 * np.sqrt(np.diag(V)); return [(float(a), float(a - b), float(a + b)) for a, b in zip(w, s)]

def study(con, season, back=3):
    """Everything the article needs, or None without enough seasons of both competitions."""
    U = beside(con)
    if U is None: return None
    a, b = lines(con, season - back, season), lines(U, season - back, season)
    if min(a.season.nunique(), b.season.nunique()) <= back: return None
    M = moves(a, b); grp = {k: M[(M.frm == k[0]) & (M.to == k[1])] for k in ("UE", "UU", "EE", "EU")}; out = dict(n={k: len(d) for k, d in grp.items()}, M=M, who=store.names(U) | store.names(con))
    out["corr"] = {n: {k: corr(rate(d, "a", x, y), rate(d, "b", x, y)) for k, d in grp.items() if len(d) > 5} for n, x, y in SKILLS}
    out["change"] = {k: fit(np.ones((len(d), 1)), rate(d, "b", "pir") - rate(d, "a", "pir"), d.player)[0] for k, d in grp.items() if len(d) > 5}
    out["slope"] = {k: fit(np.c_[np.ones(len(d)), rate(d, "a", "pir")], rate(d, "b", "pir"), d.player)[1] for k, d in grp.items() if len(d) > 5}
    # The price of moving up: next season's rate against EuroCup players with the same rate and minutes who stayed.
    d = M[M.frm == "U"]; x = rate(d, "a", "pir"); X = np.c_[np.ones(len(d)), x, d.min_a / d.games_a, d.to == "E"]
    out["cost"] = {n: fit(X if n == "PIR" else np.c_[np.ones(len(d)), rate(d, "a", p, q), d.min_a / d.games_a, d.to == "E"], rate(d, "b", p, q), d.player)[3] for n, p, q in SKILLS}
    out["minutes"] = fit(X, (d.min_b / d.games_b).to_numpy(float), d.player)[3]
    # And the price of the same move measured the other way, from players who came down.
    e = M[M.frm == "E"]; out["down"] = fit(np.c_[np.ones(len(e)), rate(e, "a", "pir"), e.min_a / e.games_a, e.to == "U"], rate(e, "b", "pir"), e.player)[3] if (e.to == "U").sum() > 5 else None
    return out

if __name__ == "__main__":
    import sys
    con = store.connect("euroleague.db"); y = int(sys.argv[1])
    for back in (3, 2, 1):
        r = study(con, y, back)
        if r: break
    if not r: sys.exit("Needs both databases with at least two seasons")
    f = lambda t: f"{t[0]:+.2f} ({t[1]:+.2f} to {t[2]:+.2f})"; print("seasons back", back, r["n"])
    for k in ("change", "slope", "cost"): print(k); [print(f"   {n:24s}", f(v)) for n, v in r[k].items()]
    print("minutes a game", f(r["minutes"]), "| coming down", r["down"] and f(r["down"])); print("correlation")
    for n, d in r["corr"].items(): print(f"   {n:24s}", *(f"{k} {f(v)}" for k, v in d.items()), sep="  ")
    d = r["M"]; d = d[(d.frm == "U") & (d.to == "E")]
    for t in d.assign(a=rate(d, "a", "pir"), b=rate(d, "b", "pir")).sort_values(["season", "a"], ascending=False).itertuples(): print(t.season, f"{r['who'].get(t.player, t.player):26s} {t.team_a} {t.min_a:4.0f} min {t.a:5.1f}  ->  {t.team_b} {t.min_b:4.0f} min {t.b:5.1f}")
