# Methods

Figures below were measured in December 2026, after round 19 of 2026-27.

| Number | How it is made | How well it does |
|---|---|---|
| Team ratings | Ridge regression on scoring margins, pulled toward average by 8 games' worth, plus home advantage that starts from the last three seasons | See forecasts |
| Game forecasts | Rating gap plus home advantage, turned into a chance with a normal curve that includes rating uncertainty | 2022-23 to 2025-26, 1,187 games: error (Brier) 0.201 to 0.222 by season, against 0.223 to 0.241 for a constant home chance. Teams given about 74% won 73%. This season it has picked 106 of 180 winners; always picking the home team gives 97. |
| Season odds | 10,000 simulations of the remaining regular season. The draws are fixed, so the same games should give the same odds on any computer. Ties are broken by total point difference, not the official rules. | Not tested as a whole; the game forecasts under it are |
| In-game win chance | Logistic regression on margin, time left and home court, fitted on this season | On unseen games the error is 0.155, against 0.248 for a constant. Least reliable in the final seconds. Ignores which team is stronger. |
| Points above expected | Points minus what an average player gets from the same distance and angle. Players are never judged by a model that saw their own shots. | One half of a season barely predicts the other (correlation 0.20, 82 players). Shot selection is steadier (0.64). Cannot see defenders. |
| Shot areas | Rim within 1.25 m, short twos within 3 m, mid-range beyond that, corner threes up to 1.475 m out from hoop level, non-corner threes the rest | Totals match the database for all 20 teams, both directions, and all 311 players. On maps, spots under 10 shots (league), 8 (team) or 4 (player) are grey. |
| On-court difference | Team margin per 40 minutes with a player minus without him | Lineups match official plus-minus in 99.1% of player-games, and the lineup explorer in all of them. Teammates affect it heavily. |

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
| Points difference per 100 possessions | Not adjusted for opponents, teammates or games already decided | Even games barely predict odd games: correlation 0.21 for pairs and 0.27 for single players. Do not rank. |

## Corrections

- **29 December 2026, points above expected.** The model first used the feed's fast-break and second-chance flags. Those are only set on made shots, so the model partly knew the result. Season totals were wrong by up to about 19 points for a player. The flags are no longer used, and a test guards against it.

- **29 December 2026, running score.** The matchday page and scouting sheets used the feed's running score, which is early by a few points in 3 games. All pages now count the baskets. Eight on-court figures on the scouting sheets moved, all by less than one point, and win chances by at most 0.1 percentage points.

## Known shortcuts

- The shot model and the in-game model are fitted on the whole season so far, so past rounds are described with slightly better models than existed then. Forecasts and season odds do not do this.
- Five-man lineups are not ranked. After 19 rounds only one five had played 60 minutes together.
- Season odds assume the 2025-26 format: six teams go to the playoffs and places seven to ten enter the play-in.
