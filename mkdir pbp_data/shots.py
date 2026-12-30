import sys
from collections import Counter
import requests

game_id = sys.argv[1]
url = f"https://nba-prod-us-east-1-mediaops-stats.s3.amazonaws.com/NBA/liveData/playbyplay/playbyplay_{game_id}.json"
response = requests.get(url, timeout=30)
response.raise_for_status()

shots, made, assisted = Counter(), Counter(), Counter()

for play in response.json()["game"]["actions"]:
    if play["actionType"] not in ("2pt", "3pt"):
        continue
    x, y = play.get("xLegacy"), play.get("yLegacy")
    if x is None or y is None:
        zone = "Unknown"
    elif play["actionType"] == "3pt":
        zone = "Corner3" if y <= 87 else "Arc3"
    else:
        feet = (x * x + y * y) ** 0.5 / 10
        zone = "AtRim" if feet < 4 else "ShortMidRange" if feet < 14 else "LongMidRange"
    key = (play["teamId"], zone)
    shots[key] += 1
    if play["shotResult"] == "Made":
        made[key] += 1
        if play.get("assistPersonId"):
            assisted[key] += 1

for key in sorted(shots):
    print(key[0], key[1], "shots:", shots[key], "made:", made[key], "assisted:", assisted[key])