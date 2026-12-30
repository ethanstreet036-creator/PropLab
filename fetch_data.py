"""Download NBA game logs and team defense ranks.

Writes logs.csv (one row per player game) and defense.csv (1 = toughest defense).
Usage: py fetch_data.py
"""
import os
import shutil
import time

import pandas as pd
from nba_api.stats.endpoints import leaguegamelog

SEASONS = ["2024-25", "2025-26", "2026-27"]
PAUSE = 3  # seconds between requests, to be polite


def get_log(season, kind):
    for attempt in range(3):
        try:
            return leaguegamelog.LeagueGameLog(
                season=season, player_or_team_abbreviation=kind, timeout=60
            ).get_data_frames()[0]
        except Exception as e:
            print(f"  retry {attempt + 1} for {season} {kind}: {e}")
            time.sleep(10)
    raise RuntimeError(f"Could not download {season} {kind}")


def opponent_of(matchup):
    # "BOS vs. NYK" or "BOS @ NYK" -> NYK
    return matchup.replace(" vs. ", " @ ").split(" @ ")[1]


def main():
    players, teams = [], []
    for season in SEASONS:
        print(f"Downloading {season}...")
        try:
            p = get_log(season, "P")
            time.sleep(PAUSE)
            t = get_log(season, "T")
            time.sleep(PAUSE)
        except RuntimeError as e:
            print(f"  skipped: {e}")
            continue
        p["season"] = season
        t["season"] = season
        players.append(p)
        teams.append(t)

    if not players:
        raise SystemExit("No data downloaded. Check your internet and try again.")

    p = pd.concat(players)
    t = pd.concat(teams)

    logs = pd.DataFrame({
        "date": pd.to_datetime(p.GAME_DATE),
        "player": p.PLAYER_NAME,
        "opponent": p.MATCHUP.map(opponent_of),
        "minutes": p.MIN,
        "points": p.PTS,
        "rebounds": p.REB,
        "assists": p.AST,
        "threes": p.FG3M,
        "season": p.season,
    })
    logs = logs[logs.minutes > 0]

    # Team defense: average the opponent's box score against each team, per season.
    # Each game has two team rows, so a team's opponent row in the same game is what it allowed.
    allowed = t.merge(t, on="GAME_ID", suffixes=("", "_opp"))
    allowed = allowed[allowed.TEAM_ID != allowed.TEAM_ID_opp]
    d = allowed.groupby(["season", "TEAM_ABBREVIATION"]).agg(
        pts_allowed=("PTS_opp", "mean"),
        reb_allowed=("REB_opp", "mean"),
        ast_allowed=("AST_opp", "mean"),
        threes_allowed=("FG3M_opp", "mean"),
    ).reset_index()
    for col in ["pts_allowed", "reb_allowed", "ast_allowed", "threes_allowed"]:
        # rank 1 = allows the least (toughest), rank 30 = allows the most (easiest)
        d[col.replace("_allowed", "_rank")] = d.groupby("season")[col].rank(method="min")
    d = d.rename(columns={"TEAM_ABBREVIATION": "team"})

    if os.path.exists("logs.csv") and not os.path.exists("logs_test.csv"):
        shutil.copy("logs.csv", "logs_test.csv")
    logs.to_csv("logs.csv", index=False)
    d.to_csv("defense.csv", index=False)
    print(f"Saved {len(logs)} player games to logs.csv")
    print(f"Saved {len(d)} team rows to defense.csv")


if __name__ == "__main__":
    main()