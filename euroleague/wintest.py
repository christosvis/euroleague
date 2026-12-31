"""Does the in-game win chance hold up? Fits it on past seasons and scores it on a season it has never seen.

uv run python -m euroleague.wintest 2026        needs the past seasons in the database; prints results, changes nothing"""
import sys
import numpy as np
from scipy.special import expit
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold
from . import analyse as A, store
from .analyse import left

EVEN = np.arange(0, 2400, 30)                         # every half minute, as the page's model has always used
LATE = np.unique(np.r_[EVEN, np.arange(2285, 2400, 5)])          # and every five seconds in the last two minutes

def strength(con, season):
    """Pre-game chance of a home win from earlier rounds only, for regular-season games from round 4."""
    G = [dict(r) for r in con.execute("select * from games where season=? and played=1 and phase='RS' order by round", (season,))]
    T = sorted({g["home"] for g in G} | {g["away"] for g in G}); ix = {t: i for i, t in enumerate(T)}; h0 = A.usual_home(con, season); out = {}
    for n in sorted({g["round"] for g in G if g["round"] > 3}):
        model = A.rate([g for g in G if g["round"] < n], T, h0)
        out.update({g["game"]: A.win_prob(*model, ix, g) for g in G if g["round"] == n})
    return out

def table(con, season, grid):
    """One row per game and moment: game, time, home margin, home won, pre-game log-odds (nan if unknown)."""
    pre = strength(con, season); rows = []
    for g, (t, m) in A.margins(con, season).items():
        won, end = con.execute("select home_pts>away_pts,? from games where season=? and game=?", (int(t.max()), season, g)).fetchone()
        at = np.r_[grid, np.arange(2400, end, 30)]; p = pre.get(g, np.nan)
        rows.append(np.c_[np.full(len(at), season * 1000 + g), at, m[np.searchsorted(t, at, side="right") - 1], np.full(len(at), won), np.full(len(at), np.log(p / (1 - p)))])
    return np.vstack(rows).astype(float)

def scaled(c):
    return lambda d: np.c_[d[:, 2] / np.sqrt(left(d[:, 1]) / 60 + c), d[:, 2] / 40, np.sqrt(left(d[:, 1]) / 2400)]
def raw(d): return np.c_[d[:, 2], left(d[:, 1])]

def logit(X, y): return LogisticRegression(C=10, fit_intercept=False, max_iter=1000).fit(X, y)
def trees(X, y): return HistGradientBoostingClassifier(max_iter=150, learning_rate=.05, max_leaf_nodes=8, min_samples_leaf=400, monotonic_cst=[1, 0], early_stopping=False, random_state=0).fit(X, y)

def home_edge(X, y, w):
    """The home weight alone, with the two score weights held at w."""
    h = w[2]
    for _ in range(20): p = expit(X[:, :2] @ w[:2] + X[:, 2] * h); h += (X[:, 2] @ (y - p)) / (X[:, 2] ** 2 @ (p * (1 - p)))
    return h

# name: (rows to learn from, features, learner). The first is the page's model.
FORMS = {"page's form": ("even", scaled(.15), logit), "page's form, last minutes added": ("late", scaled(.15), logit), "less give at the end (0.05)": ("late", scaled(.05), logit),
         "more give at the end (0.5)": ("late", scaled(.5), logit), "decision trees": ("late", raw, trees)}

def fit(form, train):
    grid, f, learn = FORMS[form]; d = train[(train[:, 1] < 2400) & (np.isin(train[:, 1], EVEN) if grid == "even" else True)]
    model = learn(f(d), d[:, 3]); return model, lambda x: np.clip(model.predict_proba(f(x))[:, 1], 1e-4, 1 - 1e-4)

def brier(p, d): return (p - d[:, 3]) ** 2
def logloss(p, d): return -np.log(np.where(d[:, 3] == 1, p, 1 - p))

