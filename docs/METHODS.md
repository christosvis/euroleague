# Methods

Figures below were measured in December 2026, after round 19 of 2026-27.

| Number | How it is made | How well it does |
|---|---|---|
| Team ratings | Ridge regression on scoring margins, pulled toward average by 8 games' worth, plus home advantage that starts from the last three seasons | See forecasts |
| Game forecasts | Rating gap plus home advantage, turned into a chance with a normal curve that includes rating uncertainty | 2022-23 to 2025-26, 1,187 games: error (Brier) 0.201 to 0.222 by season, against 0.223 to 0.241 for a constant home chance. Teams given about 74% won 73%. This season it has picked 106 of 180 winners; always picking the home team gives 97. |
| Season odds | 10,000 simulations of the remaining regular season. The draws are fixed, so the same games should give the same odds on any computer. Teams level on wins are split by the [official rules](#ties-and-playoffs). | The tie-breaks match past official tables; the odds as a whole are not tested, the game forecasts under them are |
| Playoff chances | 10,000 simulations of the remaining knockout games, with the official pairings, home games and results so far. | [Past playoffs](#ties-and-playoffs) |
| In-game win chance | Logistic regression on margin, time left and home court, fitted on this season | On unseen games the error is 0.154, against 0.248 for a constant, and stated chances land within 5 points of what happened. Tested against past seasons, [see below](#in-game-win-chances-tested-on-past-seasons). The thick line. Ignores which team is stronger. |
| In-game win chance, strength counted | The same, but it starts at our forecast before the game, whose weight fades with the clock. The thin line. | [Better on unseen games](#counting-team-strength-and-starting-a-season) in both competitions |
| Points above expected | Points minus what an average player gets from the same distance and angle. Players are never judged by a model that saw their own shots. | One half of a season barely predicts the other (correlation 0.20, 82 players). Shot selection is steadier (0.64). Cannot see defenders. |
| Shot areas | Rim within 1.25 m, short twos within 3 m, mid-range beyond that, corner threes up to 1.475 m out from hoop level, non-corner threes the rest | Totals match the database for all 20 teams, both directions, and all 311 players. On maps, spots under 10 shots (league), 8 (team) or 4 (player) are grey. |
| On-court difference | Team margin per 40 minutes with a player minus without him | Lineups match official plus-minus in 99.1% of player-games, and the lineup explorer in all of them. Teammates affect it heavily. |

## Round recap

Sentences are put together by `euroleague/recap.py` from the numbers already on the matchday page. There is no language model. A sentence appears only when its fact is worth telling: a team given 60% or more lost, a comeback from 12 down, a margin of 20, overtime, four wins or five losses in a row, a top-six chance that moved by 5 points. The game in the headline is not told twice as a comeback.

On 30 December 2026 every claim in the recaps of rounds 1 to 20 was compared with the stored results or the page's own numbers by a separate script. None was wrong.

## Comparing two teams

`scout.html#team-OLY-vs-PAN` sets one team's attack beside the other's defence, using the same season rates as the single sheets. It compares averages and predicts nothing.

- **Shaded row:** both sides lean the same way from the average team, each by at least 0.5 standard deviations and 1.6 together.
- **Strength against strength:** the attack and the defence are both at least 0.8 standard deviations better than average at the same thing.

These cut-offs were chosen to keep the list short, not tested against results.

## Comparing EuroCup groups

Groups do not meet in the regular season, so results cannot rank them against each other. `euroleague/groups.py` asks how well each club did in the three seasons before, in the EuroCup and the Euroleague, and learns from every season since 2009-10 what that is worth. A group's number is the average for its clubs. It feeds the playoff chances and the list of strongest teams, and leaves every forecast inside a group unchanged.

Measured on 31 December 2026 on 779 games between groups, from later stages of 17 seasons, each scored by weights from the other seasons:

- **Inside groups the past says something:** its correlation with the new season's ratings is mostly between 0.4 and 0.75.
- **Between groups it helps a little:** the error falls from 0.2208 to 0.2195, which luck alone could do (−0.0032 to +0.0008).
- **Groups have been close to even.** The results fit best if groups differ from what the past suggests by 0 to 1 points. A spread of 3 points or more fits clearly worse. The page uses 1 point, so its ranges are about ±2.
- **This season:** all four groups are within 0.6 points of each other.

Repeat it with `uv run python -m euroleague.groups`. It does not look at this season's new players, so a club that changed completely is judged by its old results.

## Scouting sheet

| Number | How it is made | Check |
|---|---|---|
| Possessions | Attempts − offensive rebounds + turnovers + 0.44 × free throws, averaged over both teams in each game. Pace is per 40 minutes, so overtime does not inflate it. | An estimate. The totals it uses match the play-by-play exactly for every team. |
| Shooting, turnovers, rebounds, free throws | Season totals, not averages of games. Shooting counts a three as one and a half twos; turnovers are per possession; offensive rebounds are the share of misses recovered; free throws are made per shot taken. | Points match final scores in every game |
| What stands out | The five numbers furthest from the average team, measured in standard deviations between teams | Describes, does not explain. With 19 numbers per team, some stand out by chance. |
| Close games | Margin of five or less in the last five minutes or overtime. Minutes, shots and margin count only while it is that close. | Minutes match a second-by-second recount within 5 seconds. About 20 to 60 minutes per team by round 20, so a small sample. |
| Most used players | Top ten by total minutes for the club, leaving out players whose latest game was for another club | Injuries are not in the data; "played in last 5" is the only hint |

## Lineup explorer

| Number | How it is made | Check |
|---|---|---|
| Counts on court | Every play is credited to the ten players on court at that moment, in feed order | Team totals match the official box scores for all 20 teams, both sides. For all 2,380 pairs, the four on/off combinations add up to the team's total. |
| Luck | 1.96 × the spread of the margin per possession between short stretches ÷ √possessions | Between even and odd games, 596 pairs with 100 minutes differed by less than their luck range 96% of the time (target 95%) |
| Adjusted | The points difference minus what an average five would have had against the same opponents in the same place. Opponents are judged by their players' adjusted plus-minus from this season and up to three before | Adds up to zero over the league |
| Each player's own record | The five players' adjusted plus-minus, added up | See below |
| Points difference per 100 possessions | Not adjusted for anything | Even games barely predict odd games: correlation 0.21 for pairs and 0.27 for single players. Do not rank. |

**Does adjusting help?** Measured on 31 December 2026 in both competitions, 2023-24 to now. Learn from a random half of a season's games and the seasons before, then look at the same players and pairs in the other half, for groups with 100 minutes in both. Four random splits per season. Correlation with the other half, for Euroleague pairs:

| Season | As it happened | Adjusted for opponents and home court | Each player's own record |
|---|---|---|---|
| 2023-24 | 0.18 | 0.20 | 0.28 |
| 2024-25 | 0.17 | 0.18 | 0.31 |
| 2025-26 | 0.23 | 0.25 | 0.36 |
| 2026-27 so far | 0.38 | 0.37 | 0.43 |

- Adjusting for opponents moves a number by 1 to 3 points and is never clearly worse, but over half a season schedules even out and the gain is small.
- The players' own records are the better guide in every season and both competitions, clearly so in most. The page says so next to the number.
- What is left for a pair after opponents and own records, its "chemistry", hardly lasts: correlation 0.05 to 0.16 between halves. The page does not show it.

Repeat it with `uv run python -m euroleague.adjust`.

## Ask the data

- **The lookups** are checked against the same sums in pandas, on made-up tables in the tests. On 31 December 2026 the lookups behind 43 of the 50 test questions were also written by hand and compared with answers worked out in Python. All 43 matched in the Euroleague and 42 in the EuroCup, where two players were level.
- **The AI models' own answers.** Groq's `openai/gpt-oss-120b` got 48 of the 50 test questions right (finished 1 January 2027; the target was 45), for about 11 cents at normal prices. No other model has been tested. Expect small models to do worse.
- **The two misses:** for the best PIR it did not group by player and gave the average of everybody. A lookup that ranks or filters one total is now refused, with the reason, so the model can try again. For the best finisher at the rim it named the right player, but gave points per attempt (1.95) where the test wanted the percentage (97.5). The model is now told to give percentages. Neither question has been asked again since, so the score stays at 48.
- **The requests** to each company are tested against stand-ins that answer in its format (`tests/ai.js`). On 31 December 2026 the page also reached all eight with a made-up key and showed each refusal. See item 9 in [PLAN.md](PLAN.md#9-ask-the-data-assistant).
- Six of the 50 questions cannot be answered from the data, and the right answer is to say so.

## Player pages

Nothing new is estimated. Shots, lineups, similar players, predictions and win chances are the numbers of those pages.

- **Places** ("3rd in the Euroleague") are for averages per game, among players in at least half of their club's games. Equal averages share a place. Only the first 20 are shown.
- **Has not played in the last games** counts the club's games since the player's last minute. The data does not say why.
- **Checked on 31 December 2026:** games, points and made shots of all 807 pages agree with the box scores, shot totals with the shot map, and predictions and win chances with their pages. `uv run python -m euroleague.players` compares every loaded season with the box scores.

## Team pages

Nothing new is estimated. Odds, chances, rates, shots and lineups are the numbers of the matchday, scouting, shot map and lineup pages.

- **Place** is the table today, by the [official rules](#ties-and-playoffs), from regular-season games. The matchday page lists teams by projected wins instead, so the two orders can differ. With equal wins, the team with fewer losses is ahead.
- **Record** counts all games, playoffs too.
- **Most used fives** leave out moments when the feed has more or fewer than five players on court. The lineup page counts six as every five in it, so its minutes can be a little higher.
- **Checked on 31 December 2026** for all 52 clubs: records, odds, chances, rates, squad averages and shot counts agree with their pages. So do 673 of 676 pairs and fives; the other three are fives with six players in the feed.

## League leaders

- **Per game** counts players in at least half of their club's games, the same rule as the ranks on player pages.
- **Shooters** need a number of attempts for every game their club has played: 3 twos, 2 threes or 1.5 free throws.
- **Checked on 31 December 2026** against the averages Euroleague publishes, for 180 places in the two competitions. All agree, except that Euroleague rounds an exact half to the even digit, so 19.95 is 20.0 there and 19.9 here. Its list also asks for more games than ours, which leaves out eight of the places we show.

## Corrections

- **29 December 2026, points above expected.** The model first used the feed's fast-break and second-chance flags. Those are only set on made shots, so the model partly knew the result. Season totals were wrong by up to about 19 points for a player. The flags are no longer used, and a test guards against it.

- **29 December 2026, running score.** The matchday page and scouting sheets used the feed's running score, which is early by a few points in 3 games. All pages now count the baskets. Eight on-court figures on the scouting sheets moved, all by less than one point, and win chances by at most 0.1 percentage points.

## In-game win chances, tested on past seasons

The live page uses the same model as Matchday. Its own calculation was compared with this one on seven stored games, four of them with overtime: every chance agreed to within rounding, and every final score matched.

Measured on 30 December 2026: 1,063 games from 2023-24 to 2025-26 and 195 from this season. Error is the Brier score, lower is better. Ranges are 95%, resampling whole games. Repeat it by running the "Check on past seasons" workflow, or `uv run python -m euroleague.wintest 2026` with the past seasons loaded.

| Season scored | Learned from other past seasons | Learned from the same season, unseen games |
|---|---|---|
| 2023-24 | 0.1707 | 0.1709 |
| 2024-25 | 0.1661 | 0.1660 |
| 2025-26 | 0.1648 | 0.1655 |
| 2026-27 | 0.1635 | 0.1537 |

- **The page keeps learning from the current season.** Past seasons bring no gain. They tie in a normal season and look worse in this one, by 0.010 (−0.001 to 0.021).
- **The reason is home advantage.** Home teams won 62% to 65% in past seasons and 54% so far in this one. The past model calls an even game 65% for the home team; when it said 36%, home teams won 15%. With its home edge refitted to this season, the gap shrinks to 0.001.
- **Late-game detail did not help.** Adding five-second steps in the last two minutes, two other time curves and decision trees were compared on past seasons only. None beat the page's form.
- **Knowing the stronger team helps,** mostly early in games. It would change what the line means, so since 31 December 2026 it has a thin line of its own. See below.
- **Fixed on the way:** time left now counts to the end of the current overtime. Before, a game with two overtimes counted to the end of the last one. Eight past games had that, none this season.

The same-season figures use games from before and after each scored game, so they are a little kinder than a live forecast would be.

### Counting team strength, and starting a season

Measured on 31 December 2026 on four seasons of each competition. Sections 6 and 7 of `euroleague/wintest.py`.

**The thin line.** Its log-odds are margin and time, as in the thick line, plus the log-odds of our forecast times the square root of the share of regulation left. At tip-off it equals the forecast. Letting the forecast's weight vary gave no steady gain, so it is fixed at one.

| Season | Euroleague: score only | strength counted | EuroCup: score only | strength counted |
|---|---|---|---|---|
| 2023-24 | 0.170 | 0.158 | 0.166 | 0.152 |
| 2024-25 | 0.167 | 0.159 | 0.163 | 0.151 |
| 2025-26 | 0.166 | 0.162 | 0.156 | 0.146 |
| 2026-27 so far | 0.151 | 0.151 | 0.148 | 0.136 |

The gain is clear in six of the eight; in the Euroleague's last two seasons it is within what luck could do. It comes mostly from the first half.

**The first rounds of a season.** Both models start from the three seasons before, counted as 40 games, and move to the new season as games come in (`analyse.earlier`). Error on the next 40 games, average of four seasons:

| Games played so far | Euroleague: this season alone | with past seasons | EuroCup: alone | with past seasons |
|---|---|---|---|---|
| 10 | 0.172 | 0.169 | 0.164 | 0.150 |
| 20 | 0.180 | 0.175 | 0.158 | 0.155 |
| 40 | 0.174 | 0.175 | 0.165 | 0.162 |
| 80 | 0.167 | 0.167 | 0.163 | 0.161 |
| 160 | 0.149 | 0.149 | 0.161 | 0.161 |

With strength counted, the start matters more: from 0.233 to 0.167 after 10 Euroleague games. Any count from 20 to 160 games does about as well. Without past seasons in the database, both models learn from the current season alone, as before.

## Similar players

| Number | How it is made | Check |
|---|---|---|
| Traits | Fourteen rates per season: shares of shots from five areas; plays finished, assists, rebounds, steals and blocks out of the chances while on court; baskets made off a pass; free throws; turnovers | Counts match the box scores for every player this season. Minutes come from substitutions and differ from the official figure by 8.6 minutes at most. |
| Few chances | Each rate is pulled toward that season's average, more when it rests on few chances. At least 200 minutes. | |
| Distance | Traits as standard scores within their own season, combined with more weight on those that stay steady for the same player from year to year | See below |
| Very close, close | Very close: nearer than the typical player is to their own previous season. Close: within nine in ten of those. | Most players have at least one very close match, because there are over 800 player seasons to choose from |

Measured on 30 December 2026. **Does a player's own last season come out near the top?** From this season's numbers, looking through all 247 players of 2025-26, with weights learned from earlier seasons only:

| Measure | Own season in the top ten | Own season first |
|---|---|---|
| Chance | 4% | under 1% |
| Shot areas only | 48% | 10% |
| Everything but shot areas | 63% | 22% |
| All traits alike | 79% | 33% |
| **Steady traits count more (used)** | **82%** | **35%** |
| Also removing overlap between traits | 84% | 36% |

The same measure gave 85% for each of the two earlier season pairs. It is 79% for the 52 players who changed club, so it is not only picking up a team's system. The last version is slightly better, but its matches cannot be explained trait by trait.

Steals are the least steady trait (correlation 0.53 between seasons) and count least. **Across competitions** (31 December 2026): since then the page searches the Euroleague and the EuroCup together, about 400 player seasons a year. Of 91 moves from one competition to the other between seasons, the player's own season before is in the top ten 57% of the time and first 19%, where chance gives 2% and under 1%. Scoring everybody against their own competition does slightly better than scoring both together (54%). Inside the EuroCup, 78% are in the top ten this season; it has fewer players who stay, so its figures move more from year to year.

The measure knows nothing about height, position, speed or defence away from the ball, and says nothing about quality.

## Known shortcuts

- The shot model and the in-game model are fitted on the whole season so far, so past rounds are described with slightly better models than existed then. Forecasts and season odds do not do this.
- Five-man lineups are not ranked. After 19 rounds only one five had played 60 minutes together.
- Euroleague season odds follow the 2026-27 bylaws: six teams go to the playoffs and places seven to ten enter the play-in. The format changes in 2027-28, so `playoffs.known` must be updated then.
- EuroCup season odds use the [2026-27 format](https://www.eurohoops.net/en/eurocup/1989369/eurocup-draw-sets-the-2026-27-regular-season-groups/): four groups of eight, and the top four of each go on. Places count inside the group.
- EuroCup groups do not play each other in the regular season, so team ratings and rankings cannot say which group is stronger. This matters for scouting ranks, comparisons of teams from different groups, and the first playoff forecasts.

## Clutch shooting, timeouts and the mid-range

Behind three articles in `euroleague/articles.py`: [clutch](https://christosvis.github.io/euroleague/clutch.html), [timeouts](https://christosvis.github.io/euroleague/timeouts.html) and [mid-range](https://christosvis.github.io/euroleague/mid-range.html). They use this season and the three before it. Ranges are 95% and treat each game as one draw, because shots in the same game are related. The words on the pages are chosen from the numbers. Repeat the check with the "Check on past seasons" workflow.

Results on 30 December 2026, from 1,258 games:

- **Clutch.** Late means the last five minutes and overtime with the score within five. A player's edge is points per shot late, minus the rest of the time, minus the league's own difference. A free throw counts as 0.44 of a shot.
    - Edge one season against the next: correlation 0.06 (−0.16 to 0.28), 78 pairs with at least 15 late shots in both.
    - Edges spread 0.97 times as wide as luck alone would give, over 228 player seasons.
    - Usual shooting predicts next season's late shooting at 0.28 (0.06 to 0.47), late shooting at 0.13 (−0.10 to 0.34).
    - Raising the minimum to 25 or 40 late shots did not reveal an edge, but left only 20 and 6 pairs.
- **Timeouts.** Only attacks that start after the opponents score are compared, so both groups begin the same way. A timeout called more than two seconds later is left out, because the attack may already be in trouble. So are attacks where the opponents called time.
    - After six or more unanswered points, the next eight possessions: +0.10 with a timeout (2,068 times), +0.12 without (8,871). Gap −0.02 (−0.18 to 0.15).
    - First attack, before the last two minutes: 1.11 points against 1.13. Gap −0.02 (−0.06 to 0.01), and the same when each team is compared with itself.
    - This is not an experiment. Coaches choose when to stop the game.
- **Mid-range.** Twos from more than 3 m. 14.6%, 14.8%, 13.9% and 14.4% of shots. This season against the past three: 0.0 points (−0.6 to 0.7). A share within one point of the past is called "not lately" even if the gap is beyond luck.

## Player impact, passing, foul trouble and rest

Four more articles in `euroleague/articles.py`, with the same rules as above. Results on 30 December 2026.

- **Player impact** ([page](https://christosvis.github.io/euroleague/impact.html)). Adjusted plus-minus: ridge regression on every stretch of play over four seasons, one number per player plus home court. The pull toward average is worth 16 games.
    - Tested on unseen games within each season, it misses the final margin by 11.6 to 12.0 points. Plain team ratings miss by 11.5 to 11.9, so it says nothing extra about who wins.
    - One season against the next: correlation 0.18 (0.08 to 0.27), 391 pairs.
    - Of 158 listed players, 9 are above average with their whole 95% range; about 4 would be by luck.
- **Passing** ([page](https://christosvis.github.io/euroleague/passing.html)). Each assist is paired with the basket just before it by the same team. Assists in the play-by-play match the box scores for all 4,666 player games this season. Assists on free throws have no basket and are left out.
- **Foul trouble** ([page](https://christosvis.github.io/euroleague/foul-trouble.html)). Players averaging 20 minutes or more. After two fouls in the first quarter, 454 of 614 were off within 45 seconds and 86 were still on after two minutes. Margin to half-time: gap −0.6 points for sitting (−2.4 to 1.3). Personal fouls are all `CM` events plus `OF`, which match the box scores exactly.
- **Rest** ([page](https://christosvis.github.io/euroleague/rest.html)). 5,081 games since 2006-07, with a rating for every team each season. Two nights' rest against a rested team: 0.0 points (−1.6 to 1.6), 212 games. Second road game in two nights: +0.1 (−1.8 to 2.0). Domestic games are missing, which is the main weakness.

## EuroCup form

[Page](https://christosvis.github.io/euroleague/eurocup-form.html), code in `euroleague/moving.py`. It needs both databases with four seasons each; without them the article is left out.

- **Who counts:** players with at least 200 minutes in one season and in the next. Someone with enough minutes in both competitions in one season counts once, for the one with more minutes.
- **The drop:** next season's PIR per 40 minutes, given this season's PIR and minutes a game, for EuroCup players who moved up against those who stayed. Ranges allow for a player appearing in more than one pair of seasons.
- **What carries over:** the correlation between the two seasons for each skill, with players who stayed in the Euroleague as the yardstick.
- **Result on 30 December 2026:** 56 players moved up. The drop is 4.4 (2.9 to 5.9). PIR has a correlation of 0.73 with the next season, against 0.68 for players who stayed in the Euroleague.
- **Checks:** the drop is 4.4 to 5.4 with limits from 100 to 400 minutes, 4.3 to 5.7 in each of the three pairs of seasons, 4.6 for the 21 players whose whole club moved up and 4.1 for the others. Players who came down gained 5.9.
- **Main weakness:** players who moved up and hardly played are missing, and they probably struggled most.

## Fantasy picks

Behind the [fantasy page](https://christosvis.github.io/euroleague/fantasy.html), in `euroleague/fantasy.py`. PIR is `Valuation` in the box scores. For each round from the sixth on, a ridge regression predicts every player's PIR from what was known before: average so far, last five games, minutes, starts, home court, team strength and the opponent. Players who then did not play count as zero.

| Season | Model error | Season average error | Ten picks: model | Ten picks: season average | Best possible |
|---|---|---|---|---|---|
| 2023-24 | 6.76 | 7.02 | 158.6 | 158.2 | 252.8 |
| 2024-25 | 6.89 | 7.15 | 174.0 | 170.0 | 260.9 |
| 2025-26 | 7.00 | 7.32 | 161.1 | 155.5 | 265.6 |
| 2026-27, 15 rounds | 6.99 | 7.39 | 170.9 | 159.1 | 274.5 |

Picks are four guards, four forwards and two centres, with no budget. The model beat the season average in 76 of 133 rounds. The gain is real but small, about 3%. About 18% of candidates do not play in a given game, so injury news would help more than a better formula. Decision trees were no clear improvement.

How the page keeps an honest record:

- Every update before a round makes the picks again and saves them. Once the round's first game starts, they never change.
- Saved picks are published in `picks.json` on the site. If the database is lost, the next update reads them back, ignoring any made after the round started.
- Rounds from before the page existed are worked out afterwards, using only games before that round, and are marked as a test.
- A game moved more than four days from the rest of its round does not count for that round.
- Only players at the club now can be picked for the next round. Positions come from the API, and past rounds use today's positions.
- "Best possible" is the ten with the highest PIR by position. It shows how much luck there is, and no method would come close.

## Beat the model

Behind the [picks page](https://christosvis.github.io/euroleague/beat.html). The model's picks are the game forecasts on the matchday page, as whole percentages.

- **Points:** 25 minus 100 times the square of the chance not given to the winner, rounded. With 60, 75 or 90% that is +9, +19 or +24 when right and −11, −31 or −56 when wrong. A 50% pick scores 0. This is the error used elsewhere here, turned round so that more is better. Nobody gains on average by claiming to be surer than they are.
- **The model so far in 2026-27:** 113 of 190 Euroleague winners for 354 points, 1.9 a game. In the EuroCup 129 of 176 for 791 points, 4.5 a game.
- **Fair comparison:** each player is set against the model on the same games, those the player picked.
- **When the model's pick is fixed:** a forecast uses results up to the end of the round before. Once a round starts, its forecasts stay as they are, also for games on later evenings. A postponed game keeps getting new forecasts until its new date. Checked on 31 December 2026: none of the forecasts for round 20 of the Euroleague or round 12 of the EuroCup changed between the first evening and the end of the round.
- **They are worked out again at every build,** not saved. A change to the rating model would change past points a little.
- **Trust:** picks lock by the visitor's own clock, so a determined cheat can win. A friend's picks that arrive before a game starts cannot be changed by a later link. Those that arrive after it are marked with a star.

## Home court

Behind the [home court article](https://christosvis.github.io/euroleague/home-court.html), in `euroleague/homecourt.py`. It covers every game before the playoffs since 2006-07. "Usual" pools all past seasons except 2020-21, when most games had no fans: 63.2% home wins.

Results on 30 December 2026, after 195 games:

- **How rare:** at the usual rate, 106 or fewer home wins in 195 games has a 0.7% chance. We looked because the number was low, so the fair question is how often at least one of 21 seasons would look this bad: 14%.
- **Past seasons differ no more than luck.** The spread between their home win rates is 1.8 points; chance alone would give 3.2. So there is no evidence that home court was ever worth more in one season than another, 2020-21 aside.
- **Margin:** home teams win by 2.8 points on average, usually 3.9. That gap is 1.3 standard errors, well within luck.
- **Close games:** 23 of 57 decided by five points or fewer, usually 57%. They are 29% of the games and about half of the missing wins.
- **What predicts the rest of a season:** over 16 past seasons the usual rate missed by 6.3 points and the season so far by 7.2. The usual rate was closer in 10 of the 16, so this is weak evidence.
- **Moved games:** 22 home games were played in another country. Home teams won 12 of them; without them the rate is 54.3%.
- **Forecast on record:** at the usual rate for the remaining 185 games, the season ends between 55.8% and 61.6% (90% range). It is fixed in `SAID` and must not be edited.

The text on the page is chosen from the numbers, so it can change its answer. "Yes" needs less than a 5% chance that any of the seasons would look this bad.

## Ties and playoffs

In `euroleague/table.py` and `euroleague/playoffs.py`. The rules come from articles 18 and 19 of the 2026-27 bylaws of [the Euroleague](https://ftpserver.euroleague.net/general/2026_27_EuroLeague_Bylaws.pdf) and [the EuroCup](https://ftpserver.euroleague.net/general/2026_27_EuroCup_Bylaws.pdf).

**Ties.** Wins in the games between the level teams, then points difference in those games, then points difference, points scored and the sum of points quotients over all games. When a step splits a group only in part, it starts again with the teams still level. Overtime points never count. If the teams have not all met twice, their own games are skipped.

- **Test:** the official tables of nine Euroleague and five EuroCup seasons since 2016-17, plus the EuroCup so far this season: 284 of 286 places match. Total points difference alone, used before, got 58 wrong.
- **The two that differ** are Berlin and Munich in 2022-23. The official table gives Panathinaikos nine wins that season, but the results give 11. A penalty like that is not in the data, and would need a correction by hand.
- **In the simulations,** a game won by less than 0.7 points stands for one decided in overtime, about one in twenty.
- **Not covered:** the special rules for punished teams and for 20-0 defaults.

**Playoffs.** Each simulation draws one strength per team, as the season odds do, and plays the bracket from where it stands. The higher-placed team has the home games the bylaws give it. The Final Four counts as neutral, even when a club from the host city plays in it.

- **Knockout games, forecast before each round:** 123 of 195 winners in nine Euroleague seasons, error 0.228 (home teams won 116; always giving the average home chance scores 0.241). 51 of 76 in five EuroCup seasons, error 0.215 (home teams won 50; 0.225). That is about as good as in the regular season.
- **The Euroleague bracket** gave the real pairings in all three seasons with this format. The EuroCup format is new, so its bracket has only been checked against the bylaws and made-up results.
- **The title chances** cannot be judged from three seasons.
- **Safety check:** if the schedule has a pairing the bracket does not, the build prints a CHECK message and the page shows the series without chances.
- **EuroCup:** groups do not meet before the eighthfinals, so the first chances cannot tell a strong group from a weak one.
