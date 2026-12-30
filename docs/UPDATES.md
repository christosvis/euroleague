# How updates start

GitHub's own schedule was four hours late on this repo in December 2026. Of 17 daily schedules checked in other public repos, 8 were usually 4 to 7 hours late. Runs started directly begin within seconds, so the site uses a chain of those.

## The chain

1. `clock.yml` waits on a timer, then runs `euroleague/clock.py`. This compares the official schedules with `loaded.json` and `eurocup/loaded.json`, the lists of games on the live site.
2. If a finished game is missing from the site, it starts `update.yml`. It also does this once a day, at the first look after 06:00 UTC, to pick up corrected stats.
3. It then starts the next `clock.yml` run, which waits 15, 60 or 360 minutes: the longest wait that does not overshoot the next moment worth looking.

It looks for a result from 1h45 to 5h after tip-off. After that, the game is left to the morning update.

In a simulation of the 2026-27 schedule, a result was on the site 17 minutes after the final whistle in the typical case and 33 at worst. That assumes final stats arrive within 15 minutes. On the first real evening, 30 December 2026, five Euroleague results were on the site 9, 12, 15, 16 and 33 minutes after the feed called the game over. The slow one was marked as played 18 minutes late by the source. It took about 15 looks and 3 updates a day.

## Two competitions

One update does both, Euroleague first. If the EuroCup download fails, the site is still published with the EuroCup games already stored. If more than ten finished EuroCup games are missing, the EuroCup pages and the switch are left out until they are loaded. Each database has its own cache in `update.yml`. Do not put both files in one cache step: GitHub would treat it as a new cache and start from nothing.

To load a past season, run "Update the site" by hand with the season and the competition.

## The timers

Each wait is the wait timer of an environment in the repository settings: `wait-15`, `wait-60` and `wait-360`. No machine runs during the wait. **Do not delete them.** GitHub would create the environment again without a timer, so the run would not wait. The clock checks for this and stops rather than restart itself nonstop. If you change `TIMERS` in `clock.py`, change the environments and the choices in `clock.yml` too.

To create one again:

    echo '{"wait_timer":15}' | gh api -X PUT repos/christosvis/euroleague/environments/wait-15 --input -

## If it stops

`update.yml` still has GitHub's own schedule, twice a day, and also runs on every merge. Both restart the clock if no run of it is waiting. To restart it sooner, open "Clock" on the Actions page and press "Run workflow".

GitHub emails the owner about failed scheduled runs, but not about runs the clock started. A lasting problem therefore shows up in an email from the next scheduled run.

To stop the clock, disable the "Clock" workflow on the Actions page. Cancelling a waiting run only stops it until the next scheduled run or merge.
