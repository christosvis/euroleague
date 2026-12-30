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

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--season", type=int, default=store.this_season(dt.date.today()), help="start year: 2026 means 2026-27")
    ap.add_argument("--no-download", action="store_true", help="rebuild the pages from stored games")
    ap.add_argument("--no-build", action="store_true", help="only download, for loading a past season")
    ap.add_argument("--open", action="store_true"); a = ap.parse_args(); con = store.connect(build.ROOT / "euroleague.db")
    if not a.no_download:
        print(f"Checking for new {a.season}-{(a.season + 1) % 100:02d} games", flush=True)
        new, fixed, waiting, warn = store.update(con, a.season)
        print(f"{len(new)} new, {len(fixed)} checked again for corrections")
        if not a.no_build: warn += fantasy.refresh(con, a.season)
        for w in warn: print("  CHECK:", w)
        for w in waiting: print("  NOT LOADED:", w)
    gone = store.missing(con, a.season); late = [g for g in gone if store.now() - store.when(g["tip"]) > dt.timedelta(hours=LATE)]
    stored = con.execute("select count(distinct game) from raw where season=?", (a.season,)).fetchone()[0]
    if a.no_build: return int(bool(late))
    if len(gone) > TOO_MANY: print(f"{len(gone)} finished games are missing, so the old page stays. Run this again."); tell(built="false", late=len(late)); return 1
    if stored < 30: print("Too few games so far this season, so the old page stays."); tell(built="false", late=0); return 0
    build.build(con, a.season); tell(built="true", late=len(late))
    if gone: print(f"{len(gone)} finished games have no final stats yet. The next run will try them again.")
    if a.open: webbrowser.open((build.SITE / "index.html").as_uri())
    return 0

if __name__ == "__main__": sys.exit(main())
