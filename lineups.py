"""Who was on the court. Reads the substitutions in the game files and adds up each player's numbers
for every mix of teammates he shared the floor with. Saved in lineups.csv; only new games are read.

    py lineups.py
"""
import json
import os
import re

import pandas as pd

import gamepack

HERE = os.path.dirname(os.path.abspath(__file__))
FILE = os.path.join(HERE, "lineups.csv")
STATS = ["seconds", "points", "rebounds", "assists", "threes", "fga"]
SEEN = ("2pt", "3pt", "rebound", "freethrow", "turnover", "steal", "block", "foul", "jumpball")


def left(clock):
    """'PT11M36.00S' -> seconds left in the period."""
    m = re.match(r"PT(\d+)M([\d.]+)S", str(clock))
    return int(m.group(1)) * 60 + float(m.group(2)) if m else 0.0


def on_floor(a):
    """True if this action shows the player was playing (not a technical from the bench)."""
    return a.get("actionType") in SEEN and not (a.get("actionType") == "foul"
                                                and "technical" in str(a.get("subType", "")).lower())


def starters(actions, before):
    """Who began the period: seen playing, or taken off, before ever being brought on."""
    team_of, start, came_on = {}, {}, set()
    for a in actions:
        kind, team = a.get("actionType"), a.get("teamId")
        people = []
        if kind == "substitution":
            if str(a.get("subType")).lower() == "in":
                came_on.add(a.get("personId"))
                continue
            people = [a.get("personId")]
        elif on_floor(a):
            people = [a.get("personId"), a.get("assistPersonId")]
        for p in people:
            if p and team and p not in came_on:
                start.setdefault(team, set()).add(p)
                team_of[p] = team
    # someone who played the whole period without touching the box score carries on from the last one
    subbed = {a.get("personId") for a in actions if a.get("actionType") == "substitution"}
    for team, last in before.items():
        now = start.setdefault(team, set())
        for p in sorted(last):
            if len(now) < 5 and p not in subbed:
                now.add(p)
    return start


def game_rows(actions):
    """{(player, team, teammates on with him): [seconds, points, rebounds, assists, threes, fga]}."""
    if not any(a.get("actionType") == "substitution" for a in actions):
        return {}  # a trimmed copy of the game: nothing to work from
    periods = {}
    for a in actions:
        if a.get("period"):
            periods.setdefault(int(a["period"]), []).append(a)
    total, before = {}, {}

    def row(player, team, floor):
        mates = " ".join(str(p) for p in sorted(floor.get(team, set()) - {player}))
        return total.setdefault((player, team, mates), [0.0] * len(STATS))

    for period in sorted(periods):
        plays = periods[period]
        floor = starters(plays, before)
        clock = 720.0 if period <= 4 else 300.0

        def passed(now):
            nonlocal clock
            if now < clock:
                for team, players in floor.items():
                    for p in players:
                        row(p, team, floor)[0] += clock - now
                clock = now

        for a in plays:
            kind, player, team = a.get("actionType"), a.get("personId"), a.get("teamId")
            if kind == "substitution" and player and team:
                passed(left(a.get("clock")))
                if str(a.get("subType")).lower() == "in":
                    floor.setdefault(team, set()).add(player)
                else:
                    floor.setdefault(team, set()).discard(player)
                continue
            if not player or not team or player not in floor.get(team, set()):
                continue
            made = a.get("shotResult") == "Made"
            r = row(player, team, floor)
            if kind in ("2pt", "3pt"):
                r[5] += 1
                if made:
                    r[1] += 3 if kind == "3pt" else 2
                    r[4] += kind == "3pt"
                    helper = a.get("assistPersonId")
                    if helper and helper in floor[team]:
                        row(helper, team, floor)[3] += 1
            elif kind == "freethrow" and made:
                r[1] += 1
            elif kind == "rebound":
                r[2] += 1
        passed(0.0)
        before = {team: set(players) for team, players in floor.items()}
    return total


def load():
    if not os.path.exists(FILE):
        return pd.DataFrame(columns=["game_id", "player", "team", "mates"] + STATS)
    return pd.read_csv(FILE, dtype={"mates": str}).fillna({"mates": ""})


def update(folder=None):
    """Add any finished game not yet in lineups.csv. Returns how many were added."""
    folder = folder or gamepack.games_folder(HERE)
    old = load()
    have = set(old.game_id)
    rows, added = [], 0
    for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        if not (name.endswith(".json") and name[:-5].isdigit()) or int(name[:-5]) in have:
            continue
        try:
            with open(os.path.join(folder, name), encoding="utf-8") as f:
                actions = json.load(f)["game"]["actions"]
        except (OSError, ValueError, KeyError):
            continue
        if not actions or actions[-1].get("actionType") != "game":
            continue  # still being played
        found = game_rows(actions)
        added += bool(found)
        rows += [[int(name[:-5]), p, t, mates] + [round(v, 1) for v in values]
                 for (p, t, mates), values in found.items()]
    if rows:
        new = pd.DataFrame(rows, columns=list(old.columns))
        (new if old.empty else pd.concat([old, new])).to_csv(FILE, index=False)
    return added


def check():
    """How well the worked-out minutes agree with the box scores in logs.csv."""
    table, logs = load(), os.path.join(HERE, "logs.csv")
    players = os.path.join(HERE, "Players.csv")
    if table.empty or not os.path.exists(logs) or not os.path.exists(players):
        return None
    mine = table.groupby(["game_id", "player"]).seconds.sum() / 60
    who = pd.read_csv(players)
    names = dict(zip(who.iloc[:, 0], (who.firstName + " " + who.lastName) if "firstName" in who else who.iloc[:, 1]))
    box = pd.read_csv(logs, usecols=["game_id", "player", "minutes"])
    box = {(int(g) % 100000, p): m for g, p, m in box.itertuples(index=False)}
    gaps = [abs(v - box[(g % 100000, names.get(p))]) for (g, p), v in mine.items() if (g % 100000, names.get(p)) in box]
    return (sum(x <= 1.5 for x in gaps) / len(gaps), len(gaps)) if gaps else None


if __name__ == "__main__":
    print("Added", update(), "games. Games with lineups:", load().game_id.nunique())
    result = check()
    if result:
        print(f"Minutes agree with the box scores for {result[0]:.0%} of {result[1]} player games.")
