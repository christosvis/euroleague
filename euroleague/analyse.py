"""Everything the matchday page shows, worked out from the database."""
import collections, datetime as dt, functools, json, warnings
import numpy as np, pandas as pd
from scipy.special import expit, logit
from scipy.stats import norm
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.model_selection import GroupKFold
from . import playoffs, recap, table
from .store import names, when
warnings.filterwarnings("ignore", category=FutureWarning)

SIMS = 10000
PRIOR = 8.0            # pulls team ratings toward average, worth 8 games
OVERTIME = .7         # a simulated margin this small stands for a game won in overtime: about one in twenty
PAST_GAMES = 40        # the in-game win chance starts from past seasons, counted as this many games
HOME_GAMES = 60        # weight of past seasons when estimating home advantage

# ---------- team ratings and season odds ----------
def usual_home(con, season):
    r = con.execute("select avg(home_pts-away_pts) from games where season between ? and ? and played=1 and phase='RS' and neutral=0", (season - 3, season - 1)).fetchone()[0]
    return 3.5 if r is None else r

def rate(played, teams, home0):
    """Ridge regression on scoring margins: rating per team plus home advantage, with uncertainty."""
    ix = {t: i for i, t in enumerate(teams)}; n, k = len(played), len(teams)
    X = np.zeros((n, k + 1)); y = np.zeros(n)
    for i, g in enumerate(played): X[i, ix[g["home"]]] = 1; X[i, ix[g["away"]]] = -1; X[i, k] = 1; y[i] = g["home_pts"] - g["away_pts"]
    R = np.diag([PRIOR] * k + [HOME_GAMES]).astype(float); m0 = np.r_[np.zeros(k), home0]
    A = np.linalg.inv(X.T @ X + R); w = A @ (X.T @ y + R @ m0); res = y - X @ w
    s2 = (res @ res + 20 * 12.0 ** 2) / (max(n - k * .6, 0) + 20)
    return w, A * s2, s2 ** .5

def win_prob(w, cov, sd, ix, g):
    x = np.zeros(len(w)); x[ix[g["home"]]] = 1; x[ix[g["away"]]] = -1; x[-1] = g.get("phase") != "FF"          # the Final Four is in one place
    return float(norm.cdf(x @ w / np.sqrt(sd ** 2 + x @ cov @ x)))

def aims(groups, k=20):
    """The two finishing places worth showing: [(places, name)], the main one first. With groups, places count inside the group. k is the number of teams: with 24, from 2027-28, places 7 to 12 go to the play-in."""
    return [(4, "top four"), (1, "first")] if groups else [(6, "top six"), (12, "top twelve") if k > 20 else (10, "top ten")]

def odds(played, left, teams, model, seed=0, groups={}, level={}):
    """Chances for the two aims, from playing the rest of the regular season many times. groups is {team: group}, or empty for one table."""
    w, cov, sd = model; rng = np.random.default_rng(seed); k = len(teams); ix = {t: i for i, t in enumerate(teams)}
    t = table.tally(played, ix, level); W, M = (np.tile(t[x], (SIMS, 1)) for x in "WM"); V, D = (np.tile(t[x].astype(np.float32), (SIMS, 1, 1)) for x in "VD"); B = t["B"] + 0; N = t["N"] + 0
    draw = rng.multivariate_normal(w, cov, SIMS, method="cholesky")       # the default method gives different draws on different machines
    for g in left:
        h, a = ix[g["home"]], ix[g["away"]]; d = draw[:, h] - draw[:, a] + draw[:, k] + rng.normal(0, sd, SIMS); won = d > 0
        gap = np.where(abs(d) < OVERTIME, 0, np.where(won, np.ceil(d), np.floor(d)))      # a game won in overtime counts as level when ties are broken
        W[:, h] += won; W[:, a] += ~won; V[:, h, a] += won; V[:, a, h] += ~won; M[:, h] += gap; M[:, a] -= gap; D[:, h, a] += gap; D[:, a, h] -= gap; B[h, a] += 1; B[a, h] += 1; N[[h, a]] += 1
    place = np.zeros((SIMS, k), int); (a, _), (b, _) = aims(groups, k)
    for x in sorted(set(groups.values())) or [None]: m = [ix[c] for c in teams if groups.get(c) == x]; q = np.ix_(m, m); place[:, m] = table.places(W[:, m], V[:, *q], D[:, *q], M[:, m], B[q], N[m], t["P"][m], t["Q"][m])
    return {c: dict(w=int(t["W"][i]), l=int(t["N"][i] - t["W"][i]), xw=W[:, i].mean(), aim=(place[:, i] <= a).mean(), also=(place[:, i] <= b).mean(), place=place[:, i].mean()) for c, i in ix.items()}

