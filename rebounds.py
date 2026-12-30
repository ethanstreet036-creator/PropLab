import time
import requests
import pandas as pd

BASE = “https://api.pbpstats.com”
HEADERS = {“User-Agent”: “Mozilla/5.0”}

def get_totals(kind, season=“2026-27”, season_type=“Regular Season”):
    params = {“Season”: season, “SeasonType”: season_type, “Type”: kind}
    r = requests.get(BASE + “/get-totals/nba”, params=params,
                     headers=HEADERS, timeout=30)
    r.raise_for_status()
    return pd.DataFrame(r.json().get(“multi_row_table_data”, []))

def keep(df, words):
    id_cols = [c for c in df.columns if c in (“Name”, “TeamAbbreviation”, “TeamId”)]
    hits = [c for c in df.columns
            if any(w in c.lower() for w in words)]
    return df[id_cols + hits]

reb_words = [“reb”, “arc3”, “corner3”, “atrim”, “shortmidrange”, “longmidrange”]

opp = get_totals(“Opponent”)
time.sleep(2)
team = get_totals(“Team”)

keep(opp, reb_words).to_csv(“opp_rebounds_by_zone.csv”, index=False)
keep(team, reb_words).to_csv(“team_rebounds_by_zone.csv”, index=False)

print(list(keep(opp, reb_words).columns))