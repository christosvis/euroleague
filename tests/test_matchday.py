"""Run with: uv run python -m unittest discover tests"""
import datetime as dt, io, unittest, urllib.error
from unittest import mock
import numpy as np, pandas as pd
from euroleague import analyse, build, shotmaps, store

def row(typ, team="", clock="", a=None, b=None, pid=""): return dict(PLAYTYPE=typ, CODETEAM=team, PLAYER_ID=pid, MARKERTIME=clock, POINTS_A=a, POINTS_B=b)
def feeds():
    pl = lambda t, pts: [dict(Player_ID=f"{t}{i}", Player=f"X, {t}{i}", IsStarter=1, Minutes="40:00", Points=pts if i == 0 else 0, FieldGoalsAttempted2=int(i == 0), FieldGoalsAttempted3=0, Plusminus=0) for i in range(5)]
    shot = lambda t, k: dict(ID_ACTION=k, TEAM=t, ID_PLAYER=t + "0", COORD_X=0, COORD_Y=10, FASTBREAK="0", SECOND_CHANCE="0")
    return dict(PlaybyPlay=dict(Live=False, FirstQuarter=[row("BP"), row("2FGM", "AAA", "09:30", 2, None, "AAA0"), row("2FGA", "BBB", "09:10", pid="BBB0")], SecondQuarter=[], ThirdQuarter=[], ForthQuarter=[row("BP"), row("EG")], ExtraTime=[]),
        Points=dict(Rows=[shot("AAA", "2FGM"), shot("BBB", "2FGA")]), Boxscore=dict(Live=False, Stats=[dict(PlayersStats=pl("AAA", 2)), dict(PlayersStats=pl("BBB", 0))]))

class Fake:
    def __init__(self, hours_ago=100, live=False): self.calls = []; self.live = live; self.tip = (store.now() - dt.timedelta(hours=hours_ago)).isoformat()
    def __call__(self, url):
        self.calls.append(url)
        if "/seasons/" in url:
            club = lambda c: dict(code=c, abbreviatedName=c, isVirtual=False)
            return dict(data=[dict(gameCode=1, round=1, phaseType=dict(code="RS"), played=True, utcDate=self.tip, local=dict(club=club("AAA"), score=2), road=dict(club=club("BBB"), score=0), audience=1)])
        f = feeds()[url.split("/")[-1].split("?")[0]]
        if self.live and "Live" in f: f["Live"] = True
        return f

