"""Download new games and rebuild every page:  uv run update.py --open
Exit codes: 0 fine, 1 something needs a person."""
import argparse, datetime as dt, os, pathlib, sys, webbrowser
from euroleague import build, fantasy, store

TOO_MANY = 10      # with more finished games than this missing, keep the old page instead of building a bad one
LATE = 24          # hours after tip-off when missing stats stop being normal

def tell(**kv):
    """Pass results to later steps of the GitHub workflow."""
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as f: f.writelines(f"{k}={v}\n" for k, v in kv.items())

def download(con, season, build_too):
    print(f"Checking for new {store.CUPS[con.cup][1]} games, {season}-{(season + 1) % 100:02d}", flush=True)
    new, fixed, waiting, warn = store.update(con, season)
    print(f"{len(new)} new, {len(fixed)} checked again for corrections")
    if build_too: warn += fantasy.refresh(con, season)
    for w in warn: print("  CHECK:", w)
    for w in waiting: print("  NOT LOADED:", w)

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--season", type=int, default=store.this_season(dt.date.today()), help="start year: 2026 means 2026-27")
    ap.add_argument("--cup", choices=list(store.CUPS), help="only this competition: E for Euroleague, U for EuroCup. Without it, both")
    ap.add_argument("--no-download", action="store_true", help="rebuild the pages from stored games")
    ap.add_argument("--no-build", action="store_true", help="only download, for loading a past season")
    ap.add_argument("--open", action="store_true"); a = ap.parse_args(); ready, late, bad = {}, 0, False
    for cup in [a.cup] if a.cup else store.CUPS:
        con = store.connect(build.ROOT / store.CUPS[cup][0], cup); name = store.CUPS[cup][1]
        if not a.no_download:
            try: download(con, a.season, not a.no_build)
            except Exception as e:
                if cup == "E" or a.cup: raise
                print(f"::warning::{name} could not be updated, so its pages use what is stored: {e!r}"); bad = True      # it must never hold up the Euroleague
        gone = store.missing(con, a.season); late += sum(store.now() - store.when(g["tip"]) > dt.timedelta(hours=LATE) for g in gone)
        stored = con.execute("select count(distinct game) from raw where season=?", (a.season,)).fetchone()[0]
        if len(gone) > TOO_MANY: print(f"{len(gone)} finished {name} games are missing, so its pages are not built. Run this again."); bad = True
        elif stored < 30: print(f"Too few {name} games so far this season, so its pages are not built.")
        else: ready[cup] = con
        if gone: print(f"{len(gone)} finished {name} games have no final stats yet. The next run will try them again.")
    if a.no_build: return int(bool(late))
    if "E" not in ready and not a.cup: tell(built="false", late=late); return int(bad)      # the old site stays
    for cup, con in ready.items(): build.build(con, a.season, tuple(ready))
    tell(built="true", late=late)
    if a.open: webbrowser.open((build.SITE / store.FOLDER[next(iter(ready))] / "index.html").as_uri())
    return 0

if __name__ == "__main__": sys.exit(main())
