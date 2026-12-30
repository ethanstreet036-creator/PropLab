from collections import Counter
from pbpstats.client import Client
from pbpstats.resources.enhanced_pbp import FieldGoal

settings = {
    "Possessions": {"source": "web", "data_provider": "live"},
}
client = Client(settings)
game = client.Game("0022600001")

shots = Counter()
made = Counter()
assisted = Counter()
for possession in game.possessions.items:
    for event in possession.events:
        if isinstance(event, FieldGoal):
            key = (event.team_id, event.shot_type)
            shots[key] += 1
            if event.is_made:
                made[key] += 1
            if event.is_assisted:
                assisted[key] += 1

for key in sorted(shots):
    print(key[0], key[1], "shots:", shots[key], "made:", made[key], "assisted:", assisted[key])