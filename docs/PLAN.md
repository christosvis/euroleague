# Plan

What is built, what comes next, and what "done" means for each. Items are in the suggested order; the owner decides changes.

**Status:** Done, Ready (can start now), Waiting (needs something first), Owner (needs the owner's decision).

| # | Item | Kind | Status |
|---|---|---|---|
| 0 | Matchday page | Page | Done |
| 1 | Past seasons in the database | Groundwork | Ready |
| 2 | Shot maps | Page | Done |
| 3 | Opponent scouting sheet | Page | Ready |
| 4 | Lineup explorer | Page | Ready |
| 5 | Live game page | Page | Ready |
| 6 | Similar player finder | Page | Waiting for 1 |
| 7 | Automatic round recap | Text | Ready |
| 8 | Beat the model | Game | Owner |
| 9 | Ask-the-data assistant | Tool | Owner |
| 10 | Shot map posters | Print | Owner |
| Q1 to Q9 | Questions worth asking | Articles | See below |

## 0. Matchday page

Live at https://christosvis.github.io/euroleague/. It already covers the "season odds tracker" idea: odds after every round, the change, and a small history chart per team.

Left to do:

- [ ] Check it on the first play-in and playoff rounds. It has only been run on the regular season. Season odds should freeze and playoff series need their own view.
- [ ] Use the official tie-break rules in the season odds.

## 1. Past seasons in the database

Several items below need more than one season.

- **Build:** run the "Update the site" workflow with `load_season` set to 2025, then 2024 and 2023, one at a time. Locally: `uv run update.py --season 2025 --no-build`.
- **Watch for:** about 1,200 requests a season, so 25 minutes or more each. The workflow cache can be evicted; a lost cache reloads only the current season.
- **Done when:** three past seasons pass `store.problems`, any failures are listed in `DATA.md`, and the in-game win model is fitted on past seasons and tested on this one.

## 2. Shot maps

Live at https://christosvis.github.io/euroleague/shots.html, for the league, every team (shots taken and allowed) and every player. Link to a view with `#team-OLY`, `#team-OLY-allowed` or `#player-P003469`.

For item 3, reuse `shotmaps.zone` and `shotmaps.ZONES` for the five shooting areas, and the map drawing in `pages/shots.html`.

Left to do:

- [ ] Check left and right against video of one game. The map follows the feed, which has not been verified.
- [ ] Move the court drawing into a shared file once a second page needs it.

## 3. Opponent scouting sheet

- **Shows:** one printable page per team: shot maps for and against, pace, the four factors (shooting, turnovers, rebounds, free throws) with league rank, who changes the game when he comes on, who finishes close games, last five results.
- **Data:** all tables, plus item 2.
- **Watch for:** possessions are estimated as attempts − offensive rebounds + turnovers + 0.44 × free throws. Label close-game numbers with their minutes.
- **Done when:** all 20 teams have a sheet and it prints on two pages.

## 4. Lineup explorer

- **Shows:** pick a team, then mark players on or off. See minutes, points scored and allowed per 100 possessions, shot mix and rebounding.
- **Data:** stints, meaning unbroken stretches with the same ten players. Extend `analyse.on_court` to return them.
- **Watch for:** samples shrink fast. Show minutes first and dim anything under 100. Do not rank five-man lineups.
- **Done when:** a pair's minutes add up to the team's total across all four on/off combinations.

## 5. Live game page

- **Shows:** tonight's games with score, win chance and shot map, refreshed while they are played.
- **How:** in the visitor's browser, straight from the API, which allows it. Export the in-game model's three coefficients to the page. No server needed.
- **Watch for:** poll one game at a time, at most every 30 seconds, and only while the tab is visible. The `Live` flag exists but has never been watched during a game; do that first and write down what changes.
- **Done when:** it has been watched through a full live game, including the end, and shows a clear message when nothing is on.

## 6. Similar player finder

- **Shows:** choose a player and see the ten closest by shot locations, usage, playmaking and rebounding, across seasons and EuroCup.
- **Needs:** item 1, and EuroCup support in `store.py`, where the competition code `E` is fixed today.
- **Watch for:** pull low-minute players toward the average before comparing. Say which traits made two players match.
- **Done when:** a player's own previous season usually ranks near the top of his list.

## 7. Automatic round recap

- **Shows:** a few paragraphs per round and an RSS feed.
- **How:** start with sentences built from the numbers, as the matchday headline does. No language model, so nothing can be made up and there is no cost.
- **Done when:** recaps for every past round read well and each figure matches the matchday page.

## 8. Beat the model

- **Shows:** friends pick winners each round against the forecast, with a season table.
- **Owner decides:** where picks are stored. GitHub Pages cannot save anything, so this needs a small backend and a privacy note, or picks kept only in each visitor's browser with a code to share.
- **Watch for:** lock picks at tip-off. Score by confidence as well as right or wrong. No money.

## 9. Ask-the-data assistant

- **Shows:** a question such as "Olympiacos with and without Vezenkov", answered from the database, with the query visible.
- **Owner decides:** it needs a paid model key and a backend that hides it, plus a spending limit. A free first step is a local command-line version using the owner's own key.
- **Watch for:** read-only database access, a row and time limit, and "I cannot answer that" as a valid answer.
- **Done when:** it gets at least 45 of 50 written test questions right.

## 10. Shot map posters

- **Shows:** a career or a famous game as a print-ready file.
- **Owner decides:** nothing may be sold before image, name and data rights are checked.

---

## Questions worth asking

Each becomes a short article page: the answer, one main chart, how sure we are, and the method. A clear "we cannot tell" is a good result.

| # | Question | Approach | Needs | Main trap |
|---|---|---|---|---|
| Q1 | Is the mid-range dying? | Share and value of twos beyond 3 m by season and team | Item 1 | Free throws are not in shot data, which undersells the rim |
| Q2 | Is home court really worth less this season? | Follow the 54% home win rate (63% over the previous 20 seasons) to the end of the season | Ready | Home teams won only 21 of 55 games decided by five points or fewer, which may be luck |
| Q3 | What do timeouts buy? | Points per possession right after a timeout against normal play | Item 1 | Timeouts are called after bad spells, so some recovery would happen anyway |
| Q4 | Who feeds whom? | Pair each `AS` event with the basket beside it; draw the passing network | Ready | Check that pairs match official assist totals |
| Q5 | Do tired teams fade? | Rest days and distance between arenas against forecast error | Item 1, arena locations | Domestic league games are not in the data |
| Q6 | Who is good in the clutch? | Last five minutes, margin within five; pull small samples toward average | Item 1 | Tiny samples. Test whether one season predicts the next. |
| Q7 | Does EuroCup form carry over? | Players who moved up: before and after | Item 1, EuroCup | Only the better players get to move |
| Q8 | When should a player in foul trouble sit? | Results when coaches bench early against when they do not | Item 1 | Coaches choose for a reason, so compare similar situations |
| Q9 | Which players lift everyone else? | Adjusted plus-minus: ridge regression on stints | Item 1, stints from item 4 | Half a season is mostly noise. Publish ranges, not just ranks. |

**On hold: do referees differ?** Fouls and free throws by crew is possible, since `games` replies include referees. It names individuals and is easy to misread, so it needs several seasons, fair adjustment for who was playing, and the owner's agreement before anything is published.

## Before growing the site

- [ ] Owner: read Euroleague's terms for reusing data.
- [ ] Owner: choose a licence for this repo. Without one, others may look but not reuse.
