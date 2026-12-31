"""One page per club: results, season odds, squad, style, shots, lineups and earlier seasons.
Everything but the place in the table comes from the reports of the other pages, so a number is the same wherever it is shown."""
import collections
import numpy as np
from . import analyse, players, playoffs, table

FIVES, PAIRS = 5, 8          # most used groups of players shown

def standing(con, season):
    """{team: (place, group or None)} by the official rules, from the regular-season games played so far."""
    games = [dict(g) for g in con.execute("select * from games where season=? and phase='RS'", (season,))]; groups = dict(con.execute("select team,grp from groups where season=?", (season,))); level = analyse.level(con, season); out = {}
    teams = sorted({g[s] for g in games for s in ("home", "away")})
    for x in sorted(set(groups.values())) or [None]:
        mine = [t for t in teams if groups.get(t) == x]; done = [g for g in games if g["played"] and g["home"] in mine and g["away"] in mine]
        out |= {t: (p, x) for t, p in table.final(done, mine, level).items()}
    return out

def together(L):
    """{team: (fives, pairs)} from lineups.report, most minutes first: [[player ids], minutes, difference, adjusted, luck]."""
    out = {}
    for code, _, squad, flat in L["teams"]:
        A = np.array(flat, float).reshape(-1, L["wide"]); mask = A[:, 1].astype(np.int64); V = A[:, 2:]; five, two = (collections.defaultdict(lambda: np.zeros(V.shape[1])) for _ in range(2))
        for m in np.unique(mask):
            on = [i for i in range(len(squad)) if m >> i & 1]; s = V[mask == m].sum(0)
            if len(on) == 5: five[tuple(on)] += s
            for i in on:
                for j in on:
                    if i < j: two[i, j] += s
        out[code] = tuple([[[squad[i][0] for i in k], *players.measure(r, L["noise"])] for k, r in sorted(d.items(), key=lambda x: (-x[1][0], x[0]))[:n]] for d, n in ((five, FIVES), (two, PAIRS)))
    return out

def report(con, season, R, S, M, L, P):
    """{team: data for its page}. R, S, M, L are the reports of the matchday, scouting, shot map and lineup pages, P that of the player pages."""
    B = players.lines(con, season); who = players.store.names(con); name = players.clubs(con, season); place = standing(con, season); groups = together(L); _, league = players.shots(M); level = analyse.level(con, season)
    games = [dict(g) for g in con.execute("select * from games where season=? order by tip,game", (season,))]; spare = playoffs.unneeded(games, con.cup, season); games = [g for g in games if g["game"] not in spare]
    rounds = [r for r in R["rounds"] if r["phase"] == "RS"]; left = any(g["phase"] == "RS" and not g["played"] for g in games); out = {}
    for i, (t, _) in enumerate(M["teams"]):
        sheet = S["sheets"][t]; log = []
        for g in games:
            if t not in (g["home"], g["away"]) or not g["played"] and not g["tip"]: continue
            home = g["home"] == t; p = R["forecast"].get(g["game"]); score = ((g["home_pts"], g["away_pts"]) if home else (g["away_pts"], g["home_pts"])) if g["played"] else (None, None)
            log.append([g["round"], g["away"] if home else g["home"], int(home), *score, None if p is None else round(100 * (p if home else 1 - p)), g["tip"], int(g["game"] in level), int(g["neutral"] or 0)])
        squad = []
        for p, d in sorted(B[B.team == t].groupby("player"), key=lambda x: -x[1]["min"].sum()):
            n = len(d); squad.append([p, who.get(p, p), P[p]["pos"], n, *(round(float(d[k].sum()) / n, 1) for k in ("min", "pts", "reb", "ast", "pir")), int(d.m3.sum()), int(d.a3.sum()), int(P[p]["here"] and P[p]["team"] == t), P[p]["missed"]])
        odds = [[r["n"], o["aim"], o["also"]] for r in rounds for o in r["odds"] if o["n"] == name[t]]
        shots = [[0, int(h != i), int(a != i), [x for k in range(0, len(v), 3) for x in (v[k], v[k + 1], 0)]] for _, h, a, v in M["games"] if i in (h, a)]        # court.js only needs to know which side shot
        out[t] = dict(id=t, name=name[t], coach=sheet["coach"], place=place[t][0], group=place[t][1], log=log, odds=odds, over=not left, goals=R["goals"], squad=squad, **{k: sheet[k] for k in ("net", "net_rank", "pace", "pace_rank", "off", "dfn", "past")},
            factors=S["factors"], leaguewide=S["league"], lpace=S["lpace"], fives=groups[t][0], pairs=groups[t][1], least=L["least"], league=league, zones=M["zones"], wide=M["wide"], step=M["step"], players=[], teams=[], games=shots,
            names={c: name[c] for c in {x[1] for x in log} if c in name})
    return out