# ---------- play-by-play with a score that can be trusted ----------
POINTS = {"2FGM": 2, "3FGM": 3, "FTM": 1}

@functools.lru_cache(maxsize=2)
def plays(con, season):
    """{game: [(seq, t, type, team, player, home points, away points)]}, with the score counted from the baskets.
    The feed's own running score is briefly wrong in a few games. It is used only if the baskets do not add up to the final score."""
    final = {r[0]: tuple(r)[1:] for r in con.execute("select game,home,away,home_pts,away_pts from games where season=?", (season,))}; feed = collections.defaultdict(list); out = {}
    for r in con.execute("select game,seq,t,type,team,player,home_pts,away_pts from events where season=? order by game,seq", (season,)): feed[r[0]].append(tuple(r)[1:])
    for g, rows in feed.items():
        home, away, *score = final[g]; h = a = 0; counted = []
        for seq, t, typ, tm, pl, _, _ in rows:
            p = POINTS.get(typ, 0); h += p * (tm == home); a += p * (tm == away); counted.append((seq, t, typ, tm, pl, h, a))
        if [h, a] != score: print(f"  CHECK: the baskets in game {g} add up to {h}-{a}, not {score[0]}-{score[1]}; using the feed's running score")
        out[g] = counted if [h, a] == score else rows
    return out

def level(con, season):
    """{game: score after 40 minutes} of games with overtime."""
    out = {}
    for g, rows in plays(con, season).items():
        over = next((i for i, r in enumerate(rows) if r[1] > 2400), 0)      # in playing order: a late entry can carry the wrong clock
        if over: out[g] = rows[over - 1][5:]
    return out

# ---------- win probability inside a game ----------
def feat(m, left): return np.c_[m / np.sqrt(left / 60 + .15), m / 40, np.sqrt(left / 2400)]

def left(t):
    """Seconds left in regulation, or in the current overtime."""
    return np.where(t < 2400, 2400 - t, 300 - (t - 2400) % 300)

def margins(con, season):
    """{game: (times, home margins)} in clock order."""
    return {g: tuple(np.array([(t, h - a) for _, t, _, _, _, h, a in sorted(rows, key=lambda r: (r[1], r[0]))]).T) for g, rows in plays(con, season).items()}

def learn(X, y, base=0., prior=None, games=PAST_GAMES):
    """Logistic regression by Newton steps. base is added to the log-odds as it is. prior = (weights, information per game) pulls toward earlier seasons, as if they were this many games."""
    k = X.shape[1]; w0, H = (np.zeros(k), np.zeros((k, k))) if prior is None else (np.array(prior[0]), games * np.array(prior[1])); w = w0.copy(); R = .1 * np.eye(k)
    for _ in range(50):
        p = expit(base + X @ w); step = np.linalg.solve((X * (p * (1 - p))[:, None]).T @ X + R + H, X.T @ (y - p) - R @ w - H @ (w - w0)); w = w + step
        if np.abs(step).max() < 1e-9: break
    return w

