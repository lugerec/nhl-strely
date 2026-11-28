#!/usr/bin/env python3
"""
NHL strely – denný report (all situations, len základná časť).
Strely A = 0,40 × (SF_A + SA_B)/2 [L10] + 0,60 × (SF_A + SA_B)/2 [sezóna]
Zápas    = strely A + strely B
Spustenie:  python nhl_strely.py            (dnešné zápasy)
            python nhl_strely.py 2026-11-29 (konkrétny deň)
Výstup: nhl_strely.html vedľa skriptu. Boxscore sa cachujú v nhl_cache.json.
"""
import json, sys, os, datetime as dt, urllib.request, html
from concurrent.futures import ThreadPoolExecutor

API = "https://api-web.nhle.com/v1"
W_L10, W_SEASON, LAST_N = 0.40, 0.60, 10
DIR = os.path.dirname(os.path.abspath(__file__))
CACHE_FILE = os.path.join(DIR, "nhl_cache.json")
OUT_FILE = os.path.join(DIR, "nhl_strely.html")


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def load_cache():
    try:
        with open(CACHE_FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_cache(c):
    with open(CACHE_FILE, "w", encoding="utf-8") as f:
        json.dump(c, f)


def games_on(date):
    data = get(f"{API}/schedule/{date}")
    for day in data.get("gameWeek", []):
        if day.get("date") == date:
            return [g for g in day.get("games", []) if g.get("gameType") == 2]
    return []


def finished_games(team):
    data = get(f"{API}/club-schedule-season/{team}/now")
    gs = [g for g in data.get("games", [])
          if g.get("gameType") == 2 and g.get("gameState") in ("OFF", "FINAL")]
    return sorted(gs, key=lambda g: g["gameDate"])


def boxscore_sog(gid, cache):
    k = str(gid)
    if k not in cache:
        b = get(f"{API}/gamecenter/{gid}/boxscore")
        cache[k] = {b["awayTeam"]["abbrev"]: b["awayTeam"]["sog"],
                    b["homeTeam"]["abbrev"]: b["homeTeam"]["sog"]}
    return cache[k]


def team_rows(team, cache):
    rows = []
    for g in finished_games(team):
        sog = boxscore_sog(g["id"], cache)
        opp = next(t for t in sog if t != team)
        rows.append((sog[team], sog[opp]))
    return rows


def value(rows):
    if not rows:
        return None
    sf = sum(r[0] for r in rows) / len(rows)
    sa = sum(r[1] for r in rows) / len(rows)
    return sf, sa, (sf + sa) / 2


def team_calc(rows):
    s, l = value(rows), value(rows[-LAST_N:])
    if not s:
        return None
    return {"gp": len(rows), "season": s, "l10": l}


def expected(att, dfn):
    """Strely tímu att = (SF att + SA dfn) / 2, zvlášť L10 a sezóna, potom 40/60."""
    if not att or not dfn:
        return None
    l = (att["l10"][0] + dfn["l10"][1]) / 2
    s = (att["season"][0] + dfn["season"][1]) / 2
    return {"l10": l, "season": s, "total": W_L10 * l + W_SEASON * s}


def fmt(x, d=2):
    return f"{x:.{d}f}".replace(".", ",")


def render(date, matches):
    def team_block(abbr, opp, ca, co, e):
        if not e:
            return f"<div class='t'><b>{abbr}</b><span>bez dát</span></div>"
        return (f"<div class='t'><b>{abbr}</b>"
                f"<span>L10: {abbr} SF {fmt(ca['l10'][0])} + {opp} SA {fmt(co['l10'][1])} → {fmt(e['l10'])} × 0,40 = {fmt(e['l10']*W_L10,3)}</span>"
                f"<span>Sezóna: {abbr} SF {fmt(ca['season'][0])} + {opp} SA {fmt(co['season'][1])} → {fmt(e['season'])} × 0,60 = {fmt(e['season']*W_SEASON,3)}</span>"
                f"<em>{fmt(e['total'])}</em></div>")

    cards = []
    for m in matches:
        a, h = m["away"], m["home"]
        ea, eh = expected(m["a"], m["h"]), expected(m["h"], m["a"])
        tot = (ea["total"] + eh["total"]) if ea and eh else None
        cards.append(
            f"<article><header><h2>{a} @ {h}</h2><time>{m['time']}</time>"
            f"<strong>{fmt(tot) if tot else '–'}</strong></header>"
            f"{team_block(a, h, m['a'], m['h'], ea)}{team_block(h, a, m['h'], m['a'], eh)}</article>")
    body = "\n".join(cards) or "<p>Žiadne zápasy základnej časti.</p>"
    gen = dt.datetime.now().strftime("%d.%m.%Y %H:%M")
    return f"""<!DOCTYPE html><html lang="sk"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>NHL strely {date}</title><style>
body{{margin:0;padding:16px;background:#0e0f11;color:#e8e8e8;font:15px/1.45 system-ui,sans-serif}}
h1{{font-size:20px;margin:0 0 4px}} .sub{{color:#888;font-size:13px;margin-bottom:16px}}
article{{background:#17191c;border-radius:12px;padding:14px;margin-bottom:12px}}
header{{display:flex;align-items:baseline;gap:10px;margin-bottom:8px}}
h2{{font-size:17px;margin:0}} time{{color:#888;font-size:13px}}
header strong{{margin-left:auto;font-size:22px;color:#f5b82e}}
.t{{display:grid;grid-template-columns:44px 1fr auto;gap:0 10px;padding:8px 0;border-top:1px solid #26292d;font-size:13px}}
.t b{{grid-row:span 2}} .t span{{color:#aaa}} .t em{{grid-column:3;grid-row:1/span 2;align-self:center;font-style:normal;color:#f5b82e}}
</style></head><body>
<h1>NHL strely – {html.escape(date)}</h1>
<div class="sub">Strely tímu = (jeho SF + SA súpera) / 2 · 0,40 × L10 + 0,60 × sezóna · zápas = súčet · all situations · vygenerované {gen}</div>
{body}
</body></html>"""


def main():
    date = sys.argv[1] if len(sys.argv) > 1 else dt.date.today().isoformat()
    games = games_on(date)
    teams = sorted({t for g in games for t in (g["awayTeam"]["abbrev"], g["homeTeam"]["abbrev"])})
    cache = load_cache()

    # predfetch boxscore paralelne
    with ThreadPoolExecutor(8) as ex:
        sched = dict(zip(teams, ex.map(finished_games, teams)))
        ids = {g["id"] for gs in sched.values() for g in gs if str(g["id"]) not in cache}
        for gid, res in zip(ids, ex.map(lambda i: get(f"{API}/gamecenter/{i}/boxscore"), ids)):
            cache[str(gid)] = {res["awayTeam"]["abbrev"]: res["awayTeam"]["sog"],
                               res["homeTeam"]["abbrev"]: res["homeTeam"]["sog"]}
    save_cache(cache)

    calc = {}
    for t in teams:
        rows = []
        for g in sched[t]:
            sog = cache[str(g["id"])]
            opp = next(x for x in sog if x != t)
            rows.append((sog[t], sog[opp]))
        calc[t] = team_calc(rows)

    matches = []
    for g in games:
        a, h = g["awayTeam"]["abbrev"], g["homeTeam"]["abbrev"]
        start = dt.datetime.fromisoformat(g["startTimeUTC"].replace("Z", "+00:00")).astimezone()
        matches.append({"away": a, "home": h, "a": calc[a], "h": calc[h],
                        "time": start.strftime("%d.%m. %H:%M")})
    matches.sort(key=lambda m: m["time"])

    with open(OUT_FILE, "w", encoding="utf-8") as f:
        f.write(render(date, matches))
    print(f"OK → {OUT_FILE} ({len(matches)} zápasov)")


if __name__ == "__main__":
    main()
