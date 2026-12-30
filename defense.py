"""Defense and pace rankings: season, last 5, 10, 15 and 30.

py defense.py logs.csv points G
py defense.py logs.csv assists G-F --sort L10
py defense.py logs.csv pace
py defense.py logs.csv points G --season 2025-26
Each cell is: rank (value). Rank 1 = softest defense, or fastest pace.
Defense values are against league average (1.00 = average).
"""
import argparse

import pandas as pd

STATS = ["points", "rebounds", "assists", "threes"]
COLUMNS = ["Season", "L5", "L10", "L15", "L30"]


def season_start(latest):
    """NBA seasons start in the autumn, so count from the last 1 August."""
    return pd.Timestamp(latest.year if latest.month >= 8 else latest.year - 1, 8, 1)


def cut(games, column, team_col):
    if column == "Season":
        return games[games.date >= season_start(games.date.max())]
    return games.sort_values("date").groupby(team_col).tail(int(column[1:]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("stat", choices=STATS + ["pace"])
    ap.add_argument("position", nargs="?", help="G, F, C, G-F or F-C (not needed for pace)")
    ap.add_argument("--sort", default="Season", choices=COLUMNS)
    ap.add_argument("--season", help="e.g. 2025-26 (default: the current one)")
    a = ap.parse_args()

    df = pd.read_csv(a.csv, parse_dates=["date"])
    year = season_start(df.date.max()).year
    if a.season:
        try:
            year = int(a.season.split("-")[0])
        except ValueError:
            print("Write the season like 2025-26")
            return
    label = f"{year}-{(year + 1) % 100:02d}"
    # every column, including L5 to L30, stays inside the chosen season
    df = df[(df.date >= pd.Timestamp(year, 8, 1)) & (df.date < pd.Timestamp(year + 1, 8, 1))]
    if df.empty:
        print("No games for", label, "in this file")
        return
    values = {}
    if a.stat == "pace":
        from proj import team_games
        games = team_games(df)
        for c in COLUMNS:
            values[c] = cut(games, c, "team").groupby("team").pace.mean()
        title, fmt = "Pace", "{:.1f}"
    else:
        pos = (a.position or "").upper()
        games = df[df.position == pos].groupby(["opponent", "date"], as_index=False)[a.stat].sum()
        if games.empty:
            print("Add a position: G, F, C, G-F or F-C")
            return
        for c in COLUMNS:
            part = cut(games, c, "opponent")
            values[c] = part.groupby("opponent")[a.stat].mean() / part[a.stat].mean()
        title, fmt = f"Defense vs {pos} {a.stat}", "{:.2f}"

    table = pd.DataFrame(values).sort_values(a.sort, ascending=False)
    shown = pd.DataFrame(index=table.index)
    for c in COLUMNS:
        ranks = table[c].rank(ascending=False, method="min")
        shown[c] = ["-" if pd.isna(v) else f"{int(r)} ({fmt.format(v)})"
                    for r, v in zip(ranks, table[c])]
    shown.index.name = None
    print(f"\n{title}, {label} season, sorted by {a.sort}. Rank 1 = {'fastest' if a.stat == 'pace' else 'softest'}")
    print(shown.to_string())


if __name__ == "__main__":
    main()