class T(unittest.TestCase):
    def stats(self, f): return [u for u in f.calls if "gamecode" in u]
    def test_loads_once_then_leaves_alone(self):
        con = store.connect(":memory:"); f = Fake(); new, _, waiting, warn = store.update(con, 2030, f); self.assertEqual((len(new), waiting, warn), (1, [], []))
        n = len(self.stats(f)); self.assertEqual(store.update(con, 2030, f)[0], []); self.assertEqual(len(self.stats(f)), n); self.assertEqual(store.missing(con, 2030), [])
    def test_live_game_is_not_stored(self):
        con = store.connect(":memory:"); new, _, waiting, _ = store.update(con, 2030, Fake(1, True)); self.assertEqual((len(new), len(waiting), len(store.missing(con, 2030))), (0, 1, 1))
    def test_recent_game_is_checked_again_once(self):
        con = store.connect(":memory:"); f = Fake(60); store.update(con, 2030, f); con.execute("update raw set fetched=?", ((store.now() - dt.timedelta(hours=58)).isoformat(),))
        self.assertEqual(len(store.update(con, 2030, f)[1]), 1); self.assertEqual(len(store.update(con, 2030, f)[1]), 0)
    def test_score_mismatch_is_reported(self):
        f = Fake(); g = f.__call__
        def wrong(u):
            d = g(u)
            if "/seasons/" in u: d["data"][0]["local"]["score"] = 9
            return d
        self.assertTrue(any("play-by-play" in w for w in store.update(store.connect(":memory:"), 2030, wrong)[3]))
    def test_waits_as_long_as_asked(self):
        busy = urllib.error.HTTPError("u", 429, "", {"retry-after": "167"}, None); ok = mock.MagicMock(); ok.__enter__.return_value = io.BytesIO(b"{}")
        with mock.patch("urllib.request.urlopen", side_effect=[busy, ok]), mock.patch("time.sleep") as z: self.assertEqual(store.fetch("http://x"), {})
        self.assertIn(mock.call(169), z.call_args_list)
    def test_names(self):
        for raw, want in (("LAWSON, A.J.", "A.J. Lawson"), ("MILLER-MCINTYRE, CODI", "Codi Miller-McIntyre"), ("BRISSETT, O'SHAE J", "O'Shae J Brissett"), ("SMITH JR, NICK", "Nick Smith Jr."), ("SHORTS, TJ", "TJ Shorts"), ("BALDWIN IV, WADE", "Wade Baldwin IV")):
            self.assertEqual(store.nice(raw), want); self.assertEqual(store.tidy(want), want)
    def test_overtime_clock(self):
        d = {q: [] for q in store.QUARTERS}; d["ExtraTime"] = [row("BP"), row("3FGM", "A", "04:00", 3), row("EP"), row("BP"), row("2FGM", "A", "05:00", 5)]
        self.assertEqual([e[1] for e in store.parse_events(d)], [2400, 2460, 2700, 2700, 2700])
    def test_every_page_has_its_marks(self):
        for file, _, template, _ in build.PAGES:
            html = (build.ROOT / "pages" / template).read_text(encoding="utf-8")
            for mark in ("/*DATA*/null", "<!--NAV-->"): self.assertEqual(html.count(mark), 1, f"{template} {mark}")
            self.assertIn("aria-current=page", build.nav(file))
    def test_shot_model_ignores_flags_that_reveal_the_result(self):
        s = pd.DataFrame(dict(x=[100, 100], y=[200, 200], value=[2, 2], made=[0, 1], fastbreak=[0, 1], second_chance=[0, 1])); f = analyse.shot_features(s)
        self.assertEqual(f[0].tolist(), f[1].tolist()); self.assertEqual(f.shape[1], len(analyse.SHOT_FEATURES))
    def test_packed_shots_unpack(self):
        s = pd.DataFrame(dict(x=[0, -660, 680, 5, -300, 9000], y=[10, 100, 300, 250, 400, 1304], value=[2, 3, 3, 2, 2, 3], made=[1, 0, 1, 1, 0, 0], fastbreak=[1, 0, 0, 0, 0, 0], second_chance=[0, 1, 0, 0, 0, 0], home=[1, 0, 1, 0, 1, 0]))
        where, what = shotmaps.pack(s); self.assertEqual((what // 4).tolist(), [0, 3, 4, 1, 2, 4]); self.assertEqual((what & 1).tolist(), s.made.tolist()); self.assertEqual((what & 2).astype(bool).tolist(), s.home.astype(bool).tolist())
        x, y = (where % shotmaps.WIDE - 100) * 10, (where // shotmaps.WIDE - 20) * 10
        self.assertTrue((abs(x - s.x)[:5] <= 5).all() and (abs(y - s.y) <= 5).all()); self.assertEqual(x[5], 990)
    def test_odds_add_up(self):
        teams = [f"T{i}" for i in range(12)]; G = [dict(home=a, away=b, home_pts=80 + 11 - i, away_pts=80, game=i) for i, a in enumerate(teams) for b in teams if a != b]
        m = analyse.rate(G, teams, 3.5); o = analyse.odds(G[:66], G[66:], teams, m); self.assertAlmostEqual(sum(v["t6"] for v in o.values()), 6); self.assertAlmostEqual(sum(v["xw"] for v in o.values()), len(G)); self.assertGreater(m[0][0], m[0][11])
if __name__ == "__main__": unittest.main()
