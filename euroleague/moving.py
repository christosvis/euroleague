"""Does EuroCup form carry over? Follows players from one season to the next, across both databases, for the article of that name."""
import collections, gzip, json, pathlib
import numpy as np, pandas as pd
from . import store
from .articles import SEASONS, corr, missing, sg, word, yr

LEAST = 200                                   # minutes in both seasons
STATS = dict(pir=["Valuation"], pts=["Points"], ast=["Assistances"], reb=["TotalRebounds"], to=["Turnovers"], stl=["Steals"], blk=["BlocksFavour"], a3=["FieldGoalsAttempted3"], m3=["FieldGoalsMade3"], fga=["FieldGoalsAttempted2", "FieldGoalsAttempted3"], fta=["FreeThrowsAttempted"], ftm=["FreeThrowsMade"])
# name, numerator, denominator (None: per 40 minutes)
SKILLS = [("PIR", "pir", None), ("Points", "pts", None), ("Assists", "ast", None), ("Rebounds", "reb", None), ("Steals", "stl", None), ("Turnovers", "to", None), ("Threes, share of shots", "a3", "fga"), ("Threes, share made", "m3", "a3")]
NAMES = ["PIR", "scoring", "passing", "rebounding", "stealing", "ball security", "how many threes a player takes", "three-point accuracy"]      # the same, inside a sentence

def beside(con, cup="U"):
    """The other competition's database next to con's, or None."""
    p = con.execute("pragma database_list").fetchone()[2]; q = pathlib.Path(p).with_name(store.CUPS[cup][0]) if p else None
    return store.connect(q, cup) if q and q.exists() else None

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

def moves(E, U, least=LEAST):
    """Players with enough minutes in one season and the next, with where they were: columns _a before, _b after, and frm, to."""
    A = pd.concat([E.assign(cup="E"), U.assign(cup="U")]); A = A[A["min"] >= least]; B = A.assign(season=A.season - 1); M = A.merge(B, on=["season", "player"], suffixes=("_a", "_b")).rename(columns=dict(cup_a="frm", cup_b="to"))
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
    # Players whose whole club moved up were not picked one by one, so they show whether picking explains the drop.
    k = ((d.to == "U") | (d.team_a == d.team_b)).to_numpy(); c = d[k]; m = int((c.to == "E").sum()); out["club"] = (m, *fit(X[k], rate(c, "b", "pir"), c.player)[3]) if m >= 15 else None
    # And the price of the same move measured the other way, from players who came down.
    e = M[M.frm == "E"]; out["down"] = fit(np.c_[np.ones(len(e)), rate(e, "a", "pir"), e.min_a / e.games_a, e.to == "U"], rate(e, "b", "pir"), e.player)[3] if (e.to == "U").sum() > 5 else None
    return out

