"""Article: is home court worth less this season? Compares the share of home wins with every season since 2006-07.
The wording follows the numbers, so the page stays right as games come in."""
import numpy as np, pandas as pd
from scipy.stats import binom

CLOSE = 5            # points: a game that could have gone either way
EMPTY = 2020         # most games had no fans, so it is left out of the usual rate
SAID = dict(games=195, low=.558, high=.616)      # our forecast of 30 December 2026: nine in ten chance the final share lands in here

def load(con, season):
    g = pd.read_sql("select season,home_pts-away_pts m from games where played=1 and phase in ('RS','TS') and season between ? and ? order by season,tip,game", con, params=(2006, season))
    return g.assign(w=g.m > 0, close=g.m.abs() <= CLOSE)

def check(g, n, season):
    """After n games, or half of a short season: does the usual rate or the season so far come closer to the rest? Typical miss of each."""
    miss = []
    for y in range(2009, season):
        d, past = g[g.season == y].w, g[(g.season < y) & (g.season != EMPTY)].w
        k = n if len(d) > n + 30 else len(d) // 2
        if y != EMPTY and k >= 30 and len(past): r = d.iloc[k:].mean(); miss.append((past.mean() - r, d.iloc[:k].mean() - r))
    return [float(v) for v in np.sqrt(np.mean(np.square(miss), axis=0))] if miss else None

def answer(d):
    """The answer in a few sentences, for the top of the article and the list of articles."""
    if not d.get("p"): return "There are no games to look at yet this season."
    pc = lambda x: f"{int(100 * x + .5)}%"; over = not d["left"]; ahead = d["k"] / d["n"] >= d["p"]; level = 0 if ahead or d["any"] > .3 else 1 if d["any"] > .05 else 2
    first = ("There is no good sign of it", "Maybe, but " + ("luck could explain it" if over else "it is too early to say"), "Yes, by more than luck would explain")[level]
    why = "" if ahead else (" A gap of that size often turns up by chance.", " That is unusual, but bad luck could still explain it.", " A gap this large should almost never appear by chance.")[level]
    return f"{first}. Home teams {'won' if over else 'have won'} {pc(d['k'] / d['n'])} of games this season, against {pc(d['p'])} usually.{why}"

def report(con, season):
    g = load(con, season); now, old = g[g.season == season], g[(g.season < season) & (g.season != EMPTY)]
    if old.season.nunique() < 10: print(f"  CHECK: the home court page has only {old.season.nunique()} past seasons to compare with")
    if not len(now) or not len(old): return dict(season=season, rows=[], answer=answer({}))
    p, n, k = old.w.mean(), len(now), int(now.w.sum()); luck = float(binom.cdf(k, n, p)); S = g.season.nunique()
    left = con.execute("select count(*) from games where season=? and phase='RS' and played=0", (season,)).fetchone()[0]
    rows = [[int(y), len(d), round(d.w.mean(), 4), round(d.m.mean(), 2), *(round(float(binom.ppf(q, len(d), p)) / len(d), 4) for q in (.025, .975))] for y, d in g.groupby("season")]
    full = np.array([(r[2], p * (1 - p) / r[1]) for r in rows if r[0] not in (EMPTY, season)])
    part = lambda d: [len(d), int(d.w.sum()), round(float(d.w.mean()), 4) if len(d) else None]
    d = dict(season=season, rows=rows, p=float(p), n=n, k=k, left=left, luck=luck, any=1 - (1 - luck) ** S, margin=[float(now.m.mean()), float(old.m.mean())], close=CLOSE, empty=EMPTY,
        split=[[part(now[now.close]), part(old[old.close])], [part(now[~now.close]), part(old[~old.close])]], spread=[float(full[:, 0].std(ddof=1)) if len(full) > 1 else 0.0, float(full[:, 1].mean() ** .5)],
        check=check(g, n, season), said=SAID if season == 2026 else None)
    return d | dict(answer=answer(d))
