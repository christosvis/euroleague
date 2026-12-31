"""Beat the model: every game with a forecast, for visitors to pick against. The picks themselves never leave the visitor's browser; see pages/beat.html."""
from . import playoffs

def report(con, season, forecast):
    """forecast: {game: home team's chance}, the last one made before each game, from analyse.report."""
    games = [dict(r) for r in con.execute("select * from games where season=? and tip is not null order by tip,game", (season,))]; called = playoffs.rounds(games, con.cup, season); spare = playoffs.unneeded(games, con.cup, season)
    out = [dict(id=g["game"], n=g["round"], tip=g["tip"], h=g["home_name"], a=g["away_name"], p=round(forecast[g["game"]] * 100, 1), **(dict(s=[g["home_pts"], g["away_pts"]]) if g["played"] else {})) for g in games if g["game"] in forecast and g["game"] not in spare]
    return dict(code=f"{con.cup}{season}", games=out, names={n: called[n] for n in sorted({g["n"] for g in out})})
