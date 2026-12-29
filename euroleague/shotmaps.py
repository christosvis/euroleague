"""Every shot of the season, packed small enough to explore in the browser."""
import numpy as np, pandas as pd
from . import analyse
from .store import names

# Order matters: the page reads zones by position.
ZONES = [("At the rim", 2), ("Short twos", 2), ("Mid-range twos", 2), ("Corner threes", 3), ("Non-corner threes", 3)]
STEP = 10             # positions are rounded to 10 cm
WIDE = 200            # columns in a packed position; x runs from -100 to 99 steps
MIN_EXTRA = 60        # attempts before points above expected is shown

def zone(s):
    """0 to 4, as in ZONES. Two or three comes from the official call, not the position."""
    d = np.hypot(s.x, s.y)
    return np.select([(s.value == 3) & (s.y <= 147.5), s.value == 3, d <= 125, d <= 300], [3, 4, 0, 1], 2)

def pack(s):
    """Two whole numbers per shot: where, and what (made 1, by the home team 2, zone x 4)."""
    x = np.clip(np.round(s.x / STEP), -100, 99).astype(int); y = np.clip(np.round(s.y / STEP) + 20, 0, 199).astype(int)
    return y * WIDE + x + 100, s.made + 2 * s.home + 4 * zone(s)

def report(con, season):
    s = analyse.shooting(con, season).copy().sort_values(["round", "game", "seq"])
    games = pd.read_sql("select game,round,home,away,home_name,away_name from games where season=?", con, params=(season,)).set_index("game")
    s["home"] = (s.team == s.game.map(games.home)).astype(int)
    who = names(con)
    teams = {**dict(zip(games.away, games.away_name)), **dict(zip(games.home, games.home_name))}
    codes = sorted(set(s.team), key=lambda t: teams[t]); tix = {t: i for i, t in enumerate(codes)}
    # Totals must agree with the box scores, player by player.
    box = pd.read_sql("select player,sum(fga) n from box where season=? group by player", con, params=(season,)).set_index("player").n
    off = (s.groupby("player").size().reindex(box.index, fill_value=0) != box).sum()
    if off: print(f"  CHECK: shot totals differ from the box scores for {off} players")
    p = s.groupby("player").agg(team=("team", "last"), n=("made", "size"), extra=("extra", "sum")).reset_index()
    p["name"] = p.player.map(who); p = p.sort_values("name").reset_index(drop=True); pix = {k: i for i, k in enumerate(p.player)}
    where, what = pack(s); s["where"], s["what"], s["p"] = where, what, s.player.map(pix)
    return dict(season=season, round=int(s["round"].max()), step=STEP, wide=WIDE, zones=ZONES,
        teams=[[t, teams[t]] for t in codes],
        players=[[r.player, r.name_, tix[r.team], round(r.extra, 1) if r.n >= MIN_EXTRA else None] for r in p.rename(columns={"name": "name_"}).itertuples()],
        games=[[int(games["round"][g]), tix[games.home[g]], tix[games.away[g]], np.c_[k["where"], k.what, k.p].ravel().tolist()] for g, k in s.groupby("game", sort=False)])
