# Euroleague

Euroleague and EuroCup basketball pages that rebuild themselves after every round.

**Live site: https://christosvis.github.io/euroleague/**

The matchday page shows, for any round this season:

- the round's best game as a win probability chart, a short written recap, and every other result
- each team's chance of a top-six and top-ten finish, and how it moved
- the best shooters and plus-minus of the round and the season
- forecasts for the next games, with the model's record so far

The [shot maps page](https://christosvis.github.io/euroleague/shots.html) shows where every team and player shoots from, what those shots are worth, and what each team allows.

The [scouting sheets](https://christosvis.github.io/euroleague/scout.html) put each team on one printable page, or compare two teams for one game.

The [articles](https://christosvis.github.io/euroleague/articles.html) each answer one question and say how sure the answer is.

The [lineup explorer](https://christosvis.github.io/euroleague/lineups.html) shows how a team does with any players on or off court.

The [similar players page](https://christosvis.github.io/euroleague/similar.html) finds who plays most like any player, this season or in the three before it.

The [live page](https://christosvis.github.io/euroleague/live.html) follows games as they are played: score, chance of winning, every shot and who is on court.

The [fantasy page](https://christosvis.github.io/euroleague/fantasy.html) picks ten players for the next round, and keeps an open record of how earlier picks did.

On [Beat the model](https://christosvis.github.io/euroleague/beat.html) you pick the winners of each round against our forecast. Your picks stay in your browser.

The [EuroCup](https://christosvis.github.io/euroleague/eurocup/) has the same pages, apart from the articles. A switch in the menu moves between the two.

[docs/PLAN.md](docs/PLAN.md) lists what gets built next.

## Run it yourself

You need [uv](https://docs.astral.sh/uv/).

    uv run update.py --open

The first run downloads both competitions at about one request a second, so allow about 40 minutes. Add `--cup E` for the Euroleague only. After that, a full round takes about a minute and a half. `uv run update.py --help` lists the options.

## How it stays up to date

A small [clock](.github/workflows/clock.yml) checks for finished games every 15 minutes on game nights, and starts the [update](.github/workflows/update.yml) when there are new results. There is also one update each morning. The update fetches finished games, checks them against the official scores, rebuilds the site and publishes it. The database is kept in the workflow's cache and is not in this repo.

## Working on this repo

People and coding agents should start with [AGENTS.md](AGENTS.md). [docs/DATA.md](docs/DATA.md) covers the API and database. [docs/METHODS.md](docs/METHODS.md) covers the models and how well they do.

## Credits

This is an unofficial project with no link to Euroleague Basketball. Data comes from Euroleague's public API. The ideas grew out of work by [Georgios Giasemidis](https://github.com/giasemidis/euroleague_api) and [Yigit Asik](https://github.com/YigitAsik/Euroleague-Apps); none of their code is used here.
