"""Decides when the site needs an update. Run by .github/workflows/clock.yml, because GitHub's own schedule starts hours late.
Standard library only, so a look takes seconds:  python3 -m euroleague.clock"""
import datetime as dt, json, os, urllib.error, urllib.request
from . import store

SITE = "https://christosvis.github.io/euroleague/%sloaded.json"    # written by build.py: which games the live site has. %s is the competition's folder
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

def check(cup, t):
    """look() for one competition, from its schedule and what the live site has."""
    season = store.this_season(t)
    try:
        with urllib.request.urlopen(f"{SITE % store.FOLDER[cup]}?{int(t.timestamp())}", timeout=30) as r: live = json.load(r)
    except urllib.error.HTTPError as e:
        if cup == "E" or e.code != 404: raise
        return False, TIMERS[0]                 # not on the site, so nothing to keep up to date. The morning update tries again
    if live["season"] != season: live = dict(games=[], built="2000-01-01T00:00:00+00:00")
    return look([(g["gameCode"], store.when(g["utcDate"]), g["played"]) for g in store.fetch(store.api(cup, season, "games?limit=1000"))["data"]], set(live["games"]), store.when(live["built"]), t)

def main():
    found = []
    for cup in store.FOLDER:
        try: found.append(check(cup, store.now()))
        except Exception as e: print(f"::warning::Could not look at {store.CUPS[cup][1]}, so trying again within an hour: {e!r}"); found.append((False, 60))
    update, wait = any(u for u, _ in found), min(w for _, w in found)
    print(f"Update now: {'yes' if update else 'no'}. Next look in {wait} minutes.")
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as f: f.write(f"update={str(update).lower()}\nwait={wait}\n")

if __name__ == "__main__": main()