def gap(a, b, d, reps=2000):
    """Mean of a-b with a 95% range, resampling whole games because moments of one game move together."""
    _, g = np.unique(d[:, 0], return_inverse=True); s = np.bincount(g, a - b); n = np.bincount(g); r = np.random.default_rng(0).integers(0, len(n), (reps, len(n)))
    lo, hi = np.percentile(s[r].sum(1) / n[r].sum(1), [2.5, 97.5]); return f"{(a - b).mean():+.4f} ({lo:+.4f} to {hi:+.4f})"

def report(con, test):
    seasons = [r[0] for r in con.execute("select distinct season from events order by 1")]; past = [s for s in seasons if s < test]
    print(f"Learn from {past}, test on {test}")
    if len(past) < 2 or test not in seasons: raise SystemExit("This needs at least two past seasons with play-by-play. See 'Past seasons' in docs/PLAN.md.")
    D = {s: table(con, s, LATE) for s in past + [test]}
    for s, d in D.items():
        g = d[np.unique(d[:, 0], return_index=True)[1]]; ot = len(np.unique(d[d[:, 1] >= 2400, 0])); two = len(np.unique(d[d[:, 1] >= 2700, 0]))
        print(f"  {s}: {len(g)} games, home won {g[:, 3].mean():.3f}, overtime {ot}, more than one overtime {two}")

    print("\n1. Pick the form on past seasons only: each season scored by a model that learned from the others")
    score = {}
    for form in FORMS:
        part = []
        for s in past: part.append((D[s], fit(form, np.vstack([D[o] for o in past if o != s]))[1](D[s])))
        d, p = np.vstack([x[0] for x in part]), np.concatenate([x[1] for x in part]); score[form] = p
        reg = d[:, 1] < 2400; end = reg & (d[:, 1] >= 2280); even = np.isin(d[:, 1], EVEN)
        print(f"  {form:34s} brier {brier(p, d)[even].mean():.4f}  log loss {logloss(p, d)[even].mean():.4f} | last two minutes {brier(p, d)[end].mean():.4f} {logloss(p, d)[end].mean():.4f}")
    first = score["page's form"]
    for form in list(FORMS)[1:]: print(f"  {form:34s} log loss minus page's form: all {gap(logloss(score[form], d)[even], logloss(first, d)[even], d[even])}, last two minutes {gap(logloss(score[form], d)[end], logloss(first, d)[end], d[end])}")

    print(f"\n2. Test on {test}, never used above")
    d = D[test]; train = np.vstack([D[s] for s in past]); P = {}
    for form in FORMS:
        model, P[form] = fit(form, train); P[form] = P[form](d)
        if hasattr(model, "coef_"): print(f"  {form}: weights {[round(float(w), 4) for w in model.coef_[0]]}")
    own = np.zeros(len(d))
    for a, b in GroupKFold(10).split(d, groups=d[:, 0]): own[b] = fit("page's form", d[a])[1](d[b])
    P[f"page today, learns from {test}"] = own; P["always the past home win rate"] = np.full(len(d), train[np.isin(train[:, 1], [0]), 3].mean())
    t, m = d[:, 1], np.abs(d[:, 2]); even = np.isin(t, EVEN)
    parts = {"all": even, "Q1": even & (t < 600), "Q2": even & (t >= 600) & (t < 1200), "Q3": even & (t >= 1200) & (t < 1800), "Q4": even & (t >= 1800), "last 2 min": (t >= 2280) & (t < 2400),
             "last 2 min, within 6": (t >= 2280) & (t < 2400) & (m <= 6), "overtime": t >= 2400}
    for name, loss in (("brier", brier), ("log loss", logloss)):
        print(f"  {name:38s}" + "".join(f"{k:>22s}" for k in parts))
        for k, p in P.items(): print(f"    {k:36s}" + "".join(f"{loss(p, d)[i].mean():22.4f}" if i.any() else f"{'-':>22s}" for i in parts.values()))
    today = P[f"page today, learns from {test}"]
    for form in FORMS:
        print(f"  {form}, past seasons, minus page today: " + "; ".join(f"{k} brier {gap(brier(P[form], d)[i], brier(today, d)[i], d[i])}" for k, i in parts.items() if k in ("all", "last 2 min")))

    print("\n3. Said against happened")
    for k in ("page's form", "page's form, last minutes added", f"page today, learns from {test}"):
        for what, i in (("all", even), ("last 2 min", parts["last 2 min"])):
            print(f"  {k}, {what}: " + "  ".join(f"{P[k][i & j].mean():.2f}/{d[i & j, 3].mean():.2f} ({len(np.unique(d[i & j, 0]))} games)" for a in np.arange(0, 1, .1) if (i & (j := (P[k] >= a) & (P[k] < a + .1))).any()))

    print("\n4. Is it the home edge? Each season in turn: learned from other past seasons, from itself (unseen games), or a mix (others' score weights, its own home edge)")
    S = []
    for s in past + [test]:
        d = D[s]; d = d[np.isin(d[:, 1], EVEN)]; f = scaled(.15); X = f(d); o = np.vstack([D[q] for q in past if q != s]); o = o[np.isin(o[:, 1], EVEN)]
        w = logit(f(o), o[:, 3]).coef_[0]; other = expit(X @ w); own, mix = np.zeros(len(d)), np.zeros(len(d)); homes = []
        for a, b in GroupKFold(10).split(d, groups=d[:, 0]):
            own[b] = expit(X[b] @ logit(X[a], d[a, 3]).coef_[0]); h = home_edge(X[a], d[a, 3], w); homes.append(h); mix[b] = expit(X[b] @ np.r_[w[:2], h])
        print(f"  {s}: home edge at tip-off, others {expit(w[2]):.3f}, own {expit(np.mean(homes)):.3f}, games won at home {d[d[:, 1] == 0, 3].mean():.3f} | brier others {brier(other, d).mean():.4f}, own {brier(own, d).mean():.4f}, mix {brier(mix, d).mean():.4f}"
              f" | others minus own {gap(brier(other, d), brier(own, d), d)}, mix minus own {gap(brier(mix, d), brier(own, d), d)}")
        g = lambda x: np.c_[f(x)[:, :2], x[:, 4] * np.sqrt(left(x[:, 1]) / 2400)]; k = lambda x: ~np.isnan(x[:, 4])     # pre-game odds already hold the home edge
        full = np.zeros(len(d)); full[k(d)] = expit(g(d[k(d)]) @ logit(g(o[k(o)]), o[k(o), 3]).coef_[0]); S.append((s, d[k(d)], full[k(d)], own[k(d)]))

    print("\n5. Would knowing the stronger team help? Regular season from round 4, against a model learned from the same season")
    for name, sel in [(str(s[0]), [s]) for s in S] + [("past seasons", S[:-1])]:
        d, full, own = (np.concatenate([x[i] for x in sel]) for i in (1, 2, 3))
        print(f"  {name}: " + "; ".join(f"{k} without {brier(own, d)[i].mean():.4f} with {brier(full, d)[i].mean():.4f} ({gap(brier(full, d)[i], brier(own, d)[i], d[i])})" for k, i in (("all", d[:, 1] >= 0), ("tip-off", d[:, 1] == 0), ("half-time", d[:, 1] == 1200), ("Q4", d[:, 1] >= 1800))))

