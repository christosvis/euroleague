"""Local database of one competition: download, parse, check. Calls the public API directly."""
import datetime as dt, gzip, json, re, sqlite3, time, urllib.error, urllib.request

LIVE = "https://live.euroleague.net/api"
API = "https://api-live.euroleague.net/v2/competitions"
CUPS = {"E": ("euroleague.db", "Euroleague"), "U": ("eurocup.db", "EuroCup")}       # competition code: (database file, name). One database each, so they can never mix
FOLDER = {"E": "", "U": "eurocup/"}      # where each competition's pages go in the site
PARTS = ("PlaybyPlay", "Points", "Boxscore")
QUARTERS = ("FirstQuarter", "SecondQuarter", "ThirdQuarter", "ForthQuarter", "ExtraTime")
GAP = 1.1            # seconds between requests: faster than this gets blocked
FIRST = 2006         # results only, back to 2006-07, for the home court page
SETTLE = 48          # hours after tip-off when stats are fetched once more, to pick up corrections

SCHEMA = """
create table if not exists raw(season int, game int, part text, fetched text, body blob, primary key(season,game,part));
create table if not exists games(season int, game int, round int, phase text, played int, tip text, home text, away text,
  home_name text, away_name text, home_pts int, away_pts int, attendance int, neutral int, primary key(season,game));
create table if not exists events(season int, game int, seq int, period int, t int, type text, team text, player text,
  home_pts int, away_pts int, primary key(season,game,seq));
create table if not exists shots(season int, game int, seq int, team text, player text, value int, made int, x int, y int,
  fastbreak int, second_chance int, primary key(season,game,seq));
create table if not exists box(season int, game int, team text, player text, starter int, seconds int, points int,
  fga int, plus_minus int, primary key(season,game,player));
create table if not exists players(player text primary key, name text);
create table if not exists logos(team text primary key, url text, png blob);
create table if not exists groups(season int, team text, grp text, primary key(season,team));
"""

class DB(sqlite3.Connection): cup = "E"

def connect(path, cup="E"):
    con = sqlite3.connect(path, factory=DB); con.cup = cup; con.row_factory = sqlite3.Row; con.executescript(SCHEMA); return con

def api(cup, season, what): return f"{API}/{cup}/seasons/{cup}{season}/{what}"

def now(): return dt.datetime.now(dt.timezone.utc)
def when(s): return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))

def this_season(t): return t.year if t.month >= 8 else t.year - 1      # start year: 2026 means 2026-27

def fetch(url, tries=5, read=json.loads):
    """One polite request. Waits as long as the server asks when it says slow down."""
    for k in range(tries):
        time.sleep(GAP)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "python-client"}), timeout=30) as r:
                return read(r.read())
        except urllib.error.HTTPError as e:
            if e.code == 429:
                wait = max(int(e.headers.get("retry-after") or 0), 10) + 2
                print(f"  server asked for a pause, waiting {wait}s", flush=True); time.sleep(wait)
            elif e.code >= 500: time.sleep(3 * (k + 1))
            else: raise
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError): time.sleep(3 * (k + 1))
    raise RuntimeError(f"gave up after {tries} tries: {url}")

def save_games(con, season, data):
    rows, group = [], {}
    for g in data["data"]:
        h, a = g["local"], g["road"]
        if h["club"].get("isVirtual") or a["club"].get("isVirtual"): continue
        if g["phaseType"]["code"] == "RS" and (g.get("group") or {}).get("rawName"): group.update({s["club"]["code"]: g["group"]["rawName"] for s in (h, a)})
        rows.append((season, g["gameCode"], g["round"], g["phaseType"]["code"], int(g["played"]), g["utcDate"], h["club"]["code"], a["club"]["code"],
            *[(s["club"].get("abbreviatedName") or s["club"].get("name") or s["club"]["code"]).strip() for s in (h, a)], h["score"], a["score"], g["audience"], int(bool(g.get("isNeutralVenue")))))
    if not rows: raise RuntimeError(f"no games returned for season {season}")
    with con:
        con.execute("delete from games where season=?", (season,)); con.execute("delete from groups where season=?", (season,))
        if len(set(group.values())) > 1: con.executemany("insert into groups values(?,?,?)", [(season, t, x) for t, x in group.items()])      # one group is no group
        con.executemany(f"insert into games values({','.join('?' * 14)})", rows)