def moments(ev, games, pre=None):
    """Every half minute of these games: features, home won, and what the forecast adds. The forecast counts in full at tip-off and fades with the clock."""
    X, y, base, grid = [], [], [], np.arange(0, 2400, 30)
    for g in games:
        if g["game"] not in ev or pre is not None and g["game"] not in pre: continue
        t, m = ev[g["game"]]; X.append(feat(m[np.searchsorted(t, grid, side="right") - 1].astype(float), 2400.0 - grid)); y += [float(g["home_pts"] > g["away_pts"])] * len(grid)
        base.append(np.sqrt(1 - grid / 2400) * logit(np.clip(pre[g["game"]], .01, .99)) if pre is not None else np.zeros(len(grid)))
    return (np.vstack(X), np.array(y), np.concatenate(base)) if X else (np.zeros((0, 3)), np.zeros(0), np.zeros(0))

def forecasts(con, season):
    """{game: home team's chance} from earlier rounds only, for a finished season."""
    G = [dict(r) for r in con.execute("select * from games where season=? and played=1 order by round,tip", (season,))]; T = sorted({g[s] for g in G for s in ("home", "away")}); ix = {t: i for i, t in enumerate(T)}; h0 = usual_home(con, season); out = {}
    for n in sorted({g["round"] for g in G})[1:]:
        now = [g for g in G if g["round"] == n]; start = min(g["tip"] for g in now); model = rate([g for g in G if g["round"] < n and g["tip"] < start], T, h0); out.update({g["game"]: win_prob(*model, ix, g) for g in now})
    return out

def information(X, w, base, n):
    p = expit(base + X @ w); return ((X * (p * (1 - p))[:, None]).T @ X / n).tolist()

def earlier(con, season):
    """What the three seasons before say about both models: ((weights, information per game), the same). None without their play-by-play. Worked out once and kept, because it takes a while."""
    past = [r[0] for r in con.execute("select distinct season from events where season between ? and ? order by 1", (season - 3, season - 1))]
    if not past: return None
    con.execute("create table if not exists earlier(season int primary key, past text, body text)"); key = json.dumps(past); r = con.execute("select body from earlier where season=? and past=?", (season, key)).fetchone()
    if not r:
        A, B = [], []
        for s in past:
            ev = margins(con, s); G = [dict(g) for g in con.execute("select * from games where season=? and played=1", (s,))]; A.append(moments(ev, G)); B.append(moments(ev, G, forecasts(con, s)))
        X, y, _ = (np.concatenate(v) for v in zip(*A)); Z, z, base = (np.concatenate(v) for v in zip(*B)); Z = Z[:, :2]; w, v = learn(X, y), learn(Z, z, base)
        body = json.dumps([[w.tolist(), information(X, w, 0., len(y) / 80)], [v.tolist(), information(Z, v, base, len(z) / 80)]])
        with con: con.execute("insert or replace into earlier values(?,?,?)", (season, key, body))
    else: body = r[0]
    return json.loads(body)


def curves(ev, games, w):
    out = {}
    for g in games:
        t, m = ev[g["game"]]; end = int(t.max()); won = g["home_pts"] > g["away_pts"]
        move = np.diff(m) != 0; keep = np.r_[True, move] | np.r_[move, True]; t, m = t[keep], m[keep]      # last moment before each score too, so the clock counts
        p = expit(feat(m.astype(float), np.where(t < end, left(t), 0.0)) @ w)
        live = t < end; wp = np.where(live, p if won else 1 - p, 1); i = int(wp.argmin()); behind = np.where(live, -m if won else m, 0)
        pts = [[int(a), round(float(b), 3), int(c)] for a, b, c in zip(t, p, m)]
        if pts[-1][0] < end: pts.append([end, float(won), int(m[-1])])
        else: pts[-1][1] = float(won)
        out[g["game"]] = dict(end=end, pts=pts, swing=float(np.abs(np.diff(p)).sum()), low=float(wp[i]), low_t=int(t[i]), low_m=int(behind[i]), down=int(max(behind.max(), 0)))
    return out

