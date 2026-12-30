"""The articles that share one template, pages/article.html.
Each function returns the answer and the sections: words chosen from the numbers, so the page stays right as games come in.
Most need past seasons with play-by-play. Without them "ready" is False and the article is left out of the list."""
import collections, functools
import numpy as np, pandas as pd
from scipy import sparse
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

# ---------- who feeds whom ----------
def feeds(con, season):
    who = store.names(con); pair = collections.Counter(); made = collections.Counter(); fed = collections.Counter(); names = dict(con.execute("select home,home_name from games where season=?", (season,)))
    for home, away, plays in feed(con, season).values():
        last = None
        for _, _, typ, tm, pl, _, _ in plays:
            if typ in ("2FGM", "3FGM"): last = (tm, pl); made[tm] += 1
            elif typ == "AS" and last and last[0] == tm and last[1] != pl: pair[tm, pl, last[1]] += 1; fed[tm] += 1; last = None
            elif typ in ("2FGA", "3FGA", "FTM", "FTA", "TO", "AS"): last = None
    if len(pair) < 50: return missing(season)
    top = pair.most_common(10); (t, a, b), n = top[0]; own = {q: max((k for k in pair.items() if k[0][0] == q), key=lambda k: (k[1], k[0])) for q in fed}; share = sorted(((k[1] / fed[q], q, k) for q, k in own.items()), reverse=True); help_ = sorted(((fed[q] / made[q], q) for q in made), reverse=True); all_ = sum(fed.values()) / sum(made.values())
    return dict(season=season, ready=True, answer=f"{who[a]} to {who[b]} is the league’s most productive link this season: {n} baskets for {names[t]}. " + ("But no team leans on one pair for much: even the most reliant gets only " if share[0][0] < .15 else "The team that leans most on one pair gets ") + f"{pc(share[0][0])} of its assisted baskets that way.", sections=[
        dict(chart=dict(kind="dots", title="Baskets from one player’s passes to another, this season", sub="The passer is named first.", unit="int", zero=True, rows=[dict(t=f"{who[p]} to {who[s]}", v=k, team=q, on=i == 0) for i, ((q, p, s), k) in enumerate(top)]), text=["Teams have played different numbers of games, so a gap of one or two baskets means little."]),
        dict(title="Each team’s main link", chart=dict(kind="dots", title="Share of a team’s assisted baskets that come from its top pair", unit="pct1", zero=True, rows=[dict(t=names[q], v=v, team=q, small=f"{who[k[0][1]]} to {who[k[0][2]]}") for v, q, k in share]), text=[]),
        dict(title="Who shares the ball", chart=dict(kind="dots", title="Share of baskets that come from a pass", unit="pct", rows=[dict(t=names[q], v=v, team=q) for v, q in help_]), text=[f"{names[help_[0][1]]} have the highest share of assisted baskets and {names[help_[-1][1]]} the lowest. The league average is {pc(all_)}. More is not always better: a team with a great one-on-one scorer needs fewer passes."]),
        dict(title="What this cannot tell you", text=["Only the last pass before a basket is recorded. Passes to a shooter who misses, or who is fouled, are not counted here.", "Assists are judged by scorers at each arena, and some may be more generous than others."])],
        data=dict(pairs=sum(pair.values()), made=sum(made.values())))

# ---------- rest ----------
SHORT = 2.7                                   # days since the last Euroleague game: two nights, never three
def rested(con, season):
    """Every regular season game since 2006, with days since each team's last one and where that was."""
    g = pd.read_sql("select season,tip,home,away,home_pts-away_pts m from games where played=1 and phase in ('RS','TS') and season between 2006 and ?", con, params=(season,)); g["tip"] = pd.to_datetime(g.tip, utc=True, format="ISO8601"); g = g.sort_values(["tip", "home"]).reset_index(drop=True); last = {}; R = []
    for r in g.itertuples():
        a, b = (last.get((r.season, t)) for t in (r.home, r.away)); R.append((*((r.tip - x[0]).total_seconds() / 86400 if x else 99 for x in (a, b)), bool(b and b[1]))); last[r.season, r.home] = (r.tip, False); last[r.season, r.away] = (r.tip, True)
    g["rh"], g["ra"], g["road"] = zip(*R) if R else ((), (), ()); return g

