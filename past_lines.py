"""Test the projections against real closing lines from past games (DunkAPI free plan).

Put your key in dunk_key.txt, then:  py past_lines.py
Each game costs up to 20 of your 500 free credits, so it takes the 24 latest games.
Lines are saved in closing_lines.csv and never paid for twice.
"""
import os
import sys
import unicodedata
import re
import warnings

import numpy as np
import pandas as pd
import requests

import model
import zonematch
from nba_projections import probabilities

warnings.filterwarnings("ignore")
HERE = os.path.dirname(os.path.abspath(__file__))
URL = "https://mcp.dunkapi.com/v1/"
SAVED = os.path.join(HERE, "closing_lines.csv")
MARKETS = {"player_points": "points", "player_rebounds": "rebounds",
           "player_assists": "assists", "player_threes": "threes"}
GAMES = 24


def plain(name):
    text = unicodedata.normalize("NFKD", str(name)).encode("ascii", "ignore").decode().lower()
    words = re.sub(r"[^a-z ]", "", text.replace("-", " ")).split()
    return " ".join(w for w in words if w not in ("jr", "sr", "ii", "iii", "iv"))


def decimal(american):
    try:
        a = float(american)
    except (TypeError, ValueError):
        return np.nan
    return 1 + (a / 100 if a > 0 else 100 / -a) if a else np.nan


def call(tool, body, key):
    r = requests.post(URL + tool, json=body, headers={"x-api-key": key}, timeout=60)
    if r.status_code != 200:
        raise RuntimeError(f"DunkAPI said {r.status_code}: {r.text[:300]}")
    reply = r.json()
    return reply.get("data", reply)


def download(last_day):
    have = pd.read_csv(SAVED, dtype={"game_id": str}) if os.path.exists(SAVED) else pd.DataFrame()
    path = os.path.join(HERE, "dunk_key.txt")
    if not os.path.exists(path):
        if len(have):
            return have
        sys.exit("No key yet. Put your DunkAPI key in dunk_key.txt in this folder.")
    with open(path, encoding="utf-8-sig") as f:
        key = f.read().strip()
    done = set(have.game_id) if len(have) else set()
    if len(done) >= GAMES:
        return have
    try:
        games = call("list_games", {"from": str((last_day - pd.Timedelta(days=12)).date()),
                                    "to": str(last_day.date()), "limit": 200}, key)["games"]
        games = sorted((g for g in games if (g.get("home") or {}).get("score")), key=lambda g: g["date"], reverse=True)
        for g in games[:GAMES]:
            game_id = str(g["game_id"])
            if game_id in done:
                continue
            reply = call("get_player_props", {"game_id": game_id, "bookmaker": "draftkings", "limit": 2000}, key)
            rows = pd.DataFrame(reply.get("props") or [])
            print(f"  {g['date'][:10]}  {g['away']['abbrev']} at {g['home']['abbrev']}: {len(rows)} lines")
            if rows.empty:
                continue
            rows = rows.assign(game_id=game_id, game_date=str(g["date"])[:10])
            have = pd.concat([have, rows], ignore_index=True)
            have.to_csv(SAVED, index=False)  # saved as it goes
    except Exception as e:
        print("Stopped downloading:", e)
    return have


def zones_file():
    for folder, _, files in os.walk(HERE):
        if "zones.csv" in files:
            return os.path.join(folder, "zones.csv")


