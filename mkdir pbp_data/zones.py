import json
import os
import sys
import time
import pandas as pd
import requests

last = int(sys.argv[1])
os.makedirs("games", exist_ok=True)
rows = []
skipped = 0

for number in range(1, last + 1):
    game_id = f"00226{number:05d}"
    path = f"games/{game_id}.json"
    if not os.path.exists(path):
        url = f"https://nba-prod-us-east-1-mediaops-stats.s3.amazonaws.com/NBA/liveData/playbyplay/playbyplay_{game_id}.json"
        response = requests.get(url, timeout=30)
        time.sleep(0.5)
        if response.status_code != 200:
            skipped += 1
            continue
        with open(path, "w") as file:
            json.dump(response.json(), file)
        print("downloaded", game_id)

    with open(path) as file:
        plays = json.load(file)["game"]["actions"]

    date = (pd.to_datetime(plays[0]["timeActual"]) - pd.Timedelta(hours=8)).date()
    shots = [p for p in plays if p["actionType"] in ("2pt", "3pt")]
    teams = {p["teamId"] for p in shots}

    for p in shots:
        x, y = p.get("xLegacy"), p.get("yLegacy")
        if x is None or y is None:
            zone = "Unknown"
        elif p["actionType"] == "3pt":
            zone = "Corner3" if y <= 87 else "Arc3"
        else:
            feet = (x * x + y * y) ** 0.5 / 10
            zone = "AtRim" if feet < 4 else "ShortMidRange" if feet < 14 else "LongMidRange"
        made = p["shotResult"] == "Made"
        rows.append({
            "date": date,
            "game_id": game_id,
            "team_id": p["teamId"],
            "opponent_id": (teams - {p["teamId"]}).pop(),
            "zone": zone,
            "shots": 1,
            "made": int(made),
            "assisted": int(made and bool(p.get("assistPersonId"))),
        })

if not rows:
    sys.exit("No games found")

table = pd.DataFrame(rows)
table = table.groupby(["date", "game_id", "team_id", "opponent_id", "zone"], as_index=False).sum()
table.to_csv("zones.csv", index=False)
print("games saved:", table["game_id"].nunique(), "| numbers skipped:", skipped)