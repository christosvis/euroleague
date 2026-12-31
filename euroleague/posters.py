"""Every shot of this season and the three before, packed for the poster page: a player or a team, over years, one season or one game.

uv run python -m euroleague.posters 2026      checks the packed shots against the box scores, season by season. Prints only."""
import sys
import numpy as np, pandas as pd
from . import store

ABC = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
STEP, WIDE, HIGH = 6, 250, 188        # positions are rounded to 6 cm; the last row means too far away to draw
LEFT, TOP = -750, -160                # where the first column and row are, in centimetres from the hoop

def pack(s):
    """Three characters per shot: position, made, and two or three."""
    x = np.clip(np.round((s.x - LEFT) / STEP), 0, WIDE - 1).astype(int); y = np.clip(np.round((s.y - TOP) / STEP), 0, HIGH - 2).astype(int).where(s.y <= 950, HIGH - 1)
    n = (y * WIDE + x) * 4 + s.made * 2 + (s.value == 3); return [ABC[k >> 12] + ABC[k >> 6 & 63] + ABC[k & 63] for k in n]

def report(con, season):
    s = pd.read_sql("select season,game,team,player,value,made,x,y from shots where season between ? and ? order by season,game,seq", con, params=(season - 3, season)); who = store.names(con)
    G = {(g["season"], g["game"]): g for g in con.execute("select * from games where season between ? and ? and played=1 order by season,tip,game", (season - 3, season))}
    teams = {g[k]: g[k + "_name"] for g in G.values() for k in ("home", "away")}; codes = sorted(teams, key=lambda t: teams[t]); tix = {t: i for i, t in enumerate(codes)}
    players = sorted(set(s.player), key=lambda p: who.get(p, p)); pix = {p: i for i, p in enumerate(players)}
    s["c"] = pack(s) if len(s) else []; by = {}
    for (y, g, t, p), c in s.groupby(["season", "game", "team", "player"], sort=False).c: by.setdefault((y, g), {}).setdefault(t, []).extend([pix[p], "".join(c)])
    out = [[y, g, r["tip"][:10], tix[r["home"]], tix[r["away"]], r["home_pts"], r["away_pts"], by[y, g].get(r["home"], []), by[y, g].get(r["away"], [])] for (y, g), r in G.items() if (y, g) in by]
    # zones and games are empty because court.js expects them; this page unpacks its own.
    return dict(season=season, players=[[p, who.get(p, p)] for p in players], teams=[[t, teams[t]] for t in codes], zones=[], games=[], all=out, abc=ABC, grid=[STEP, WIDE, HIGH, LEFT, TOP])

if __name__ == "__main__":
    season = int(sys.argv[1]) if len(sys.argv) > 1 else 2026
    for path, cup in (("euroleague.db", "E"), ("eurocup.db", "U")):
        con = store.connect(path, cup); d = report(con, season); got = {}
        for y, _, _, _, _, _, _, h, a in d["all"]:
            for side in (h, a):
                for p, c in zip(side[::2], side[1::2]): got[y, d["players"][p][0]] = got.get((y, d["players"][p][0]), 0) + len(c) // 3
        for y in sorted({k[0] for k in got}):
            box = dict(con.execute("select player,sum(fga) from box where season=? group by player", (y,))); mine = {p: n for (s, p), n in got.items() if s == y}
            print(f"{store.CUPS[cup][1]} {y}: {sum(mine.values())} shots by {len(mine)} players, {sum((box.get(p) or 0) != mine.get(p, 0) for p in set(box) | set(mine))} differ from the box scores")
