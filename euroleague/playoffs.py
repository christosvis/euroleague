"""After the regular season: names of the rounds, the series so far, and each team's chance of going further.
Pairings and home games follow article 18 of the 2026-27 bylaws. A season with another format still shows its series, without chances."""
import collections
import numpy as np
from . import table

NAMES = {"PI": "Play-in", "PO": "Playoffs", "FF": "Final Four", "8F": "Eighthfinals", "4F": "Quarterfinals", "2F": "Semifinals", "Final": "Finals"}
AFTER = {"RS": "regular season", "PI": "play-in", "PO": "playoffs", "FF": "Final Four", "8F": "eighthfinals", "4F": "quarterfinals", "2F": "semifinals", "Final": "finals"}
HOME = {1: "h", 2: "hah", 3: "hhaah"}         # wins needed: where the higher-placed team plays
SIMS = 10000

def need(cup, season, phase):
    """Wins that decide a series."""
    if cup == "E": return 3 if phase == "PO" else 1
    return 2 if season >= 2026 or phase in ("2F", "Final") and season >= 2023 else 1

def label(cup, season, phase, k):
    """Name of the k-th round of a phase, for headings."""
    if phase == "PI": return ("Play-in", "Last play-in game")[min(k, 2) - 1]
    if phase == "FF": return ("Final Four semifinals", "Final")[min(k, 2) - 1]
    return NAMES[phase] + (f", game {k}" if need(cup, season, phase) > 1 else "")

def rounds(games, cup, season):
    """{round: name} for every round in the schedule."""
    first = {}; [first.__setitem__(g["phase"], min(g["round"], first.get(g["phase"], 999))) for g in games]
    return {g["round"]: label(cup, season, g["phase"], g["round"] - first[g["phase"]] + 1) if g["phase"] in NAMES else f"Round {g['round']}" for g in games}

def series(games, cup, season):
    """Every pairing so far as (phase, home team of the first game, other team, wins, wins, {team: wins} by game), in playing order."""
    out = {}
    for g in sorted((g for g in games if g["phase"] in NAMES), key=lambda g: (g["tip"], g["game"])):
        s = out.setdefault((g["phase"], frozenset((g["home"], g["away"]))), dict(phase=g["phase"], a=g["home"], b=g["away"], won=[], games=[])); s["games"].append(g)
        if g["played"]: s["won"].append(g["home"] if g["home_pts"] > g["away_pts"] else g["away"])
    for s in out.values(): s["s"] = [s["won"].count(s[x]) for x in "ab"]; s["over"] = max(s["s"]) >= need(cup, season, s["phase"])
    return list(out.values())

def unneeded(games, cup, season):
    """Codes of games still in the schedule although their series is over."""
    return {g["game"] for s in series(games, cup, season) if s["over"] for g in s["games"] if not g["played"]}

class Bracket:
    """Plays the knockout rounds many times from where they are now."""
    def __init__(s, cup, season, regular, found, teams, model, groups, level, seed=0):
        w, cov, sd = model; s.rng = np.random.default_rng(seed); s.ix = {t: i for i, t in enumerate(teams)}; s.teams = teams; s.cup, s.season, s.sd = cup, season, sd
        s.draw = s.rng.multivariate_normal(w, cov, SIMS, method="cholesky"); s.pairs = []; s.found = {(x["phase"], frozenset((s.ix[x["a"]], s.ix[x["b"]]))): [s.ix[t] for t in x["won"]] for x in found}
        t = table.tally(regular, s.ix, level); s.place = {}
        for g in sorted(set(groups.values())) or [None]: s.place |= {(n, g): x for x, n in table.final([r for r in regular if groups.get(r["home"]) == g], [x for x in teams if groups.get(x) == g], level).items()}
        # Who gets home advantage: place, then share of wins, wins, points difference, points, quotients
        key = {x: (n, -t["W"][s.ix[x]] / max(t["N"][s.ix[x]], 1), -t["W"][s.ix[x]], -t["M"][s.ix[x]], -t["P"][s.ix[x]], -t["Q"][s.ix[x]]) for (n, _), x in s.place.items()}
        s.high = np.zeros(len(teams), int); s.high[[s.ix[x] for x in sorted(key, key=key.get)]] = range(len(teams))
    def seed(s, n, g=None): return np.full(SIMS, s.ix[s.place[n, g]])
    def tie(s, phase, x, y):
        """(winners, losers) of one pairing. x and y hold a team per simulation."""
        up = s.high[x] <= s.high[y]; x, y = np.where(up, x, y), np.where(up, y, x); n = need(s.cup, s.season, phase); won = np.zeros((2, SIMS), int); rows = np.arange(SIMS)
        for (ph, two), wins in s.found.items():
            if ph != phase: continue
            i, j = two; hit = (x == i) & (y == j) | (x == j) & (y == i)
            for w in wins: won[0] += hit & (x == w); won[1] += hit & (y == w)
        gap = s.draw[rows, x] - s.draw[rows, y]
        for k, where in enumerate(HOME[n]):
            on = (won.sum(0) == k) & (won.max(0) < n); d = gap + (0 if phase == "FF" else s.draw[:, -1] * (1 if where == "h" else -1)) + s.rng.normal(0, s.sd, SIMS); won[0] += on & (d > 0); won[1] += on & (d <= 0)
        first = won[0] > won[1]; win, lose = np.where(first, x, y), np.where(first, y, x)
        if (x == x[0]).all() and (y == y[0]).all(): s.pairs.append(dict(phase=phase, a=s.teams[x[0]], b=s.teams[y[0]], p=float(first.mean())))
        return win, lose
    def play(s):
        """[(stage, the teams that reach it in each simulation)]"""
        t, S = s.tie, s.seed
        if s.cup == "E":
            w1, l1 = t("PI", S(7), S(8)); w2, _ = t("PI", S(9), S(10)); w3, _ = t("PI", l1, w2); PO = [(S(1), w3), (S(4), S(5)), (S(3), S(6)), (S(2), w1)]
            A, B, C, D = (t("PO", *p)[0] for p in PO); (a, x), (b, y) = t("FF", A, B), t("FF", D, C); champ, _ = t("FF", a, b)
            if any(p == "FF" and two == frozenset((x[0], y[0])) for p, two in s.found): t("FF", x, y)      # the game for third place, played in some years
            return [("playoffs", sum(PO, ())), ("Final Four", (A, B, C, D)), ("final", (a, b)), ("title", (champ,))]
        E = [t("8F", S(m, g), S(n, h))[0] for m, g, n, h in ((1, "A", 4, "B"), (2, "C", 3, "D"), (2, "D", 3, "C"), (1, "B", 4, "A"), (1, "D", 4, "C"), (2, "A", 3, "B"), (2, "B", 3, "A"), (1, "C", 4, "D"))]
        Q = [t("4F", *E[i:i + 2])[0] for i in range(0, 8, 2)]; F = [t("2F", *Q[i:i + 2])[0] for i in (0, 2)]; return [("quarterfinals", E), ("semifinals", Q), ("finals", F), ("title", t("Final", *F)[:1])]