def tired(con, season):
    g = rested(con, season); sh, sa = (g.rh < SHORT).to_numpy(), (g.ra < SHORT).to_numpy(); one = sh ^ sa
    if one.sum() < 50: return missing(season)
    ids = {k: i for i, k in enumerate(sorted(set(zip(g.season, g.home)) | set(zip(g.season, g.away))))}; n, k = len(g), len(ids); X = np.zeros((n, k + 4)); row = np.arange(n)
    X[row, [ids[q] for q in zip(g.season, g.home)]] = 1; X[row, [ids[q] for q in zip(g.season, g.away)]] = -1
    X[:, k] = 1; X[:, k + 1] = sh.astype(int) - sa; X[:, k + 2] = sh & sa; X[:, k + 3] = sa & g.road.to_numpy(bool)         # home edge; the short-rest side; both short; away team straight from another road game
    C = np.linalg.inv(X.T @ X + np.diag([6.] * k + [0.] * 4)); w = C @ X.T @ g.m.to_numpy(float); s2 = ((g.m - X @ w) ** 2).sum() / (n - k * .7); se = 1.96 * np.sqrt(np.diag(C)[k:] * s2); e = [(float(w[k + i]), float(w[k + i] - se[i]), float(w[k + i] + se[i])) for i in range(4)]
    cost = e[1]; back = tuple(-v for v in (e[3][0], e[3][2], e[3][1])); real = cost[2] < 0; first = "Yes" if real else "Not that we can see"
    return dict(season=season, ready=True, answer=f"{first}. Teams playing two nights after their last Euroleague game, against a team with more rest, " + ("do as well as expected." if abs(cost[0]) < .05 else f"do {abs(cost[0]):.1f} points {'worse' if cost[0] < 0 else 'better'} than expected, " + ("more than luck explains." if real else "which is within luck.")), sections=[
        dict(chart=dict(kind="dots", title="Points gained or lost, compared with what each team’s strength predicts", sub="Grey bars show the range that luck would allow.", unit="sign1", zero=True, rows=[dict(t="Short rest, rested opponent", v=cost[0], r=cost[1:], on=True, note=f"{int(one.sum())} games"), dict(t="Second road game in two nights", v=back[0], r=back[1:], note=f"{int(X[:, k + 3].sum())} games"), dict(t="Playing at home, for scale", v=e[0][0], r=e[0][1:], note=f"{n:,} games")]),
             text=[f"We compared {n:,} games since 2006-07, allowing for how strong each team was that season and who was at home. Playing at home is worth {e[0][0]:.1f} points. " + ("Short rest costs less than that." if real and -cost[0] < e[0][0] else "Next to that, any cost of short rest is too small to see." if not real else ""), f"“Short rest” means two nights since the last Euroleague game. In {int((sh & sa).sum())} games both teams were in that position, so neither had an advantage. Only {int(one.sum())} games had one tired team and one rested one."]),
        dict(title="What this cannot tell you", text=["Domestic league games are not in our data. A team that looks rested may have played at home two days earlier, which would hide some of the effect.", "Coaches may rest key players in busy weeks. We compare whole teams, so that is part of the result.", f"The true cost could still be up to {max(-cost[1], 0):.1f} points, or none at all." if not real else f"The true cost is probably between {-cost[2]:.1f} and {-cost[1]:.1f} points."])],
        data=dict(short=cost, road=e[3], both=e[2], home=e[0]))

# ---------- foul trouble ----------
STAR, SAT, STAYED = 20, 45, 120               # minutes a game; seconds after the foul: out by the first counts as sitting, still on after the second as playing on
CASES = [("Two fouls in the first quarter", 2, 0, 600, 1200, "half-time"), ("Three fouls before half-time", 3, 0, 1200, 1800, "the end of the third quarter"), ("Four fouls in the third quarter", 4, 1200, 1800, 2400, "the end of regulation")]
def trouble(con, ys):
    R = []
    for y in ys:
        use = dict(con.execute("select player,avg(seconds)/60.0 from box where season=? and seconds>0 group by player", (y,))); games = {g[0]: g[1] for g in con.execute("select game,home from games where season=?", (y,))}; ev = collections.defaultdict(list)
        for g, _, typ, tm, pl, _, b, m, d, _ in analyse.walk(con, y): ev[g["game"]].append((typ, tm, pl, b, m + d))
        for g, E in ev.items():
            n = collections.Counter()
            for i, (typ, tm, pl, t, m) in enumerate(E):
                if not pl or not (typ.startswith("CM") or typ == "OF"): continue
                n[pl] += 1
                for c, (_, k, a, b, end, _) in enumerate(CASES):
                    if n[pl] == k and a <= t < b and use.get(pl, 0) >= STAR:
                        out = next((e[3] for e in E[i:] if e[0] == "OUT" and e[2] == pl), 9999) - t; s = 1 if tm == games[g] else -1; then = next(e[4] for e in reversed(E) if e[3] <= end)
                        R.append((c, y * 1000 + g, out <= SAT, out > STAYED, (then - m) * s, sum(e[2] == pl and (e[0].startswith("CM") or e[0] == "OF") for e in E) >= 5))
    return pd.DataFrame(R, columns="case key sat stayed gain fouled".split())

