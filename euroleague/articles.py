"""Three articles that share one template, pages/article.html: mid-range shots, timeouts and clutch shooting.
Each function returns the answer and the sections: words chosen from the numbers, so the page stays right as games come in.
They need past seasons with play-by-play. Without them "ready" is False and the article is left out of the list."""
import functools
import numpy as np, pandas as pd
from scipy.stats import chi2
from . import analyse, shotmaps, store

SEASONS = 3                                   # past seasons an article needs
SHOT = {"2FGM": 2, "2FGA": 0, "3FGM": 3, "3FGA": 0}
RUN, NEXT = 6, 8                              # unanswered points that make a run; possessions watched after it
LATE, CLOSE, LEAST = 2100, 5, 15              # clutch: from this second, within this margin, at least this many shots
word = lambda n: "zero one two three four five six seven eight nine ten".split()[n] if n <= 10 else str(n)
yr = lambda y: f"{y}-{str(y + 1)[2:]}"
pc = lambda x, d=0: f"{100 * x:.{d}f}%"
sg = lambda x, d=2: ("+" if round(x, d) > 0 else "−" if round(x, d) < 0 else "") + f"{abs(x):.{d}f}"

def seasons(con, season):
    return [r[0] for r in con.execute("select distinct season from events where season<=? order by season desc limit ?", (season, SEASONS + 1))][::-1]

def missing(season): return dict(season=season, ready=False, answer="This needs past seasons, which are not loaded.", sections=[])

def ratio(a, b, game):
    """Sum of a over sum of b with a 95% range, treating each game as one draw. Also each game's pull on it, to compare two ratios."""
    g = pd.DataFrame(dict(a=np.asarray(a, float), b=np.asarray(b, float), g=np.asarray(game))).groupby("g").sum(); r = g.a.sum() / g.b.sum(); pull = (g.a - r * g.b) / g.b.sum()
    w = 1.96 * np.sqrt((pull ** 2).sum()); return float(r), float(r - w), float(r + w), pull

def gap(x, y):
    """Difference between two ratios with a 95% range. The same game can be in both."""
    d = x[0] - y[0]; w = 1.96 * np.sqrt((x[3].sub(y[3], fill_value=0) ** 2).sum()); return float(d), float(d - w), float(d + w)

def corr(a, b):
    r = np.corrcoef(a, b)[0, 1]; w = 1.96 / np.sqrt(len(a) - 3); return float(r), float(np.tanh(np.arctanh(r) - w)), float(np.tanh(np.arctanh(r) + w))

@functools.lru_cache(4)
def feed(con, season):
    """{game: (home, away, plays)}"""
    g = {r[0]: (r[1], r[2]) for r in con.execute("select game,home,away from games where season=?", (season,))}
    return {k: (*g[k], v) for k, v in analyse.plays(con, season).items()}