def carry(con, season, r=None):
    """The article. r is study's answer, for tests."""
    r = r or study(con, season, SEASONS)
    if not r or r["n"]["UE"] < 15 or r["n"]["EE"] < 15: return missing(season)
    M, n, who = r["M"], r["n"], r["who"]; C = r["corr"]; up, stay = C["PIR"]["UE"], C["PIR"]["EE"]; cost, fell = r["cost"]["PIR"], r["change"]["UE"]; sure, dear = up[1] > 0, cost[2] < 0; now = M[(M.frm == "U") & (M.to == "E") & (M.season == season - 1)]
    first = "Yes, but at a lower level" if sure and dear else "Yes" if sure else "The numbers drop, and we cannot say more yet" if dear else "We cannot tell yet"
    order = "The better players in the EuroCup are usually still the better ones a year later in the Euroleague." if sure else "How a player ranked in the EuroCup says little for certain about the next season in the Euroleague."
    price = f"But moving up costs about {abs(cost[0]):.0f} points of PIR per 40 minutes, compared with similar players who stayed." if dear else "We see no clear drop compared with similar players who stayed."
    skill = sorted(((x, C[x]["UE"], C[x]["EE"]) for x, _, _ in SKILLS if x != "PIR"), key=lambda t: -t[1][0]); say = dict(zip([x[0] for x in SKILLS], NAMES)); firm = [say[t[0]] for t in skill if t[1][1] > .5][:3]; weak = [t[0] for t in skill if t[1][1] <= 0]
    names = dict(con.execute("select home,home_name from games where season=?", (season,))); old = dict(beside(con).execute("select home,home_name from games where season=?", (season - 1,))) if beside(con) else {}
    P = now.assign(a=rate(now, "a", "pir"), b=rate(now, "b", "pir")).sort_values("b", ascending=False); drop = int((P.b < P.a).sum()); label = dict(UE="EuroCup to Euroleague", UU="Stayed in the EuroCup", EE="Stayed in the Euroleague", EU="Euroleague to EuroCup")
    join = lambda w: w[0] if len(w) == 1 else ", ".join(w[:-1]) + " and " + w[-1]
    return dict(season=season, ready=True, answer=f"{first}. {order} {price}", sections=[x for x in [
        dict(chart=dict(kind="dots", title="Change in PIR per 40 minutes from one season to the next", sub=f"Players with at least {LEAST} minutes in both seasons, {yr(season - SEASONS)} to now. Grey bars show the range that luck would allow.", unit="sign1", zero=True, rows=[dict(t=label[k], v=r["change"][k][0], r=r["change"][k][1:], on=k == "UE", note=f"{n[k]} players") for k in ("UE", "UU", "EE", "EU") if k in r["change"]]),
             text=["PIR is the Euroleague’s own rating of a player’s game. We count it per 40 minutes, so playing less does not lower it.",
                   f"Players who moved up changed by {sg(fell[0], 1)}. Part of that is not the move: clubs sign players after their best seasons, and best seasons are hard to repeat. " + (f"Compared with EuroCup players who had the same PIR and playing time but stayed, the drop is {abs(cost[0]):.1f}, and the likely range is {abs(cost[2]):.1f} to {abs(cost[1]):.1f}." if dear else f"Compared with EuroCup players who had the same PIR and playing time but stayed, the difference is {sg(cost[0], 1)}, which is within luck."),
                   f"Of these players, {r['club'][0]} moved up with their whole club, so nobody picked them one by one. Their drop is {abs(r['club'][1]):.1f}" + (", much the same." if abs(r["club"][1] - cost[0]) < 1.5 else ".") if r["club"] and r["club"][3] < 0 and dear else "",
                   f"Players who moved up also played {abs(r['minutes'][0]):.0f} minutes a game {'less' if r['minutes'][0] < 0 else 'more'} than similar players who stayed." if abs(r["minutes"][0]) >= 1 and (r["minutes"][2] < 0 or r["minutes"][1] > 0) else ""]),
        dict(title="What carries over", chart=dict(kind="dots", title="How closely the second season follows the first, for players who moved up", sub="1 means the players keep exactly the same order, 0 means no link. The number after each value is for players who stayed in the Euroleague.", unit="num2", zero=True, rows=[dict(t=x, v=a[0], r=a[1:], on=a[1] > .5, note=f"{b[0]:.2f}") for x, a, b in skill]),
             text=[f"{join([firm[0][0].upper() + firm[0][1:], *firm[1:]])} {'carry' if len(firm) > 1 else 'carries'} over best." if firm else "", f"PIR as a whole has a link of {up[0]:.2f}, against {stay[0]:.2f} for players who stayed in the Euroleague. " + ("So a EuroCup season tells you about as much as a Euroleague one." if up[1] <= stay[0] <= up[2] else "So a EuroCup season tells you less than a Euroleague one." if up[0] < stay[0] else "So a EuroCup season tells you at least as much as a Euroleague one."), f"For {join([say[w] for w in weak])} the link could still be luck." if weak else ""]),
        dict(title="This season’s arrivals", chart=dict(kind="dots", title=f"PIR per 40 minutes in the Euroleague this season", sub=f"Players who had at least {LEAST} minutes in the EuroCup last season and have as many in the Euroleague already.", unit="num1", rows=[dict(t=who.get(p.player, p.player), small=f"{p.a:.1f} in the EuroCup" + (f" with {old[p.team_a]}" if old.get(p.team_a) and p.team_a != p.team_b else ""), v=p.b, team=p.team_b, on=p.b >= p.a) for p in P.itertuples()]),
             text=[(f"All {word(len(P))} have a lower PIR than last season." if drop == len(P) else f"{word(drop).capitalize()} of the {word(len(P))} have a lower PIR than last season.") + (" Orange marks those who have not dropped." if drop < len(P) else "")]) if len(P) >= 5 else None,
        dict(title="What this cannot tell you", text=["Clubs choose who moves up. They see things our numbers do not, so these players are not a random pick, and a different EuroCup player might drop more.", f"Only {n['UE']} players fit, so the ranges are wide. Players who moved up but got fewer than {LEAST} minutes are left out, and they are probably the ones who struggled most.", "A new club, coach and role come with the move. We cannot separate those from the stronger opponents."])] if x],
        data=dict(n=n, cost=r["cost"], change=r["change"], slope=r["slope"], corr=C, minutes=r["minutes"], club=r["club"], down=r["down"]))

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
    if back == SEASONS: x = carry(con, y, r); print("ARTICLE", x["answer"], *(t for s in x["sections"] for t in [s.get("title", "")] + s["text"]), sep="\n  ")
    a, b = lines(con, y - back, y), lines(beside(con), y - back, y)
    def price(M, keep=lambda d: d.to != ""): d = M[(M.frm == "U")]; d = d[(d.to == "U") | keep(d)]; return (d.to == "E").sum(), f(fit(np.c_[np.ones(len(d)), rate(d, "a", "pir"), d.min_a / d.games_a, d.to == "E"], rate(d, "b", "pir"), d.player)[3])
    for k in (100, 150, 200, 300, 400): print("cost with at least", k, "minutes", *price(moves(a, b, k)))
    M = r["M"]; print("cost, same club", *price(M, lambda d: d.team_a == d.team_b)); print("cost, new club", *price(M, lambda d: d.team_a != d.team_b)); [print("cost, moved after", s, *price(M[M.season == s])) for s in sorted(M.season.unique())]
    for t in d.assign(a=rate(d, "a", "pir"), b=rate(d, "b", "pir")).sort_values(["season", "a"], ascending=False).itertuples(): print(t.season, f"{r['who'].get(t.player, t.player):26s} {t.team_a} {t.min_a:4.0f} min {t.a:5.1f}  ->  {t.team_b} {t.min_b:4.0f} min {t.b:5.1f}")