def fouls(con, season):
    ys = seasons(con, season)
    if len(ys) <= SEASONS or ys[-1] != season: return missing(season)
    T = trouble(con, ys); parts = [[d[d.sat], d[d.stayed]] for _, d in T.groupby("case")]; total = T.groupby("case").size().tolist(); r = [ratio(d.gain, np.ones(len(d)), d.key) for d in parts[0]]; g = gap(*r); share = [len(a) / n for (a, _), n in zip(parts, total)]; a, b = parts[0]; clear = not g[1] <= 0 <= g[2]
    first = "We cannot tell, because coaches rarely try the other way" if not clear else "Sitting looks right" if g[0] > 0 else "Playing on looks better"
    return dict(season=season, ready=True, answer=f"{first}. When a key player picks up two fouls in the first quarter, {pc(share[0])} are taken off at once. " + ("Teams that left the player on did about as well." if not clear else f"Teams that {'sat' if g[0] > 0 else 'left'} the player {'' if g[0] > 0 else 'on '}did better by half-time."), sections=[
        dict(chart=dict(kind="dots", title="How often key players are taken off at once", sub=f"Players who average {STAR} minutes or more. At once means within {SAT} seconds of the foul.", unit="pct", zero=True, rows=[dict(t=c[0], v=v, on=i == 0, note=f"{len(p[0])} of {n}") for i, (c, v, p, n) in enumerate(zip(CASES, share, parts, total))]), text=[f"Later in games the habit is even stronger. After three fouls in the first half, only {len(parts[1][1])} players in {word(len(ys))} seasons stayed on, which is too few to learn from." if len(parts[1][1]) < 40 else ""]),
        dict(title="Two early fouls", chart=dict(kind="dots", title="Points the team gained or lost from the second foul to half-time", sub=f"Played on means still on court {STAYED // 60} minutes later. Grey bars show the range that luck would allow.", unit="sign1", zero=True, rows=[dict(t=t, v=v[0], r=v[1:3], on=i == 0, note=f"{len(d)} times") for i, (t, v, d) in enumerate(zip(("Taken off at once", "Played on"), r, parts[0]))]), text=[f"The difference is {abs(g[0]):.1f} points, " + ("well within luck." if not clear else "more than luck explains."), f"Of the players who stayed on, {pc(b.fouled.mean())} ended up fouling out, against {pc(a.fouled.mean())} of those taken off."]),
        dict(title="What this cannot tell you", text=["Coaches have reasons. They may leave a player on because the substitute is weak, or because the player rarely fouls. So the two groups are not quite alike.", f"The data fits anything from {sg(g[1], 1)} to {sg(g[2], 1)} points for sitting, so a real difference either way could be hidden."])],
        data=dict(gap=g, n=[[len(x) for x in p] for p in parts]))

# ---------- who lifts the others ----------
PULL, ENOUGH = 16, 1000                       # strength of the pull to average, in games; minutes over all seasons to be listed
def impact(con, ys):
    """Adjusted plus-minus: each player's effect on the score per 40 minutes, given everyone else on court. {player: (effect, standard error, minutes)}"""
    L = []
    for y in ys:
        prev = None
        for g, a, b, _, d, five in analyse.stints(con, y):
            k = (y, g["game"], frozenset(five[g["home"]]), frozenset(five[g["away"]]))
            if prev and prev[0] == k: prev[1] += b - a; prev[2] += d
            else: prev = [k, b - a, d]; L.append(prev)
    ids = {p: i for i, p in enumerate(sorted({p for k, *_ in L for p in k[2] | k[3]}))}; n = len(ids); r, c, v = [], [], []
    for i, (k, _, _) in enumerate(L):
        for five, s in ((k[2], 1), (k[3], -1)):
            for p in five: r.append(i); c.append(ids[p]); v.append(s)
        r.append(i); c.append(n); v.append(1)
    X = sparse.csr_matrix((v, (r, c)), shape=(len(L), n + 1)); s = np.array([max(x[1], 1) for x in L]) / 2400; d = np.array([x[2] for x in L], float)
    C = np.linalg.inv((X.T @ sparse.diags(s) @ X).toarray() + np.diag([float(PULL)] * n + [1e-6])); w = C @ (X.T @ d); s2 = ((d - s * (X @ w)) ** 2).sum() / s.sum(); m = np.asarray(abs(X).T @ s).ravel() * 40
    return {p: (float(w[i]), float((C[i, i] * s2) ** .5), float(m[i])) for p, i in ids.items()}

