"""A few sentences about each round, put together from the numbers on the matchday page. No language model, so nothing can be made up."""
import math

SURE = .6              # a team given this chance or more is a favourite
WORDS = "none one two three four five six seven eight nine ten".split()

def num(n): return WORDS[n] if 0 <= n < len(WORDS) else str(n)
def cap(s): return s[0].upper() + s[1:]
def whole(x): return math.floor(x * 100 + .5)                                      # rounds as the page does
def pct(p): return ">99%" if p >= .995 else "<1%" if p < .005 else f"{whole(p)}%"
def odd(p): return f"{'an' if 80 <= whole(p) < 90 else 'a'} {pct(p)} chance"             # for favourites, so 50% and up
def both(names): return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]

def headline(games):
    """The game the page opens with: the same rule as best() in pages/matchday.html."""
    k = [g for g in games if g.get("pts")]
    if not k: return None
    low = min(k, key=lambda g: g["low"])
    return low if low["low"] < .1 else max(k, key=lambda g: g["swing"])

def runs(played):
    """{team: wins in a row, or minus losses in a row}, from (tip, home, away, home points, away points) in order of play."""
    out = {}
    for _, h, a, x, y in sorted(played):
        for t, won in ((h, x > y), (a, y > x)): n = out.get(t, 0); out[t] = (max(n, 0) + 1) if won else (min(n, 0) - 1)
    return out

def score(g): return f"{max(g['hs'], g['as_'])}-{min(g['hs'], g['as_'])}" + (" after overtime" if g.get("end", 0) > 2400 else "")
def sides(g): return (g["h"], g["a"]) if g["hs"] > g["as_"] else (g["a"], g["h"])       # winner, loser

def results(r, say):
    done = [g for g in r["games"] if "hs" in g]; n, total = len(done), r["total"]; home = sum(g["hs"] > g["as_"] for g in done); out = []
    if r["phase"] == "FF" or r["phase"] != "RS" and total < 2: pass      # nobody is at home, or there is one game and the rest says it all
    elif n < total: out.append(f"{cap(num(n))} of {num(total)} games {'has' if n == 1 else 'have'} been played so far. Home teams have won {num(home)}.")
    elif n == 2 and not home: out.append("Home teams won neither game.")
    elif home == n: out.append(f"The home side won {'both' if n == 2 else 'all ' + num(n)} games.")
    else: out.append(say(f"Home teams won {num(home)} of the {num(n)} games.", f"The home side won {num(home)} of the {num(n)} games."))
    told = [headline(done)]; new = lambda g: not any(g is t for t in told); margin = lambda g: abs(g["hs"] - g["as_"])
    called = [g for g in done if g.get("p") is not None]; chance = lambda g: max(g["p"], 1 - g["p"]); right = lambda g: (g["p"] > .5) == (g["hs"] > g["as_"])
    sure = [g for g in called if chance(g) >= SURE]; wrong = [g for g in sure if not right(g)]
    if wrong:
        g = max(wrong, key=chance); w, l = sides(g); behind = f", after trailing by {g['down']}" if g.get("down", 0) >= 12 and new(g) else ""
        if n == 1: out.append(f"{w} beat {l} {score(g)}{behind}, although the forecast had given {l} {odd(chance(g))}."); told.append(g)
        else: out.append(say(f"The biggest surprise was {w} beating {l} {score(g)}{behind}: the forecast had given {l} {odd(chance(g))}.", f"{w} upset the forecast most, beating {l} {score(g)}{behind}. {l} had been given {odd(chance(g))}.")); told.append(g)
    elif len(sure) > 1: out.append(f"There were no big surprises: {'both' if len(sure) == 2 else 'all ' + num(len(sure))} teams given at least a {whole(SURE)}% chance won.")
    back = [g for g in done if g.get("down", 0) >= 12 and new(g)]
    if back: g = max(back, key=lambda g: g["down"]); w, l = sides(g); out.append(f"{w} came back from {g['down']} down to beat {l} {score(g)}."); told.append(g)
    wide = max(done, key=margin)
    if margin(wide) >= 20 and new(wide): w, l = sides(wide); out.append(say(f"The widest margin was {margin(wide)} points, in {w}’s {score(wide)} win over {l}.", f"{w} won by the most, {score(wide)} against {l}.")); told.append(wide)
    extra = [g for g in done if g.get("end", 0) > 2400 and new(g)]
    if extra: out.append(cap(both([f"{sides(g)[0]} beat {sides(g)[1]} {score(g)}" for g in extra])) + ".")
    if len(called) == 1 < n or len(called) > 1: out.append(f"The forecast picked {'both' if len(called) == 2 == sum(map(right, called)) else num(sum(map(right, called))) + ' of ' + num(len(called))} winners.")
    elif called and not wrong: out.append(f"The forecast {'had the winner right' if right(called[0]) else 'had picked ' + sides(called[0])[1]}.")
    return " ".join(out)

