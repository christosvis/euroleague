# Instructions for agents

This repo builds a static site about Euroleague and EuroCup basketball from a public API and publishes it on GitHub Pages. Read this file first, then the item you are building in [docs/PLAN.md](docs/PLAN.md).

## Commands

| Task | Command |
|---|---|
| Fetch new games and rebuild | `uv run update.py` |
| Rebuild without downloading | `uv run update.py --no-download` |
| Load a past season | `uv run update.py --season 2025 --cup E --no-build` |
| Only one competition | add `--cup E` (Euroleague) or `--cup U` (EuroCup) |
| Tests | `uv run python -m unittest discover tests` |

The site is written to `site/`. Open `site/index.html` directly; no server is needed.

## Where things are

| Path | What it does |
|---|---|
| `update.py` | The one command. Downloads, then builds. |
| `euroleague/store.py` | API requests, parsing, checks, SQLite schema |
| `euroleague/analyse.py` | Models and numbers for the matchday page |
| `euroleague/table.py` | The official order of teams level on wins |
| `euroleague/playoffs.py` | Names of the knockout rounds, the series, the bracket and the chances in it |
| `euroleague/recap.py` | The written recap of each round, from the matchday numbers |
| `euroleague/feed.py` | The recaps as an RSS feed |
| `euroleague/groups.py` | How strong each EuroCup group is, from its clubs' past seasons |
| `euroleague/shotmaps.py` | Shot areas and the packed shots for the shot maps page |
| `euroleague/posters.py` | Every shot of four seasons, packed for the poster page |
| `euroleague/scouting.py` | Team rates, rotation and close games for the scouting sheets |
| `euroleague/lineups.py` | Counts for every five on court, for the lineup explorer |
| `euroleague/adjust.py` | Player impact, and what each five was up against. Used by lineups and the impact article |
| `euroleague/similar.py` | Player traits and distances for the similar players page, and the check behind them |
| `euroleague/fantasy.py` | Predicted PIR, the picks for each round and their saved record |
| `euroleague/beat.py` | The forecasts visitors pick against. Picks are kept by `pages/beat.html` in the visitor's browser |
| `euroleague/ask.py` | Tables and test questions for Ask the data. The lookups are in `pages/ask.js`, and the AI companies in `pages/ai.js` |
| `euroleague/players.py` | One page per player, from the numbers of the other pages. The search box is `pages/find.js` |
| `euroleague/teams.py` | One page per club, from the numbers of the other pages |
| `euroleague/leaders.py` | The top ten in each stat |
| `euroleague/homecourt.py` | Numbers behind the home court article |
| `euroleague/wintest.py` | Scores the in-game win chances on a season they have not seen. Not part of the build. |
| `euroleague/build.py` | The list of pages, the menu, writing files to `site/` |
| `euroleague/clock.py` | Decides when the site needs an update. Run by `.github/workflows/clock.yml`; see [UPDATES.md](docs/UPDATES.md). |
| `pages/*.html` | One template per page |
| `pages/court.js` | Court, hexagons and shot unpacking, shared by pages with a map |
| `docs/DATA.md` | Endpoints, tables, known data problems |
| `docs/METHODS.md` | How each number is made and how far to trust it |
| `docs/UPDATES.md` | How updates start, and what to do when they stop |
| `docs/PLAN.md` | What to build, in order, with a definition of done |

## Building something from the plan

1. Take the first item in the plan marked **Ready**, unless you were given another one. Check that no open pull request already covers it.
2. Work on a branch named after the item, such as `scouting-sheet`.
3. Put new analysis in its own module, such as `euroleague/scouting.py`. Reuse `analyse.py` functions; do not copy them.
4. Add the template to `pages/` and one line to `PAGES` in `euroleague/build.py`, or to `INNER` if it is reached from another page. The menu updates itself. An article goes in `ARTICLES` instead, newest first: its function must also return an `answer`, which appears in the list of articles and, for the newest, on the matchday page. Most articles can use `pages/article.html`, which needs no new template: return `answer` and `sections` as in `euroleague/articles.py`. Return `ready=False` when the data is not loaded, and the article is left off the list. A page that uses past seasons can be built on GitHub before merging: see `.github/workflows/past.yml`.
5. Test the model on games it has not seen, and write the result in `docs/METHODS.md`, good or bad.
6. Run the tests, build the site, and look at the page at 390 px and 1100 px wide, in light and dark mode.
7. Update the item's status in the plan in the same pull request. If you learned something about the data, add it to `docs/DATA.md`.

