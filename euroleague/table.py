"""The official order of a regular-season table: wins, then the tie-breaks in article 19 of the 2026-27 Euroleague and EuroCup bylaws. Both competitions use the same ones.
Not covered: teams punished with a loss (19.1) and the special case of 20-0 defaults (19.6)."""
import numpy as np

def tally(played, ix, level={}):
    """What the tie-breaks need from finished games. level is {game: (home, away)} with the score after 40 minutes, for games with overtime, which the rules leave out."""
    k = len(ix); W, N, M, P, Q = (np.zeros(k) for _ in range(5)); V, D, B = (np.zeros((k, k)) for _ in range(3))
    for g in played:
        h, a = ix[g["home"]], ix[g["away"]]; x, y = level.get(g["game"], (g["home_pts"], g["away_pts"])); w, l = (h, a) if g["home_pts"] > g["away_pts"] else (a, h)
        W[w] += 1; V[w, l] += 1; B[h, a] += 1; B[a, h] += 1; D[h, a] += x - y; D[a, h] += y - x
        for t, f, c in ((h, x, y), (a, y, x)): N[t] += 1; M[t] += f - c; P[t] += f; Q[t] += f / max(c, 1)
    return dict(W=W, N=N, V=V, D=D, B=B, M=M, P=P, Q=np.round(Q, 5))

def places(W, V, D, M, B, N, P, Q):
    """Places from 1. W and M are (tables, teams), V and D (tables, teams, teams): wins and points of one team against another. B counts their meetings; N, P and Q are games, points and quotients per team.
    Every step splits each tied group by the first rule that can, then starts again with the teams still level, as the bylaws say."""
    k = W.shape[1]; pos = (W[:, None, :] > W[:, :, None]).sum(2); todo = np.arange(len(W)); short = (B < 2) & ~np.eye(k, dtype=bool)
    while len(todo):
        same = pos[todo][:, :, None] == pos[todo][:, None, :]; tied = same.sum(2) > 1; keep = tied.any(1)
        if not keep.any(): break
        todo, same = todo[keep], same[keep]; early = (same & (same & short).any(2)[:, None, :]).any(2)        # some have not met twice, so meetings do not count yet
        flat = lambda v: np.broadcast_to(v, (len(todo), k)); val = np.zeros((len(todo), k)); found = np.zeros((len(todo), k), bool)
        among = lambda v: np.where(early, 0, np.einsum("sij,sij->si", v[todo], same))
        for rule in (lambda: flat(-N), lambda: among(V), lambda: among(D), lambda: M[todo], lambda: flat(P), lambda: flat(Q)):
            v = rule(); splits = (same & (v[:, None, :] != v[:, :, None])).any(2) & ~found; val[splits] = v[splits]; found |= splits
            if (found | (same.sum(2) == 1)).all(): break
        step = (same & (val[:, None, :] > val[:, :, None])).sum(2); pos[todo] += step; todo = todo[step.any(1)]
    return pos + (np.tril(pos[:, :, None] == pos[:, None, :], -1)).sum(2) + 1                                   # level on everything: any order will do

def final(played, teams, level={}):
    """{team: place} from finished games."""
    t = tally(played, {x: i for i, x in enumerate(teams)}, level); p = places(t["W"][None], t["V"][None], t["D"][None], t["M"][None], t["B"], t["N"], t["P"], t["Q"])[0]
    return dict(zip(teams, map(int, p)))