def season(r, before, run, say, goal):
    if r["phase"] != "RS": return ""
    out = []; o = r["odds"]; here = {t for g in r["games"] if "hs" in g for t in (g["h"], g["a"])}; share = lambda t: t["w"] / max(t["w"] + t["l"], 1)
    if r["n"] >= 3:
        top = [t for t in o if share(t) == max(map(share, o))]
        if len(top) <= 3: out.append(f"{both([t['n'] for t in top])} {'share' if len(top) > 1 else 'have'} the best record, {top[0]['w']:.0f}-{top[0]['l']:.0f}.")
    beaten = {t["n"] for t in o if t["l"]}; streak = []
    for sign, least, word in ((1, 4, "won"), (-1, 5, "lost")):
        k = {t: v * sign for t, v in run.items() if t in here and v * sign >= least and (sign < 0 or t in beaten)}
        if k: m = max(k.values()); streak.append(f"{both(sorted(t for t in k if k[t] == m))} have {word} {num(m)} in a row")
    if streak: out.append(" and ".join(streak) + ".")
    was = {t["n"]: t["aim"] for t in before["odds"]} if before else {}; move = [t for t in o if "up" in t and t["n"] in was]
    if r.get("ko"):                                                              # the table is final
        if len(r["odds"]) and "g" not in o[0]: out.append(f"That settles the {goal}: {both([t['n'] for t in o if t['aim'] == 1])}.")
    elif move:
        up, down = max(move, key=lambda t: t["up"]), min(move, key=lambda t: t["up"]); a, b = whole(up["up"]) >= 5, whole(-down["up"]) >= 5; step = lambda t: f"from {pct(was[t['n']])} to {pct(t['aim'])}"
        if a and b: out.append(say(f"In the race for the {goal}, {up['n']} gained most, {step(up)}, and {down['n']} lost most, {step(down)}.", f"{up['n']} helped their {goal.replace(' ', '-')} chances most, going {step(up)}. {down['n']} hurt theirs most, dropping {step(down)}."))
        elif a: out.append(f"In the race for the {goal}, {up['n']} gained most, {step(up)}.")
        elif b: out.append(f"In the race for the {goal}, {down['n']} lost most, {step(down)}.")
    return " ".join(out)

GOES = {"Playoffs": "in the Final Four", "Eighthfinals": "in the quarterfinals", "Quarterfinals": "in the semifinals", "Semifinals": "in the finals", "Finals": "the champions"}

