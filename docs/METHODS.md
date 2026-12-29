# Methods

Figures below were measured in December 2026, after round 19 of 2026-27.

| Number | How it is made | How well it does |
|---|---|---|
| Team ratings | Ridge regression on scoring margins, pulled toward average by 8 games' worth, plus home advantage that starts from the last three seasons | See forecasts |
| Game forecasts | Rating gap plus home advantage, turned into a chance with a normal curve that includes rating uncertainty | 2022-23 to 2025-26, 1,187 games: error (Brier) 0.201 to 0.222 by season, against 0.223 to 0.241 for a constant home chance. Teams given about 74% won 73%. This season it has picked 106 of 180 winners; always picking the home team gives 97. |
| Season odds | 10,000 simulations of the remaining regular season. Ties are broken by total point difference, not the official rules. | Not tested as a whole; the game forecasts under it are |
| In-game win chance | Logistic regression on margin, time left and home court, fitted on this season | On unseen games the error is 0.155, against 0.248 for a constant. Least reliable in the final seconds. Ignores which team is stronger. |
| Points above expected | Points minus what an average player gets from the same distance and angle. Players are never judged by a model that saw their own shots. | One half of a season barely predicts the other (correlation 0.20, 82 players). Shot selection is steadier (0.64). Cannot see defenders. |
| Shot areas | Rim within 1.25 m, short twos within 3 m, mid-range beyond that, corner threes up to 1.475 m out from hoop level, non-corner threes the rest | Totals match the database for all 20 teams, both directions, and all 311 players. On maps, spots under 10 shots (league), 8 (team) or 4 (player) are grey. |
| On-court difference | Team margin per 40 minutes with a player minus without him | Lineups match official plus-minus in 99.3% of player-games. Teammates affect it heavily. |

## Corrections

- **29 December 2026, points above expected.** The model first used the feed's fast-break and second-chance flags. Those are only set on made shots, so the model partly knew the result. Season totals were wrong by up to about 19 points for a player. The flags are no longer used, and a test guards against it.

## Known shortcuts

- The shot model and the in-game model are fitted on the whole season so far, so past rounds are described with slightly better models than existed then. Forecasts and season odds do not do this.
- Five-man lineups are not ranked. After 19 rounds only one five had played 60 minutes together.
- Season odds assume the 2025-26 format: six teams go to the playoffs and places seven to ten enter the play-in.