def known(cup, season, groups):
    """Whether Bracket plays this season's format. The Euroleague's for 2027-28 is not out: 24 teams, the best six straight to the playoffs, 7th to 12th for the last two places, pairings unknown."""
    return 2023 <= season < 2027 if cup == "E" else season >= 2026 and sorted(set(groups.values())) == list("ABCD")

def view(cup, season, regular, late, teams, model, groups, level, name, before=None):
    """What the page shows about the knockout rounds. regular and late are the finished regular-season games, and every knockout game that counts, with results known by then."""
    found = series(late, cup, season); shown = [dict(x) for x in found]; odds = goals = None
    if known(cup, season, groups):
        b = Bracket(cup, season, regular, found, teams, model, groups, level); stages = b.play(); ours = {(p["phase"], frozenset((p["a"], p["b"]))): p for p in b.pairs}; odd = [x for x in found if (x["phase"], frozenset((x["a"], x["b"]))) not in ours]
        if odd: print(f"  CHECK: the schedule has {odd[0]['a']} against {odd[0]['b']}, which the bracket does not. The page shows no playoff chances")
        else:
            for x in shown: p = ours.pop((x["phase"], frozenset((x["a"], x["b"])))); x["p"] = p["p"] if p["a"] == x["a"] else 1 - p["p"]
            shown += [p | dict(s=[0, 0], over=False, games=[]) for p in ours.values()]; goals = [n for n, _ in stages]
            share = np.array([np.bincount(np.concatenate(v), minlength=len(teams)) / SIMS for _, v in stages]); old = {r["n"]: r["reach"][-1] for r in (before or {}).get("odds") or []}
            odds = [dict(n=name[teams[i]], reach=[round(float(v), 4) for v in share[:, i]], **({"up": round(float(share[-1, i] - old[name[teams[i]]]), 4)} if name[teams[i]] in old else {})) for i in sorted(range(len(teams)), key=lambda i: (*-share[::-1, i], teams[i])) if share[0, i]]
    order = list(NAMES); going = {x["phase"] for x in shown if not x["over"]}; shown.sort(key=lambda x: (x["phase"] not in going, order.index(x["phase"]) * (1 if x["phase"] in going else -1)))      # what is being played first, then the finished ones backwards
    return dict(goals=goals, odds=odds, stages=[dict(name=NAMES[p], need=need(cup, season, p), series=[dict(a=name[x["a"]], b=name[x["b"]], s=x["s"], over=x["over"], **({"p": round(x["p"], 3)} if "p" in x else {}),
        games=[[name[g["home"]], g["home_pts"], g["away_pts"]] for g in x["games"] if g["played"]], next=next((g["tip"] for g in x["games"] if not g["played"]), None)) for x in shown if x["phase"] == p]) for p in dict.fromkeys(x["phase"] for x in shown)])

if __name__ == "__main__":        # used by .github/workflows/past.yml: the knockout rounds of a finished season, as Matchday would have shown them
    import sys
    from . import analyse, build, store
    for c in store.CUPS:
        for r in analyse.report(store.connect(build.ROOT / store.CUPS[c][0], c), int(sys.argv[1]))["rounds"]:
            if r.get("ko"): print(f"\n{store.CUPS[c][1]}, {r['name']}: " + "\n".join(r["recap"])); print([(o["n"], o["reach"]) for o in (r["ko"]["odds"] or [])[:4]])
