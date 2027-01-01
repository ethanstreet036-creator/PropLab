"""Bring everything up to date: results, shot data, fixtures, injuries and lines.

py update.py              run it now
py update.py --if-stale   only if it has not worked yet today
"""
import json
import os
import shutil
import subprocess
import sys
import time
import zipfile

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
MARK = os.path.join(HERE, "updated.txt")
DATASET = "eoinamoore/historical-nba-data-and-player-box-scores"
GAME_URL = ("https://nba-prod-us-east-1-mediaops-stats.s3.amazonaws.com/NBA/liveData/playbyplay/"
            "playbyplay_{}.json")


def run(args, folder=HERE):
    subprocess.run([sys.executable] + args, cwd=folder, check=True)


def results():
    """New game results from Kaggle into logs.csv."""
    if not os.path.exists("convert_logs.py"):
        raise RuntimeError("convert_logs.py is not in this folder")
    run(["-m", "kaggle", "datasets", "download", DATASET, "-f", "PlayerStatistics.csv", "--force"])
    if os.path.exists("PlayerStatistics.csv.zip"):
        with zipfile.ZipFile("PlayerStatistics.csv.zip") as z:
            z.extractall(HERE)
        os.remove("PlayerStatistics.csv.zip")
    had = pd.read_csv("logs.csv") if os.path.exists("logs.csv") else None
    if had is not None:
        shutil.copy("logs.csv", "logs_before_update.csv")
    run(["convert_logs.py"])
    new = pd.read_csv("logs.csv")
    if had is not None and (len(new) < 0.9 * len(had) or set(had.columns) - set(new.columns)):
        shutil.copy("logs_before_update.csv", "logs.csv")
        raise RuntimeError("the new logs.csv looked wrong, so the old one was put back")
    print("Results now go up to", new.date.max())


def find(filename):
    for folder, _, files in os.walk(HERE):
        if filename in files:
            return folder
    return None


def shots():
    """Download any new games, then rebuild zones.csv and playerstats.csv."""
    import requests
    folder = find("zones.py")
    if folder is None:
        raise RuntimeError("zones.py was not found")
    games = os.path.join(folder, "games")
    os.makedirs(games, exist_ok=True)
    import scores
    print("downloaded", scores.refresh(), "games")
    scores.shot_table()
    try:  # who was on the court, read while the new game files are still complete
        import lineups
        lineups.update(games)
    except Exception as e:
        print("Lineups not updated:", e)
    if os.path.exists("export.py"):
        run(["export.py"])


def play_types():
    import synergy
    print("Real play types for", synergy.download(), "players")


def schedule():
    import fetch_nba
    print("Fixtures:", len(fetch_nba.fixtures()), "games")


def injuries():
    import fetch_nba
    print("Injuries:", len(fetch_nba.injuries()), "players")


def lines():
    import lines as book
    print("Lines:", len(book.get()), "player lines")


def main():
    today = time.strftime("%Y-%m-%d")
    if "--if-stale" in sys.argv and os.path.exists(MARK) and open(MARK).read().strip() == today:
        print("Already updated today.")
        return
    worked = {}
    for name, job in [("Results", results), ("Shot data", shots), ("Play types", play_types), ("Fixtures", schedule),
                      ("Injuries", injuries), ("Lines", lines)]:
        print(f"\n--- {name} ---")
        try:
            job()
            worked[name] = "ok"
        except Exception as e:
            worked[name] = f"FAILED: {e}"
            print(worked[name])
    with open("update_log.txt", "a", encoding="utf-8") as f:
        f.write(time.strftime("%Y-%m-%d %H:%M ") + " | ".join(f"{k} {v}" for k, v in worked.items()) + "\n")
    print("\n" + "\n".join(f"{k}: {v}" for k, v in worked.items()))
    if worked["Results"] == "ok":
        with open(MARK, "w") as f:
            f.write(today)


if __name__ == "__main__":
    main()
