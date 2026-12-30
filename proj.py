"""Projection with matchup, pace, rest, home/away and usage.

py proj.py logs.csv "Player Name" Opponent --home
py proj.py logs.csv "Player Name" Opponent --away --b2b --minutes 30-36
py proj.py logs.csv "Player Name" Opponent --home --usage 29
"""
import argparse

import pandas as pd

from nba_projections import project

STATS = ["points", "rebounds", "assists", "threes"]
WEIGHTS = {5: 0.10, 10: 0.20, 15: 0.30, 30: 0.40}
SHRINK = 0.5        # keep half of the defense gap from average
PACE_GAMES = 10     # team games used for tonight's expected pace


def team_games(df):
    """One row per team per game: pace, team totals, rest."""
    t = df.groupby(["game_id", "team", "opponent", "date"], as_index=False)[
        ["fga", "fta", "oreb", "turnovers", "minutes"]].sum()
    t["poss"] = t.fga + 0.44 * t.fta - t.oreb + t.turnovers
    t["used"] = t.fga + 0.44 * t.fta + t.turnovers
    both = t.groupby("game_id")
    t["pace"] = both.poss.transform("mean") * 48 / (both.minutes.transform("mean") / 5)
    t = t.sort_values(["team", "date"])
    t["b2b"] = t.groupby("team").date.diff().dt.days == 1
    return t


def defense_ratio(df, tg, opp, position, stat, window):
    """Opponent's allowance to the position vs average, with pace taken out."""
    g = df[df.position == position].groupby(["opponent", "date"])[stat].sum().reset_index()
    last = g.sort_values("date").groupby("opponent").tail(window)
    if opp not in set(last.opponent):
        return 1.0
    allowed = last[last.opponent == opp][stat].mean() / last[stat].mean()
    recent = tg.sort_values("date").groupby("team").tail(window)
    pace = recent[recent.team == opp].pace.mean() / recent.pace.mean()
    return allowed / pace


def league_split(df, stat, column):
    """League-wide effect of a yes/no situation, against each player's own rate."""
    totals = df.groupby("player")[[stat, "minutes"]].transform("sum")
    expected = df.minutes * totals[stat] / totals.minutes
    return df.groupby(column)[stat].sum() / expected.groupby(df[column]).sum()


def minute_values(text):
    if text is None:
        return [None]
    parts = [float(x) for x in text.split("-")]
    lo, hi = min(parts), max(parts)
    return [lo + i for i in range(int(hi - lo) + 1)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("player")
    ap.add_argument("opponent")
    ap.add_argument("--minutes", help="34 or a range like 30-36")
    ap.add_argument("--home", action="store_true")
    ap.add_argument("--away", action="store_true")
    ap.add_argument("--b2b", action="store_true", help="second night of a back-to-back")
    ap.add_argument("--usage", type=float, help="your expected usage rate, e.g. 29")
    a = ap.parse_args()

    df = pd.read_csv(a.csv, parse_dates=["date"])
    if "fga" not in df.columns:
        print("Run the new convert_logs.py first, then try again.")
        return
    mine = df[df.player.str.lower() == a.player.lower()].sort_values("date")
    if mine.empty:
        print("Player not found")
        return
    teams = {t.lower(): t for t in df.opponent.dropna().unique()}
    opp = teams.get(a.opponent.lower())
    if not opp:
        print("Opponent not found. Teams:", ", ".join(sorted(teams.values())))
        return
    team, position = mine.team.iloc[-1], mine.position.iloc[-1]

    tg = team_games(df)
    df = df.merge(tg[["game_id", "team", "b2b", "pace", "used", "minutes"]].rename(
        columns={"minutes": "team_minutes", "used": "team_used"}), on=["game_id", "team"], how="left")
    mine = df[df.player.str.lower() == a.player.lower()].sort_values("date")

    recent = tg.sort_values("date").groupby("team").tail(PACE_GAMES).groupby("team").pace.mean()
    expected_pace = recent[team] + recent[opp] - recent.mean()
    pace_factor = expected_pace / mine.pace.mean()

    def usage(g):
        used = g.fga + 0.44 * g.fta + g.turnovers
        return 100 * (used * g.team_minutes / 5).sum() / (g.minutes * g.team_used).sum()

    season_usage, recent_usage = usage(mine), usage(mine.tail(10))

    results, notes, mins = {}, {}, minute_values(a.minutes)
    for stat in STATS:
        ratio = sum(w * defense_ratio(df, tg, opp, position, stat, n) for n, w in WEIGHTS.items())
        factors = {"defense": 1 + SHRINK * (ratio - 1), "pace": pace_factor}

        # rest and venue: tonight's league effect vs the mix in this player's past games
        for name, column, tonight in [
                ("rest", "b2b", a.b2b),
                ("venue", "home", 1 if a.home else 0 if a.away else None)]:
            if tonight is None:
                factors[name] = 1.0
                continue
            effect = league_split(df, stat, column)
            usual = mine[column].map(effect).mean()
            factors[name] = effect.get(tonight, usual) / usual

        factors["usage"] = a.usage / season_usage if a.usage and stat in ("points", "threes") else 1.0

        total = 1.0
        for f in factors.values():
            total *= f
        runs = [project(mine, stat, m, total) for m in mins]
        results[stat] = sum(r[0] for r in runs) / len(runs)
        used_minutes = sum(r[2] for r in runs) / len(runs)
        notes[stat] = factors

    print(f"\n{a.player} ({team}, {position}) vs {opp}, {used_minutes:.1f} minutes")
    print(f"Expected pace {expected_pace:.1f} (his games averaged {mine.pace.mean():.1f})")
    print(f"Usage: season {season_usage:.1f}%, last 10 games {recent_usage:.1f}%")
    print("-" * 56)
    print(f"{'':<12}" + "".join(f"{s:>11}" for s in STATS))
    print(f"{'PROJECTION':<12}" + "".join(f"{results[s]:>11.1f}" for s in STATS))
    print("-" * 56)
    for name in ["defense", "pace", "rest", "venue", "usage"]:
        print(f"{name:<12}" + "".join(f"{(notes[s][name] - 1):>+11.1%}" for s in STATS))


if __name__ == "__main__":
    main()