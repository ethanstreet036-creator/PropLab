"""Download one team's player game logs from Basketball Reference into logs.csv.

Usage: py fetch_team.py ATL 2026
"""
import io
import os
import sys
import time

import pandas as pd
import requests

BASE = "https://www.basketball-reference.com"
HEADERS = {"User-Agent": "Mozilla/5.0 (personal research script)"}
PAUSE = 4  # seconds between requests (site limit is 20 per minute)


def get(url):
    time.sleep(PAUSE)
    r = requests.get(url, headers=HEADERS, timeout=30)
    if r.status_code in (403, 429):
        raise SystemExit(f"Blocked (status {r.status_code}). Stop now and try again in a few hours.")
    r.raise_for_status()
    return r.text


def roster(team, year):
    html = get(f"{BASE}/teams/{team}/{year}.html")
    table = pd.read_html(io.StringIO(html), attrs={"id": "roster"})[0]
    # Pull player page links from the roster table
    import re
    ids = re.findall(r'href="/players/\w/(\w+)\.html"', html.split('id="roster"')[1].split("</table>")[0])
    names = table["Player"].tolist()
    return list(zip(names, dict.fromkeys(ids)))


def game_log(name, pid, year):
    html = get(f"{BASE}/players/{pid[0]}/{pid}/gamelog/{year}")
    try:
        df = pd.read_html(io.StringIO(html), attrs={"id": "player_game_log_reg"})[0]
    except ValueError:
        return None
    df = df[df["Rk"] != "Rk"]  # drop repeated header rows
    df = df[pd.to_numeric(df["MP"].astype(str).str.split(":").str[0], errors="coerce").notna()]
    mins = df["MP"].astype(str).str.split(":", expand=True)
    minutes = mins[0].astype(float) + mins[1].astype(float) / 60
    return pd.DataFrame({
        "date": pd.to_datetime(df["Date"]),
        "player": name,
        "opponent": df["Opp"],
        "minutes": minutes.round(1),
        "points": df["PTS"].astype(int),
        "rebounds": df["TRB"].astype(int),
        "assists": df["AST"].astype(int),
        "threes": df["3P"].astype(int),
    })


def main():
    if len(sys.argv) != 3:
        raise SystemExit("Usage: py fetch_team.py ATL 2026")
    team, year = sys.argv[1].upper(), sys.argv[2]
    frames = []
    for name, pid in roster(team, year):
        print(f"Fetching {name}...")
        df = game_log(name, pid, year)
        if df is not None and len(df):
            frames.append(df)
    if not frames:
        raise SystemExit("Nothing downloaded.")
    new = pd.concat(frames)
    if os.path.exists("logs.csv"):
        old = pd.read_csv("logs.csv", parse_dates=["date"])
        new = pd.concat([old, new]).drop_duplicates(["date", "player"], keep="last")
    new.to_csv("logs.csv", index=False)
    print(f"Saved. logs.csv now has {len(new)} player games.")


if __name__ == "__main__":
    main()