START = (10, 20, 40, 80, 160)           # games played so far

def start(con, test):
    """How should a new season begin? After n games, learned from this season alone, from past seasons alone, or from both, scored on the next 40 games. Then what knowing the forecast adds."""
    seasons = [r[0] for r in con.execute("select distinct season from events order by 1")]; ev, G, pre = {}, {}, {}
    if len(seasons) < 3: return print("Not enough seasons for the start of a season")
    for s in seasons: ev[s] = A.margins(con, s); G[s] = [dict(g) for g in con.execute("select * from games where season=? and played=1 order by tip,game", (s,)) if g["game"] in ev[s]]; pre[s] = A.forecasts(con, s)
    keep = (0, 10, 20, 40, 80, 160, 1e6)
    for name, known in (("score only", False), ("with the forecast", True)):
        print(f"\n6. {store.CUPS[con.cup][1]}, {name}: brier on the next 40 games, by games played so far and how many games past seasons count for")
        print(f"  {'games so far':>14s}" + "".join(f"{'past only' if k > 1e5 else k:>12}" for k in keep)); M = {s: [A.moments(ev[s], [g], pre[s] if known else None) for g in G[s]] for s in seasons}; cut = slice(0, 2 if known else 3); total = {}
        join = lambda l: tuple(np.concatenate(v) for v in zip(*l))
        for n in START:
            out = {k: [] for k in keep}
            for s in seasons:
                if len(G[s]) < n + 20: continue
                X, y, b = join([m for o in seasons if o != s for m in M[o]]); X = X[:, cut]; w = A.learn(X, y, b); prior = (w, A.information(X, w, b, len(y) / 80)); a, c, d = join(M[s][:n]); a = a[:, cut]; e, f, g = join(M[s][n:n + 40]); e = e[:, cut]
                for k in keep: out[k].append((expit(g + e @ (A.learn(a, c, d, prior, k) if k else A.learn(a, c, d))) - f) ** 2)
            print(f"  {n:14d}" + "".join(f"{np.concatenate(v).mean():12.4f}" for v in out.values()))
            for k, v in out.items(): total.setdefault(k, []).append(np.concatenate(v).mean())
        print(f"  {'mean':>14s}" + "".join(f"{np.mean(v):12.4f}" for v in total.values()))
    print(f"\n7. {store.CUPS[con.cup][1]}: each season, both ways learned from it (unseen games) with past seasons worth {A.PAST_GAMES} games. The last column lets the forecast's weight vary")
    for s in seasons:
        g = [x for x in G[s] if x["game"] in pre[s]]; X, y, _ = A.moments(ev[s], g); _, _, b = A.moments(ev[s], g, pre[s]); ids = np.repeat(np.arange(len(g)), 80); others = lambda k: join([A.moments(ev[o], G[o], pre[o] if k else None) for o in seasons if o != s])
        P = []
        for k in (0, 1, 2):
            U = [X, X[:, :2], np.c_[X[:, :2], b]][k]; base = b if k == 1 else b * 0; OX, oy, ob = others(k > 0); O = [OX, OX[:, :2], np.c_[OX[:, :2], ob]][k]; ob = ob if k == 1 else ob * 0; w = A.learn(O, oy, ob); prior = (w, A.information(O, w, ob, len(oy) / 80)); p = np.zeros(len(y))
            for a, c in GroupKFold(10).split(U, groups=ids): p[c] = expit(base[c] + U[c] @ A.learn(U[a], y[a], base[a], prior))
            P.append((p - y) ** 2)
        d = np.c_[ids, ids]; t = np.tile(np.arange(80), len(g)); q = lambda i: f"{P[0][i].mean():.4f} {P[1][i].mean():.4f} {P[2][i].mean():.4f}"
        print(f"  {s}: {len(g)} games, all {q(t >= 0)}, tip-off {q(t == 0)}, half-time {q(t == 40)}, last quarter {q(t >= 60)} | with forecast minus without {gap(P[1], P[0], d)} | forecast weight {w[2]:.2f}")

if __name__ == "__main__":
    test = int(sys.argv[1]) if len(sys.argv) > 1 else 2026
    report(store.connect("euroleague.db"), test); start(store.connect("euroleague.db"), test); start(store.connect("eurocup.db", "U"), test)