# ---------- mid-range ----------
def midrange(con, season):
    ys = seasons(con, season)
    if len(ys) <= SEASONS or ys[-1] != season: return missing(season)
    S = pd.concat([pd.read_sql("select season,game,team,value,made,x,y from shots where season=?", con, params=(y,)) for y in ys]); S["z"] = shotmaps.zone(S); S["pts"] = S.made * S.value; S["mid"] = S.z == 2; S["key"] = S.season * 1000 + S.game
    share = {y: ratio(d.mid, np.ones(len(d)), d.key) for y, d in S.groupby("season")}; now, old = S[S.season == season], S[S.season < season]
    past = ratio(old.mid, np.ones(len(old)), old.key); g = gap(share[season], past); val = lambda d, z: ratio(d.pts[d.z == z], np.ones((d.z == z).sum()), d.key[d.z == z])
    worth = [(val(now, z), val(old, z)) for z in range(5)]; mid = worth[2]; worst = min(range(5), key=lambda z: worth[z][0][0]) == 2; three = ratio(now.pts[now.value == 3], np.ones((now.value == 3).sum()), now.key[now.value == 3])
    first = "Not lately" if g[1] <= 0 <= g[2] or abs(g[0]) < .01 else "It is fading" if g[0] < 0 else "No, it is growing"
    T = S.groupby(["season", "team"]).agg(mid=("mid", "mean"), v=("pts", "mean")).reset_index(); T["m0"] = T.mid - T.groupby("season").mid.transform("mean"); T["v0"] = T.v - T.groupby("season").v.transform("mean"); c = corr(T.m0, T.v0)
    names = dict(con.execute("select home,home_name from games where season=?", (season,))); teams = sorted(((t, ratio(d.mid, np.ones(len(d)), d.key), d.pts.mean()) for t, d in now.groupby("team")), key=lambda t: -t[1][0])
    vals = [v[0] for y, v in share.items()]
    return dict(season=season, ready=True, answer=f"{first}. Mid-range twos are {pc(share[season][0])} of all shots this season, {'the same as' if pc(share[season][0]) == pc(past[0]) else 'against ' + pc(past[0])} over the past {word(SEASONS)} seasons. "
        + (f"They {'are still' if min(range(5), key=lambda z: worth[z][1][0]) == 2 else 'are'} the worst shot in the game, worth {mid[0][0]:.2f} points each." if worst else f"They are worth {mid[0][0]:.2f} points each."), sections=[
        dict(chart=dict(kind="dots", title="Mid-range twos as a share of all shots", sub="Twos from more than 3 metres. Grey bars show the range that luck from game to game would allow.", unit="pct1", rows=[dict(t=yr(y), v=v[0], r=v[1:3], on=y == season) for y, v in share.items()]),
             text=[f"The share has stayed between {pc(min(vals), 1)} and {pc(max(vals), 1)} in all {word(len(ys))} seasons we have. This season is {abs(100 * g[0]):.1f} percentage points away from the average of the past {word(SEASONS)}, " + ("which is within luck." if g[1] <= 0 <= g[2] else "a little more than luck explains." if abs(g[0]) < .01 else "more than luck explains.")]),
        dict(title="What each shot is worth", chart=dict(kind="dots", title="Points per shot this season, by area", sub=f"The number after each value is the average of the past {word(SEASONS)} seasons.", unit="num2", rows=[dict(t=shotmaps.ZONES[z][0], v=a[0], r=a[1:3], on=z == 2, note=f"{b[0]:.2f}") for z, (a, b) in enumerate(worth)]),
             text=[f"A mid-range two brings {mid[0][0]:.2f} points and a three brings {three[0]:.2f}. Teams may still take the mid-range shot because it is the one left open, or because the clock is running out. The data records neither."]),
        dict(title="Who takes them", chart=dict(kind="dots", title="Mid-range twos as a share of each team’s shots, this season", unit="pct", rows=[dict(t=names[t], v=v[0], r=v[1:3], team=t) for t, v, _ in teams]),
             text=[f"{names[teams[0][0]]} take the most and {names[teams[-1][0]]} the fewest. " + ("Taking fewer has not clearly gone with better shooting overall" if c[1] <= 0 <= c[2] else "Teams that take fewer have also scored more per shot" if c[0] < 0 else "Teams that take more have also scored more per shot") + f": across {len(T)} team seasons the link is {'weak' if abs(c[0]) < .3 else 'clear'} (correlation {sg(c[0])})."]),
        dict(title="What this cannot tell you", text=[f"We have shot positions for {word(len(ys))} seasons only. A decline before {yr(ys[0])} would not show here.", "Free throws are not in the shot data. Shots at the rim usually draw more fouls, so the real gap between the rim and the mid-range is probably wider than shown."])],
        data=dict(share={y: v[:3] for y, v in share.items()}, gap=g, corr=c))

# ---------- timeouts ----------
def possessions(plays, home, away):
    """Each attack as a dict: when it began, team, points, how the one before ended, who called time before it, and whether that was after the attack had begun."""
    out = []; cur = when = None; how = "period"; called = set(); last = before = 0
    for _, t, typ, tm, _, h, a in plays:
        if typ in ("TOUT", "TOUT_TV"): called.add(tm if typ == "TOUT" else "TV"); when = t if when is None else when; continue
        if typ in ("BP", "EP", "EG"):
            if cur: out.append(cur)
            cur = when = None; how = "period"; called = set(); continue
        if (typ in SHOT or typ in ("TO", "OF", "FTM", "FTA")) and tm in (home, away):
            if cur is None or cur["team"] != tm:
                if cur: out.append(cur); how = "score" if cur["end"] in ("2FGM", "3FGM", "FTM") else "other"
                cur = dict(t=t, team=tm, pts=0, how=how, called=called, late=when is not None and when - last > 2, before=before if tm == home else -before)
            called = set(); when = None; last = t; cur["pts"] += SHOT.get(typ, int(typ == "FTM")); cur["end"] = typ
        before = h - a
    return out + [cur] if cur else out