def lift(con, season):
    ys = seasons(con, season)
    if len(ys) <= SEASONS or ys[-1] != season: return missing(season)
    who = store.names(con); I = impact(con, ys); club = {}
    for p, t in con.execute("select b.player,b.team from box b join games g using(season,game) where season=? and seconds>0 order by g.tip", (season,)): club[p] = t
    rows = sorted(((*I[p], p) for p in club if p in I and I[p][2] >= ENOUGH), reverse=True)
    if len(rows) < 20: return missing(season)
    sure = [x for x in rows if x[0] - 1.96 * x[1] > 0]; luck = .025 * len(rows); alone = {y: impact(con, [y]) for y in ys}; pairs = [(alone[a][p][0], alone[b][p][0]) for a, b in zip(ys, ys[1:]) for p in alone[a] if p in alone[b] and min(alone[a][p][2], alone[b][p][2]) >= 250]; c = corr(*zip(*pairs))
    lead = [who.get(x[3], x[3]) for x in sure[:3]]; named = lead[0] if len(lead) == 1 else ", ".join(lead[:-1]) + " and " + lead[-1] if lead else ""
    return dict(season=season, ready=True, answer=(f"Only a few stand out from the noise. Of {len(rows)} regular players, we can say with some confidence that {word(len(sure))} {'makes' if len(sure) == 1 else 'make'} their team better: {named}" + (" lead the list." if len(sure) > 1 else ".") if len(sure) > luck * 1.5 else f"The data cannot say. Of {len(rows)} regular players, no more stand out than luck would produce."), sections=[
        dict(chart=dict(kind="dots", title="Points a player adds per 40 minutes, given everyone else on court", sub=f"The top twelve of {len(rows)} players with at least {ENOUGH:,} minutes in {word(len(ys))} seasons. Zero is an average player. Grey bars show the likely range.", unit="sign1", zero=True, rows=[dict(t=who.get(p, p), v=v, r=[v - 1.96 * e, v + 1.96 * e], team=club[p], on=v - 1.96 * e > 0, note=f"{m:,.0f} min") for v, e, m, p in rows[:12]]),
             text=["Look at the bars, not the order. They overlap so much that the player in tenth place could easily be better than the one in first. Orange marks players whose whole range is above average.", f"Among {len(rows)} players, luck alone would put about {max(1, round(luck))} in orange. We found {len(sure)}."]),
        dict(title="How it works", text=["Ordinary plus-minus counts the score while a player is on court, so it flatters anyone with good teammates. This version looks at every stretch of play and splits the credit among all ten players at once.", "It also pulls everyone toward average, and more so with less playing time. A short hot spell will not top this list."]),
        dict(title="Does it last?", text=[f"{'A little' if c[1] > 0 else 'Not clearly'}. Measured one season at a time, a player’s number has a correlation of {sg(c[0])} with the next season’s, where 0 means no link and 1 a perfect one. One season is mostly noise, which is why this page uses {word(len(ys))}."]),
        dict(title="What this cannot tell you", text=["It does not say why. A player may help through defence, screens or passing, or because the coach uses them in the right moments.", "Players who are nearly always on court together are hard to tell apart, so some credit may belong to a teammate.", "Players without enough minutes, including many newcomers, are not listed."])],
        data=dict(sure=len(sure), players=len(rows), corr=c, pairs=len(pairs)))

if __name__ == "__main__":
    import json, sys
    con = store.connect("euroleague.db"); y = int(sys.argv[1]) if len(sys.argv) > 1 else 2026
    for f in (lift, feeds, fouls, tired, clutch, timeouts, midrange): d = f(con, y); print(f.__name__, d["answer"], *(t for s in d["sections"] for t in s["text"]), json.dumps(d.get("data"), default=float), sep="\n  ")
