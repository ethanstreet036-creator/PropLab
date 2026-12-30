"""Player game log filtered by how soft or tough the opponent was that day.

Usage:
  py splits.py logs.csv "RJ Barrett" points soft 10
  py splits.py logs.csv "RJ Barrett" points tough 10 --window 30
  py splits.py logs.csv "RJ Barrett" rebounds soft 10 --window 15 --last 40
  py splits.py logs.csv "RJ Barrett" points soft 10 --min-minutes 24
  py splits.py logs.csv "RJ Barrett" points soft 10 --min-minutes 24 --max-minutes 34

soft  = the opponent was among the N softest defenses vs his position
tough = the opponent was among the N toughest defenses vs his position

For every game, teams are ranked using only the games played BEFORE that date,
over their previous --window games (default 30), so nothing leaks from the future.
--last N only looks at his most recent N games (default: all in logs.csv).
--min-minutes M only counts games where he played at least M minutes.
--max-minutes M only counts games where he played at most M minutes.
The --last cut happens first, then the minutes filters.
"""
import argparse

import pandas as pd

STATS = ["points", "rebounds", "assists", "threes"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("player")
    ap.add_argument("stat", choices=STATS)
    ap.add_argument("kind", choices=["soft", "tough"])
    ap.add_argument("n", type=int, help="how many teams count, e.g. 10")
    ap.add_argument("--window", type=int, default=30, help="each team's previous games used for the ranking")
    ap.add_argument("--last", type=int, help="only his most recent N games")
    ap.add_argument("--min-games", type=int, default=5, help="skip a team if it has fewer prior games")
    ap.add_argument("--min-minutes", type=float, help="only games where he played at least this many minutes")
    ap.add_argument("--max-minutes", type=float, help="only games where he played at most this many minutes")
    a = ap.parse_args()

    df = pd.read_csv(a.csv, parse_dates=["date"])
    mine = df[df.player.str.lower() == a.player.lower()].sort_values("date")
    if mine.empty:
        print("Player not found in", a.csv)
        return
    position = mine.position.iloc[-1]

    # total the position group scored against each team, per game date
    g = df[df.position == position].groupby(["opponent", "date"])[a.stat].sum().reset_index()

    games = mine.copy()
    if a.last:
        games = games.tail(a.last)
    if a.min_minutes:
        games = games[games.minutes >= a.min_minutes]
    if a.max_minutes:
        games = games[games.minutes <= a.max_minutes]

    rows = []
    for _, row in games.iterrows():
        d = row["date"]
        prior = g[g["date"] < d]
        # each team's previous N games before this date
        prior = prior.sort_values("date").groupby("opponent").tail(a.window)
        counts = prior.groupby("opponent")[a.stat].count()
        per_team = prior.groupby("opponent")[a.stat].mean()
        per_team = per_team[counts >= a.min_games]
        if row["opponent"] not in per_team.index or len(per_team) < a.n:
            continue
        ranked = per_team.sort_values(ascending=False)
        rank = list(ranked.index).index(row["opponent"]) + 1  # 1 = softest
        total = len(ranked)
        ok = rank <= a.n if a.kind == "soft" else rank > total - a.n
        if ok:
            rows.append((d.date(), row["opponent"], rank, row["minutes"], row[a.stat]))

    if not rows:
        print("No games matched. Try a bigger N, a shorter --window, or fewer --min-games.")
        return

    out = pd.DataFrame(rows, columns=["date", "opponent", "rank", "minutes", a.stat])
    print(f"\n{a.player} ({position}) {a.stat} vs the {a.n} {a.kind} teams, rankings over previous {a.window} games")
    print("Rank 1 = softest defense that day")
    print("-" * 52)
    print(out.to_string(index=False))
    print("-" * 52)
    print(f"Games: {len(out)}   Average {a.stat}: {out[a.stat].mean():.1f}   "
          f"Median: {out[a.stat].median():.1f}   Average minutes: {out.minutes.mean():.1f}")
    allavg = games[a.stat].mean()
    print(f"His average in all games shown: {allavg:.1f}")


if __name__ == "__main__":
    main()