def main():
    raw = pd.read_csv(os.path.join(HERE, "logs.csv"), parse_dates=["date"])
    book = download(raw.date.max())
    if book.empty:
        sys.exit("No past lines to test.")
    book = book[book.market.isin(MARKETS)].copy()
    book["stat"] = book.market.map(MARKETS)
    book["date"] = pd.to_datetime(book.game_date.astype(str).str[:10])
    book = book.drop_duplicates(["date", "player_name", "stat"], keep="last")
    first = book.date.min()

    print("\nTraining the model on games before", first.date(), "only...")
    path = zones_file()
    zones = pd.read_csv(path, parse_dates=["date"]) if path else None
    weights = model.fit(raw[raw.date < first], zones[zones.date < first] if zones is not None else None)
    if zones is not None:
        weights["zones"] = zones  # each game still only sees earlier ones
    p = model.features(raw, zones=weights.get("zones"))
    p = p[(p.date >= first) & (p.n_prior >= 5)]
    index = {(plain(r.player), r.date): i for i, r in zip(p.index, p[["player", "date"]].itertuples(index=False))}

    cache, rows = {}, []
    matchups, shots, people = {}, None, None
    folder = os.path.join(os.path.dirname(path), "games") if path else ""
    if os.path.isdir(folder) and os.path.exists(os.path.join(HERE, "Players.csv")):
        shots = zonematch.read_shots(folder)
        people = pd.read_csv(os.path.join(HERE, "Players.csv"), usecols=["personId", "firstName", "lastName"])
    now = raw[raw.date.dt.year - (raw.date.dt.month < 8) == first.year - (first.month < 8)]
    for r in book.itertuples():
        i = index.get((plain(r.player_name), r.date))
        if i is None:
            continue  # did not play, so the bet would be void
        if i not in cache:
            cache[i] = model.numbers(p.loc[[i]], weights)[1]
        game = p.loc[i]
        mean, var = cache[i][r.stat]
        earlier = now[(now.date < r.date) & (now.position == game.position)]
        allowed = earlier.groupby(["opponent", "date"])[r.stat].sum().groupby("opponent").mean()
        rank = allowed.rank(method="min").get(game.opponent)
        factor = 1.0
        if rank is not None:
            factor = 1 + 0.08 * (min(max((rank - 20) / 10, 0), 1) - min(max((11 - rank) / 10, 0), 1))
        mean, var = mean * factor, var * factor
        plain_over, plain_under, _ = probabilities(mean, var, float(r.line))
        if shots is not None:  # shot zone boost, using only games before this one
            if r.date not in matchups:
                matchups[r.date] = zonematch.Matchup(shots, raw, people, before=r.date)
            boost = matchups[r.date].factor(game.player, game.opponent, r.stat)
            mean, var = mean * boost, var * boost
        over, under, _ = probabilities(mean, var, float(r.line))
        side = "Over" if over >= under else "Under"
        actual = game[r.stat]
        if actual == r.line:
            continue
        went = "Over" if actual > r.line else "Under"
        price = decimal(r.over_odds if side == "Over" else r.under_odds)
        rows.append({"date": r.date.date(), "player": r.player_name, "stat": r.stat, "line": r.line,
                     "projected": round(mean, 2), "pick": side, "chance": round(100 * max(over, under), 1),
                     "actual": actual, "right": side == went, "went": went,
                     "right_without_zones": ("Over" if plain_over >= plain_under else "Under") == went,
                     "profit": (price - 1 if side == went else -1) if price == price else np.nan})

    t = pd.DataFrame(rows)
    if t.empty:
        sys.exit("None of the lines matched your logs.")
    t.to_csv(os.path.join(HERE, "past_results.csv"), index=False)
    print(f"\n{len(t)} real lines from {t.date.nunique()} days")
    print(f"Picks right: {t.right.mean():.1%}   (about 53-54% is needed to break even)")
    if shots is not None:
        print(f"With shot zone boost: {t.right.mean():.1%}   without it: {t.right_without_zones.mean():.1%}")
    print(f"Profit with 1 unit on every pick: {t.profit.sum():+.1f} units")
    for side in ("Over", "Under"):
        part = t[t.pick == side]
        if len(part):
            print(f"  {side} picks: {len(part)}, right {part.right.mean():.1%}")
    print(f"Lines that actually finished under: {(t.went == 'Under').mean():.1%}")
    print(f"Projection minus line (below 0 = model sits low): {(t.projected - t.line).mean():+.2f}")
    print(f"Real result minus projection (above 0 = model sits low): {(t.actual - t.projected).mean():+.2f}")
    print("\nBy how sure the model was:")
    for lo, hi in ((50, 55), (55, 60), (60, 70), (70, 101)):
        part = t[(t.chance >= lo) & (t.chance < hi)]
        if len(part):
            print(f"  {lo}-{min(hi, 100)}%: {len(part)} picks, right {part.right.mean():.1%}")
    print("\nBy stat:")
    for stat, part in t.groupby("stat"):
        print(f"  {stat}: {len(part)} picks, right {part.right.mean():.1%}")
    print("\nNote: this assumes you knew who was out, so real results would be a bit worse.")


if __name__ == "__main__":
    main()
