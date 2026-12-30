"""The real play types: NBA.com's Synergy numbers, copied from a free public GitHub page
(github.com/gabriel1200/site_Data), because NBA.com itself will not answer scripts.

Season totals only. Defence is by whole team, not by position.
    py synergy.py     fetch them now
"""
import io
import os
import time
import unicodedata

import pandas as pd
import requests

HERE = os.path.dirname(os.path.abspath(__file__))
SOURCE = "https://raw.githubusercontent.com/gabriel1200/site_Data/master/"
PLAYERS = os.path.join(HERE, "synergy_players.csv")
TEAMS = os.path.join(HERE, "synergy_teams.csv")
TYPES = {"spot": "Spot-up", "tran": "Transition", "pr_ball": "P&R ball handler", "pr_roll": "P&R roll man",
         "hand_off": "Handoff", "off_screen": "Off screen", "cut": "Cut", "oreb": "Putback", "iso": "Isolation",
         "post": "Post-up", "misc": "Other"}


def plain(name):
    text = unicodedata.normalize("NFKD", str(name)).encode("ascii", "ignore").decode()
    return "".join(c for c in text.lower() if c.isalnum())


def latest(filename, columns):
    r = requests.get(SOURCE + filename, timeout=60)
    r.raise_for_status()
    table = pd.read_csv(io.BytesIO(r.content), low_memory=False)
    table = table[table.year == table.year.max()]
    table = table[table.playtype.isin(TYPES)]
    if table.empty:
        raise RuntimeError(filename + " had no play types in it")
    return table[[c for c in columns if c in table.columns]]


def download():
    """Fetch this season's numbers. Returns how many players."""
    players = latest("playtype.csv", ["Player", "Team", "playtype", "GP", "Points", "year"])
    teams = latest("teamplayd.csv", ["full_name", "playtype", "GP", "Points", "year"])
    players.to_csv(PLAYERS, index=False)
    teams.to_csv(TEAMS, index=False)
    return players.Player.nunique()


def refresh(hours=12):
    """Fetch again if what we have is old. A failure just keeps the old copy, and is not retried for an hour."""
    mark = os.path.join(HERE, "synergy_checked.txt")
    now = time.time()
    fresh = os.path.exists(PLAYERS) and now - os.path.getmtime(PLAYERS) < hours * 3600
    tried = os.path.exists(mark) and now - os.path.getmtime(mark) < 3600
    if fresh or tried:
        return
    with open(mark, "w") as f:
        f.write(time.ctime())
    try:
        download()
    except Exception as e:
        print("Real play types not fetched:", e)


def players():
    """One row per player (plain name) and type: points a game."""
    if not os.path.exists(PLAYERS):
        return None
    t = pd.read_csv(PLAYERS)
    t["key"] = t.Player.map(plain)
    games = t.groupby(["key", "Team"]).GP.max().groupby("key").sum()  # a traded player has two teams
    points = t.groupby(["key", "playtype"]).Points.sum().unstack(fill_value=0)
    return points.div(games, axis=0).reindex(columns=list(TYPES), fill_value=0)


def defence(nicknames):
    """(points a game each team allows by type, rank with 1 = allows the fewest). Teams go by nickname."""
    if not os.path.exists(TEAMS):
        return None, None
    t = pd.read_csv(TEAMS)
    t["team"] = t.full_name.map(lambda full: next((n for n in nicknames if str(full).endswith(n)), None))
    t = t.dropna(subset=["team"])
    games = t.groupby("team").GP.max()
    points = t.groupby(["team", "playtype"]).Points.sum().unstack(fill_value=0)
    allowed = points.div(games, axis=0).reindex(columns=list(TYPES), fill_value=0)
    return allowed, allowed.rank(method="min").astype(int)


if __name__ == "__main__":
    print("Real play types for", download(), "players")
