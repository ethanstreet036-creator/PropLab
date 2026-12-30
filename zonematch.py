"""Shot-zone matchup: where a player gets his points and assists, against what the opponent allows there.

Each zone is weighted by the share of his points (or assists) that come from it, so a zone that gives him
32% of his assists counts far more than one that gives him 4%. The opponent's figure is the average of
their last 5, 10, 15 and 30 games and the season, compared with the league average.
"""
import json
import os

import numpy as np
import pandas as pd

ZONES = {"AtRim": "at rim", "ShortMidRange": "short mid-range", "LongMidRange": "long mid-range",
         "Corner3": "corner three", "Arc3": "above the break three"}
TEAMS = ["Hawks", "Celtics", "Cavaliers", "Pelicans", "Bulls", "Mavericks", "Nuggets", "Warriors",
         "Rockets", "Clippers", "Lakers", "Heat", "Bucks", "Timberwolves", "Nets", "Knicks", "Magic",
         "Pacers", "76ers", "Suns", "Trail Blazers", "Kings", "Spurs", "Thunder", "Raptors", "Jazz",
         "Grizzlies", "Wizards", "Pistons", "Hornets"]  # in NBA team id order
WINDOWS = (5, 10, 15, 30, 0)  # 0 = whole season
STRENGTH = 1.0   # the whole weighted difference is passed on to the projection
CAP = 0.10       # never moves a projection more than 10% either way
STATS = ("points", "threes", "assists")


def read_shots(folder):
    """Every made shot in the game files: who scored it, who assisted, which zone."""
    rows = []
    for name in sorted(os.listdir(folder)):
        if not (name.endswith(".json") and name[:-5].isdigit()):
            continue
        try:
            with open(os.path.join(folder, name), encoding="utf-8") as f:
                plays = json.load(f)["game"]["actions"]
        except (OSError, ValueError, KeyError):
            continue
        teams = {p.get("teamId") for p in plays if p.get("actionType") in ("2pt", "3pt")}
        if len(teams) != 2:
            continue
        for p in plays:
            x, y = p.get("xLegacy"), p.get("yLegacy")
            if p.get("actionType") not in ("2pt", "3pt") or p.get("shotResult") != "Made" or x is None or y is None:
                continue
            if p["actionType"] == "3pt":
                zone = "Corner3" if y <= 87 else "Arc3"
            else:
                feet = (x * x + y * y) ** 0.5 / 10
                zone = "AtRim" if feet < 4 else "ShortMidRange" if feet < 14 else "LongMidRange"
            other = next(t for t in teams if t != p.get("teamId"))
            rows.append((int(name[:-5]), other, p.get("personId"), p.get("assistPersonId"), zone))
    return pd.DataFrame(rows, columns=["game_id", "defense_id", "player_id", "assist_id", "zone"])


class Matchup:
    """shots from read_shots, logs = the game logs (for dates), players = Players.csv."""

    def __init__(self, shots, logs, players, before=None):
        dates = logs.drop_duplicates("game_id").set_index("game_id").date
        shots = shots.assign(date=shots.game_id.map(dates)).dropna(subset=["date"])
        if before is not None:
            shots = shots[shots.date < before]
        if len(shots):  # this season only
            last = shots.date.max()
            start = pd.Timestamp(year=last.year - (last.month < 8), month=8, day=1)
            shots = shots[shots.date >= start]
        names = (players.firstName.fillna("") + " " + players.lastName.fillna("")).str.strip()
        ids = dict(zip(players.personId, names))
        three = shots.zone.isin(["Corner3", "Arc3"])
        value = np.where(three, 3, 2)
        scorer, passer = shots.player_id.map(ids), shots.assist_id.map(ids)
        # where each player's points, threes and assists come from
        self.counts = {
            "points": self._table(scorer, shots.zone, value),
            "threes": self._table(scorer[three], shots.zone[three], np.ones(int(three.sum()))),
            "assists": self._table(passer, shots.zone, np.ones(len(shots))),
        }
        # what each defense allows there, against the league, averaged over the windows
        opponent = shots.defense_id.map({1610612737 + i: n for i, n in enumerate(TEAMS)})
        self.ratios, self.ranks = {}, {}
        for kind, mask in [("made", pd.Series(True, index=shots.index)), ("assisted", shots.assist_id.notna())]:
            games = pd.DataFrame({"opponent": opponent, "date": shots.date, "game_id": shots.game_id}).drop_duplicates()
            part = pd.DataFrame({"opponent": opponent[mask], "game_id": shots.game_id[mask], "zone": shots.zone[mask]})
            per = part.groupby(["opponent", "game_id", "zone"]).size().unstack("zone", fill_value=0)
            table = games.sort_values("date").join(per, on=["opponent", "game_id"])
            for zone in ZONES:
                if zone not in table:
                    table[zone] = 0.0
            table[list(ZONES)] = table[list(ZONES)].fillna(0)
            ratios = []
            for n in WINDOWS:
                recent = table.groupby("opponent").tail(n) if n else table
                mean = recent.groupby("opponent")[list(ZONES)].mean()
                ratios.append(mean / table[list(ZONES)].mean().replace(0, np.nan))
            games_played = table.groupby("opponent").size()
            ratio = sum(ratios) / len(ratios) if ratios else pd.DataFrame(columns=list(ZONES))
            ratio = ratio[games_played.reindex(ratio.index) >= 5].fillna(1.0)
            self.ratios[kind] = ratio
            self.ranks[kind] = ratio.rank(ascending=False, method="min")  # 1 = softest

    @staticmethod
    def _table(names, zones, weights):
        t = pd.DataFrame({"name": names.to_numpy(), "zone": zones.to_numpy(), "w": weights}).dropna(subset=["name"])
        if t.empty:
            return {}
        t = t.groupby(["name", "zone"]).w.sum().unstack(fill_value=0).reindex(columns=list(ZONES), fill_value=0)
        return {name: row for name, row in zip(t.index, t.to_numpy(dtype=float))}

    def shares(self, player, stat):
        """(share of his points/threes/assists from each zone, how many that is based on)."""
        row = self.counts.get(stat, {}).get(player)
        if row is None or row.sum() <= 0:
            return None, 0.0
        return pd.Series(row / row.sum(), index=list(ZONES)), float(row.sum())

    def breakdown(self, player, opp, stat):
        """One row per zone he uses: his share, the opponent's figure against the league and rank."""
        share, total = self.shares(player, stat)
        kind = "assisted" if stat == "assists" else "made"
        if share is None or opp not in self.ratios[kind].index:
            return None, 0.0
        return pd.DataFrame({"share": share, "ratio": self.ratios[kind].loc[opp],
                             "rank": self.ranks[kind].loc[opp]}), total

    def factor(self, player, opp, stat):
        """What to multiply the projection by. 1 = no change."""
        if stat not in STATS:
            return 1.0
        t, total = self.breakdown(player, opp, stat)
        if t is None:
            return 1.0
        edge = float((t.share * (t.ratio - 1)).sum())  # weighted by where he gets them
        small = {"points": 60, "threes": 15, "assists": 25}[stat]  # little to go on = smaller move
        return 1 + min(max(edge * STRENGTH * total / (total + small), -CAP), CAP)
