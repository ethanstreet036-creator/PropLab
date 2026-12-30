"""Sum your games folder into one small file, playerstats.csv. Keep next to logs.csv.

py export.py
"""
import json
import os

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ZONES = ["AtRim", "ShortMidRange", "LongMidRange", "Corner3", "Arc3"]


def find_games():
    for folder, _, files in os.walk(HERE):
        if os.path.basename(folder) == "games" and any(f.endswith(".json") for f in files):
            return folder
    raise SystemExit("No games folder found.")


def zone_of(play):
    x, y = play.get("xLegacy"), play.get("yLegacy")
    if x is None or y is None:
        return None
    if play["actionType"] == "3pt":
        return "Corner3" if y <= 87 else "Arc3"
    feet = (x * x + y * y) ** 0.5 / 10
    return "AtRim" if feet < 4 else "ShortMidRange" if feet < 14 else "LongMidRange"


def main():
    folder = find_games()
    rows, skipped = {}, 0

    def row(game, player, team):
        if (game, player) not in rows:
            rows[(game, player)] = {"game_id": game, "player_id": player, "team_id": team}
        return rows[(game, player)]

    def add(r, key, amount=1):
        r[key] = r.get(key, 0) + amount

    files = [f for f in os.listdir(folder) if f.endswith(".json") and f[:-5].isdigit()]
    for name in files:
        try:
            with open(os.path.join(folder, name), encoding="utf-8") as f:
                plays = json.load(f)["game"]["actions"]
        except (ValueError, KeyError):
            skipped += 1
            continue
        game = int(name[:-5])
        for p in plays:
            kind, player, team = p.get("actionType"), p.get("personId"), p.get("teamId")
            if kind not in ("2pt", "3pt", "freethrow", "rebound") or not player or not team:
                continue
            r = row(game, player, team)
            if kind == "rebound":
                sub = str(p.get("subType", "")).lower()
                if sub in ("offensive", "defensive"):
                    add(r, sub[:3] + "_reb")
                continue
            made = p.get("shotResult") == "Made"
            points = (1 if kind == "freethrow" else int(kind[0])) if made else 0
            tags = p.get("qualifiers") or []
            for tag in ("pointsinthepaint", "fastbreak", "2ndchance", "fromturnover"):
                if tag in tags:
                    add(r, "pts_" + tag, points)
            if kind == "freethrow":
                add(r, "fta")
                add(r, "ftm", int(made))
                continue
            # shot type, from the description of the shot
            style = str(p.get("descriptor", "")).lower().replace("-", "").replace(" ", "")
            shape = str(p.get("subType", "")).lower().replace("-", "").replace(" ", "")
            for label, found in (("pullup", "pullup" in style), ("stepback", "stepback" in style),
                                 ("driving", "driving" in style), ("cutting", "cutting" in style),
                                 ("fadeaway", "fadeaway" in style), ("floating", "floating" in style),
                                 ("running", "running" in style), ("layup", shape == "layup"),
                                 ("dunk", shape == "dunk"), ("hook", shape == "hook"),
                                 ("jumpshot", shape == "jumpshot")):
                if found:
                    add(r, "att_" + label)
                    add(r, "pts_" + label, points)
            zone = zone_of(p)
            if zone:
                add(r, "shots_" + zone)
                add(r, "made_" + zone, int(made))
                passer = p.get("assistPersonId")
                if made and passer:  # where this player's assists come from
                    add(row(game, passer, team), "ast_" + zone)

    table = pd.DataFrame(list(rows.values()))
    ids = ["game_id", "player_id", "team_id"]
    table = table.fillna(0).astype(int)
    table = table[ids + sorted(c for c in table.columns if c not in ids)]
    out = os.path.join(HERE, "playerstats.csv")
    table.to_csv(out, index=False)
    print(f"Saved playerstats.csv: {len(files) - skipped} games, {len(table)} rows, "
          f"{os.path.getsize(out) // 1024} KB")
    if skipped:
        print(f"Skipped {skipped} unreadable files.")


if __name__ == "__main__":
    main()
