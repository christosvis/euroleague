"""Decides when the site needs an update. Run by .github/workflows/clock.yml, because GitHub's own schedule starts hours late.
Standard library only, so a look takes seconds:  python3 -m euroleague.clock"""
import datetime as dt, json, os, urllib.request
from . import store

SITE = "https://christosvis.github.io/euroleague/loaded.json"    # written by build.py: which games the live site has
TIMERS = (360, 60, 15)     # minutes. Each needs an environment named wait-<minutes> in the repository settings
FIRST, LAST = 105, 300     # minutes after tip-off to start looking for a result, and to leave it to the morning
MORNING = 6                # UTC hour of the daily update, which also picks up corrected stats

def look(games, loaded, built, t):
    """games: [(code, tip, played)]. Returns (update now?, minutes until the next look)."""
    m = dt.timedelta(minutes=1); morning = t.replace(hour=MORNING, minute=0, second=0, microsecond=0)
    if morning > t: morning -= dt.timedelta(days=1)
    open_ = [(tip, played) for code, tip, played in games if code not in loaded and t < tip + LAST * m]
    update = built < morning or any(played for _, played in open_)
    due = min([morning + dt.timedelta(days=1)] + [max(tip + FIRST * m, t) for tip, _ in open_])
    return update, next((w for w in TIMERS if t + w * m <= due), TIMERS[-1])

def main():
    try:
        t = store.now(); season = store.this_season(t); old = dict(season=season, games=[], built="2000-01-01T00:00:00+00:00")
        games = [(g["gameCode"], store.when(g["utcDate"]), g["played"]) for g in store.fetch(f"{store.API}/E{season}/games?limit=1000")["data"]]
        with urllib.request.urlopen(f"{SITE}?{int(t.timestamp())}", timeout=30) as r: live = json.load(r)
        if live["season"] != season: live = old
        update, wait = look(games, set(live["games"]), store.when(live["built"]), t)
    except Exception as e: print(f"::warning::Could not look, so trying again in an hour: {e!r}"); update, wait = False, 60
    print(f"Update now: {'yes' if update else 'no'}. Next look in {wait} minutes.")
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as f: f.write(f"update={str(update).lower()}\nwait={wait}\n")

if __name__ == "__main__": main()