# ---------- shooting ----------
SHOT_FEATURES = ("distance", "angle", "value")

def shot_features(s):
    """Only what is known before the shot goes in. The feed's fast-break and second-chance flags are set on made shots only, so they give the answer away."""
    return np.c_[np.hypot(s.x, s.y), np.abs(np.degrees(np.arctan2(s.x, s.y + 1e-6))), s.value]

@functools.lru_cache(maxsize=2)      # two pages use it
def shooting(con, season):
    s = pd.read_sql("select s.*,g.round from shots s join games g using(season,game) where season=?", con, params=(season,))
    X = shot_features(s); p = np.zeros(len(s))
    for a, b in GroupKFold(6).split(X, groups=s.player):       # a player is never judged by a model that saw his own shots
        p[b] = HistGradientBoostingClassifier(max_iter=120, learning_rate=.05, max_leaf_nodes=12, min_samples_leaf=80, l2_regularization=5, early_stopping=False, random_state=0).fit(X[a], s.made.iloc[a]).predict_proba(X[b])[:, 1]
    s["pts"] = s.value * s.made; s["extra"] = s.pts - s.value * p
    return s

def shot_table(s, least, n):
    t = s.groupby("player").agg(team=("team", "last"), n=("pts", "size"), pts=("pts", "sum"), v=("extra", "sum")).reset_index()
    return t[t.n >= least].sort_values("v", ascending=False).head(n).to_dict("records")

# ---------- who was on court ----------
def walk(con, season):
    """Every event in order as (game, seq, type, team, player, from, to, home margin before it, change it makes, {team: players on court}). Substitutions apply after their own event."""
    ev = plays(con, season); fives = collections.defaultdict(lambda: collections.defaultdict(set))
    for r in con.execute("select game,team,player from box where season=? and starter=1", (season,)): fives[r[0]][r[1]].add(r[2])
    for g in con.execute("select * from games where season=? and played=1", (season,)).fetchall():
        if g["game"] not in ev: continue
        five = {g["home"]: fives[g["game"]][g["home"]], g["away"]: fives[g["game"]][g["away"]]}; t0 = m = 0
        for seq, t, typ, tm, pl, x, y in ev[g["game"]]:
            d = x - y - m; yield g, seq, typ, tm, pl, t0, max(t, t0), m, d, five
            t0 = max(t, t0); m += d
            if typ == "IN" and tm in five: five[tm].add(pl)
            elif typ == "OUT" and tm in five: five[tm].discard(pl)

def stints(con, season):
    """The stretches of play in walk: only the moments when time passes or the score changes."""
    for g, _, _, _, _, a, b, m, d, five in walk(con, season):
        if b > a or d: yield g, a, b, m, d, five

def on_court(con, season):
    """Seconds and score margin with each player on court."""
    rows = {}; end = {}
    for g, a, b, m, d, five in stints(con, season):
        end[g["game"]] = (b, m + d)
        for tm, ps in five.items():
            for p in ps: r = rows.setdefault((g["game"], g["round"], tm, p), [0, 0]); r[0] += b - a; r[1] += d if tm == g["home"] else -d
    home = {r[0]: r[1] for r in con.execute("select game,home from games where season=?", (season,))}
    return pd.DataFrame([(*k, *v, end[k[0]][0], end[k[0]][1] * (1 if home[k[0]] == k[2] else -1)) for k, v in rows.items()], columns="game round team player sec d gsec gd".split())

