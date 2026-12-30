import sys
import pandas as pd

names = "ATL BOS CLE NOP CHI DAL DEN GSW HOU LAC LAL MIA MIL MIN BKN NYK ORL IND PHI PHX POR SAC SAS OKC TOR UTA MEM WAS DET CHA".split()
teams = {1610612737 + i: name for i, name in enumerate(names)}

zone = sys.argv[1]
table = pd.read_csv("zones.csv")
games = table.groupby("opponent_id")["game_id"].nunique()
rows = table[table["zone"] == zone]
allowed = rows.groupby("opponent_id")[["shots", "made", "assisted"]].sum()
allowed = allowed.div(games, axis=0).round(1)
allowed["rank"] = allowed["shots"].rank(method="min").astype(int)
allowed.index = allowed.index.map(teams)
allowed.index.name = "team"
print(allowed.sort_values("rank"))