def tidy(name):
    """Capitals inside names: A.J., Miller-McIntyre, O'Shae. Safe to apply twice."""
    name = re.sub(r"(?<=[.\-'’])[a-z](?=[a-z.])", lambda m: m[0].upper(), name)
    name = re.sub(r"\b([A-Z])\.([a-z])\b", lambda m: m[1] + "." + m[2].upper(), re.sub(r" - (?=\w)", "-", name))      # E.j, Robinson - Earl
    name = re.sub(r"\bJr\b\.?", "Jr.", name, flags=re.I)
    name = re.sub(r"^Rj\b", "RJ", name).replace("Dejulius", "DeJulius").replace("Dibartolomeo", "DiBartolomeo")
    return re.sub(r"\bMc([a-z])", lambda m: "Mc" + m[1].upper(), name)

def names(con): return {p: tidy(n) for p, n in con.execute("select player,name from players")}

def respell(con, season):
    """Use this season's spelling of every name, whatever order the seasons were loaded in."""
    for (body,) in con.execute("select body from raw where season=? and part='Boxscore' order by game", (season,)).fetchall():
        with con: con.executemany("insert or replace into players values(?,?)", parse_box(json.loads(gzip.decompress(body)), ("", ""))[1].items())

def nice(s):
    s = re.sub(r"\s+", " ", s or "").strip()
    fix = {"Leday": "LeDay", "Horton Tucker": "Horton-Tucker"}
    cap = lambda w: " ".join(z if re.fullmatch(r"I+|IV|JR", z) else z.upper() if re.fullmatch(r"[TDCPJA]J", z) else z.capitalize() for z in w.split())
    p = [x.strip() for x in s.split(",")]
    out = f"{cap(p[1])} {cap(p[0])}" if len(p) > 1 else cap(s)
    for a, b in fix.items(): out = out.replace(a, b)
    return tidy(out)

def parse_events(d):
    ev, h, a, ot = [], 0, 0, 0
    for qi, q in enumerate(QUARTERS):
        last = None
        for r in d.get(q) or []:
            typ = r["PLAYTYPE"].strip()
            if qi == 4 and typ == "BP": ot += 1
            per = qi + 1 if qi < 4 else 4 + max(ot, 1); length = 600 if per <= 4 else 300
            m = re.match(r"(\d+):(\d+)", (r["MARKERTIME"] or "").strip())
            left = int(m[1]) * 60 + int(m[2]) if m else length if typ == "BP" else 0 if typ in ("EP", "EG") else last if last is not None else length
            last = left
            if r["POINTS_A"] is not None: h = r["POINTS_A"]
            if r["POINTS_B"] is not None: a = r["POINTS_B"]
            ev.append((per, 600 * min(per - 1, 4) + 300 * max(per - 5, 0) + length - left, typ, r["CODETEAM"].strip(), (r["PLAYER_ID"] or "").strip(), h, a))
    return ev

def parse_shots(d):
    out = []
    for r in d["Rows"]:
        k = r["ID_ACTION"].strip()
        if k[:3] in ("2FG", "3FG"):
            out.append((r["TEAM"].strip(), r["ID_PLAYER"].strip(), int(k[0]), int(k[-1] == "M"), r["COORD_X"], r["COORD_Y"], int(r["FASTBREAK"] == "1"), int(r["SECOND_CHANCE"] == "1")))
    return out

def parse_box(d, codes):
    out, names = [], {}
    for s, team in zip(d["Stats"], codes):
        for p in s["PlayersStats"]:
            m = (p["Minutes"] or "").split(":"); pid = p["Player_ID"].strip(); names[pid] = nice(p["Player"])
            out.append((team, pid, int(p["IsStarter"] == 1), int(m[0]) * 60 + int(m[1]) if len(m) == 2 and m[0].isdigit() else 0, p["Points"], p["FieldGoalsAttempted2"] + p["FieldGoalsAttempted3"], p["Plusminus"]))
    return out, names

def problems(g, ev, shots, box):
    """What disagrees between the three feeds and the official score."""
    out, final = [], (g["home_pts"], g["away_pts"])
    if not ev or (ev[-1][5], ev[-1][6]) != final: out.append("play-by-play score differs from the final score")
    if len(shots) != sum(b[5] for b in box): out.append(f"{len(shots)} shots but {sum(b[5] for b in box)} attempts in the box score")
    if tuple(sum(b[4] for b in box if b[0] == t) for t in (g["home"], g["away"])) != final: out.append("box score points differ from the final score")
    if [sum(b[2] for b in box if b[0] == t) for t in (g["home"], g["away"])] != [5, 5]: out.append("starting fives are incomplete")
    return out