def after_scores(con, ys):
    """Attacks that began after the opponents scored, with or without a timeout by the attacking team in between."""
    R = []
    for y in ys:
        for g, (home, away, plays) in feed(con, y).items():
            P = possessions(plays, home, away); run = {home: 0, away: 0}
            for k, p in enumerate(P):
                me = p["team"]; own = me in p["called"]; r = run[me]
                if p["how"] == "score" and not (p["called"] - {me, "TV"}) and not (own and p["late"]):
                    nx = P[k:k + NEXT]; R.append((y * 1000 + g, y, me, p["t"], own, p["pts"], r, sum(q["pts"] if q["team"] == me else -q["pts"] for q in nx) if len(nx) == NEXT else np.nan, p["before"]))
                if p["pts"]: run[me] = 0; run[away if me == home else home] += p["pts"]
    return pd.DataFrame(R, columns="key season team t own pts run next before".split())

def timeouts(con, season):
    ys = seasons(con, season)
    if len(ys) <= SEASONS or ys[-1] != season: return missing(season)
    A = after_scores(con, ys); A["level"] = A.pts - A.groupby(["season", "team"]).pts.transform("mean"); early = A[A.t < 2280]; late = A[A.t >= 2280]; runs = early[(early.run >= RUN) & early.next.notna()]
    two = lambda d, c: [ratio(d[c][d.own == o], np.ones((d.own == o).sum()), d.key[d.own == o]) for o in (True, False)]
    r, f, l = two(runs, "next"), two(early, "pts"), two(late, "pts"); gr, gf, gl = gap(*r), gap(*f), gap(*l); adj = gap(*two(early, "level")); side = lambda v: "come out level" if abs(v) < .05 else f"outscore their opponents by {v:.1f} points" if v > 0 else f"are outscored by {-v:.1f} points"; n = lambda d: [int(d.own.sum()), int((~d.own).sum())]
    rows = lambda x, d: [dict(t=t, v=v[0], r=v[1:3], on=i == 0, note=f"{k:,} times") for i, (t, v, k) in enumerate(zip(("After a timeout", "Played on"), x, n(d)))]
    first = "There is no sign that they do" if gr[1] <= 0 <= gr[2] else "Yes, a little" if gr[0] > 0 else "No. If anything, they do harm"
    tell = lambda g: "The difference is within luck." if g[1] <= 0 <= g[2] else "The difference is more than luck explains."
    size = [("6 or 7", 6, 7), ("8 or 9", 8, 9), ("10 or more", 10, 99)]; by = [(t, *two(d, "next"), d) for t, a, b in size for d in [runs[runs.run.between(a, b)]]]
    return dict(season=season, ready=True, answer=f"{first}. After {word(RUN)} or more unanswered points, teams that call a timeout {side(r[0][0])} over the next {word(NEXT)} possessions. Teams that play on " + ("do just the same." if side(r[0][0]) == side(r[1][0]) else side(r[1][0]) + "."), sections=[
        dict(chart=dict(kind="dots", title=f"Points won or lost over the next {word(NEXT)} possessions, after {word(RUN)} or more unanswered points", sub="Four attacks for each side. Grey bars show the range that luck would allow.", unit="sign2", zero=True, rows=rows(r, runs)),
             text=[f"Runs mostly end by themselves. On average, a team that has just given up {word(RUN)} or more points in a row plays the next {word(NEXT)} possessions about level, whether or not the coach stops the game. {tell(gr)}", f"The two groups were in similar trouble: behind by {-runs.before[runs.own].mean():.1f} points on average with a timeout, and by {-runs.before[~runs.own].mean():.1f} without." if min(-runs.before[runs.own].mean(), -runs.before[~runs.own].mean()) > 0 else ""]),
        dict(title="Longer runs", chart=dict(kind="dots", title="The same, by the size of the run", unit="sign2", zero=True, rows=[dict(t=f"{t} points, {w}", v=v[0], r=v[1:3], on=i == 0, note=f"{n(d)[i]:,} times") for t, a, b, d in by for i, (w, v) in enumerate((("timeout", a), ("played on", b)))]),
             text=["Timeouts look no more useful after bigger runs." if all(gap(a, b)[1] <= 0 for _, a, b, _ in by) else "For at least one size of run, teams did better with a timeout. With three sizes tested, one can stand out by luck."]),
        dict(title="The play drawn up in the huddle", chart=dict(kind="dots", title="Points from the first attack after the opponents score", sub="All such attacks, not only after runs.", unit="num2", rows=[x | dict(t=x["t"] + w) for w, a, b in ((", minutes 1 to 38", f, early), (", final minutes", l, late)) for x in rows(a, b)]),
             text=[f"The first attack after a timeout brings {f[0][0]:.2f} points, against {f[1][0]:.2f} when teams play on. {tell(gf)} " + (f"In the last two minutes and overtime it is {l[0][0]:.2f} against {l[1][0]:.2f}, " + ("also within luck." if gl[1] <= 0 <= gl[2] else "more than luck explains."))]),
        dict(title="What this cannot tell you", text=["Coaches choose when to stop the game. They may do it when things are worse than the score shows, which would hide a real benefit.", "Timeouts also rest players, allow a change of defence, and move the ball forward late in games. None of that is measured here.", f"A small effect could still be there: the data fits anything from {sg(gr[1], 1)} to {sg(gr[2], 1)} points over {word(NEXT)} possessions."])],
        data=dict(run=gr, first=gf, late=gl, same_team=adj, n=[n(runs), n(early), n(late)]))

