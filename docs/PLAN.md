# Plan

What is built, what comes next, and what "done" means for each. Items are in the suggested order; the owner decides changes.

**Status:** Done, Ready (can start now), Waiting (needs something first), Owner (needs the owner's decision).

| # | Item | Kind | Status |
|---|---|---|---|
| 0 | Matchday page | Page | Done |
| 1 | Past seasons in the database | Groundwork | Done |
| 2 | Shot maps | Page | Done |
| 3 | Opponent scouting sheet | Page | Done |
| 4 | Lineup explorer | Page | Done |
| 5 | Live game page | Page | Done |
| 6 | Similar player finder | Page | Done |
| 7 | Automatic round recap | Text | Done |
| 8 | Beat the model | Game | Done |
| 9 | Ask-the-data assistant | Tool | Done |
| 10 | Shot map posters | Print | Done |
| 11 | EuroCup | Pages | Done |
| 12 | Fantasy picks | Page | Done |
| 13 | Player pages and search | Pages | Done |
| 14 | Team pages | Pages | Done |
| 15 | League leaders | Pages | Done |
| Q1 to Q9 | Questions worth asking | Articles | All done |

## 0. Matchday page

Live at https://christosvis.github.io/euroleague/. It already covers the "season odds tracker" idea: odds after every round, the change, and a small history chart per team.

Left to do:

- [x] Use the official tie-break rules in the season odds. See [METHODS.md](METHODS.md#ties-and-playoffs).
- [x] Playoffs: named rounds, every series, and chances to go further. Tried on the 2025-26 playoffs and on made-up results.
- [ ] Look at it when the first real rounds arrive: EuroCup eighthfinals from 2 February 2027, Euroleague play-in on 20 April 2027.
- [x] The Euroleague's 24 teams from 2027-28, as far as it is announced: top six and top twelve in the season odds, and no playoff chances until the pairings are known.
- [ ] When the 2027-28 bylaws are out, check four things. **Pairings** of the play-in and playoffs, for `playoffs.Bracket` and `known`. **Series lengths**, for `playoffs.need`. **One table or two:** press reports of December 2026 speak of places 7 to 12 in "the regular season standings", which reads as one table. **Tie-breaks:** clubs of different conferences meet once, and `table.places` ignores head-to-head until teams have met twice.

## 1. Past seasons in the database

2023-24, 2024-25 and 2025-26 were loaded on GitHub on 29 December 2026: 331, 330 and 402 games, every finished game, with no failed checks. They are in the workflow cache, not in this repo or on anyone's computer.

- **If the cache is lost,** the next run reloads only the current season. Load the others again by running "Update the site" with `load_season` set to 2025, then 2024 and 2023, one at a time. Each takes 35 to 60 minutes.
- **To work on them locally:** `uv run update.py --season 2025 --no-build`, and the same for the others. It is just as slow.

Left to do:

- [x] Fit the in-game win model on past seasons and test it on this one. It did not beat the page's model, so the page is unchanged. See [METHODS.md](METHODS.md#in-game-win-chances-tested-on-past-seasons).
- [x] Check that the baskets add up to the final score in past seasons. They do in all 1,063 games.
- [x] Start the win model from past seasons, and move to the new one as games come in.
- [x] Count which team is stronger. Owner's choice (31 December 2026): a second, thinner line, and the first stays as it was.

## 2. Shot maps

Live at https://christosvis.github.io/euroleague/shots.html, for the league, every team (shots taken and allowed) and every player. Link to a view with `#team-OLY`, `#team-OLY-allowed` or `#player-P003469`.

For item 3, reuse `shotmaps.zone` and `shotmaps.ZONES` for the five shooting areas, and the map drawing in `pages/shots.html`.

Left to do:

- [ ] Check left and right against video of one game. The map follows the feed, which has not been verified.

## 3. Opponent scouting sheet

Live at https://christosvis.github.io/euroleague/scout.html, one page per team on A4 or US Letter. Link to a team with `#team-OLY`. The numbers are in `euroleague/scouting.py`.

For item 4, `analyse.stints` gives every stretch of play with the players on court and the score change.

Left to do:

- [x] Compare two teams side by side: `#team-OLY-vs-PAN`, home team first.
- [x] Season by season: this one and up to three before, on each team's sheet.

## 4. Lineup explorer

Live at https://christosvis.github.io/euroleague/lineups.html. Mark players on or off court and compare with the team's other minutes. Link to a view with `#team-OLY-on-P003469-P013380-off-P012610`. The numbers are in `euroleague/lineups.py`.

Left to do:

- [x] Adjust for opponents and teammates. The adjustment helps a little; the players' own records are the better guide. See [METHODS.md](METHODS.md#lineup-explorer).

## 5. Live game page

Live at https://christosvis.github.io/euroleague/live.html, and the same for the EuroCup. The visitor's browser reads the feed; the build supplies upcoming games, names and the win-chance model's three numbers (`euroleague/live.py`). How the feed behaves is in [DATA.md](DATA.md#during-a-game).

- **Polite by design:** one request at a time, at least 1.2 seconds apart. The open game is asked for every 30 seconds, other games' scores every minute. Nothing while the tab is hidden, and longer and longer waits when the feed fails.
- **Main game first:** before anything has loaded, the clock decides which game is probably on, or finished last. That game loads first, then the other scores.
- **Tested:** by replaying the recording of 30 December 2026, from before the first tip-off to after the last buzzer.
- [ ] Watch it during a real game, which the replay cannot fully stand in for.
- [ ] Watch an overtime. None was played that night, so how the scoreboard names it is unknown; the page then relies on the play-by-play.
- [ ] Watch a EuroCup game. The addresses and replies are the same, but none has been recorded.

## 6. Similar player finder

Live at https://christosvis.github.io/euroleague/similar.html. Ten closest players for anyone with 200 minutes in a season, 2023-24 to now, in both competitions together, with the traits they share and a side-by-side view. A player's own previous season is in the top ten 82% of the time. See [METHODS.md](METHODS.md#similar-players).

It needs the past seasons in the workflow cache. Without them it still builds, covers this season only and prints a CHECK message.

Left to do:

- [ ] Add EuroCup players. `store.py` has the competition code `E` fixed today, and three more seasons would have to be downloaded.

## 7. Automatic round recap

On the matchday page, under the headline, for every round. Built from sentences and the page's own numbers, with no language model, so nothing can be made up. See [METHODS.md](METHODS.md#round-recap).

Left to do:

- [x] An RSS feed of finished rounds: `feed.xml`, one per competition. Its links use `SITE` in `euroleague/clock.py`.
- [x] Playoff rounds: the recap says where each series stands and who is likeliest to win the title.

## 8. Beat the model

Live at https://christosvis.github.io/euroleague/beat.html, and the same for the EuroCup. Visitors pick winners and say how sure they are. The model's forecast plays by the same rules. The forecasts come from `euroleague/beat.py`; all the rest is in `pages/beat.html`. Scoring is in [METHODS.md](METHODS.md#beat-the-model).

- **Owner's decision (31 December 2026):** picks stay in each visitor's browser, with no accounts and no server. A link carries a player's picks to friends or to another device.
- **Storage:** `beat-me` (name and a random id), `beat-E2026` (picks) and `beat-E2026-friends`. A pick is one digit, 1 to 6. Never change its meaning, or old picks and links break.
- **Before moving to another address:** browsers keep these per address, so everyone's picks would be lost. Leave a page at the old address that sends visitors to the new one with their own link (`#from=...`).

Left to do:

- [ ] Look at it once the first picked games have finished: EuroCup on 5 January 2027, Euroleague on 6 January 2027.
- [ ] Owner: a shared table for everyone would need a small server and a privacy note.

## 9. Ask-the-data assistant

Live at https://christosvis.github.io/euroleague/ask.html, and the same for the EuroCup.

- **Shows:** a question such as "Olympiacos with and without Vezenkov", answered from the database, with the query visible.
- **Owner's decision (31 December 2026):** visitors use their own key, from the AI company they choose. It stays in their browser and goes only to that company. No server, and no cost to the owner.
- **How it works:** `euroleague/ask.py` packs eight tables and the lineups into `pages/ask.html`. The model asks for lookups, `pages/ask.js` runs them in the browser, and the page shows each one. No SQL, no server. Eight lookups in a row and 60 rows per lookup at most.
- **Companies:** Claude, OpenAI, Gemini, Groq, OpenRouter, Mistral, DeepSeek and Grok, all in `pages/ai.js`, with a suggested model and its price for each. The other models come from the company's own list. When a suggested model is retired, change it there. To add a company, check that it accepts calls from a web page and that its error answers can be read there too (Cerebras failed that on 31 December 2026), then add it to `LIST` and to the page's Content-Security-Policy.
- **The key:** kept for the tab, or in the browser if the visitor ticks the box. The page's Content-Security-Policy lets it connect to the listed companies and nowhere else, and `ai.js` sends a key only to the company it belongs to. Keep it that way, and never add a script from another site to this page. Other pages on the same address could read a remembered key, so the rule matters for the whole site.
- **Done when:** it gets at least 45 of 50 written test questions right. Run `uv run python -m euroleague.ask`, open `site/asktest.html`, choose a company, enter your own key and press the button. It costs one to three dollars with the suggested Claude model. A result counts only for the model tested. Groq's free plan (100 requests and 200,000 tokens a day in December 2026) is too small for all 50 in one day: the test pauses at a limit and continues later. Never commit or publish that page.
- [x] Owner: run the test before this is published. 48 of 50 with `openai/gpt-oss-120b` on Groq, finished 1 January 2027. See [METHODS.md](METHODS.md#ask-the-data).

## 10. Shot map posters

Live at https://christosvis.github.io/euroleague/posters.html, and the same for the EuroCup. Reached from Shot maps, not from the menu (`INNER` in `euroleague/build.py`). Any player or team: everything since 2023-24, one season, or one game. The browser prints it or saves it as a PDF with the paper's exact size.

- **Owner's decision (31 December 2026):** for printing only. Nothing is sold. No photos and no club logos on a poster.
- **Data:** `euroleague/posters.py` packs every shot into three characters, rounded to 6 cm. `uv run python -m euroleague.posters` compares the totals with the box scores.
- If you change the drawing, print a player, a team and one game to PDF. Each must be one page.

## 11. EuroCup

Live at https://christosvis.github.io/euroleague/eurocup/. The same six pages as the Euroleague, from its own database, with a switch in the menu. Season odds follow its groups: top four and first.

- [x] Load the three seasons before this one, so that similar players and fantasy learn from more games.
- [x] Then article Q7.
- [x] Playoffs: best-of-three series with 16 teams, with the pairings from the bylaws.
- [x] A fair comparison between groups, which only meet in the playoffs. See [METHODS.md](METHODS.md#comparing-eurocup-groups).

## 12. Fantasy picks

Live at https://christosvis.github.io/euroleague/fantasy.html. Four guards, four forwards and two centres for the next round, saved before it starts, with every past round against the season average and the best possible ten. Method and test in [METHODS.md](METHODS.md#fantasy-picks).

Left for later:

- **Prices (owner decides).** The official game has a 100-credit budget. We found no public price feed, and the operator's terms claim rights over its databases and allow non-commercial use only. Without prices this is a list of the best players, not a full legal team.
- **Injuries.** The biggest gain still open: about 18% of candidates do not play in a given game. It needs a source we are allowed to use.
- **Captain, bench and coach.** Confirm the scoring rules in the official game first.

---

## 13. Player pages and search

One file per player and competition, such as https://christosvis.github.io/euroleague/player-P003469.html, and a list of all players. Reached from the search box on the matchday page, and from shot maps, similar players and fantasy picks.

- **Data:** `euroleague/players.py` joins the reports of the other pages, so a number is the same everywhere. Each file holds only its own player.
- **Search:** `pages/find.js` reads `players.js`, which lists the players of both competitions. Accents do not matter.
- `player-*.html` files are deleted and written again at every build. A player has a page only while they have played this season, so links to someone can stop working when a new season starts.
- [x] Links from the names on the matchday, lineup, scouting and fantasy pages.

## 14. Team pages

One file per club, such as https://christosvis.github.io/euroleague/team-OLY.html, and a list of all clubs in `teams.html`. Reached from the search box and from club names on most pages; not in the menu.

- **Data:** `euroleague/teams.py` joins the reports of the matchday, scouting, shot map and lineup pages. Only the place in the table is worked out there, with `table.final`.
- `team-*.html` files are deleted and written again at every build, for the clubs with a stored game this season.
- During the playoffs the page keeps the regular-season odds and lists the knockout games. The chances to go further are on the matchday page only.
- [ ] Look at a club that is in the playoffs, from February 2027 (EuroCup).
- [x] Names on the live page, in Beat the model and in articles are links too. Articles need nothing extra: `mentions` in `build.py` finds the names in their text.

## 15. League leaders

`leaders.html`, for both competitions: the top ten per game, in total and in one game, and the best shooters. Reached from the matchday page and the lists of players; not in the menu.

- **Data:** `euroleague/leaders.py`, from the same box score lines as the player pages.

## Questions worth asking

Published ones are listed at https://christosvis.github.io/euroleague/articles.html. Each becomes a short article page: the answer, one main chart, how sure we are, and the method. A clear "we cannot tell" is a good result.

| # | Question | Approach | Needs | Main trap |
|---|---|---|---|---|
| Q1 | Is the mid-range dying? | [Published](https://christosvis.github.io/euroleague/mid-range.html), and it updates itself. Not lately: 14% of shots in each of four seasons. | Done | Free throws are not in shot data, which undersells the rim |
| Q2 | Is home court really worth less this season? | [Published](https://christosvis.github.io/euroleague/home-court.html), and it updates itself. After 195 games: too early to say, luck could explain it. | Done; check the forecast in April | Home teams won only 23 of 57 games decided by five points or fewer, which may be luck |
| Q3 | What do timeouts buy? | [Published](https://christosvis.github.io/euroleague/timeouts.html), and it updates itself. No sign that they stop a run or improve the next attack. | Done | Timeouts are called after bad spells, so some recovery would happen anyway |
| Q4 | Who feeds whom? | [Published](https://christosvis.github.io/euroleague/passing.html), and it updates itself. No team leans on one pair for more than about a tenth of its assisted baskets. | Done | Check that pairs match official assist totals |
| Q5 | Do tired teams fade? | [Published](https://christosvis.github.io/euroleague/rest.html), and it updates itself. No sign of it, but domestic games are missing. | Done | Domestic league games are not in the data |
| Q6 | Who is good in the clutch? | [Published](https://christosvis.github.io/euroleague/clutch.html), and it updates itself. No sign that anyone is. One season does not predict the next. | Done | Tiny samples. Test whether one season predicts the next. |
| Q7 | Does EuroCup form carry over? | [Published](https://christosvis.github.io/euroleague/eurocup-form.html), and it updates itself. Yes, but at a lower level: about 4 PIR per 40 minutes less than similar players who stayed. | Done | Only the better players get to move |
| Q8 | When should a player in foul trouble sit? | [Published](https://christosvis.github.io/euroleague/foul-trouble.html), and it updates itself. We cannot tell: coaches rarely leave the player on. | Done | Coaches choose for a reason, so compare similar situations |
| Q9 | Which players lift everyone else? | [Published](https://christosvis.github.io/euroleague/impact.html), and it updates itself. A few stand out; most of it is noise. | Done | Half a season is mostly noise. Publish ranges, not just ranks. |

**On hold: do referees differ?** Fouls and free throws by crew is possible, since `games` replies include referees. It names individuals and is easy to misread, so it needs several seasons, fair adjustment for who was playing, and the owner's agreement before anything is published.

## Before growing the site

- [ ] Owner: move to its own address. Pages already carry no links to GitHub. Change `SITE` in `euroleague/clock.py` and the links in the docs when it happens.
- [ ] Owner: read Euroleague's terms for reusing data.
- [x] Licence. Owner's decision (31 December 2026): none, because the code is not for others to use. The repo stays public for now. Making it private needs another way to publish and to time updates: on a free account GitHub Pages goes offline, and wait timers need a public repo. The likely answer is a private repo for the code and a public one with only the finished pages and the clock.
