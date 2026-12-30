"""Get upcoming fixtures from ESPN (or the NBA). Keep next to logs.csv.

py fetch_nba.py          upcoming fixtures and today's injury report
py fetch_nba.py stats    also try the NBA stats server (it has not been answering)
"""
import os
import sys
import time

import pandas as pd
import requests

HERE = os.path.dirname(os.path.abspath(__file__))
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/126.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-GB,en;q=0.9",
    "Referer": "https://www.nba.com/",
    "Origin": "https://www.nba.com",
}
# the first address is the file host your game downloads already come from
SCHEDULE = ["https://nba-prod-us-east-1-mediaops-stats.s3.amazonaws.com/NBA/staticData/scheduleLeagueV2.json",
            "https://cdn.nba.com/static/json/staticData/scheduleLeagueV2.json"]
TRACKING = "https://stats.nba.com/stats/leaguedashptstats"
# rebounding has offensive, defensive and rebound chances; passing has potential assists
KINDS = ["Rebounding", "Passing", "Possessions", "Drives"]


ESPN = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard"


def save(rows):
    table = pd.DataFrame(rows, columns=["game_id", "date", "uk_time", "home", "away"]).drop_duplicates("game_id")
    table = table.sort_values(["date", "uk_time"])
    table.to_csv(os.path.join(HERE, "fixtures.csv"), index=False)
    return table


def espn_fixtures(days=10):
    """The next few days from ESPN's free scoreboard, one day at a time."""
    now = pd.Timestamp.now(tz="Europe/London")
    today = now.strftime("%Y-%m-%d")
    rows = []
    for n in range(-1, days):  # -1 because ESPN's days are American
        r = requests.get(ESPN, params={"dates": (now + pd.Timedelta(days=n)).strftime("%Y%m%d")}, timeout=30)
        r.raise_for_status()
        for event in r.json()["events"]:
            if event.get("season", {}).get("type", 2) != 2:  # regular season only
                continue
            sides = {c["homeAway"]: c["team"]["name"] for c in event["competitions"][0]["competitors"]}
            when = pd.to_datetime(event["date"], utc=True).tz_convert("Europe/London")
            if when.strftime("%Y-%m-%d") >= today:
                rows.append((event["id"], when.strftime("%Y-%m-%d"), when.strftime("%H:%M"),
                             sides["home"], sides["away"]))
    if not rows:
        raise ValueError("ESPN had no upcoming games")
    return save(rows)


def fixtures():
    try:
        return espn_fixtures()
    except Exception as e:
        print("ESPN did not work:", e)
    error = None
    for url in SCHEDULE:
        try:
            data = requests.get(url, timeout=30)
            data.raise_for_status()
            days = data.json()["leagueSchedule"]["gameDates"]
            break
        except Exception as e:
            error = e
    else:
        raise error
    today = pd.Timestamp.now(tz="Europe/London").strftime("%Y-%m-%d")
    rows = []
    for day in days:
        for g in day["games"]:
            if not str(g["gameId"]).startswith("002"):  # regular season only
                continue
            when = pd.to_datetime(g["gameDateTimeUTC"], utc=True).tz_convert("Europe/London")
            if when.strftime("%Y-%m-%d") >= today:
                rows.append((g["gameId"], when.strftime("%Y-%m-%d"), when.strftime("%H:%M"),
                             g["homeTeam"]["teamName"], g["awayTeam"]["teamName"]))
    return save(rows)


INJURIES = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/injuries"


def injuries():
    """ESPN's injury list for all 30 teams, saved to injuries.csv."""
    r = requests.get(INJURIES, timeout=60)
    r.raise_for_status()
    rows = []
    for team in r.json()["injuries"]:
        for i in team["injuries"]:
            details = i.get("details") or {}
            rows.append((team["displayName"], i["athlete"]["displayName"], i.get("status", ""),
                         details.get("type", ""), details.get("returnDate", ""), i.get("shortComment", "")))
    if not rows:
        raise ValueError("ESPN listed no injuries")
    table = pd.DataFrame(rows, columns=["team", "player", "status", "injury", "return_date", "note"])
    table.to_csv(os.path.join(HERE, "injuries.csv"), index=False)
    return table


def tracking(kind, day, season):
    """Every player's numbers for one day."""
    us_date = day.strftime("%m/%d/%Y")
    params = {name: "" for name in (
        "College Conference Country Division DraftPick DraftYear GameScope Height Location Outcome "
        "PlayerExperience PlayerPosition SeasonSegment StarterBench VsConference VsDivision Weight").split()}
    params.update(DateFrom=us_date, DateTo=us_date, LastNGames=0, LeagueID="00", Month=0, OpponentTeamID=0,
                  PORound=0, PerMode="Totals", PlayerOrTeam="Player", PtMeasureType=kind, Season=season,
                  SeasonType="Regular Season", TeamID=0)
    r = requests.get(TRACKING, params=params, headers=HEADERS, timeout=45)
    r.raise_for_status()
    result = r.json()["resultSets"][0]
    table = pd.DataFrame(result["rowSet"], columns=result["headers"])
    table.insert(0, "date", day.strftime("%Y-%m-%d"))
    return table


PLAY_TYPES = ["Transition", "Isolation", "PRBallHandler", "PRRollman", "Postup", "Spotup", "Handoff",
              "Cut", "OffScreen", "OffRebound", "Misc"]


