# Data

## Where it comes from

No login is needed. `E2026` means the Euroleague season starting in 2026; EuroCup is competition `U`, so `/competitions/U/seasons/U2026` and `seasoncode=U2026`. The replies look the same.

| Endpoint | Gives |
|---|---|
| `api-live.euroleague.net/v2/competitions/E/seasons/E2026/games?limit=1000` | Schedule, scores, attendance, arena, referees |
| `live.euroleague.net/api/PlaybyPlay?gamecode=1&seasoncode=E2026` | Every event with the clock and score |
| `live.euroleague.net/api/Points?...` | Every shot with its position |
| `live.euroleague.net/api/Boxscore?...` | Players' lines, starters, minutes, plus-minus |
| `live.euroleague.net/api/Header?...` | Live score, quarter, coaches. Used by the live page. |
| `api-live.euroleague.net/v2/competitions/E/seasons/E2025/rounds/38/standings` | The official table after a round, tie-breaks included. Used only to test ours. |
| `api-live.euroleague.net/v3/competitions/E/statistics/players/advanced?seasonMode=Single&seasonCode=E2026&limit=600` | Season stats for players; `teams` works too. Not used yet. |

Both hosts send `access-control-allow-origin: *` (checked December 2026), so a web page can read them straight from the visitor's browser.

**Limits.** A few hundred quick requests lead to 429 replies, then a `retry-after` of nearly three minutes. One request every 1.1 seconds has worked for hundreds of requests in a row. Euroleague's terms for reusing the data have not been reviewed.

## The database

`euroleague.db` and `eurocup.db` are SQLite, with the same tables. Everything is keyed by `season` and `game` (the API's game code).

| Table | One row is | Notes |
|---|---|---|
| `games` | a game | `round`, `phase` (`RS`, `PI`, `PO`, `FF`), `played`, `tip` in UTC, `neutral` |
| `events` | a play-by-play event | `t` is seconds since tip-off: 2400 is the end of regulation. The score is the feed's running score; use `analyse.plays` for one counted from the baskets. |
| `shots` | a two or three-point attempt | `x`, `y` in centimetres with the hoop at 0,0. No free throws. |
| `box` | a player in a game | `seconds`, `fga`, `plus_minus`, `starter` |
| `players` | a player | Tidied name |
| `groups` | a team in a season with groups | Regular season group. Empty for the Euroleague, which has one table |
| `raw` | an API reply, compressed | Rebuild the other tables from here instead of downloading again |

Common event types: `2FGM` `2FGA` `3FGM` `3FGA` `FTM` `FTA` (made, missed), `AS` assist, `D` `O` rebounds, `TO` turnover, `ST` steal, `CM` foul, `RV` foul drawn, `IN` `OUT` substitutions, `TOUT` timeout, `BP` `EP` period start and end.

`2FGA` in `events` means a miss, not an attempt. `box.fga` counts all attempts.

## Known problems

- **`shots.fastbreak` and `shots.second_chance` are set only on made shots** (3,195 of 3,195 in the first 191 games of 2026-27). Never use them to predict or judge a shot, or to compute a shooting percentage. They are fine for counting points scored that way.
- Several events can share one second. Substitutions between two free throws are in feed order, which gives plus-minus matching the official figure for 99.1% of player-games.
- Some clock values are blank. The parser reuses the last one in that period.
- A few shots are placed on the wrong side of the three-point line: 8 of 25,000 in the first 19 rounds of 2026-27.
- Which side is left and which is right in `x` has not been checked against video. Pages turn the court half a circle (x to -x, hoop on top), never mirror it.
- `shots.seq` and `events.seq` are each feed's own order and do not match. To join a shot to its play, use `NUM_ANOT` in Points and `NUMBEROFPLAY` in PlaybyPlay (see `lineups.areas`). It joined 25,113 of 25,113 shots. The two feeds' clocks differ for 2.6% of them.
- The feed's running score credits some points before they are scored in 3 of the first 191 games of 2026-27 (games 4, 125 and 150). Final scores are right. Always read the play-by-play through `analyse.plays`, which counts the baskets and falls back to the feed, with a CHECK message, if they do not add up to the final score. The official plus-minus follows the feed's running score there, so ours differs from it in 8 more player-games.
- Players change clubs mid-season. Group by team and player, not only by player.
- Early-season attendance can be 0 when unknown.
- Every stored game passes four checks (`store.problems`): final score from the events, points from the box score, number of shots, and complete starting fives.
- Results from 2006-07 on are known to load. Play-by-play, shots and box scores for 2023-24 to 2025-26 pass all four checks in every game. Older seasons have only been spot-checked.
- Player positions (Guard, Forward, Center) and current clubs come from `/seasons/E2026/people?personType=J`, kept in the `roster` table and fetched at every update. A player's id in the box scores is `P` plus `person.code`. The `picks` table holds the saved fantasy picks, see [METHODS.md](METHODS.md#fantasy-picks).
- Club logos come from `images.crest` in the schedule and the club lists, asked for at 96 pixels. They are kept in the `logos` table and fetched again only when their address changes.
- Names are spelled differently from season to season (PJ Dozier, Perry Dozier Jr.). `store.respell` keeps the spelling of the season updated last, which is the current one in the workflow. Match players by code, never by name.

## During a game

Recorded on 30 December 2026: five Euroleague games, two of them in full, 4,472 requests without an error. Browsers may read these addresses directly (`access-control-allow-origin: *`), and replies are cached for 10 to 30 seconds.

- **Before the game** the reply is empty, not JSON. It appears 1 to 7 minutes before the scheduled start, with `Live` true, an empty `Quarter` and 0-0.
- **Clock:** `Quarter` is `1` to `4` during play and empty in breaks. `RemainingPartialTime` is the time left in the quarter, and can be empty just after a quarter starts. `GameTime` moves in whole minutes, so use it only in breaks.
- **Delay:** a shot appears 50 to 60 seconds after it was taken in the typical case, and within 90 seconds nine times out of ten.
- **Score:** baskets counted from the plays, the box score and the scoreboard agree within a few points at any moment, since each arrives at its own time. The score never went backwards.
- **Plays** are sometimes removed or changed later: 2 and 6 removed out of about 600 per game. They are not always in clock order.
- **On court:** `IsPlaying` in the box score marks exactly five players per team in all but one of 318 replies.
- **End:** `Quarter` goes empty at 40:00, and `Live` turns false 2 to 4 minutes later. Plays and box scores changed for at most about a minute after that.
- **`played` in the schedule** turned true about a minute after `Live` went false in four games, and 18 minutes after in one.
- **Not seen yet:** overtime, a EuroCup game, a postponed or interrupted game.

## Knockout rounds

- **Phases:** `RS`, then `PI`, `PO`, `FF` in the Euroleague and `8F`, `4F`, `2F`, `Final` in the EuroCup. Round numbers simply go on, so game 2 of a series is the next round. The feed calls them "Round 42"; our names come from `playoffs.rounds`.
- **They appear in the schedule only once the teams are known.** No finished season keeps games that were not needed. Whether they are listed while a series is on is unknown, so they are dropped once a series is over.
- **`isNeutralVenue`** is not reliable for the Final Four: it was set in one of the last three.
- **`standingsScore`** is the score after 40 minutes. We work it out from the play-by-play instead, and it matches in all 14 overtime games so far this season.
- **Clock:** a few entries made after an overtime carry the time 40:00. Read the score at the end of regulation in playing order, not by the clock.
