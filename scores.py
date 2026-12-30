"""Games just played, read from the NBA's live play-by-play (the same files zones.py uses)."""
import json
import os
import time

import pandas as pd
import requests

import model

HERE = os.path.dirname(os.path.abspath(__file__))
URL = "https://nba-prod-us-east-1-mediaops-stats.s3.amazonaws.com/NBA/liveData/playbyplay/playbyplay_{}.json"
TEAMS = {1610612737 + i: name for name, i in model.NUMBER.items()}
COLUMNS = ["date", "game", "player", "team", "points", "rebounds", "assists", "threes", "minutes", "final"]


def folder():
    for where, _, files in os.walk(HERE):
        if "zones.py" in files:
            return os.path.join(where, "games")
    return os.path.join(HERE, "games")


def numbers():
    games = folder()
    if not os.path.isdir(games):
        return []
    return sorted(int(f[5:10]) for f in os.listdir(games)
                  if f.startswith("00226") and f.endswith(".json") and f[5:10].isdigit())


def path(number):
    return os.path.join(folder(), f"00226{number:05d}.json")


def plays(number):
    try:
        with open(path(number), encoding="utf-8") as f:
            return json.load(f)["game"]["actions"]
    except (OSError, ValueError, KeyError):
        return []


def finished(actions):
    return bool(actions) and actions[-1].get("actionType") == "game" and actions[-1].get("subType") == "end"


def in_order():
    """Saved game numbers that run in date order.

    NBA Cup week games are numbered from 1201 although they were played in early December,
    so they must not be taken as the latest games.
    """
    return [n for n in numbers() if n < 1200]


def refresh():
    """Download new games, and again any that were still being played. Returns how many."""
    os.makedirs(folder(), exist_ok=True)
    have, got = in_order(), 0
    if not have:  # the online copy keeps a small summary instead of the game files
        old = saved()
        if len(old):
            have = [int(old.game[old.game < 1200].max())]

    def fetch(number):
        r = requests.get(URL.format(f"00226{number:05d}"), timeout=30)
        time.sleep(0.2)
        if r.status_code != 200:
            return False
        with open(path(number), "w", encoding="utf-8") as f:
            json.dump(r.json(), f)
        return True

    for number in have[-15:]:
        if not finished(plays(number)):
            got += fetch(number)
    number, misses = (have[-1] if have else 0) + 1, 0
    while misses < 12:
        if fetch(number):
            got, misses = got + 1, 0
        else:
            misses += 1
        number += 1
    return got


def names():
    file = os.path.join(HERE, "Players.csv")
    if not os.path.exists(file):
        return {}
    p = pd.read_csv(file, usecols=["personId", "firstName", "lastName"]).fillna("")
    return dict(zip(p.personId, (p.firstName + " " + p.lastName).str.strip()))


def shot_table():
    """Rebuild zones.csv from every saved game (the same table zones.py makes, without its counting loop)."""
    rows = []
    for number in numbers():
        actions = plays(number)
        if not actions or not actions[0].get("timeActual"):
            continue
        day = (pd.to_datetime(actions[0]["timeActual"]) - pd.Timedelta(hours=8)).date()
        shots = [p for p in actions if p.get("actionType") in ("2pt", "3pt")]
        teams = {p["teamId"] for p in shots}
        if len(teams) != 2:
            continue
        for p in shots:
            x, y = p.get("xLegacy"), p.get("yLegacy")
            if x is None or y is None:
                zone = "Unknown"
            elif p["actionType"] == "3pt":
                zone = "Corner3" if y <= 87 else "Arc3"
            else:
                feet = (x * x + y * y) ** 0.5 / 10
                zone = "AtRim" if feet < 4 else "ShortMidRange" if feet < 14 else "LongMidRange"
            made = p["shotResult"] == "Made"
            rows.append({"date": day, "game_id": f"00226{number:05d}", "team_id": p["teamId"],
                         "opponent_id": (teams - {p["teamId"]}).pop(), "zone": zone, "shots": 1,
                         "made": int(made), "assisted": int(made and bool(p.get("assistPersonId")))})
    if not rows:
        raise RuntimeError("No games found")
    table = pd.DataFrame(rows)
    table = table.groupby(["date", "game_id", "team_id", "opponent_id", "zone"], as_index=False).sum()
    table.to_csv(os.path.join(os.path.dirname(folder()), "zones.csv"), index=False)


SUMMARY = os.path.join(HERE, "recent_games.csv")


def saved():
    if not os.path.exists(SUMMARY):
        return pd.DataFrame(columns=COLUMNS)
    return pd.read_csv(SUMMARY, parse_dates=["date"])


def recent(last=60):
    """One row per player for each of the latest games."""
    known, rows = names(), []
    have = in_order()
    # Christmas Day games have very low numbers, so those are always read too
    for number in sorted(set(have[-last:] + [n for n in have if n < 30])):
        actions = plays(number)
        if not actions or not actions[0].get("timeActual"):
            continue
        # the US date, which is what the logs use
        day = (pd.to_datetime(actions[0]["timeActual"]) - pd.Timedelta(hours=8)).tz_localize(None).normalize()
        box = {}

        def row(person, team, spare):
            if person not in box:
                box[person] = {"date": day, "game": number, "player": known.get(person) or spare or str(person),
                               "team": TEAMS.get(team, ""), "points": 0, "rebounds": 0, "assists": 0,
                               "threes": 0, "minutes": 1, "final": finished(actions)}
            return box[person]

        for a in actions:
            kind, person, team = a.get("actionType"), a.get("personId"), a.get("teamId")
            if kind not in ("2pt", "3pt", "freethrow", "rebound") or not person or not team:
                continue
            r = row(person, team, a.get("playerName"))
            if kind == "rebound":
                r["rebounds"] += 1
                continue
            if a.get("shotResult") != "Made":
                continue
            r["points"] += 1 if kind == "freethrow" else int(kind[0])
            r["threes"] += kind == "3pt"
            passer = a.get("assistPersonId")
            if passer and kind != "freethrow":
                row(passer, team, a.get("assistPlayerNameInitial"))["assists"] += 1
        rows += box.values()
    table = pd.DataFrame(rows, columns=COLUMNS)
    old = saved()
    if len(old):
        table = old if table.empty else pd.concat([old, table], ignore_index=True)
        table = table.drop_duplicates(["date", "player"], keep="last").reset_index(drop=True)
    return table