def play_types(season):
    """Season averages: how each player scores, and what each team's defense allows."""
    frames = []
    for who, side in [("P", "offensive"), ("T", "defensive")]:
        for kind in PLAY_TYPES:
            params = dict(LeagueID="00", PerMode="PerGame", PlayType=kind, PlayerOrTeam=who,
                          SeasonType="Regular Season", SeasonYear=season, TypeGrouping=side)
            r = requests.get("https://stats.nba.com/stats/synergyplaytypes", params=params,
                             headers=HEADERS, timeout=45)
            r.raise_for_status()
            result = r.json()["resultSets"][0]
            table = pd.DataFrame(result["rowSet"], columns=result["headers"])
            table.insert(0, "side", side)
            table.insert(1, "play", kind)
            frames.append(table)
            print(f"  {side} {kind}: {len(table)} rows")
            time.sleep(1.5)
    out = pd.concat(frames, ignore_index=True)
    out.to_csv(os.path.join(HERE, "playtypes.csv"), index=False)
    return out


def nba(endpoint, **wanted):
    """One season table from stats.nba.com. Anything not listed is sent blank."""
    params = {name: "" for name in (
        "CloseDefDistRange College Conference Country DateFrom DateTo Division DraftPick DraftYear DribbleRange "
        "GameScope GameSegment GeneralRange Height Location Outcome PlayerExperience PlayerPosition "
        "SeasonSegment ShotClockRange ShotDistRange StarterBench TouchTimeRange TwoWay VsConference "
        "VsDivision Weight").split()}
    params.update(LastNGames=0, LeagueID="00", Month=0, OpponentTeamID=0, PORound=0, PaceAdjust="N",
                  PerMode="PerGame", Period=0, PlusMinus="N", Rank="N", SeasonType="Regular Season",
                  TeamID=0)
    params.update(wanted)
    r = requests.get("https://stats.nba.com/stats/" + endpoint, params=params, headers=HEADERS, timeout=45)
    r.raise_for_status()
    result = r.json()["resultSets"][0]
    names = result["headers"]
    if names and isinstance(names[0], dict):  # shot tables have two header rows
        names = names[-1]["columnNames"]
    return pd.DataFrame(result["rowSet"], columns=names)


def season_tables(season):
    """Team defense, and catch and shoot / pull up / inside 10 feet for players and defenses."""
    jobs = []
    for file, measure in [("team_advanced", "Advanced"),   # defensive rating and pace
                          ("team_allowed", "Opponent"),    # threes and free throws allowed
                          ("team_paint", "Misc")]:         # points in the paint allowed
        jobs.append((file, "leaguedashteamstats", dict(MeasureType=measure)))
    for short, general in [("catch_shoot", "Catch and Shoot"), ("pull_up", "Pullups"),
                           ("within_10ft", "Less Than 10 ft")]:
        jobs.append(("player_" + short, "leaguedashplayerptshot", dict(GeneralRange=general)))
        jobs.append(("defense_" + short, "leaguedashoppptshot", dict(GeneralRange=general)))
    failed = 0
    for file, endpoint, extra in jobs:
        try:
            table = nba(endpoint, Season=season, **extra)
            table.to_csv(os.path.join(HERE, file + ".csv"), index=False)
            print(f"  {file}: {len(table)} rows")
            failed = 0
        except Exception as e:
            print(f"  {file} failed: {e}")
            failed += 1
            if failed == 3:
                print("  Three failures in a row, so stopping here.")
                break
        time.sleep(1.5)


def main():
    everything = "all" in sys.argv
    try:
        table = fixtures()
        print(f"Fixtures: saved {len(table)} upcoming games to fixtures.csv")
        print(table.head(8).to_string(index=False))
    except Exception as e:
        print("Fixtures failed:", e)
    try:
        print(f"Injuries: saved {len(injuries())} players to injuries.csv")
    except Exception as e:
        print("Injuries failed:", e)

    if not everything and "stats" not in sys.argv:
        return  # the stats server has not been answering, so it is only tried if you ask

    logs = pd.read_csv(os.path.join(HERE, "logs.csv"), usecols=["date"], parse_dates=["date"])
    latest = logs.date.max()
    start = pd.Timestamp(latest.year if latest.month >= 8 else latest.year - 1, 8, 1)
    season = f"{start.year}-{(start.year + 1) % 100:02d}"
    days = sorted(logs.date[logs.date >= start].dt.normalize().unique())
    if not everything:
        days = days[-1:]

    for kind in KINDS:
        path = os.path.join(HERE, f"tracking_{kind.lower()}.csv")
        have = pd.read_csv(path) if os.path.exists(path) else pd.DataFrame()
        done = set(have.date) if len(have) else set()
        wanted = [d for d in pd.to_datetime(days) if d.strftime("%Y-%m-%d") not in done]
        print(f"\n{kind}: {len(wanted)} day(s) to get")
        for i, day in enumerate(wanted, 1):
            try:
                new = tracking(kind, day, season)
            except Exception as e:
                print(f"  stopped at {day:%d %b}: {e}")
                break
            if len(new):
                have = pd.concat([have, new], ignore_index=True)
                have.to_csv(path, index=False)  # saved as it goes, so you can stop and restart
            print(f"  {day:%d %b}: {len(new)} players ({i} of {len(wanted)})")
            time.sleep(1.5)
        if not everything and len(have):
            print("  columns:", ", ".join(have.columns))

    print("\nTeam defense and shot types:")
    season_tables(season)

    print("\nPlay types:")
    try:
        out = play_types(season)
        print(f"  saved {len(out)} rows to playtypes.csv")
    except Exception as e:
        print("  Play types failed:", e)


if __name__ == "__main__":
    main()