# ---------- clutch ----------
def late_shots(con, ys):
    """Points and shots of each player each season, late in close games and the rest of the time. A free throw counts as 0.44 of a shot."""
    R = []
    for y in ys:
        for g, (_, _, plays) in feed(con, y).items():
            m = 0
            for _, t, typ, _, pl, h, a in plays:
                if typ in SHOT: R.append((y, g, pl, t >= LATE and abs(m) <= CLOSE, SHOT[typ], 1.))
                elif typ in ("FTM", "FTA"): R.append((y, g, pl, t >= LATE and abs(m) <= CLOSE, int(typ == "FTM"), .44))
                m = h - a
    return pd.DataFrame(R, columns="season game player late pts use".split())

def clutch(con, season):
    ys = seasons(con, season)
    if len(ys) <= SEASONS or ys[-1] != season: return missing(season)
    R = late_shots(con, ys); who = store.names(con); lg = R.groupby(["season", "late"])[["pts", "use"]].sum(); lg = (lg.pts / lg.use).unstack(); L = R[R.late]; rate = L.pts.sum() / L.use.sum()
    s = R.groupby(["season", "player", "late"])[["pts", "use"]].sum().unstack(fill_value=0); s.columns = [f"{a}{int(b)}" for a, b in s.columns]; s = s.reset_index(); s = s[(s.use1 >= LEAST) & (s.use0 >= 4 * LEAST)]
    s["late"] = s.pts1 / s.use1; s["usual"] = s.pts0 / s.use0; s["edge"] = s.late - s.usual - s.season.map(lg[True] - lg[False])
    noise = ((L.pts - L.use * rate) ** 2).sum() / L.use.sum(); z = s.edge / np.sqrt(noise / s.use1 + noise / s.use0); wide = float(z.std()); odds = float(chi2.sf((z ** 2).sum(), len(z)))
    n = s.merge(s.assign(season=s.season - 1), on=["season", "player"], suffixes=("", "_next"))
    if len(n) < 30: return missing(season)
    e, a, b = corr(n.edge, n.edge_next), corr(n.late, n.late_next), corr(n.usual, n.late_next); up = n[n.edge > 0]; again = float((up.edge_next > 0).mean()); down = float((n[n.edge <= 0].edge_next > 0).mean())
    g = pd.read_sql("select season,home,away,home_pts-away_pts d from games where played=1 and phase in ('RS','TS') and season between 2006 and ?", con, params=(season,)); G = pd.concat([g.assign(team=g.home, w=g.d > 0), g.assign(team=g.away, w=g.d < 0)]); near = G.d.abs() <= CLOSE
    c = G[near].groupby(["season", "team"]).w.agg(["mean", "size"]).join(G[~near].groupby(["season", "team"]).w.mean().rename("rest")).dropna().reset_index(); c = c[c["size"] >= 5]; m = c.merge(c.assign(season=c.season - 1), on=["season", "team"], suffixes=("", "_next")); cc, cr = corr(m["mean"], m.mean_next) if len(m) > 9 else None, corr(m.rest, m.mean_next) if len(m) > 9 else None
    real = e[1] > 0 or odds < .01; first = "Some players may be" if real else "We cannot find anyone who is"
    text = f"{first}. Players who shoot better than usual late in close games " + (f"tend to do it again the next season." if e[1] > 0 else "are no more likely than chance to do it again the next season.")
    links = [dict(t="Late shooting this season", v=a[0], r=a[1:3]), dict(t="Usual shooting this season", v=b[0], r=b[1:3], on=True)]
    return dict(season=season, ready=True, answer=text, sections=[
        dict(chart=dict(kind="scatter", title="Better or worse than usual, late in close games", sub="Points per shot against the player’s own usual rate. Each dot is a player in two seasons in a row.", x="One season", y="The next season", pts=[[round(r.edge, 2), round(r.edge_next, 2), who.get(r.player, r.player), yr(r.season)] for r in n.itertuples()]),
             text=[f"If some players had a gift for big moments, the dots would rise from bottom left to top right. " + (f"They do, a little (correlation {sg(e[0])})." if e[1] > 0 else f"They do not (correlation {sg(e[0])}, where 0 means no link and 1 a perfect one)."), f"Of {len(up)} players who shot better than usual late in games, {pc(again)} did so again the next season. Of the {len(n) - len(up)} who had not, {pc(down)} did the next season.", f"“Late in close games” means the last five minutes and overtime, with the score within {word(CLOSE)} points. Every player here took at least {LEAST} such shots in both seasons. Two free throws count as about one shot."]),
        dict(title="Could it all be luck?", text=[f"Yes. We have {len(s)} player seasons with enough late shots. If nobody were better or worse under pressure, their results would still differ, because {LEAST} or {2 * LEAST} shots is very few. The differences we see are {round(100 * wide)}% as large as luck alone would produce." if not real else f"Not entirely. Across {len(s)} player seasons, the differences are {round(100 * wide)}% as large as luck alone would produce."]),
        dict(title="A better guide to late shooting", chart=dict(kind="dots", title="How well each number predicts late shooting the next season", sub="Correlation. Grey bars show the range that luck would allow.", unit="sign2", zero=True, rows=links),
             text=[("To guess who will score late next season, a player’s usual shooting tells you more than their late shooting. " if b[0] > a[0] else "Late shooting predicts itself at least as well as usual shooting does. ") + "The ranges overlap, so take this as a hint." if min(a[2], b[2]) > max(a[1], b[1]) else "To guess who will score late next season, use the number with the longer reach above."]),
        *([dict(title="The same goes for teams", text=[f"Since 2006-07, a team’s record in games decided by {word(CLOSE)} points or fewer says {'almost nothing' if abs(cc[0]) < .1 else 'a little'} about its close games the next season (correlation {sg(cc[0])}). Its record in all other games says more ({sg(cr[0])})." if cr[0] > cc[0] else f"Since 2006-07, a team’s record in close games has predicted its close games the next season (correlation {sg(cc[0])})."])] if cc else []),
        dict(title="What this cannot tell you", text=["This does not show that pressure has no effect. It shows that any effect is too small to see in the shots one player takes in a season or two.", "It covers shooting only. Passing, defence and staying calm with the ball may matter too. Defences may also guard the best scorers more closely late in games."])],
        data=dict(edge=e, late=a, usual=b, spread=wide, odds=odds, pairs=len(n), players=len(s), teams=[cc, cr], league=[float(lg[True].mean()), float(lg[False].mean())]))

if __name__ == "__main__":
    import json, sys
    con = store.connect("euroleague.db"); y = int(sys.argv[1]) if len(sys.argv) > 1 else 2026
    for f in (midrange, timeouts, clutch): d = f(con, y); print(f.__name__, d["answer"], *(t for s in d["sections"] for t in s["text"]), json.dumps(d.get("data"), default=float), sep="\n  ")