Merging to `main` publishes the site. Open a pull request and let the owner merge it, unless they told you otherwise.

## Rules

- **Be gentle with the API.** Every request goes through `store.fetch`, one at a time, `GAP` seconds apart. Never download in parallel and never lower `GAP`: the API answers with 429 and blocks for minutes.
- **Keep the competitions apart.** Each has its own database, and `con.cup` says which one a connection is. Pages in `PAGES` are built for both, so write `{{CUP}}` in a template where the name belongs, and never assume 20 teams or one table. Articles are about the Euroleague only.
- **Never commit data.** `euroleague.db`, `eurocup.db` and `site/` are ignored on purpose. Do not commit raw API responses either.
- **Never publish a half-loaded season.** `store.missing` lists finished games that are not stored. Check it before trusting any total.
- **No leaks from the future.** A number shown for round 10 may only use what was known after round 10. Forecasts are made before the games they are scored on. The two exceptions are listed in `docs/METHODS.md`.
- **Never change saved fantasy picks.** They are a public record. Do not edit the `picks` table or `picks.json` once a round has started.
- **Check that inputs do not contain the answer.** Some fields in the feed are only filled in after the fact. See the flags note in `docs/DATA.md`. If a group of shots or games looks perfect, suspect the data.
- **Say how sure you are.** Compare every model with a simple baseline. Do not rank players on tiny samples; state the minimum used.
- **Do not copy code** from `giasemidis/euroleague_api` (GPLv3 or a paid licence) or from the other repos listed in the plan, which had no licence file when checked in December 2026.
- **No secrets.** The site is static and public, so nothing in a page or this repo is private. Anything that needs an API key needs the owner's decision first. The one exception so far is `ask.html`, where visitors use their own key; never ask for, log or store it anywhere else.
- **No player photos.** The rights are not ours. Club logos are the owner's decision (30 December 2026): use them only as a small mark in front of a team's name, through `logo(code or name)`. They belong to the clubs, so never edit or recolour them, and never commit the files.

## Page conventions

- One HTML file with its own CSS and JavaScript, and no framework. It must contain `<!--NAV-->` once and `/*DATA*/null` once; the build fills both in. A page that draws a court also has `/*COURT*/`, which the build replaces with `pages/court.js`.
- **No links to GitHub on the pages.** The site will move to its own address. A test checks this.
- If you change the scouting sheet, print a few teams and a few comparisons to PDF. Each must stay on one page, on A4 and US Letter.
- A page that names teams has `/*LOGO*/` as the first line of its script. The build puts the `logo` function there and writes the pictures to `site/logos/`. A club without a logo shows its name alone.
- Escape names from the API before putting them in HTML (`esc` in `pages/matchday.html`).
- Use the CSS variables at the top of `pages/matchday.html`: orange for the header, blue for data, orange for the contrast. Text is never coloured by series.
- Visitors choose light, dark or automatic colours in the menu (`THEME` in `euroleague/build.py`). Colour everything with the CSS variables, so a page follows the choice at once.
- Show times in the visitor's time zone. Round dates in the data are UTC.
- Write for a fan, not an analyst. Explain a measure in one plain sentence next to the chart.
- A page with the player search has `<div id="seek"></div>`, loads `players.js` before its own script, and has `/*FIND*/` as the last line of that script.
- Link a player's name to `player-<id>.html` and a club's to `team-<code>.html`, with `class="to"`, which the build styles on every page with logos. Pages exist only for players and clubs of the current season. `D.codes` on the matchday page turns a club's name into its code. Names in an article become links by themselves.
- Views worth linking to go in the address, such as `#round-12`.