def on_off(c, team_games, rnd, n):
    """Margin per 40 minutes with a player minus without him. Counts only his club's games since he first played for it."""
    first = c.groupby(["team", "player"]).game.min(); tg = team_games.set_index(["team", "game"]).sort_index(); out = []
    for (tm, p), k in c.groupby(["team", "player"]):
        every = tg.loc[tm]; every = every[every["round"] >= k["round"].min()]; sec, d = k.sec.sum(), k.d.sum(); rs, rd = every.gsec.sum() - sec, every.gd.sum() - d
        if sec >= 60 * 10 * rnd and sec >= 60 * 13 * len(every) and rs >= 60 * 5 * len(every): out.append(dict(player=p, team=tm, min=sec / 60, on=d / sec * 2400, off=rd / rs * 2400, v=d / sec * 2400 - rd / rs * 2400))
    return sorted(out, key=lambda r: -r["v"])[:n]

# ---------- put it together ----------
def report(con, season):
    from .groups import UNSURE, across, lean          # it uses rate from here
    games = [dict(r) for r in con.execute("select * from games where season=? order by tip,game", (season,))]
    stored = {r[0] for r in con.execute("select game from raw where season=? group by game having count(*)=3", (season,))}
    done = [g for g in games if g["played"]]; full = [g for g in done if g["game"] in stored]
    if len(full) < 20: raise SystemExit("Not enough games in the database yet. Wait until two or three rounds have been played.")
    name = {}; [name.setdefault(g[s], g[s + "_name"]) for g in games for s in ("home", "away")]
    who = names(con); teams = sorted({g["home"] for g in games if g["phase"] == "RS"}); ix = {t: i for i, t in enumerate(teams)}
    home0 = usual_home(con, season); ev = margins(con, season); before = earlier(con, season) or (None, None); score = learn(*moments(ev, full)[:2], prior=before[0]); cv = curves(ev, full, score); sh = shooting(con, season); oc = on_court(con, season)
    tgames = oc.groupby(["team", "game"]).agg(round=("round", "first"), gsec=("gsec", "first"), gd=("gd", "first")).reset_index()
    box = pd.read_sql("select b.*,g.round from box b join games g using(season,game) where season=?", con, params=(season,))
    rs = lambda g: g["phase"] == "RS"; label = lambda r, *k: dict(i=r["player"], n=who[r["player"]], t=name[r["team"]], **{x: r[x] for x in k})
    groups = dict(con.execute("select team,grp from groups where season=?", (season,))); goals = [n for _, n in aims(groups, len(teams))]; off = lean(con, season) if groups else {}; even = level(con, season)
    called = playoffs.rounds(games, con.cup, season); regular = max(g["round"] for g in games if rs(g)); spare = playoffs.unneeded(games, con.cup, season); games = [g for g in games if g["game"] not in spare]
    rounds, prev, record, probs, scored = [], None, [], {}, set()
    numbers = sorted({g["round"] for g in done})
    for n in numbers:
        # A postponed game only counts from the round being played when it finally happened, so nothing leaks backwards.
        tips = sorted(g["tip"] for g in games if g["round"] == n); cut = (when(tips[len(tips) // 2]) + dt.timedelta(days=3)).isoformat()
        upto = [g for g in done if g["round"] <= n and when(g["tip"]).isoformat() <= cut]; past = {g["game"] for g in upto}
        for g in upto:
            if g["game"] in probs and g["game"] not in scored:
                scored.add(g["game"]); won = g["home_pts"] > g["away_pts"]; record.append(((probs[g["game"]] > .5) == won, won, probs[g["game"]]))
        mine = [g for g in games if g["round"] == n]; model = rate(upto, teams, home0); wide = across(model, teams, groups, off) if groups else model          # wide compares teams of different groups
        o = odds([g for g in upto if rs(g)], [g for g in games if rs(g) and g["game"] not in past], teams, model, groups=groups, level=even)
        standing = [dict(n=name[t], **{k: round(float(v), 3) for k, v in o[t].items() if k != "place"}, **({"up": round(float(o[t]["aim"] - prev[t]["aim"]), 3)} if prev else {}), **({"g": groups[t]} if groups else {})) for t in sorted(teams, key=lambda t: (groups.get(t, ""), -round(o[t]["xw"], 6), o[t]["place"], t))]
        res = []
        for g in mine:
            r = dict(h=name[g["home"]], a=name[g["away"]], tip=g["tip"])
            if g["game"] in probs: r["p"] = probs[g["game"]]
            if g["played"]:
                r.update(hs=g["home_pts"], as_=g["away_pts"])
                if g["game"] in cv: r.update({k: cv[g["game"]][k] for k in ("end", "pts", "swing", "low", "low_t", "low_m", "down")})
            res.append(r)
        upcoming = [g for g in games if not (g["game"] in past) and g["round"] <= n + 1]
        for g in upcoming:
            if g["game"] in probs and g["round"] <= n and when(g["tip"]).isoformat() <= cut: continue          # its round has started: the forecast made before the round stands
            if g["home"] in ix and g["away"] in ix: probs[g["game"]] = round(win_prob(*wide, ix, g), 3)
        nxt = [dict(h=name[g["home"]], a=name[g["away"]], tip=g["tip"], p=probs[g["game"]]) for g in upcoming if not g["played"] and g["game"] in probs]
        s_n, s_all, c_all = sh[sh["round"] == n], sh[sh.game.isin(past)], oc[oc.game.isin(past)]; b = box[box["round"] == n].sort_values(["plus_minus", "seconds"], ascending=False).head(5)
        late = [g if g["game"] in past else g | dict(played=0) for g in games if not rs(g)]; ko = None
        if any(g["played"] for g in late) or not any(rs(g) and g["game"] not in past for g in games):
            seen = [g for g in late if g["played"] or g["round"] <= n + 1 and g["home"] in ix and g["away"] in ix]
            ko = playoffs.view(con.cup, season, [g for g in upto if rs(g)], seen, teams, wide, groups, even, name, rounds[-1].get("ko") if rounds else None)
        few = min(n, regular)
        rounds.append(dict(n=n, name=called[n], date=tips[len(tips) // 2], phase=mine[0]["phase"], total=len(mine), games=res, odds=standing, next=nxt if len(nxt) else [],
            hot=[label(r, "pts", "v") | {"shots": int(r["n"])} for r in shot_table(s_n, 6, 5)],
            pm=[label(r, "plus_minus", "seconds", "points") for r in b.to_dict("records")],
            shot=[label(r, "pts", "v") | {"shots": int(r["n"])} for r in shot_table(s_all, max(20, 6 * few), 8)],
            onoff=[label(r, "min", "on", "off", "v") for r in on_off(c_all, tgames[tgames.game.isin(past)], few, 8)],
            rec=dict(k=len(record), hit=sum(r[0] for r in record), home=sum(r[1] for r in record)), **({"ko": ko} if ko else {}), **({"power": [[name[teams[i]], groups[teams[i]], round(float(wide[0][i] - wide[0][:-1].mean()), 1)] for i in np.argsort(-wide[0][:-1])[:10]]} if groups else {})))
        rounds[-1]["recap"] = recap.write(rounds[-1], rounds[-2] if len(rounds) > 1 else None, [(g["tip"], name[g["home"]], name[g["away"]], g["home_pts"], g["away_pts"]) for g in upto], n == numbers[-1], goals[0])
        prev = o
    ps = np.array([r[2] for r in record]); ys = np.array([r[1] for r in record], float)
    if len(ps): print(f"Forecasts this season: {sum(r[0] for r in record)} of {len(ps)} winners picked, error {np.mean((ps - ys) ** 2):.3f} (a coin flip is 0.250)")
    X, y, base = moments(ev, full, probs)
    return dict(season=season, rounds=rounds, goals=goals, **({"groups": [[g, round(v, 1), round(1.96 * UNSURE, 1)] for g, v in sorted(off.items())]} if groups else {}), forecast=probs, coef=[round(float(c), 6) for c in score], strong=[round(float(c), 6) for c in learn(X[:, :2], y, base, before[1])] if len(y) else None)