def knockout(r):
    """Where each series stands after the round, and who has the best chance of the title."""
    ko = r.get("ko"); out = []
    if not ko or r["phase"] == "RS": return ""
    here = {frozenset((g["h"], g["a"])) for g in r["games"] if "hs" in g}; stage = next((s for s in ko["stages"] if any(frozenset((x["a"], x["b"])) in here and sum(x["s"]) for x in s["series"])), None)
    if stage:
        through, lead, level = [], [], []
        for x in stage["series"]:
            if frozenset((x["a"], x["b"])) not in here: continue
            (w, a), (l, b) = sorted(((x["a"], x["s"][0]), (x["b"], x["s"][1])), key=lambda q: -q[1])
            if x["over"]: through.append((w, l, a, b))
            elif a > b: lead.append(f"{w} lead {l} {a}-{b}")
            else: level.append(f"{w} and {l} are level at {a}-{b}")
        if stage["name"] == "Final Four": out += [f"{w} are the champions." for w, l, _, _ in through if ko["odds"] and ko["odds"][0]["reach"][-1] == 1 and ko["odds"][0]["n"] == w] or ([f"{both([q[0] for q in through])} will play in the final."] if r["name"] != "Final" and len(through) == 2 else [])
        elif stage["name"] == "Play-in": out += [f"{w} are in the playoffs." for w, *_ in through if any(o["n"] == w and o["reach"][0] == 1 for o in ko["odds"] or [])]
        else:
            if len(through) == 1: w, l, a, b = through[0]; out.append(f"{w} beat {l}" + (f" {a}-{b} in the series" if stage["need"] > 1 else "") + f" and are {GOES[stage['name']]}.")
            elif through: out.append(f"{cap(num(len(through)))} teams are {GOES[stage['name']]}: " + both([f"{w} ({f'{a}-{b} ' if stage['need'] > 1 else ''}against {l})" for w, l, a, b in through]) + ".")
            if lead or level: out.append(cap(both(lead + level)) + ".")
    left = [o for o in ko["odds"] or [] if 0 < o["reach"][-1] < 1]
    if len(left) > 1: a, b = left[:2]; out.append(f"{a['n']} are the likeliest champions, at {pct(a['reach'][-1])}, ahead of {b['n']} at {pct(b['reach'][-1])}.")
    return " ".join(out)

def players(r, say):
    out = []; h = r["hot"][0] if r["hot"] else None; p = r["pm"][0] if r["pm"] and r["pm"][0]["plus_minus"] > 0 else None
    if h and h["v"] >= 1: out.append(say(f"{h['n']} of {h['t']} had the hottest hand: {h['pts']} points from {num(h['shots'])} shots, not counting free throws.", f"The best shooting came from {h['n']} of {h['t']}, with {h['pts']} points from {num(h['shots'])} shots before free throws.") + f" That is {h['v']:.1f} more than an average player gets from the same shots.")
    best = "joint-best" if p and sum(q["plus_minus"] == p["plus_minus"] for q in r["pm"]) > 1 else "best"
    if p: out.append(f"{p['t']} outscored their opponents by {p['plus_minus']} with {'the same player' if h and h['n'] == p['n'] and h['t'] == p['t'] else p['n']} on court, the {best} plus-minus of the round.")
    return " ".join(out)

def ahead(r):
    if not r["next"]: return ""
    g = min(r["next"], key=lambda g: abs(g["p"] - .5)); s = max(r["next"], key=lambda g: abs(g["p"] - .5)); f, u = (s["h"], s["a"]) if s["p"] > .5 else (s["a"], s["h"])
    if s is g: return f"Next: {g['h']} against {g['a']}. {f} are the favourites, with {odd(max(s['p'], 1 - s['p']))}."
    out = f"Of the next games, {g['h']} against {g['a']} looks closest, at {pct(g['p'])} to {100 - whole(g['p'])}%."
    return out + (f" {f} are the clearest favourites, with {odd(max(s['p'], 1 - s['p']))} against {u}.")

def write(r, before, played, last, goal="top six"):
    """Paragraphs for one round. r and before are this round and the last as the page gets them; played is every game known by then; last says whether this is the latest round; goal names the places teams are racing for."""
    if not any("hs" in g for g in r["games"]): return []
    say = lambda *ways: ways[r["n"] % len(ways)]                                 # so that rounds do not all read the same
    return [p for p in (results(r, say), season(r, before, runs(played), say, goal), knockout(r), players(r, say), ahead(r) if last else "") if p]
