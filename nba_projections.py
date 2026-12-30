"""NBA player projections from a game-log CSV.

CSV columns: date,player,opponent,minutes,points,rebounds,assists,threes
Usage: python nba_projections.py logs.csv "Player Name" points 24.5 [--minutes 34] [--matchup 1.03]
"""
import argparse
import math

import pandas as pd

STATS = ["points", "rebounds", "assists", "threes"]


def project(games, stat, minutes=None, matchup=1.0):
    games = games[games.minutes > 0].sort_values("date")
    if len(games) < 5:
        raise ValueError("Need at least 5 games for this player")
    recent = games.ewm(halflife=5)[["minutes", stat]].mean().iloc[-1]
    if minutes is None:
        minutes = recent.minutes
    season_rate = games[stat].sum() / games.minutes.sum()
    recent_rate = recent[stat] / recent.minutes
    rate = 0.6 * season_rate + 0.4 * recent_rate
    mean = minutes * rate * matchup
    # Spread of past results around what the season rate predicts for those minutes
    variance = ((games[stat] - games.minutes * season_rate) ** 2).sum() / (len(games) - 1)
    return mean, max(variance, mean), minutes


def probabilities(mean, variance, line):
    """Over/under/push using a negative binomial (Poisson if no extra spread)."""
    if mean <= 0:
        return 0.0, float(line > 0), float(line == 0)
    over = under = push = 0.0
    r = mean ** 2 / (variance - mean) if variance > mean * 1.0001 else None
    for k in range(200):
        if r is None:
            logp = k * math.log(mean) - mean - math.lgamma(k + 1)
        else:
            logp = (math.lgamma(k + r) - math.lgamma(r) - math.lgamma(k + 1)
                    + r * math.log(r / (r + mean)) + k * math.log(mean / (r + mean)))
        p = math.exp(logp)
        if k > line:
            over += p
        elif k < line:
            under += p
        else:
            push += p
    return over, under, push


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("player")
    ap.add_argument("stat", choices=STATS)
    ap.add_argument("line", type=float)
    ap.add_argument("--minutes", type=float, help="your expected minutes")
    ap.add_argument("--matchup", type=float, default=1.0, help="1.05 = 5%% easier than average")
    a = ap.parse_args()

    df = pd.read_csv(a.csv, parse_dates=["date"])
    games = df[df.player.str.lower() == a.player.lower()]
    mean, var, mins = project(games, a.stat, a.minutes, a.matchup)
    over, under, push = probabilities(mean, var, a.line)
    print(f"{a.player}: {mean:.1f} {a.stat} in {mins:.1f} min")
    print(f"Over {a.line}: {over:.1%} | Under: {under:.1%} | Push: {push:.1%}")


if __name__ == "__main__":
    main()