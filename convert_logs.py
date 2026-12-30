"""Convert Kaggle PlayerStatistics.csv into logs.csv (last 3 seasons).

Usage: py convert_logs.py      (needs PlayerStatistics.csv and Players.csv)
"""
import os
import shutil

import pandas as pd

SRC = "PlayerStatistics.csv"
PLAYERS = "Players.csv"
# Kaggle column -> logs.csv column
NUMS = {"numMinutes": "minutes", "points": "points", "reboundsTotal": "rebounds",
        "assists": "assists", "threePointersMade": "threes",
        "threePointersAttempted": "three_attempts", "steals": "steals",
        "blocks": "blocks", "turnovers": "turnovers", "fieldGoalsAttempted": "fga",
        "freeThrowsAttempted": "fta", "reboundsOffensive": "oreb"}
OTHER = ["firstName", "lastName", "personId", "gameId", "gameDateTimeEst", "gameType",
         "playerteamName", "opponentteamName", "home"]


def load_positions():
    p = pd.read_csv(PLAYERS, usecols=["personId", "guard", "forward", "center"])
    flags = {c: p[c].astype(str).str.lower().isin(["true", "1", "1.0", "yes"])
             for c in ["guard", "forward", "center"]}
    p["position"] = ["-".join(l for l, on in zip("GFC", row) if on) or "UNK"
                     for row in zip(flags["guard"], flags["forward"], flags["center"])]
    return p[["personId", "position"]]


def main():
    have = pd.read_csv(SRC, nrows=0).columns
    missing = [c for c in OTHER + list(NUMS) if c not in have]
    if missing:
        print("These columns are not in your file:", missing)
        print("The file has:", list(have))
        return
    df = pd.read_csv(SRC, usecols=OTHER + list(NUMS), low_memory=False)
    for c in NUMS:
        df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0)
    df["date"] = pd.to_datetime(df["gameDateTimeEst"], errors="coerce", utc=True).dt.tz_localize(None).dt.normalize()
    df = df.dropna(subset=["date"])
    df = df[df["date"] >= df["date"].max() - pd.DateOffset(years=3)]
    df = df[df["numMinutes"] > 0]
    keep = df["gameType"].fillna("").str.contains("Regular|Playoff|Play-In|NBA Cup|In-Season", case=False)
    if keep.any():
        df = df[keep]
    df = df.merge(load_positions(), on="personId", how="left")
    df["position"] = df["position"].fillna("UNK")

    out = df.rename(columns={**NUMS, "gameId": "game_id", "playerteamName": "team",
                             "opponentteamName": "opponent"})
    out["player"] = (out["firstName"].fillna("") + " " + out["lastName"].fillna("")).str.strip()
    out["home"] = out["home"].astype(str).str.lower().isin(["true", "1", "1.0"]).astype(int)
    out["date"] = out["date"].dt.strftime("%Y-%m-%d")
    out["minutes"] = out["minutes"].round(1)
    cols = ["date", "game_id", "player", "team", "opponent", "home", "position"] + list(NUMS.values())
    out = out[cols].sort_values(["player", "date"])

    if os.path.exists("logs.csv"):
        shutil.copy("logs.csv", "logs_old.csv")
    out.to_csv("logs.csv", index=False)
    print(f"Saved {len(out)} player games for {out.player.nunique()} players to logs.csv")
    print(f"Games from {out.date.min()} to {out.date.max()}")


if __name__ == "__main__":
    main()