"""Save today's bookmaker lines from SportsGameOdds.

Put your free key in sgo_key.txt (same folder), then:  py lines.py
Writes lines.csv (current lines), lines_history.csv and game_lines.csv (every day kept).
"""
import os

import pandas as pd
import requests

HERE = os.path.dirname(os.path.abspath(__file__))
URL = "https://api.sportsgameodds.com/v2/events/"
STATS = {"points": "points", "rebounds": "rebounds", "assists": "assists", "threePointersMade": "threes"}


def key():
    path = os.path.join(HERE, "sgo_key.txt")
    if os.environ.get("SGO_KEY"):  # online, the key is kept as a secret instead of a file
        return os.environ["SGO_KEY"].strip()
    if not os.path.exists(path):
        raise RuntimeError("No key yet. Put your SportsGameOdds key in sgo_key.txt in this folder.")
    with open(path, encoding="utf-8-sig") as f:
        return f.read().strip()


def decimal(american):
    """'-110' or '+125' as decimal odds."""
    try:
        a = float(american)
    except (TypeError, ValueError):
        return None
    if a == 0:
        return None
    return round(1 + (a / 100 if a > 0 else 100 / -a), 2)


def download(hours=None):
    """Upcoming games. With hours, only those tipping off that soon (cheaper on the free allowance)."""
    now = pd.Timestamp.now(tz="UTC")
    wanted = {"apiKey": key(), "leagueID": "NBA", "oddsAvailable": "true", "finalized": "false", "limit": 30,
              "startsBefore": (now + pd.Timedelta(hours=hours or 36)).strftime("%Y-%m-%dT%H:%M:%SZ")}
    if hours:
        wanted["startsAfter"] = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    events = []
    for _ in range(3):  # a few pages at most, to stay inside the free allowance
        r = requests.get(URL, params=wanted, timeout=60)
        if r.status_code != 200:
            raise RuntimeError(f"SportsGameOdds said {r.status_code}: {r.text[:200]}")
        body = r.json()
        events += body.get("data") or []
        if not body.get("nextCursor"):
            break
        wanted["cursor"] = body["nextCursor"]
    return events


def read(events):
    """Turn the reply into one row per player line, and one row per game."""
    fetched = pd.Timestamp.now(tz="Europe/London").strftime("%Y-%m-%d %H:%M")
    lines, games, books = [], [], []
    for e in events:
        start = (e.get("status") or {}).get("startsAt")
        if not start:
            continue
        start = pd.Timestamp(start).tz_convert("Europe/London")
        if start < pd.Timestamp.now(tz="Europe/London"):
            continue  # already started: in-game lines are no use here
        home, away = [((e.get("teams") or {}).get(s) or {}).get("names", {}).get("long", "") for s in ("home", "away")]
        odds, players = e.get("odds") or {}, e.get("players") or {}
        base = {"fetched": fetched, "date": start.strftime("%Y-%m-%d"), "time": start.strftime("%H:%M"),
                "home": home, "away": away}
        total = odds.get("points-all-game-ou-over") or {}
        spread = odds.get("points-home-game-sp-home") or {}
        games.append({**base, "total": total.get("bookOverUnder"), "home_spread": spread.get("bookSpread")})
        for o in odds.values():
            who = o.get("statEntityID")
            if (o.get("periodID") != "game" or o.get("betTypeID") != "ou" or o.get("sideID") != "over"
                    or o.get("statID") not in STATS or who not in players or o.get("bookOverUnder") is None):
                continue
            under = odds.get(o.get("opposingOddID")) or {}
            lines.append({**base, "player": players[who].get("name"), "stat": STATS[o["statID"]],
                          "line": float(o["bookOverUnder"]), "over": decimal(o.get("bookOdds")),
                          "under": decimal(under.get("bookOdds"))})
            # each bookmaker's own line and price, so the site can match the one you use
            others = under.get("byBookmaker") or {}
            for book, v in (o.get("byBookmaker") or {}).items():
                u = others.get(book) or {}
                if v.get("available") is False or v.get("overUnder") is None:
                    continue
                if u.get("overUnder") not in (None, v["overUnder"]):
                    u = {}
                books.append({**base, "player": players[who].get("name"), "stat": STATS[o["statID"]], "book": book,
                              "line": float(v["overUnder"]), "over": decimal(v.get("odds")),
                              "under": decimal(u.get("odds"))})
    return pd.DataFrame(lines), pd.DataFrame(games), pd.DataFrame(books)


def keep(table, name, same):
    """Add to a history file, keeping the newest copy of each line."""
    path = os.path.join(HERE, name)
    if os.path.exists(path):
        table = pd.concat([pd.read_csv(path), table], ignore_index=True)
    table.drop_duplicates(same, keep="last").to_csv(path, index=False)


def merged(new, name):
    """The new lines, plus what was already saved for every other game."""
    path = os.path.join(HERE, name)
    if not os.path.exists(path) or os.path.getsize(path) < 5:
        return new
    old = pd.read_csv(path)
    old = old[old.date >= (pd.Timestamp.now() - pd.Timedelta(days=1)).strftime("%Y-%m-%d")]
    game = ["date", "home", "away"]
    fresh = set(map(tuple, new[game].values))
    old = old[[tuple(g) not in fresh for g in old[game].values]]
    return pd.concat([old, new], ignore_index=True)


def get(hours=None):
    lines, games, books = read(download(hours))
    if len(games):
        keep(games, "game_lines.csv", ["date", "home", "away"])
    if len(lines):
        (merged(lines, "lines.csv") if hours else lines).to_csv(os.path.join(HERE, "lines.csv"), index=False)
        keep(lines, "lines_history.csv", ["date", "player", "stat"])
        if hours and len(books):
            books = merged(books, "lines_books.csv")
        books.to_csv(os.path.join(HERE, "lines_books.csv"), index=False)
    return lines


if __name__ == "__main__":
    try:
        table = get()
        print(f"Lines: saved {len(table)} player lines")
    except Exception as e:
        print("Lines failed:", e)
