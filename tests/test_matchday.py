"""Run with: uv run python -m unittest discover tests"""
import datetime as dt, gzip, io, json, pathlib, shutil, subprocess, unittest, urllib.error
from unittest import mock
import numpy as np, pandas as pd
from euroleague import analyse, posters, articles, ask, beat, build, clock, fantasy, homecourt, leaders, lineups, live, moving, players, playoffs, recap, scouting, shotmaps, similar, store, table, teams, wintest

ROOT = pathlib.Path(__file__).resolve().parent.parent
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
    def test_scouting_rates_mirror(self):
        base = dict.fromkeys(scouting.STATS, 0)
        a = base | dict(game=1, team="A", m2=20, a2=40, m3=10, a3=20, fm=10, fa=10, orb=10, drb=20, to=10, pts=80); b = base | dict(game=1, team="B", m2=15, a2=40, m3=5, a3=20, fm=15, fa=20, orb=10, drb=20, to=12, pts=60)
        off, dfn, pace, league, _ = scouting.team_rates(pd.DataFrame([a, b]), {1: 40.0})
        self.assertAlmostEqual(off.efg["A"], 35 / 60); self.assertAlmostEqual(off.orb["A"], 10 / 30); self.assertAlmostEqual(pace["A"], (64.4 + 70.8) / 2)
        for k in off: self.assertAlmostEqual(off[k]["A"], dfn[k]["B"]); self.assertAlmostEqual(off[k]["B"], dfn[k]["A"])
    def test_current_spelling_wins(self):
        con = store.connect(":memory:"); keys = "FieldGoalsAttempted2 FieldGoalsAttempted3 Points Plusminus IsStarter".split()
        for season, name in ((2026, "DOZIER, PJ"), (2024, "DOZIER JR, PERRY")):
            body = dict(Stats=[dict(PlayersStats=[dict.fromkeys(keys, 0) | dict(Player_ID="P1  ", Player=name, Minutes="1:00")]), dict(PlayersStats=[])])
            con.execute("insert into raw values(?,1,'Boxscore','',?)", (season, gzip.compress(json.dumps(body).encode()))); store.respell(con, season)
        self.assertEqual(store.names(con)["P1"], "Perry Dozier Jr."); store.respell(con, 2026); self.assertEqual(store.names(con)["P1"], "PJ Dozier")
    def test_score_is_counted_from_baskets(self):
        con = store.connect(":memory:")
        for g, final in ((1, (3, 2)), (2, (9, 9))):
            con.execute("insert into games(season,game,round,phase,played,home,away,home_pts,away_pts) values(1,?,1,'RS',1,'H','A',?,?)", (g, *final))
            con.executemany("insert into events(season,game,seq,t,type,team,player,home_pts,away_pts) values(1,?,?,?,?,?,'p',?,?)", [(g, 0, 5, "3FGM", "H", 0, 3), (g, 1, 9, "2FGA", "H", 0, 3), (g, 2, 12, "2FGM", "A", 3, 2)])
        out = io.StringIO()
        with mock.patch("sys.stdout", out): p = analyse.plays(con, 1)
        self.assertEqual([r[5:] for r in p[1]], [(3, 0), (3, 0), (3, 2)])       # the feed had the three on the wrong side
        self.assertEqual([r[5:] for r in p[2]], [(0, 3), (0, 3), (3, 2)]); self.assertIn("game 2", out.getvalue())
    def test_lineup_counts(self):
        con = store.connect(":memory:")
        con.execute("insert into games(season,game,round,phase,played,home,away,home_pts,away_pts) values(1,1,1,'RS',1,'H','A',3,2)")
        con.executemany("insert into box(season,game,team,player,starter) values(1,1,?,?,1)", [("H", "h1"), ("A", "a1")])
        rows = [(0, "BP", "", "", 0, 0), (20, "3FGM", "H", "h1", 3, 0), (40, "2FGA", "A", "a1", 3, 0), (41, "O", "A", "a1", 3, 0), (50, "OUT", "H", "h1", 3, 0), (50, "IN", "H", "h2", 3, 0), (60, "2FGM", "A", "a1", 3, 2), (80, "TO", "H", "h2", 3, 2)]
        con.executemany("insert into events(season,game,seq,t,type,team,player,home_pts,away_pts) values(1,1,?,?,?,?,?,?,?)", [(i, *r) for i, r in enumerate(rows)])
        keep = lineups.areas; lineups.areas = lambda *_: {(1, 1): 4, (1, 2): 0, (1, 6): 2}
        try: t = lineups.tally(con, 1)
        finally: lineups.areas = keep
        k = len(lineups.SIDE); first, second, away = (t[x, 1, frozenset([p])] for x, p in (("H", "h1"), ("H", "h2"), ("A", "a1")))
        self.assertEqual([first[0], second[0], away[0]], [50, 30, 80]); self.assertEqual([lineups.margin(r) for r in (first, second, away)], [3, -2, -1])
        self.assertEqual([a + b for a, b in zip(first[1:1 + k], second[1:1 + k])], away[1 + k:])        # what H did is what A allowed
        self.assertEqual(first[1 + 4], 1); self.assertEqual(first[1 + k], 1); self.assertAlmostEqual(lineups.poss(first) + lineups.poss(second), lineups.poss(away))
    def test_close_minutes(self):
        con = store.connect(":memory:"); cols = "season,game,round,phase,played,home,away,home_pts,away_pts"
        con.execute(f"insert into games({cols}) values(1,1,1,'RS',1,'H','A',72,70)")
        con.executemany("insert into box(season,game,team,player,starter) values(1,1,?,?,1)", [("H", "h1"), ("A", "a1")])
        rows = [(0, "BP", "", "", 0, 0), (2000, "2FGM", "H", "h1", 70, 60), (2160, "3FGM", "A", "a1", 70, 66), (2200, "OUT", "H", "h1", 70, 66), (2200, "IN", "H", "h2", 70, 66), (2280, "3FGA", "H", "h2", 70, 66), (2300, "2FGM", "H", "h2", 72, 66), (2400, "EG", "", "", 72, 66)]
        con.executemany("insert into events(season,game,seq,t,type,team,player,home_pts,away_pts) values(1,1,?,?,?,?,?,?,?)", [(i, *r) for i, r in enumerate(rows)])
        who, team, games = scouting.closing(con, 1)
        self.assertEqual(team["H"], [140, 2]); self.assertEqual(team["A"], [140, -2])        # close from 2160, when it became 4, to 2300, when it became 6
        self.assertEqual(who["H", "h1"], [40, 0]); self.assertEqual(who["H", "h2"], [100, 2]); self.assertEqual(games["H"], {1})
    def test_names(self):
        for raw, want in (("LAWSON, A.J.", "A.J. Lawson"), ("MILLER-MCINTYRE, CODI", "Codi Miller-McIntyre"), ("BRISSETT, O'SHAE J", "O'Shae J Brissett"), ("SMITH JR, NICK", "Nick Smith Jr."), ("SHORTS, TJ", "TJ Shorts"), ("COLE, RJ", "RJ Cole"), ("ROBINSON - EARL, JEREMIAH", "Jeremiah Robinson-Earl"), ("LIDDELL, E.J", "E.J Liddell"), ("BALDWIN IV, WADE", "Wade Baldwin IV")):
            self.assertEqual(store.nice(raw), want); self.assertEqual(store.tidy(want), want)
    def test_overtime_clock(self):
        d = {q: [] for q in store.QUARTERS}; d["ExtraTime"] = [row("BP"), row("3FGM", "A", "04:00", 3), row("EP"), row("BP"), row("2FGM", "A", "05:00", 5)]
        self.assertEqual([e[1] for e in store.parse_events(d)], [2400, 2460, 2700, 2700, 2700])
    def test_time_left_is_for_the_current_overtime(self):
        self.assertEqual(analyse.left(np.array([0, 2399, 2400, 2690, 2700, 2950])).tolist(), [2400, 1, 300, 10, 300, 50])
    def test_strength_uses_earlier_rounds_only(self):
        con = store.connect(":memory:"); rows = [(r * 10 + i, r, h, a, 80 + 5 * r, 80) for r in range(1, 7) for i, (h, a) in enumerate((("A", "B"), ("C", "D")))]
        con.executemany("insert into games(season,game,round,phase,played,home,away,home_pts,away_pts,neutral) values(1,?,?,'RS',1,?,?,?,?,0)", rows); before = wintest.strength(con, 1)
        con.execute("update games set home_pts=10 where round>=5"); after = wintest.strength(con, 1)
        self.assertEqual({g // 10 for g in before}, {4, 5, 6}); self.assertEqual([before[g] for g in (40, 41, 50, 51)], [after[g] for g in (40, 41, 50, 51)]); self.assertNotEqual(before[60], after[60])
    def test_similar_players_counts(self):
        con = store.connect(":memory:"); con.execute("insert into games(season,game,round,phase,played,home,away,home_pts,away_pts) values(1,1,1,'RS',1,'H','A',3,2)")
        con.executemany("insert into box(season,game,team,player,starter) values(1,1,?,?,1)", [("H", "h1"), ("H", "h2"), ("A", "a1")])
        rows = [(0, "BP", "", ""), (20, "3FGM", "H", "h1"), (22, "AS", "H", "h2"), (40, "2FGA", "A", "a1"), (41, "D", "H", "h2"), (50, "OUT", "H", "h2"), (60, "2FGM", "A", "a1"), (80, "TO", "H", "h1")]
        con.executemany("insert into events(season,game,seq,t,type,team,player,home_pts,away_pts) values(1,1,?,?,?,?,?,0,0)", [(i, *r) for i, r in enumerate(rows)])
        con.executemany("insert into shots(season,game,seq,team,player,value,made,x,y) values(1,1,?,?,?,?,?,0,?)", [(0, "H", "h1", 3, 1, 700), (1, "A", "a1", 2, 0, 50), (2, "A", "a1", 2, 1, 400)])
        self.assertEqual(similar.load(con, 1), {})          # nobody has 200 minutes yet, as in the first weeks of a season
        d = similar.totals(con, 1).set_index("player"); h1, h2, a1 = d.loc["h1"], d.loc["h2"], d.loc["a1"]
        self.assertEqual((h1.sec, h2.sec, h1.fed, h1.z4, h2.ast, h2.mates_fgm, h2.drb, h2.drb_chances), (80, 50, 1, 1, 1, 1, 1, 1)); self.assertEqual((a1.z0, a1.z2, a1.fga, h2.op_two, h1.op_two), (1, 1, 2, 1, 2))
    def test_few_chances_are_pulled_to_the_average(self):
        n = np.array([400] * 20 + [4]); d = pd.DataFrame({b: n for _, _, b in similar.TRAITS} | {a: (n * np.r_[np.linspace(.1, .5, 20), 1.0]) for _, a, _ in similar.TRAITS if a not in {b for _, _, b in similar.TRAITS}})
        z, rates = similar.style(d); self.assertEqual(rates.rim.idxmax(), 20); self.assertLess(z[20, 0], z[19, 0])
    def test_recap(self):
        g = lambda h, a, x, y, p, **k: dict(h=h, a=a, hs=x, as_=y, p=p, pts=[1], end=2400, low=.3, swing=1, down=0) | k; team = lambda n, w, l, t6, **k: dict(n=n, w=float(w), l=float(l), aim=t6) | k
        r = dict(n=4, phase="RS", total=4, next=[], hot=[dict(n="Ann", t="A", pts=20, shots=8, v=9.5)], pm=[dict(n="Ann", t="A", plus_minus=21), dict(n="Bo", t="A", plus_minus=21)],
            games=[g("A", "B", 90, 60, .7), g("C", "D", 80, 82, .72, down=15, end=2700), g("E", "F", 71, 70, .5, swing=9), dict(h="G", a="H", tip="")], odds=[team("A", 4, 0, .8, up=.12), team("D", 1, 3, .1, up=-.02)])
        text = recap.write(r, dict(odds=[team("A", 3, 0, .68), team("D", 0, 3, .12)]), [(str(i), "A", "B", 2, 1) for i in range(4)], True); all_ = " ".join(text)
        for want in ("Three of four games have been played so far. Home teams have won two.", "The biggest surprise was D beating C 82-80 after overtime, after trailing by 15: the forecast had given C a 72% chance.", "30 points, in A’s 90-60 win over B", "A have the best record, 4-0.",
            "A gained most, from 68% to 80%.", "20 points from eight shots", "with the same player on court, the joint-best plus-minus"): self.assertIn(want, all_)
        self.assertNotIn("A have won", all_)      # an unbeaten record already says it
        self.assertEqual(recap.write(dict(r, games=[dict(h="A", a="B", tip="")]), None, [], True), []); self.assertEqual(recap.runs([("3", "A", "B", 1, 2), ("1", "A", "B", 2, 1), ("2", "A", "B", 2, 1), ("4", "B", "A", 9, 1)]), {"A": -2, "B": 2})
        self.assertNotIn("record", " ".join(recap.write(dict(r, phase="PO"), None, [], True)))
    def test_clock(self):
        at = lambda s: store.when(f"2026-12-{s}:00Z"); tip = at("30T19:00"); game = lambda played, code=1: [(code, tip, played)]; look = clock.look; fresh = at("30T06:05")
        self.assertEqual(look(game(False), set(), fresh, at("30T06:20")), (False, 360))        # far off
        self.assertEqual(look(game(False), set(), fresh, at("30T19:30")), (False, 60))         # lands before the first look at 20:45
        self.assertEqual(look(game(False), set(), fresh, at("30T20:50")), (False, 15))         # still playing
        self.assertEqual(look(game(True), set(), fresh, at("30T21:05")), (True, 15))           # finished, not on the site
        self.assertEqual(look(game(True), {1}, at("30T21:10"), at("30T21:20")), (False, 360))  # done for tonight
        self.assertEqual(look(game(True), set(), at("30T21:10"), at("31T00:30")), (False, 60)) # stats never came: leave it to the morning
        self.assertEqual(look(game(True), {1}, at("30T21:10"), at("31T06:01")), (True, 360))   # the daily update
        self.assertEqual(look([], set(), at("31T06:05"), at("31T06:20"))[0], False)
    def test_clock_looks_at_both_competitions(self):
        t = store.now(); done = (t - dt.timedelta(hours=2)).isoformat(); api = lambda url: dict(data=[dict(gameCode=7, utcDate=done, played="/U/" in url)]); fresh = json.dumps(dict(season=store.this_season(t), games=[], built=t.isoformat())).encode()
        def site(url, timeout, there=True):
            if not there and "eurocup" in url: raise urllib.error.HTTPError(url, 404, "", {}, None)
            ok = mock.MagicMock(); ok.__enter__.return_value = io.BytesIO(fresh); return ok
        for there, want in ((True, True), (False, False)):          # a finished EuroCup game starts an update, but not when the site has no EuroCup pages
            with mock.patch.object(store, "fetch", side_effect=api), mock.patch("urllib.request.urlopen", side_effect=lambda u, timeout: site(u, timeout, there)): self.assertEqual(any(clock.check(c, t)[0] for c in store.FOLDER), want)
    def test_clock_survives_a_failed_look(self):
        with mock.patch.object(store, "fetch", side_effect=RuntimeError("down")), mock.patch.dict("os.environ", {"GITHUB_OUTPUT": ""}), mock.patch("sys.stdout", new_callable=io.StringIO) as out: clock.main()
        self.assertIn("Next look in 60 minutes", out.getvalue())
    def test_clock_timers_match_the_workflow(self):
        text = (build.ROOT / ".github/workflows/clock.yml").read_text(encoding="utf-8")
        self.assertIn(f"options: {json.dumps([str(w) for w in sorted(clock.TIMERS)])}", text)
    def test_home_court(self):
        con = store.connect(":memory:"); add = lambda y, n, wins, phase="RS", played=1: con.executemany("insert into games(season,game,phase,played,tip,home_pts,away_pts) values(?,?,?,?,?,?,?)", [(y, i + 1000 * (phase == "PO") + 2000 * (1 - played), phase, played, f"{y}-{i:04}", 80 + (4 if i % 2 else 9) * (1 if (i * 7) % n < wins else -1), 80) for i in range(n)])
        for y in range(2009, 2026): add(y, 200, 80 if y == 2020 else 126)
        add(2026, 100, 50); add(2026, 10, 0, "PO"); add(2026, 100, 0, played=0); r = homecourt.report(con, 2026)
        self.assertAlmostEqual(r["p"], .63); self.assertEqual((r["n"], r["k"], r["left"], len(r["rows"])), (100, 50, 100, 18))      # playoffs, unplayed games and 2020-21 are kept out
        self.assertAlmostEqual(r["luck"], sum(__import__("math").comb(100, i) * .63 ** i * .37 ** (100 - i) for i in range(51)), 6); self.assertGreater(r["any"], r["luck"])
        self.assertEqual(sum(a[0][0] for a in r["split"]), 100); self.assertEqual(sum(a[0][1] for a in r["split"]), 50); json.dumps(r["split"] + r["rows"], default=float)
        self.assertEqual(homecourt.report(con, 2027)["rows"], [])
        d = dict(p=.63, n=200, k=110, left=100, any=.14); self.assertEqual(homecourt.answer(d), "Maybe, but it is too early to say. Home teams have won 55% of games this season, against 63% usually. That is unusual, but bad luck could still explain it.")
        for change, start in ((dict(any=.5), "There is no good sign"), (dict(any=.01), "Yes, by more than luck"), (dict(k=130, any=.01), "There is no good sign"), (dict(left=0), "Maybe, but luck could explain it. Home teams won 55%")): self.assertTrue(homecourt.answer(d | change).startswith(start), change)
    def test_old_results_are_optional(self):
        def get(url, real=Fake()):
            if "/E2006/" in url: raise RuntimeError("down")
            return real(url)
        con = store.connect(":memory:"); new, _, _, warn = store.update(con, 2030, get); self.assertEqual(len(new), 1); self.assertTrue(any("2006" in w for w in warn))
    def test_attacks_and_timeouts(self):
        P = lambda *r: articles.possessions([(i, *x) for i, x in enumerate(r)], "A", "B")
        a = P((5, "2FGM", "A", "p", 2, 0), (5, "TOUT", "B", None, 2, 0), (20, "3FGA", "B", "q", 2, 0), (21, "O", "B", "q", 2, 0), (24, "3FGM", "B", "q", 2, 3), (40, "TO", "A", "p", 2, 3), (45, "TOUT_TV", None, None, 2, 3), (50, "2FGA", "B", "q", 2, 3))
        self.assertEqual([(p["team"], p["pts"], p["how"], p["called"], p["late"], p["before"]) for p in a], [("A", 2, "period", set(), False, 0), ("B", 3, "score", {"B"}, False, -2), ("A", 0, "score", set(), False, -1), ("B", 0, "other", {"TV"}, True, 1)])
    def test_ranges_and_missing_seasons(self):
        rng = np.random.default_rng(1); hit = 0
        for _ in range(300): x = rng.normal(1, 1, 400); r = articles.ratio(x, np.ones(400), np.arange(400) // 10); hit += r[1] <= 1 <= r[2]
        self.assertGreater(hit, 265); self.assertLess(hit, 298); r = articles.ratio([1, 2, 3], [1, 1, 1], [1, 2, 3]); self.assertEqual(articles.gap(r, r)[0:3], (0, 0, 0))
        for f in (articles.midrange, articles.timeouts, articles.clutch, articles.feeds, articles.tired, articles.fouls, articles.lift): self.assertFalse(f(store.connect(":memory:"), 2030)["ready"])
    def test_logos_are_kept_and_never_stop_an_update(self):
        con = store.connect(":memory:"); asked = []; club = lambda c, u: dict(club=dict(code=c, images=dict(crest=u)))
        def png(url):
            asked.append(url)
            if "bad" in url: raise RuntimeError("down")
            return b"\x89PNG" + url.encode()
        data = lambda u: dict(data=[dict(local=club("AAA", u), road=dict(club=dict(code="BBB")))])
        self.assertEqual(store.save_logos(con, 2030, data("a"), None, png), []); store.save_logos(con, 2030, data("a"), None, png); self.assertEqual(asked, ["a?width=96"])
        self.assertEqual(len(store.save_logos(con, 2030, data("bad"), None, png)), 1); self.assertEqual([tuple(r) for r in con.execute("select team,url from logos")], [("AAA", "a")])
        store.save_logos(con, 2030, data("new"), None, png); self.assertEqual(con.execute("select url from logos").fetchone()[0], "new")
    def league(self, bump=0):
        """Four teams, eight finished rounds a week apart and a ninth in two days. bump changes the PIRs of round 8."""
        con = store.connect(":memory:"); fantasy.tables(con); t0 = pd.Timestamp("2030-10-01T18:00Z"); rng = np.random.default_rng(1); n = 0
        for r in range(1, 10):
            for a, b in [("A", "B"), ("C", "D")] if r % 2 else [("B", "C"), ("D", "A")]:
                n += 1; tip = (t0 + pd.Timedelta(days=7 * r)).isoformat(); con.execute("insert into games values(2030,?,?,'RS',?,?,?,?,?,?,80,75,0,0)", (n, r, int(r < 9), tip, a, b, a, b))
                if r < 9: con.execute("insert into raw values(2030,?,'Boxscore',?,?)", (n, tip, gzip.compress(json.dumps(dict(Stats=[dict(PlayersStats=[dict(Player_ID=f"P{t}{i}", Team=t, Minutes="20:00" if i else "DNP" if r == 7 else "25:00", Valuation=int(rng.integers(0, 25)) + (bump if r == 8 else 0), IsStarter=1) for i in range(7)]) for t in (a, b)])).encode())))
        con.executemany("insert into roster values(2030,?,?,?,1)", [(f"P{t}{i}", t, ("Guard", "Guard", "Guard", "Forward", "Forward", "Forward", "Center")[i]) for t in "ABCD" for i in range(7)]); return con, t0 + pd.Timedelta(days=61)
    def test_win_chance_weights(self):
        rng = np.random.default_rng(0); X = rng.normal(size=(4000, 3)); true = np.array([.6, 1.2, .3]); y = (rng.random(4000) < 1 / (1 + np.exp(-X @ true))).astype(float)
        w = analyse.learn(X, y); self.assertLess(np.abs(w - true).max(), .15)
        far = ([0., 0., 0.], np.eye(3).tolist()); self.assertLess(np.abs(analyse.learn(X, y, prior=far, games=1e9)).max(), .01); self.assertLess(np.abs(analyse.learn(X, y, prior=far, games=1e-9) - w).max(), .01)
        self.assertTrue(np.allclose(analyse.learn(X[:0], y[:0], prior=([1., 2., 3.], np.eye(3).tolist())), [1, 2, 3], atol=.02))          # no games yet: past seasons alone
        ev = {1: (np.array([0, 100]), np.array([0, 2])), 2: (np.array([0]), np.array([0]))}; G = [dict(game=g, home_pts=80, away_pts=70) for g in (1, 2)]
        Z, z, base = analyse.moments(ev, G, {1: .8}); self.assertEqual((len(Z), z[0]), (80, 1)); self.assertAlmostEqual(1 / (1 + np.exp(-base[0])), .8)      # the forecast is the chance at tip-off, and a game without one is left out
        for page in ("matchday", "live"): self.assertIn("D.strong[0]*m/Math.sqrt(l/60+.15)+D.strong[1]*m/40+Math.log(p/(1-p))*Math.sqrt(l/2400)", (build.ROOT / "pages" / f"{page}.html").read_text(encoding="utf-8"))
    def test_games_to_pick(self):
        con, _ = self.league(); d = beat.report(con, 2030, {15: .504, 16: .5, 17: .7349, 99: .9}); last = {g["id"]: g for g in d["games"]}
        self.assertEqual((d["code"], sorted(last), d["names"]), ("E2030", [15, 16, 17], {8: "Round 8", 9: "Round 9"}))
        self.assertEqual((last[15]["s"], last[15]["p"], last[17]["p"]), ([80, 75], 50.4, 73.5)); self.assertNotIn("s", last[17])          # 50.4 still says which team was picked
        self.assertEqual(beat.report(con, 2030, {})["games"], [])
    def test_fantasy_picks_and_totals(self):
        con, t = self.league(); d = fantasy.report(con, 2030, t); self.assertEqual(d["next"]["n"], 9); self.assertEqual([r["n"] for r in d["rounds"]], [6, 7, 8])
        for r in d["rounds"]:
            for ten in (r["ours"], r["best"]): self.assertEqual([sum(p["pos"] == k for p in ten) for k, _ in fantasy.NEED], [4, 4, 2]); self.assertEqual(len({p["name"] for p in ten}), 10)
            self.assertFalse(r["real"]); self.assertEqual(r["total"][0], sum(p["pir"] for p in r["ours"])); self.assertGreaterEqual(r["total"][2], max(r["total"][:2]))
    def test_fantasy_never_looks_ahead(self):
        a, b = [fantasy.report(*(lambda c, t: (c, 2030, t))(*self.league(k)))["rounds"] for k in (0, 40)]; pick = lambda r: [(p["name"], p["exp"]) for p in r["ours"]]
        self.assertEqual([pick(r) for r in a], [pick(r) for r in b]); self.assertNotEqual(a[-1]["total"], b[-1]["total"])
    def test_fantasy_picks_lock_when_the_round_starts(self):
        con, t = self.league(); fantasy.report(con, 2030, t); body = lambda: con.execute("select made,body from picks where round=9").fetchone()[:]; first = body()
        fantasy.report(con, 2030, t + pd.Timedelta(hours=1)); again = body(); self.assertNotEqual(first[0], again[0])          # still open, so made again
        con.execute("update raw set body=(select body from raw where game=1) where game=2"); fantasy.report(con, 2030, t + pd.Timedelta(days=5)); self.assertEqual(body(), again)
    def test_fantasy_record_survives_a_lost_database(self):
        con, t = self.league(); fantasy.report(con, 2030, t); saved = json.loads(json.dumps(fantasy.export(con))); new = store.connect(":memory:"); fantasy.tables(new); fantasy.restore(new, saved); self.assertEqual(fantasy.export(new), saved)
        late = json.loads(json.dumps(saved)); late["picks"][0].update(made=(pd.Timestamp(late["picks"][0]["starts"]) + pd.Timedelta(hours=1)).isoformat(), players=[]); fantasy.restore(new, late); self.assertEqual(fantasy.export(new), saved)
        def gone(url): raise urllib.error.HTTPError(url, 500, "", {}, None)
        self.assertEqual(len(fantasy.refresh(new, 2030, gone)), 2); self.assertEqual(fantasy.export(new), saved)
    def test_odds_inside_groups(self):
        teams = list("ABCDEFGHIJ"); groups = {t: "XY"[i > 4] for i, t in enumerate(teams)}; model = analyse.rate([], teams, 3.0)
        o = analyse.odds([], [dict(home=a, away=b) for a in teams for b in teams if a != b and groups[a] == groups[b]], teams, model, groups=groups)
        for x in "XY": mine = [o[t] for t in teams if groups[t] == x]; self.assertAlmostEqual(sum(t["aim"] for t in mine), 4); self.assertAlmostEqual(sum(t["also"] for t in mine), 1)
    def test_groups_are_kept_only_when_there_are_several(self):
        for names, want in ((("A", "B"), 4), (("A", "A"), 0), ((None, None), 0)):
            con = store.connect(":memory:", "U"); club = lambda c: dict(club=dict(code=c, abbreviatedName=c), score=1)
            store.save_games(con, 2030, dict(data=[dict(gameCode=i, round=1, phaseType=dict(code="RS"), played=True, utcDate="", local=club(f"H{i}"), road=club(f"A{i}"), audience=0, group=n and dict(rawName=n)) for i, n in enumerate(names)]))
            self.assertEqual(con.execute("select count(*) from groups").fetchone()[0], want)
    def test_clubs_without_a_short_name(self):
        con = store.connect(":memory:", "U"); side = lambda **c: dict(club=c, score=1)
        store.save_games(con, 2006, dict(data=[dict(gameCode=1, round=1, phaseType=dict(code="RS"), played=True, utcDate="", local=side(code="AAA", abbreviatedName=None, name=" Old Club "), road=side(code="BBB", abbreviatedName=None), audience=0)]))
        self.assertEqual(con.execute("select home_name,away_name from games").fetchone()[:], ("Old Club", "BBB"))
    def test_each_competition_asks_for_its_own_games(self):
        f = Fake(); store.update(store.connect(":memory:", "U"), 2030, f); self.assertTrue(f.calls); self.assertTrue(all("/competitions/U/seasons/U2" in u or "seasoncode=U2030" in u for u in f.calls), f.calls)
    def test_switch_goes_to_the_same_page(self):
        nav = lambda *a: build.nav(*a, ("E", "U")); self.assertIn('href="eurocup/shots.html">EuroCup', nav("shots.html", "E")); self.assertIn('href="../shots.html">Euroleague', nav("shots.html", "U")); self.assertIn('href="eurocup/">EuroCup', nav("impact.html", "E"))
        self.assertIn('href="../">Euroleague', nav("index.html", "U")); self.assertIn('href="../articles.html"', nav("index.html", "U")); self.assertIn('href="./"', nav("shots.html", "U")); self.assertNotIn("EuroCup", build.nav("shots.html"))
    def test_live_page_data(self):
        con = store.connect(":memory:"); t = store.now(); at = lambda d: (t + dt.timedelta(days=d)).strftime("%Y-%m-%dT%H:%M:%SZ")
        for g, d, played in ((1, -9, 1), (2, -.1, 0), (3, 5, 0), (4, 60, 0)): con.execute("insert into games(season,game,round,played,tip,home,away,home_name,away_name) values(2026,?,1,?,?,'A','B','Aa','Bb')", (g, played, at(d)))
        r = live.report(con, 2026, dict(coef=None, strong=[.6, 1.2], forecast={2: .7})); self.assertEqual([g["id"] for g in r["games"]], [2, 3]); self.assertEqual((r["later"], r["coef"], r["code"]), (at(5), None, "E2026")); self.assertEqual([g.get("p") for g in r["games"]], [.7, None])
        html = (build.ROOT / "pages" / "live.html").read_text(); self.assertIn("a*m/Math.sqrt(left/60+.15)+b*m/40+c*Math.sqrt(left/2400)", html)      # the page repeats analyse.feat by hand
        self.assertTrue(np.allclose(analyse.feat(np.array([7.]), np.array([600.])), [[7 / np.sqrt(10.15), 7 / 40, .5]]))
    def test_moving_up(self):
        rng = np.random.default_rng(0); rows = {"E": [], "U": []}
        for i in range(900):                                          # skill lasts, a season adds luck, and the Euroleague costs everyone 3 PIR per 40 minutes
            skill = rng.normal(14, 4); cup = "U" if i < 600 else "E"
            for y in (1, 2):
                pir = skill + rng.normal(0, 2) - 3 * (cup == "E"); rows[cup].append(dict(season=y, player=f"P{i}", team="T", min=400, games=20, **{k: 10 for k in moving.STATS} | dict(pir=pir * 10)))
                if y == 1 and i % 3 == 0: cup = "E" if cup == "U" else "U"
        M = moving.moves(*[pd.DataFrame(rows[c]) for c in "EU"]); self.assertEqual({k: len(d) for k, d in M.groupby(M.frm + M.to)}, dict(UE=200, UU=400, EE=200, EU=100))
        d = M[M.frm == "U"]; c = moving.fit(np.c_[np.ones(len(d)), moving.rate(d, "a", "pir"), d.to == "E"], moving.rate(d, "b", "pir"), d.player); self.assertTrue(c[2][1] < -3 < c[2][2], c); self.assertTrue(c[1][1] < .8 < c[1][2], c)
        self.assertIsNone(moving.study(store.connect(":memory:"), 2030))
    def test_player_places_and_teammates(self):
        B = pd.DataFrame([dict(player=p, game=g, team="AAA", **{k: v for k in players.RANKS}) for p, v, n in (("a", 10, 4), ("b", 20, 4), ("c", 20, 2), ("d", 99, 1)) for g in range(n)])
        r, n = players.ranks(B); self.assertEqual((n, r["pts"]), (3, dict(a=3, b=1, c=1)))             # one game of four is too few, and equals share a place
        N = len(lineups.SIDE); i = lineups.SIDE.index("m2"); side = lambda made: [made if k in (0, i) else 0 for k in range(N)]          # every shot is a made two at the rim
        flat = lambda mask, sec, us, them: [0, mask, sec, *side(us), *side(them), 0, 0]; L = dict(wide=5 + 2 * N, noise=1, least=1, teams=[["AAA", "A", [["a", "Ana"], ["b", "Bo"]], flat(3, 600, 12, 8) + flat(1, 600, 5, 5) + flat(2, 300, 0, 10)]])
        t = players.teammates(L)["AAA", "a"]; self.assertEqual((t["on"][:2], t["off"][:2]), ([20, round(100 * 8 / 15, 1)], [5, -400.0])); self.assertEqual(t["mates"][0][:4], ["b", "Bo", 10, 80.0])
    def test_similar_players_listed_once(self):
        row = lambda p, y, z, c="E": [p, p.upper(), y, "Club", 300, 10, [z], [0], c]; S = dict(weight=[1.], own=[.5, 2.], rows=[row("a", 2030, 0), row("a", 2029, 1), row("b", 2030, 300), row("b", 2029, 20), row("c", 2030, 100, "U")])
        self.assertEqual(players.alike(S, "E", 2030)["a"], [["b", "B", "Club", 2029, "E", 0], ["c", "C", "Club", 2030, "U", 1]])
    def test_leaders(self):
        S = pd.Series(dict(a=5, b=9, c=5, d=5, e=0)); self.assertEqual(leaders.top(S, 2), ([[1, "b", 9.0], [2, "a", 5.0]], 2))          # two more are level with the last one shown
        self.assertEqual(leaders.top(S, 10)[1], 0); self.assertNotIn("e", [r[1] for r in leaders.top(S)[0]]); self.assertEqual(leaders.top(S[:0]), ([], 0))
    def test_groups_on_court(self):
        """Most used fives and pairs of a club. Moments with six players in the feed count for pairs, not for fives."""
        N = len(lineups.SIDE); i = lineups.SIDE.index("m2"); side = lambda made: [made if k in (0, i) else 0 for k in range(N)]; row = lambda mask, sec, us, them: [0, mask, sec, *side(us), *side(them), 0, 0]
        L = dict(wide=5 + 2 * N, noise=1, least=1, teams=[["AAA", "A", [[p, p] for p in "abcdef"], row(0b011111, 600, 12, 8) + row(0b111110, 900, 5, 5) + row(0b111111, 60, 9, 0)]]); fives, pairs = teams.together(L)["AAA"]
        self.assertEqual([(f[0], f[1]) for f in fives], [(list("bcdef"), 15), (list("abcde"), 10)]); self.assertEqual(fives[1][2], 80.0); self.assertEqual(len(pairs), teams.PAIRS); self.assertEqual(pairs[0][:2], [["b", "c"], 26])
    def test_places_now(self):
        con = store.connect(":memory:"); add = lambda g, h, a, x, y, phase="RS": con.execute("insert into games(season,game,round,phase,played,tip,home,away,home_name,away_name,home_pts,away_pts,neutral) values(2030,?,?,?,1,'2030-10-01T18:00:00Z',?,?,?,?,?,?,0)", (g, g, phase, h, a, h, a, x, y))
        add(1, "A", "B", 80, 70); add(2, "B", "A", 90, 85); add(3, "A", "C", 60, 70); add(4, "C", "B", 70, 90); add(5, "C", "A", 99, 1, "PO")
        self.assertEqual(teams.standing(con, 2030), dict(B=(1, None), C=(2, None), A=(3, None)))          # A and C have one win each and C has lost less; the playoff game does not count
        con.executemany("insert into groups(season,team,grp) values(2030,?,?)", [("A", "X"), ("B", "X"), ("C", "Y")]); self.assertEqual({t: v for t, v in teams.standing(con, 2030).items()}, dict(A=(1, "X"), B=(2, "X"), C=(1, "Y")))
    def test_player_page_data(self):
        con = store.connect(":memory:"); f = feeds(); two = f["Boxscore"]["Stats"][0]["PlayersStats"]
        for p in two: p["Team"] = "AAA"
        two[0] |= dict(Points=2, Valuation=3); two[1]["Minutes"] = "00:01"; two[2]["Minutes"] = "DNP"; f["Boxscore"]["Stats"][1]["PlayersStats"] = []
        for g, tip, played in ((1, "2030-10-01T18:00:00Z", 1), (2, "2030-10-08T18:00:00Z", 0)): con.execute("insert into games(season,game,round,phase,played,tip,home,away,home_name,away_name,home_pts,away_pts,neutral) values(2030,?,?,'RS',?,?,'AAA','BBB','Red','Blue',2,0,0)", (g, g, played, tip))
        con.execute("insert into raw values(2030,1,'Boxscore','',?)", (gzip.compress(json.dumps(f["Boxscore"]).encode()),))
        M = dict(players=[["AAA0", "X", 0, None]], teams=[["AAA", "Red"], ["BBB", "Blue"]], zones=shotmaps.ZONES, wide=200, step=10, games=[[1, 0, 1, [4100, 3, 0]]])
        R = players.report(con, 2030, M, dict(wide=5 + 2 * len(lineups.SIDE), noise=1, least=100, teams=[]), dict(rows=[], own=None, weight=[]), dict(everyone=dict(AAA0=4.2), next=dict(n=2)), {2: .7})
        self.assertEqual(sorted(R), ["AAA0", "AAA1", "AAA3", "AAA4"]); a = R["AAA0"]; self.assertEqual((a["log"][0][:7], a["shots"], a["league"][0]), ([1, "BBB", 1, 2, 0, 40.0, 2], [[0, 4100, 3]], [1, 2]))
        self.assertEqual((a["next"]["win"], a["next"]["exp"], a["next"]["opp"]), (70, 4.2, "Blue")); self.assertEqual(R["AAA1"]["log"][0][5], .1)          # one second on court still counts as playing
    def test_every_page_has_its_marks(self):
        for file, template in [(p[0], p[2]) for p in build.PAGES + build.INNER + build.ARTICLES + [build.LIST]] + [("players.html", "players.html"), ("player-P1.html", "player.html"), ("teams.html", "teams.html"), ("team-AAA.html", "team.html")]:
            html = (build.ROOT / "pages" / template).read_text(encoding="utf-8")
            for mark in ("/*DATA*/null", "<!--NAV-->"): self.assertEqual(html.count(mark), 1, f"{template} {mark}")
            self.assertEqual(html.count("/*LOGO*/"), int("logo(" in html), template); self.assertEqual(build.nav(file).count("aria-current"), int(not file.startswith(("player", "team")))); self.assertEqual(build.nav(file).count('id="theme"'), 1); self.assertIn("data-theme=dark]{color-scheme:dark", html); self.assertNotIn("github", (html + build.nav(file)).lower())
    def test_shot_model_ignores_flags_that_reveal_the_result(self):
        s = pd.DataFrame(dict(x=[100, 100], y=[200, 200], value=[2, 2], made=[0, 1], fastbreak=[0, 1], second_chance=[0, 1])); f = analyse.shot_features(s)
        self.assertEqual(f[0].tolist(), f[1].tolist()); self.assertEqual(f.shape[1], len(analyse.SHOT_FEATURES))
    @unittest.skipUnless(shutil.which("node"), "needs Node")
    def test_lookups(self):
        """The page's lookups against the same sums in pandas."""
        rng = np.random.default_rng(0); n = 400; d = pd.DataFrame(dict(date=[f"2026-1{i % 3}-0{i % 9 + 1}" for i in range(n)], player=rng.choice(["Ana Šarić", "Bo Li", "Bo Lind", "Cy O'Neal"], n), team=rng.choice(["Red", "Blue"], n), points=rng.integers(0, 30, n), made=rng.integers(0, 5, n), taken=rng.integers(5, 9, n)))
        rows = [0, 1, 600, *[3] + [0] * 4 + [1, 1, 1, 1, 0, 0, 0], *[2] + [0] * 4 + [1, 0, 0, 0, 0, 0, 0], 100, 200, 0, 2, 300, *[2] + [0] * 4 + [0, 0, 0, 0, 0, 0, 0], *[2] + [0] * 4 + [1, 0, 0, 0, 0, 0, 0], 0, 0]
        data = dict(tables=dict(games=dict(about="", n=n, c=ask.pack(d))), lineups=dict(teams=[["R", "Red", [["1", "Ana Šarić"], ["2", "Bo Li"]], rows]], wide=5 + 2 * len(lineups.SIDE), noise=1, seasons=1)); look = lambda **k: ("look_up", dict(table="games", **k)); w = lambda c, o, v: dict(column=c, op=o, value=v)
        calls = [look(group_by=["player"], calculate=[dict(name="p", does="average", column="points"), dict(name="r", does="ratio", column="made", divide_by="taken"), dict(name="n", does="count")], where=[w("team", "=", "red"), w("points", ">=", 10)], keep=[dict(name="n", op=">=", value=5)], sort_by="p"),
            look(calculate=[dict(name="s", does="sum", column="points"), dict(name="hi", does="highest", column="points"), dict(name="lo", does="lowest", column="points")], where=[w("date", ">=", "2026-11-01"), w("player", "in", ["saric", "oneal", "O'Neal"][::2])]), look(columns=["player", "points"], where=[w("points", ">", 27)], sort_by="points", lowest_first=True, limit=500),
            look(where=[w("player", "=", "Bo")]), look(where=[w("player", "=", "Zed")]), look(where=[w("salary", "=", 1)]), look(calculate=[dict(name="x", does="sum", column="player")]), ("drop_table", {}), look(where=[w("points", ">", "many")]), ("with_and_without", dict(team="Red", on=["Saric"])), look(calculate=[dict(name="x", does="average", column="points")], where=[w("points", ">", 99)]),
            *[look(calculate=[dict(name="p", does="average", column="points"), dict(name="n", does="count")], **k) for k in (dict(keep=[dict(name="n", op=">=", value=10)]), dict(sort_by="p"))]]          # ranking everybody without grouping, as a real model did
        out = json.loads(subprocess.run(["node", str(ROOT / "tests" / "ask.js")], input=json.dumps(dict(data=data, calls=calls)), capture_output=True, text=True, check=True).stdout)
        f = d[(d.team == "Red") & (d.points >= 10)].groupby("player"); e = pd.DataFrame(dict(p=f.points.mean(), r=f.made.sum() / f.taken.sum(), n=f.size())).query("n>=5").sort_values("p", ascending=False).round(3); self.assertEqual([r[0] for r in out[0]["rows"]], list(e.index)); np.testing.assert_allclose([r[1:] for r in out[0]["rows"]], e.values, atol=.0011)
        f = d[(d.date >= "2026-11-01") & d.player.isin(["Ana Šarić", "Cy O'Neal"])].points; self.assertEqual(out[1]["rows"], [[f.sum(), f.max(), f.min()]]); f = d[d.points > 27]; self.assertEqual((out[2]["found"], [r[1] for r in out[2]["rows"]]), (len(f), sorted(f.points)[:60]))
        self.assertIn("Bo Li, Bo Lind", out[3]["error"]); self.assertIn("Possible values", out[4]["error"]); self.assertIn("Columns: date", out[5]["error"]); self.assertTrue(all("error" in o for o in out[6:9])); self.assertEqual(out[10]["rows"], [[None]]); self.assertTrue(all('add group_by, such as ["player"]' in o["error"] for o in out[11:13]), out[11:13])
        r = rows[2:2 + 1 + 2 * len(lineups.SIDE)]; a = out[9]["rows"][0]; self.assertEqual(a[1:4], [10, 1, round(100 * lineups.margin(r) / lineups.poss(r), 1)]); self.assertAlmostEqual(a[5], (100 * lineups.margin(r) - 100) / lineups.poss(r), 1)
    def test_ask_page_talks_to_the_listed_companies_only(self):
        page = (ROOT / "pages" / "ask.html").read_text(encoding="utf-8"); ai = (ROOT / "pages" / "ai.js").read_text(encoding="utf-8"); import re
        allowed = re.search(r"connect-src ([^;]+);", page)[1].split(); self.assertEqual(sorted(allowed), sorted({re.match(r"https://[^/]+", u)[0] for u in re.findall(r"url:'([^']+)'", ai)}))
        self.assertEqual((page.count("fetch("), ai.count("fetch(")), (0, 1)); self.assertLess(page.index("Content-Security-Policy"), page.index("<script")); self.assertIsNone(re.search(r"sk-ant-api|gsk_\w{20}|AIza\w{20}", page + ai))

    @unittest.skipUnless(shutil.which("node"), "needs Node")
    def test_every_ai_company_in_its_own_format(self):
        r = subprocess.run(["node", str(ROOT / "tests" / "ai.js")], capture_output=True, text=True); self.assertEqual((r.returncode, r.stdout.strip()), (0, "ok"), r.stderr)
    def test_24_teams(self):
        self.assertEqual([n for n, _ in analyse.aims({}, 24)], [6, 12]); self.assertEqual([n for n, _ in analyse.aims({}, 20)], [6, 10])
        T = [f"T{i:02d}" for i in range(24)]; games = [dict(game=i, home=h, away=a, home_pts=80 + T.index(a), away_pts=80 + T.index(h)) for i, (h, a) in enumerate((h, a) for h in T for a in T if h != a and (T.index(h) < 12) == (T.index(a) < 12) or T.index(h) < 12 <= T.index(a))]
        self.assertEqual(len(games), 24 * 34 // 2); m = analyse.rate(games, T, 3.); o = analyse.odds(games[::2], games[1::2], T, m)              # 11 rivals twice, the other 12 once
        self.assertAlmostEqual(sum(x["aim"] for x in o.values()), 6); self.assertAlmostEqual(sum(x["also"] for x in o.values()), 12); self.assertGreater(o["T00"]["aim"], .99)
        self.assertTrue(playoffs.known("E", 2026, {})); self.assertFalse(playoffs.known("E", 2027, {}))         # no chances until the pairings are published
    def test_lineups_adjusted_for_opponents(self):
        from euroleague import adjust
        A, B, C = (frozenset(f"{t}{i}" for i in range(5)) for t in "abc"); L = [(1, 1, A, B, 2400, 20, "A", "B"), (1, 2, B, A, 2400, -14, "B", "A"), (1, 3, A, C, 2400, 5, "A", "C"), (1, 4, C, A, 2400, 1, "C", "A"), (1, 5, B, C, 2400, -12, "B", "C"), (1, 6, C, B, 2400, 18, "C", "B")]
        who, edge = adjust.impact(L); f = adjust.faced(L, who, edge); self.assertGreater(who["c0"][0], who["b0"][0]); self.assertGreater(edge, 0)
        self.assertGreater(f["A", 1, A][2], f["A", 3, A][2]); self.assertGreater(f["A", 1, A][2], f["A", 2, A][2])                              # weak opponents, then home court, both make a big win likelier
        self.assertAlmostEqual(sum(r[2] for r in f.values()), 0); self.assertAlmostEqual(sum(r[3] for r in f.values()), 0)                    # nobody is above average on average
    def test_feed(self):
        from xml.etree import ElementTree
        from euroleague import feed
        game = lambda **k: dict(h="A & B", a="C", tip="2026-10-01T18:00:00Z", hs=80, as_=70, pts=[1], low=.3, swing=1) | k; r = lambda n, games, total: dict(n=n, name=f"Round {n}", games=games, total=total, next=[dict(h="X", a="Y", p=.6)], recap=["A & B <won>.", "Next: X against Y. X are the favourites, with a 60% chance."])
        x = ElementTree.fromstring(feed.write(store.connect(":memory:"), 2026, dict(rounds=[r(1, [game()], 1), r(2, [game()], 2)])).encode()); items = x.findall(".//item")
        self.assertEqual([(i.find("title").text, i.find("guid").text) for i in items], [("Round 1: A & B beat C 80-70", "E2026-round-1")])            # round 2 is not over
        self.assertTrue(items[0].find("link").text.endswith("/euroleague/#round-1"))
        self.assertEqual(items[0].find("description").text, "<p>A &amp; B &lt;won&gt;.</p>")                                                 # what comes next is left out
    def test_groups_made_comparable(self):
        from euroleague import groups
        G = [dict(home=h, away=a, home_pts=x, away_pts=y) for h, a, x, y in (("A", "B", 90, 80), ("B", "A", 85, 80), ("C", "D", 99, 70), ("D", "C", 70, 71))]; T = list("ABCD"); m = analyse.rate(G, T, 3.); w = groups.across(m, T, dict(A="x", B="x", C="y", D="y"), dict(x=-3., y=3.)); ix = {t: i for i, t in enumerate(T)}
        p = lambda k, h, a: analyse.win_prob(*k, ix, dict(home=h, away=a)); self.assertAlmostEqual(p(m, "A", "B"), p(w, "A", "B")); self.assertLess(p(w, "A", "C"), p(m, "A", "C"))
        self.assertEqual(groups.lean(store.connect(":memory:", "U"), 2026), {})
    def test_poster_shots_unpack(self):
        from euroleague import posters
        s = pd.DataFrame(dict(x=[0, -748, 740, 5], y=[0, -155, 940, 1304], value=[2, 3, 3, 3], made=[1, 0, 1, 0])); got = []
        for c in posters.pack(s):
            self.assertEqual(len(c), 3); n = sum(posters.ABC.index(k) << (12 - 6 * i) for i, k in enumerate(c)); y, x = divmod(n >> 2, posters.WIDE); got.append((x * posters.STEP + posters.LEFT, y * posters.STEP + posters.TOP, n >> 1 & 1, 3 if n & 1 else 2, y == posters.HIGH - 1))
        for g, r in zip(got, s.itertuples()): self.assertLessEqual(abs(g[0] - r.x), 3); self.assertEqual(g[2:], (r.made, r.value, r.y > 950)); self.assertTrue(r.y > 950 or abs(g[1] - r.y) <= 3)
    def test_packed_shots_unpack(self):
        s = pd.DataFrame(dict(x=[0, -660, 680, 5, -300, 9000], y=[10, 100, 300, 250, 400, 1304], value=[2, 3, 3, 2, 2, 3], made=[1, 0, 1, 1, 0, 0], fastbreak=[1, 0, 0, 0, 0, 0], second_chance=[0, 1, 0, 0, 0, 0], home=[1, 0, 1, 0, 1, 0]))
        where, what = shotmaps.pack(s); self.assertEqual((what // 4).tolist(), [0, 3, 4, 1, 2, 4]); self.assertEqual((what & 1).tolist(), s.made.tolist()); self.assertEqual((what & 2).astype(bool).tolist(), s.home.astype(bool).tolist())
        x, y = (where % shotmaps.WIDE - 100) * 10, (where // shotmaps.WIDE - 20) * 10
        self.assertTrue((abs(x - s.x)[:5] <= 5).all() and (abs(y - s.y) <= 5).all()); self.assertEqual(x[5], 990)
    def test_odds_add_up(self):
        teams = [f"T{i}" for i in range(12)]; G = [dict(home=a, away=b, home_pts=80 + 11 - i, away_pts=80, game=i) for i, a in enumerate(teams) for b in teams if a != b]
        m = analyse.rate(G, teams, 3.5); o = analyse.odds(G[:66], G[66:], teams, m); self.assertAlmostEqual(sum(v["aim"] for v in o.values()), 6); self.assertAlmostEqual(sum(v["xw"] for v in o.values()), len(G)); self.assertGreater(m[0][0], m[0][11])

    def test_official_tie_breaks(self):
        n = iter(range(1, 99)); g = lambda h, a, x, y: dict(game=next(n), home=h, away=a, home_pts=x, away_pts=y)
        two = [g("A", "B", 80, 70), g("B", "A", 85, 80), g("A", "C", 60, 90), g("C", "A", 70, 75), g("B", "C", 99, 60), g("C", "B", 90, 80)]            # everyone 2-2: meetings are level, so points among them decide
        self.assertEqual(table.final(two, list("ABC")), {"B": 1, "C": 2, "A": 3})
        self.assertEqual(table.final(two[:2], list("AB")), {"A": 1, "B": 2})
        self.assertEqual(table.final(two[:2], list("AB"), {1: (70, 70)}), {"B": 1, "A": 2})                                                            # overtime points do not count
        three = [g(h, a, *((90, 80) if (h, a) in {("A", "B"), ("A", "C"), ("B", "A"), ("C", "A"), ("B", "C"), ("B", "D"), ("C", "D"), ("D", "A"), ("D", "B")} else (80, 90) if (h, a) in {("C", "B")} else (90, 60))) for h in "ABCD" for a in "ABCD" if h != a]
        p = table.final(three, list("ABCD")); self.assertEqual(sorted(p.values()), [1, 2, 3, 4])
        early = [g("A", "B", 80, 70), g("A", "C", 60, 90), g("B", "C", 90, 50)]; self.assertEqual(table.final(early, list("ABC")), {"B": 1, "C": 2, "A": 3})      # met once: points in all games decide

    def finished(self, cup):
        """A made-up regular season where the first team is best, the second next, and so on."""
        teams = [f"T{i:02d}" for i in range(20 if cup == "E" else 32)]; groups = {} if cup == "E" else {t: "ABCD"[i % 4] for i, t in enumerate(teams)}
        G = [dict(game=i, round=1, phase="RS", tip="2027-01-01T00:00:00Z", played=1, home=a, away=b, home_pts=80 + (a < b) * 9, away_pts=84) for i, (a, b) in enumerate((a, b) for a in teams for b in teams if a != b and groups.get(a) == groups.get(b))]
        return teams, groups, G, analyse.rate(G, teams, 3.5)

    def test_playoff_bracket(self):
        for cup, first in (("E", {("PI", "T06", "T07"), ("PI", "T08", "T09"), ("PO", "T03", "T04"), ("PO", "T02", "T05")}), ("U", {("8F", *p) for p in (("T00", "T13"), ("T06", "T11"), ("T07", "T10"), ("T01", "T12"), ("T03", "T14"), ("T04", "T09"), ("T05", "T08"), ("T02", "T15"))})):
            teams, groups, G, m = self.finished(cup); late = []; name = {t: t for t in teams}; code = 1000; look = lambda: playoffs.view(cup, 2026, G, late, teams, m, groups, {}, name)
            b = playoffs.Bracket(cup, 2026, G, [], teams, m, groups, {}); b.play(); self.assertEqual({(p["phase"], p["a"], p["b"]) for p in b.pairs}, first)
            self.assertAlmostEqual(sum(o["reach"][-1] for o in look()["odds"]), 1, 2); self.assertEqual([round(sum(o["reach"][i] for o in look()["odds"])) for i in range(3)], [8, 4, 2])
            for k in range(60):                    # play it to the end, the better team always winning
                b = playoffs.Bracket(cup, 2026, G, playoffs.series(late, cup, 2026), teams, m, groups, {}); b.play(); over = {frozenset((s["a"], s["b"])) for s in playoffs.series(late, cup, 2026) if s["over"]}
                p = next((p for p in b.pairs if frozenset((p["a"], p["b"])) not in over), None)
                if not p: break
                code += 1; late.append(dict(game=code, round=50, phase=p["phase"], tip=f"2027-05-01T{code}", played=1, home=p["a"], away=p["b"], home_pts=70 + 9 * (p["a"] < p["b"]), away_pts=75))
            v = look(); self.assertEqual((v["odds"][0]["n"], v["odds"][0]["reach"]), ("T00", [1, 1, 1, 1])); self.assertEqual(len(late), 3 + 4 * 3 + 3 if cup == "E" else 30)
            self.assertEqual(playoffs.unneeded(late + [dict(late[-1], game=9999, played=0)], cup, 2026), {9999})
            wrong = [dict(late[0], home="T00", away="T01")]; self.assertIsNone(playoffs.view(cup, 2026, G, wrong, teams, m, groups, {}, name)["odds"])          # not in the bracket: show the series, no chances

    def test_playoff_words(self):
        self.assertEqual(playoffs.rounds([dict(phase=p, round=r) for p, r in (("RS", 38), ("PI", 39), ("PI", 40), ("PO", 41), ("PO", 42), ("FF", 46), ("FF", 47))], "E", 2026), {38: "Round 38", 39: "Play-in", 40: "Last play-in game", 41: "Playoffs, game 1", 42: "Playoffs, game 2", 46: "Final Four semifinals", 47: "Final"})
        self.assertEqual([playoffs.label("U", y, "8F", 1) for y in (2025, 2026)], ["Eighthfinals", "Eighthfinals, game 1"])
        s = lambda a, b, x, y, over: dict(a=a, b=b, s=[x, y], over=over); game = lambda h, a, x, y, p: dict(h=h, a=a, hs=x, as_=y, p=p, end=2400, pts=[[0, .5, 0]], low=.4, swing=1, down=3); base = dict(n=43, name="Playoffs, game 3", phase="PO", next=[], hot=[], pm=[], odds=[])
        r = base | dict(total=2, games=[game("A", "B", 80, 70, .7), game("C", "D", 70, 75, .7)], ko=dict(odds=[dict(n="A", reach=[1, 1, .6, .4]), dict(n="C", reach=[1, .7, .4, .3])], stages=[dict(name="Playoffs", need=3, series=[s("A", "B", 3, 0, True), s("D", "C", 1, 2, False)])]))
        t = " ".join(recap.write(r, None, [], True)); self.assertIn("A beat B 3-0 in the series and are in the Final Four. C lead D 2-1. A are the likeliest champions, at 40%, ahead of C at 30%.", t)
        f = base | dict(name="Final", phase="FF", total=1, games=[game("A", "C", 70, 75, .7)], ko=dict(odds=[dict(n="C", reach=[1, 1, 1, 1])], stages=[dict(name="Final Four", need=1, series=[s("A", "C", 0, 1, True)])]))
        self.assertEqual(recap.write(f, None, [], True), ["C beat A 75-70, although the forecast had given A a 70% chance.", "C are the champions."])

if __name__ == "__main__": unittest.main()