def load_game(con, g, parts, fetched=None):
    """Parse, check and store one game in a single transaction, so a game is never half saved."""
    s, c = g["season"], g["game"]; ev, sh = parse_events(parts["PlaybyPlay"]), parse_shots(parts["Points"])
    box, names = parse_box(parts["Boxscore"], (g["home"], g["away"])); bad = problems(g, ev, sh, box)
    stamp = fetched or now().isoformat()
    with con:
        for t in ("events", "shots", "box", "raw"): con.execute(f"delete from {t} where season=? and game=?", (s, c))
        con.executemany("insert into events values(?,?,?,?,?,?,?,?,?,?)", [(s, c, i, *e) for i, e in enumerate(ev)])
        con.executemany("insert into shots values(?,?,?,?,?,?,?,?,?,?,?)", [(s, c, i, *e) for i, e in enumerate(sh)])
        con.executemany("insert into box values(?,?,?,?,?,?,?,?,?)", [(s, c, *b) for b in box])
        con.executemany("insert or replace into players values(?,?)", names.items())
        con.executemany("insert into raw values(?,?,?,?,?)", [(s, c, p, stamp, gzip.compress(json.dumps(parts[p]).encode())) for p in PARTS])
    return bad

def save_logos(con, season, data, get, png):
    """Club logos, 96 pixels wide. This season's are fetched again when their address changes, older clubs' only once. Returns warnings."""
    links = lambda clubs: {c["code"]: (c.get("images") or {}).get("crest") for c in clubs}
    have = dict(con.execute("select team,url from logos")); want = links(g[s]["club"] for g in data["data"] for s in ("local", "road")); warn = []
    for y in range(season - 1, season - 4, -1):
        if {r[0] for r in con.execute("select home from games where season=?", (y,))} - have.keys() - want.keys():
            try: want = links(c for c in get(api(con.cup, y, "clubs"))["data"] if c["code"] not in have) | want
            except (RuntimeError, urllib.error.HTTPError, KeyError) as e: warn.append(f"no club list for season {y}: {e}")
    for t, url in want.items():
        if not url or have.get(t) == url: continue
        try:
            b = png(url + "?width=96")
            if b[:4] != b"\x89PNG": raise RuntimeError("not a PNG")
            with con: con.execute("insert or replace into logos values(?,?,?)", (t, url, b))
        except urllib.error.HTTPError as e: warn.append(f"no logo for {t}: {e}")
        except RuntimeError as e: warn.append(f"no logo for {t}, trying the rest next time: {e}"); break      # a slow picture server must not hold up the results
    return warn

def update(con, season, get=fetch, png=lambda url: fetch(url, read=bytes)):
    """Fetch the schedule, then every finished game we lack. Returns (new, corrected, waiting, warnings)."""
    data = get(api(con.cup, season, "games?limit=1000")); save_games(con, season, data)
    new, fixed, waiting, warn = [], [], [], []
    for y in range(min(FIRST, season - 3), season):       # earlier results only, for the usual home advantage
        if con.execute("select 1 from games where season=?", (y,)).fetchone(): continue
        try: save_games(con, y, get(api(con.cup, y, "games?limit=1000")))
        except (RuntimeError, urllib.error.HTTPError) as e:
            if y >= season - 3: raise           # the forecasts need these
            warn.append(f"no results for season {y}, trying again next time: {e}")
    have = {r["game"]: when(r["f"]) for r in con.execute("select game,min(fetched) f from raw where season=? group by game", (season,))}
    for g in con.execute("select * from games where season=? and played=1 order by tip,game", (season,)).fetchall():
        settled = when(g["tip"]) + dt.timedelta(hours=SETTLE); c = g["game"]
        if c in have and not (have[c] < settled <= now()): continue
        label = f"{g['home_name']} {g['home_pts']}-{g['away_pts']} {g['away_name']}"
        try: parts = {p: get(f"{LIVE}/{p}?gamecode={c}&seasoncode={con.cup}{season}") for p in PARTS}
        except (RuntimeError, urllib.error.HTTPError) as e: waiting.append(f"{label}: {e}"); continue
        if any(not parts[p] for p in PARTS) or parts["PlaybyPlay"].get("Live") or parts["Boxscore"].get("Live"): waiting.append(f"{label}: stats not final yet"); continue
        bad = load_game(con, g, parts); (fixed if c in have else new).append(label); print("  " + label, flush=True)
        warn += [f"{label}: {b}" for b in bad]
    respell(con, season); warn += save_logos(con, season, data, get, png)
    return new, fixed, waiting, warn

def missing(con, season):
    return [dict(r) for r in con.execute("""select * from games g where season=? and played=1 and
        (select count(*) from raw r where r.season=g.season and r.game=g.game)<3""", (season,))]
