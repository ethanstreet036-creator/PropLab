"""Local NBA site. Keep this file next to your scripts and logs.csv.

Run:  py -m streamlit run app.py
"""
import base64
import contextlib
import io
import html
import itertools
import re
import unicodedata
import json
import os
import sys

import altair as alt
import numpy as np
import pandas as pd
import requests
import streamlit as st
import gamepack
import lineups
import scores
import synergy
import zonematch

from defense import COLUMNS, STATS, cut
from nba_projections import probabilities

HERE = os.path.dirname(os.path.abspath(__file__))
CSV = os.path.join(HERE, "logs.csv")


@st.cache_resource(show_spinner="Unpacking the games...")
def unpack_games(changed):
    return gamepack.unpack(HERE)


# online, the games arrive packed up; on your PC there is nothing to unpack
_packs = os.path.join(HERE, gamepack.PACKS)
if os.path.isdir(_packs):
    unpack_games(tuple(sorted((f.name, f.stat().st_size) for f in os.scandir(_packs))))

st.set_page_config(page_title="NBA Props", page_icon="🏀", layout="wide")

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Barlow+Condensed:wght@600;700;800&family=Inter:wght@400;500;600;800&display=swap');
.stApp {background: #0a0a0a;}
.stApp, .stApp p, .stApp label, .stApp input, .stApp button {font-family: 'Inter', 'Segoe UI', sans-serif;}
.stApp h1, .stApp h2, .stApp h3, .stApp h4 {
    font-family: 'Inter', 'Segoe UI', sans-serif; font-weight: 700; letter-spacing: -0.2px;
    padding: 2px 0; margin-bottom: 6px;
}
.block-container {padding: 1.2rem 1.6rem 3rem 1.6rem; max-width: 100%;}
header[data-testid="stHeader"] {background: transparent; height: 0;}
[data-testid="stToolbarActions"], .stAppDeployButton, [data-testid="stMainMenu"] {display: none;}
/* a wide scroll bar that is easy to see and grab */
::-webkit-scrollbar {width: 16px; height: 14px;}
::-webkit-scrollbar-track {background: #121314;}
::-webkit-scrollbar-thumb {background: #555b68; border-radius: 8px; border: 3px solid #121314;}
::-webkit-scrollbar-thumb:hover {background: #8b919e;}
/* the filter groups: flat rows with + and - */
.st-key-side_filters div[data-testid="stExpander"] details {border: none; border-bottom: 1px solid #2a2c30; border-radius: 0; background: transparent;}
.st-key-side_filters summary [data-testid="stIconMaterial"] {display: none;}
.st-key-side_filters summary > span {width: 100%;}
.st-key-side_filters summary::after {content: "+"; margin-left: auto; font-size: 1.3rem; color: #9aa0ad;}
.st-key-side_filters details[open] > summary::after {content: "−";}
.st-key-side_filters summary p {font-weight: 700;}
/* lineups: a player and his On / Off buttons stay on one line, even on a phone */
.st-key-lineup_rows [data-testid="stHorizontalBlock"] {flex-wrap: nowrap !important; gap: 0.4rem;}
.st-key-lineup_rows [data-testid="stColumn"] {min-width: 0 !important;}
.st-key-lineup_rows [data-testid="stColumn"]:last-child [data-testid="stButtonGroup"] div {flex-wrap: nowrap !important;}
.st-key-lineup_rows [data-testid="stColumn"]:last-child button {padding: 2px 8px; min-height: 2.1rem;}
.st-key-lineup_rows button[aria-checked="true"]:first-child {background: #15803d !important; color: #fff !important;}
.st-key-lineup_rows button[aria-checked="true"]:last-child {background: #dc2626 !important; color: #fff !important;}
/* every boxed section */
[class*="st-key-box_"], div[data-testid="stExpander"], div[data-testid="stDataFrame"] {border-radius: 16px;}
[class*="st-key-box_"] {
    background: #161719; border: 1px solid #222427 !important; padding: 14px 18px !important;
}
div[data-testid="stExpander"] {border: 1px solid #2a2c30; background: #121314;}
div[data-testid="stMetric"] {
    background: #161719; border: 1px solid #222427; border-radius: 12px; padding: 12px 16px;
}
div[data-testid="stMetricValue"] {font-family: 'Barlow Condensed', sans-serif; font-size: 2rem; font-weight: 700;}
.stApp [data-testid="stVerticalBlock"] {gap: 0.6rem;}
button[data-baseweb="tab"] p, [role="tab"] p {font-size: 1rem; font-weight: 700;}
/* show every player button, never scroll sideways */
[data-testid="stButtonGroup"] div {flex-wrap: wrap !important; row-gap: 6px;}
.st-key-side_pick [data-testid="stButtonGroup"] div {flex-direction: column; align-items: stretch; width: 100%;}
.st-key-side_pick [data-testid="stButtonGroup"] button {width: 100%; justify-content: flex-start;}
section[data-testid="stSidebar"] {background: #121314; border-right: 1px solid #222427;}
section[data-testid="stSidebar"] div[role="radiogroup"] p {font-size: 1.1rem; font-weight: 600;}
section[data-testid="stSidebar"] div[role="radiogroup"] label {
    padding: 9px 12px; margin-bottom: 2px; width: 100%; background: transparent;
    border: 1px solid transparent; border-radius: 10px;
}
section[data-testid="stSidebar"] div[role="radiogroup"] label:has(input:checked) {
    background: #232427;
}
section[data-testid="stSidebar"] [data-testid="stElementContainer"]:has([role="radiogroup"]),
section[data-testid="stSidebar"] [data-testid="stRadio"], section[data-testid="stSidebar"] div[role="radiogroup"] {width: 100% !important;}
section[data-testid="stSidebar"] div[role="radiogroup"] > * {width: 100%;}
section[data-testid="stSidebar"] [data-testid="stRadioOption"] > div > div:not([data-testid="stMarkdownContainer"]) {display: none;}
.st-key-side_pick button, .st-key-side_pick button * {justify-content: flex-start !important; text-align: left;}
.st-key-side_pick button p {font-size: 0.9rem; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 215px;}
section[data-testid="stSidebar"] div[role="radiogroup"] label:hover {background: #1c1d20;}
section[data-testid="stSidebar"] [data-testid="stExpander"] {border: none; background: transparent;}
/* the player names: a simple list, not a stack of buttons */
.st-key-side_pick [data-testid="stButtonGroup"] div {gap: 0; row-gap: 0;}
.st-key-side_pick [data-testid="stButtonGroup"] button {
    border: none !important; background: transparent; border-radius: 8px !important; margin: 0;
    padding: 5px 10px; min-height: 0; color: #b6bcc8;}
.st-key-side_pick [data-testid="stButtonGroup"] button:hover {background: #1c1d20; color: #fff;}
.st-key-side_pick [data-testid="stButtonGroup"] button[aria-checked="true"],
.st-key-side_pick [data-testid="stButtonGroup"] button[aria-pressed="true"],
.st-key-side_pick [data-testid="stButtonGroup"] button[kind="pillsActive"] {
    background: #232427; color: #fff; box-shadow: inset 3px 0 0 #4f86f7;}
/* the filters column beside the graph: wide tables swipe inside it */
.st-key-side_filters [data-testid="stMarkdownContainer"]:has(> table) {overflow-x: auto;}
.st-key-side_filters table {font-size: 0.8rem;}
.st-key-side_filters td, .st-key-side_filters th {padding: 3px 4px !important;}
@media (min-width: 641px) {.st-key-view_switch {display: none;}}
@media (max-width: 640px) {.st-key-view_switch {padding-left: 3.5rem;}}
/* phones only: the PC layout is not touched */
@media (max-width: 640px) {
    html {font-size: 13px !important;}  /* zoomed out by itself, so more fits across */
    .block-container {padding: 3.2rem 0.3rem 3rem 0.3rem;}
    [class*="st-key-box_"] {padding: 10px 8px !important;}
    /* wide graphs and tables swipe sideways; the graph starts at the newest games */
    .st-key-graph {overflow-x: auto; direction: rtl;}
    .st-key-graph > div {direction: ltr; flex-shrink: 0;}
    [data-testid="stMarkdownContainer"]:has(> table) {overflow-x: auto;}
}
/* the look: black page, dark rounded cards, squared-off lettering for names and numbers */
@import url('https://fonts.googleapis.com/css2?family=Chakra+Petch:wght@500;600;700&display=swap');
.stApp h1, .stApp h2, .stApp h3, .stApp h4, div[data-testid="stMetricValue"], .stApp .pm-num {
    font-family: 'Chakra Petch', 'Segoe UI', sans-serif !important;}
.stApp [data-testid="stButtonGroup"] button {border-radius: 10px !important; background: #1d1e21; border: 1px solid #1d1e21;}
.stApp [data-testid="stButtonGroup"] button[aria-checked="true"], .stApp [data-testid="stButtonGroup"] button[aria-pressed="true"],
.stApp [data-testid="stButtonGroup"] button[kind$="Active"] {background: #2c2f34; border-color: #4a5560; color: #fff;}
/* the stat tabs: words with a bar under the chosen one */
.stApp .st-key-split_stat button, .stApp .st-key-split_stat button[kind$="Active"] {
    background: transparent !important; border: none !important; border-bottom: 3px solid transparent !important;
    border-radius: 0 !important;}
.stApp .st-key-split_stat button p {font-weight: 700; color: #9aa0ad;}
.stApp .st-key-split_stat button[kind$="Active"], .stApp .st-key-split_stat button[aria-checked="true"] {
    border-bottom-color: #4a6272 !important;}
.stApp .st-key-split_stat button[kind$="Active"] p, .stApp .st-key-split_stat button[aria-checked="true"] p {color: #fff;}
@media (max-width: 640px) {  /* on a phone the tabs swipe sideways in one row */
    .st-key-split_stat [data-testid="stButtonGroup"] {overflow-x: auto;}
    .st-key-split_stat [data-testid="stButtonGroup"] div {flex-wrap: nowrap !important;}
    .st-key-split_stat button {flex: 0 0 auto;}
}
</style>
""", unsafe_allow_html=True)

# phones only: a switch to lay the page out like it is on a computer. It is kept in the web address.
with st.container(key="view_switch"):
    computer = not st.toggle("Phone view", value=st.query_params.get("view") != "computer", key="phone_view",
                             help="Turn off to lay the page out like on a computer.")
    st.session_state["computer_view"] = computer
if computer:
    st.query_params["view"] = "computer"
    st.html("""<style>@media (max-width: 640px) {
        html {font-size: 15px !important;}
        [data-testid="stMain"] .block-container {zoom: 0.55;}
        [data-testid="stMain"] [data-testid="stHorizontalBlock"] {flex-wrap: nowrap !important;}
        [data-testid="stMain"] [data-testid="stColumn"] {min-width: 0 !important;}
        [data-testid="stMain"] [data-testid="stWidgetLabel"] p {white-space: normal !important;}
        /* the graph is measured by the browser, so it is put back to full size or it draws too narrow */
        .st-key-graph {overflow-x: hidden; direction: ltr !important; zoom: 1.818;}
        .st-key-graph [data-testid="stElementContainer"] {min-width: 0 !important;}
    }</style>""")
elif "view" in st.query_params:
    del st.query_params["view"]


POSITIONS = ["PG", "SG", "SF", "PF", "C"]


def exact_positions(df):
    """Each player's position from positions.csv (taken from depth charts). New players get the closest one."""
    rough = df.position.map({"G": "SG", "F": "SF", "C": "C", "G-F": "SG", "F-C": "PF"}).fillna("SF")
    path = os.path.join(HERE, "positions.csv")
    if not os.path.exists(path):
        return df.position
    known = pd.read_csv(path).drop_duplicates("player").set_index("player").position
    return df.player.map(known).fillna(rough)


@st.cache_data
def load(modified):  # "modified" makes it reload when logs.csv changes
    df = pd.read_csv(CSV, parse_dates=["date"])
    year = df.date.dt.year - (df.date.dt.month < 8)
    df["season"] = year.astype(str) + "-" + ((year + 1) % 100).astype(str).str.zfill(2)
    df["pts+ast"] = df.points + df.assists
    df["pts+reb"] = df.points + df.rebounds
    df["reb+ast"] = df.rebounds + df.assists
    df["pts+reb+ast"] = df.points + df.rebounds + df.assists
    add_game_file_stats(df)
    df["position"] = exact_positions(df)
    return df


@st.cache_data
def latest_teams(modified):
    """Each player's most recent team, for the team picker."""
    df = load(modified)
    return df.sort_values("date").groupby("player").team.last().dropna()


# play types: every shot goes into exactly one, so they add up to everything he takes
# (name on screen, column for its points, name in the game file table)
PLAY_TYPES = [("Spot-up pts", "spot", "Spot-up points"), ("Other jumper pts", "otherjump", "Other jumper points"), ("Step-back pts", "stepback", "Step-back points"),
              ("Floater pts", "floater", "Floater points"), ("Hook pts", "hook", "Hook shot points"),
              ("Fade/turnaround pts", "fade", "Fadeaway points"), ("Drive pts", "drive", "Driving points"),
              ("Cut/alley-oop pts", "cut", "Cutting points"), ("Putback pts", "putback", "Putback points"),
              ("Other at-rim pts", "rimother", "Other at-rim points")]
# pull-ups were already counted; they are one of the play types too
BREAKDOWN = [("Pull-up", "Pull-up points")] + [(label[:-4], name) for label, _, name in PLAY_TYPES]
ATTEMPTS = [name + " tried" for _, name in BREAKDOWN]


def play_type_of(shot):
    """The one play type a shot (made or missed) belongs to, from how the play-by-play describes it."""
    words = str(shot.get("descriptor", "")).lower().replace("-", "").replace(" ", "")
    kind = str(shot.get("subType", "")).lower().replace("-", "").replace(" ", "")
    both = words + " " + kind
    for texts, name in [(("pullup",), "Pull-up points"),  # first, so it matches the pull-up numbers elsewhere
                        (("putback", "tip"), "Putback points"), (("cutting", "alleyoop"), "Cutting points"),
                        (("stepback",), "Step-back points"),
                        (("float",), "Floater points"), (("hook",), "Hook shot points"),
                        (("fade", "turnaround"), "Fadeaway points"), (("driving",), "Driving points"),
                        (("layup", "dunk"), "Other at-rim points")]:
        if any(t in both for t in texts):
            return name
    x, y = shot.get("xLegacy"), shot.get("yLegacy")
    if shot.get("actionType") == "2pt" and x is not None and y is not None and (x * x + y * y) ** 0.5 / 10 < 4:
        return "Other at-rim points"
    return "Spot-up points"  # a standing jumper: no dribble move described


# finer splits for assists (where the basket he set up came from) and made threes (how the shot was taken)
AST_TYPES = [("To corner 3s", "ast_corner", "Ast to corner 3s", "Assisted corner threes"),
             ("To other 3s", "ast_arc", "Ast to other 3s", "Assisted above-the-break threes"),
             ("At the rim", "ast_rim", "Ast at rim", "Assisted baskets at rim"),
             ("To short mid-range", "ast_short", "Ast to short mid", "Assisted short mid-range"),
             ("To long mid-range", "ast_long", "Ast to long mid", "Assisted long mid-range")]
THREE_TYPES = [("Spot-up", "spot3", "Spot-up 3s", "Spot-up threes"),
               ("Pull-up", "pull3", "Pull-up 3s", "Pull-up threes"),
               ("Step-back", "step3", "Step-back 3s", "Step-back threes"),
               ("Other", "other3", "Other 3s", "Other threes")]
# the same assists again, by how the teammate scored
AST_PLAYS = [("To spot-up shooters", "ast_spot", "Ast to spot-ups", "Assisted spot-ups"),
             ("To cutters", "ast_cut", "Ast to cuts", "Assisted cuts"),
             ("To drives", "ast_drive", "Ast to drives", "Assisted drives"),
             ("To other layups and dunks", "ast_layup", "Ast to layups/dunks", "Assisted layups and dunks"),
             ("To other shots", "ast_other", "Ast to other shots", "Assisted other shots")]
SPLITS = AST_TYPES + AST_PLAYS + THREE_TYPES
FILE_STATS = {**{c: n for _, c, _, n in SPLITS}, "off_reb": "Off. rebounds", "def_reb": "Def. rebounds", "paint": "Paint points", "ftm": "FT made",
              "pullup_pts": "Pull-up points", "pullup_att": "Pull-up attempts", "fastbreak": "Fast break points",
              "second": "2nd chance points", "turnover_pts": "Points off turnovers",
              "rim": "At rim points", "mid": "Mid-range points", **{c: n for _, c, n in PLAY_TYPES},
              "fta_file": "FT attempts", **{f"tried{i}": n for i, n in enumerate(ATTEMPTS)}}


def add_game_file_stats(df):
    """Offensive/defensive rebounds, paint points and free throws made, where there is a game file."""
    for column in FILE_STATS:
        df[column] = float("nan")
    path = zones_path()
    folder = os.path.join(os.path.dirname(path), "games") if path else ""
    ids_file = os.path.join(HERE, "Players.csv")
    if not os.path.isdir(folder) or not os.path.exists(ids_file):
        return
    files = tuple(sorted(f for f in os.listdir(folder) if f.endswith(".json") and f[:-5].isdigit()))
    if not files:
        return
    extra = load_extra(folder, files, os.path.getmtime(folder))
    p = pd.read_csv(ids_file, usecols=["personId", "firstName", "lastName"])
    names = dict(zip(p.personId, (p.firstName.fillna("") + " " + p.lastName.fillna("")).str.strip()))
    found = extra.assign(player=extra.player_id.map(names)).groupby(["game_id", "player"])[list(FILE_STATS.values())].sum()
    rows = pd.MultiIndex.from_arrays([df.game_id, df.player])
    have = df.game_id.isin(extra.game_id)
    for column, name in FILE_STATS.items():
        df.loc[have, column] = found[name].reindex(rows[have.to_numpy()]).fillna(0).to_numpy()


@st.cache_data
def soft_ranks(modified, position, stat, window, dates, opponents, min_games=5):
    """Same ranking as splits.py: only games before each date. Returns (rank, teams) per game."""
    df = load(modified)
    g = df[df.position == position].dropna(subset=[stat]).groupby(["opponent", "date"])[stat].sum().reset_index()
    g = g.sort_values("date")
    out = []
    for d, opp in zip(dates, opponents):
        prior = g[g.date < d].groupby("opponent").tail(window)
        grouped = prior.groupby("opponent")[stat]
        means = grouped.mean()[grouped.count() >= min_games]
        if opp not in means.index:
            out.append((None, len(means)))
            continue
        ranked = list(means.sort_values(ascending=True).index)
        out.append((ranked.index(opp) + 1, len(ranked)))
    return out


SPANS = {"Season": 0, "Last 30": 30, "Last 15": 15, "Last 10": 10, "Last 5": 5}


def span_games():
    """How many of each team's latest games the rankings use on Player splits. 0 = the season."""
    return SPANS.get(st.session_state.get("rank_span") or "Season", 0)


def span_words():
    return f"last {span_games()} games" if span_games() else "this season"


@st.cache_data
def span_ranks(modified, position, stat, span):
    """{opponent: rank} as things stand now, this season or each team's last N games. 1 = toughest."""
    df = load(modified)
    g = df[(df.season == df.season.max()) & (df.position == position)].dropna(subset=[stat])
    g = g.groupby(["opponent", "date"])[stat].sum().reset_index().sort_values("date")
    if span:
        g = g.groupby("opponent").tail(span)
    grouped = g.groupby("opponent")[stat]
    means = grouped.mean()[grouped.count() >= 5]
    return {team: int(rank) for team, rank in means.rank(ascending=True, method="min").items()}


def rank_style(table, ranks, fmt):
    """Show "rank (value)" but keep real numbers underneath, so clicking a column sorts properly."""
    shows = {}
    for col in table.columns:
        text = {v: f"{int(r)} ({fmt.format(v)})" for v, r in zip(table[col], ranks[col]) if pd.notna(v)}
        shows[col] = lambda v, text=text: text.get(v, "-")
    return table.style.format(shows, na_rep="-")


# ---------- shot zones (made from zones.csv) ----------
ZONES = {"At rim": "AtRim", "Short mid-range": "ShortMidRange", "Long mid-range": "LongMidRange",
         "Corner 3": "Corner3", "Above the break 3": "Arc3"}
# the court maps split the corners; the file and the filters keep them together
COURT_ZONES = {"At rim": "AtRim", "Short mid-range": "ShortMidRange", "Long mid-range": "LongMidRange",
               "Left corner 3": "LeftCorner3", "Right corner 3": "RightCorner3", "Above the break 3": "Arc3"}


def zone_names(present):
    """Split corner names when the data has them, otherwise the single corner zone."""
    return COURT_ZONES if "LeftCorner3" in present else ZONES


MEASURES = {"Shots allowed": "shots", "Makes allowed": "made", "Assisted makes allowed (assist zones)": "assisted"}
NAMES = ["Hawks", "Celtics", "Cavaliers", "Pelicans", "Bulls", "Mavericks", "Nuggets", "Warriors",
         "Rockets", "Clippers", "Lakers", "Heat", "Bucks", "Timberwolves", "Nets", "Knicks", "Magic",
         "Pacers", "76ers", "Suns", "Trail Blazers", "Kings", "Spurs", "Thunder", "Raptors", "Jazz",
         "Grizzlies", "Wizards", "Pistons", "Hornets"]  # in NBA team id order


def zones_path():
    for folder in [HERE, os.path.join(HERE, "mkdir pbp_data"), os.path.join(HERE, "pbp_data")]:
        path = os.path.join(folder, "zones.csv")
        if os.path.exists(path):
            return path
    return None


@st.cache_data
def load_zones(path, modified, logs_modified):
    z = pd.read_csv(path, parse_dates=["date"])
    z["opponent"] = z.opponent_id.map({1610612737 + i: n for i, n in enumerate(NAMES)})
    # use the same game dates as logs.csv, so "games before this date" lines up
    dates = load(logs_modified).drop_duplicates("game_id").set_index("game_id").date
    z["date"] = z.game_id.map(dates).fillna(z.date)
    return z


def zone_games(z, zone, measure):
    """One row per game for each defense: what it allowed in that zone (0 if none)."""
    keys = ["opponent", "date", "game_id"]
    every = z[keys].drop_duplicates()
    part = z[z.zone == ZONES[zone]].groupby(keys, as_index=False)[MEASURES[measure]].sum()
    out = every.merge(part, on=keys, how="left").fillna({MEASURES[measure]: 0})
    return out.rename(columns={MEASURES[measure]: "value"}).sort_values("date")


def zone_table(g, before=None, window=0, min_games=5):
    """Average allowed and rank per team. Rank 1 = allows the least (toughest)."""
    if before is not None:
        g = g[g.date < before]
    if window:
        g = g.groupby("opponent").tail(window)
    grouped = g.groupby("opponent").value
    means = grouped.mean()[grouped.count() >= min_games]
    return pd.DataFrame({"value": means, "rank": means.rank(ascending=True, method="min")})


def zone_filter(games, z, zone, measure, lo, hi, window):
    """Keep games where the opponent ranked lo to hi in the zone going into that game."""
    g = zone_games(z, zone, measure)
    cache, ranks, keep = {}, [], []
    for date, opp in zip(games.date, games.opponent):
        if date not in cache:
            cache[date] = zone_table(g, date, window)
        t = cache[date]
        if opp not in t.index or len(t) < hi:
            ranks.append(None)
            keep.append(False)
            continue
        rank = int(t.loc[opp, "rank"])
        ranks.append(rank)
        keep.append(lo <= rank <= hi)
    return games.assign(zone_rank=ranks)[pd.Series(keep, index=games.index, dtype=bool)]


def zone_controls(key, narrow=False):
    c = [st, st, st] if narrow else st.columns(3)
    zone = c[0].selectbox("Shot zone", ["Any"] + list(ZONES), key=key + "zone")
    measure = c[1].selectbox("Measured by", list(MEASURES), key=key + "measure")
    window = c[2].number_input("Team's last N games (0 = season)", 0, 82, 0, key=key + "window")
    lo, hi = st.slider("Opponent rank (1 = toughest, 30 = softest)", 1, 30, (1, 30),
                       disabled=zone == "Any", key=key + "ranks")
    return zone, measure, lo, hi, window


def zone_summary(z, window):
    """Per team and zone: shots, makes, assists and points allowed per game, plus ranks."""
    keys = ["opponent", "game_id", "date"]
    games = z[keys].drop_duplicates().sort_values("date")
    if window:
        games = games.groupby("opponent").tail(window)
    grid = games.merge(pd.DataFrame({"zone": list(zone_names(set(z.zone)).values())}), how="cross")
    part = z.groupby(keys + ["zone"], as_index=False)[["shots", "made", "assisted"]].sum()
    full = grid.merge(part, on=keys + ["zone"], how="left").fillna({"shots": 0, "made": 0, "assisted": 0})
    t = full.groupby(["opponent", "zone"])[["shots", "made", "assisted"]].mean()
    value = t.index.get_level_values("zone").map(lambda x: 3 if x.endswith("3") else 2)
    t["points"] = t.made * value
    t["fg"] = 100 * t.made / t.shots
    totals = t.groupby("opponent")[["points", "assisted"]].transform("sum")
    t["points_share"] = 100 * t.points / totals.points
    t["assist_share"] = 100 * t.assisted / totals.assisted
    for col in ["points", "fg", "assisted"]:  # rank 1 = allows the least
        t[col + "_rank"] = t.groupby("zone")[col].rank(method="min")
    return t


def court_svg(colours, labels, pill=False):
    """Half court. colours and labels are keyed by zone; a label is a list of text lines."""
    def text(x, y, zone, small=False):
        sizes = [(14, 12, 12, 12, 12, 12)[i] if small else (18, 14, 14, 14, 14)[i]
                 for i in range(len(labels[zone]))]
        height = sum(sizes) + 2 * (len(sizes) - 1)
        # y is written for a basket at the bottom; mirror the block, keeping the words upright
        y = 420 - (y - sizes[0] + height / 2) - height / 2 + sizes[0]
        if pill:
            words = labels[zone][0]
            wide, size = (68, 12) if small else (112, 19)
            mid = y - sizes[0] / 3
            return (f'<rect x="{x - wide / 2}" y="{mid - size}" width="{wide}" height="{size * 2}" rx="7" fill="#fff"/>'
                    f'<text x="{x}" y="{mid + size / 3}" text-anchor="middle" font-size="{size}" '
                    f'font-weight="800" fill="#111">{words}</text>')
        out = ""
        for words, size, i in zip(labels[zone], sizes, range(len(sizes))):
            out += (f'<text x="{x}" y="{y}" text-anchor="middle" font-size="{size}" '
                    f'font-weight="{800 if i == 0 else 500}" fill="#fff">{words}</text>')
            y += size + 2
        return out

    line = 'stroke="#e8eaf0" stroke-width="2"'
    left = "LeftCorner3" if "LeftCorner3" in labels else "Corner3"
    right = "RightCorner3" if "RightCorner3" in labels else "Corner3"
    # basket is at (250, 360); the baseline is the bottom edge
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 500 420" font-family="Arial">'
        '<defs><clipPath id="court"><rect width="500" height="420"/></clipPath></defs>'
        '<g clip-path="url(#court)"><g transform="matrix(1 0 0 -1 0 420)">'
        f'<rect width="500" height="420" fill="{colours["Arc3"]}" {line}/>'
        f'<path d="M70 420 V234 A220 220 0 0 1 430 234 V420 Z" fill="{colours["LongMidRange"]}" {line}/>'
        f'<rect x="0" y="234" width="70" height="186" fill="{colours[left]}" {line}/>'
        f'<rect x="430" y="234" width="70" height="186" fill="{colours[right]}" {line}/>'
        f'<path d="M110 420 V360 A140 140 0 0 1 390 360 V420 Z" fill="{colours["ShortMidRange"]}" {line}/>'
        f'<path d="M188 420 V360 A62 62 0 0 1 312 360 V420 Z" fill="{colours["AtRim"]}" {line}/>'
        f'<line x1="222" y1="412" x2="278" y2="412" stroke="#e8eaf0" stroke-width="4"/>'
        f'<circle cx="250" cy="399" r="10" fill="none" stroke="#4f86f7" stroke-width="3"/>'
        + '</g>'
        + text(250, 45, "Arc3") + text(250, 165, "LongMidRange") + text(250, 244, "ShortMidRange")
        + text(250, 328, "AtRim") + text(35, 300, left, True) + text(465, 300, right, True)
        + '</g></svg>')


def show_court(svg):
    data = base64.b64encode(svg.encode()).decode()
    st.markdown(f'<img src="data:image/svg+xml;base64,{data}" '
                'style="width:100%;max-width:640px;display:block;margin:auto">', unsafe_allow_html=True)


def court_map(rows, rank_col):
    """Team defense: red (rank 1, toughest) to green (30, softest)."""
    colours, labels = {}, {}
    for zone, r in rows.iterrows():
        colours[zone] = f"hsl({(r[rank_col] - 1) / 29 * 120:.0f}, 60%, 32%)"
        labels[zone] = [f"Rank {int(r[rank_col])}"]
        if rank_col == "assisted_rank":
            labels[zone] += [f"{r.assisted:.1f} ast", f"{r.assist_share:.0f}% of ast"]
        elif rank_col == "fg_rank":
            labels[zone] += [f"{r.fg:.0f}% FG", f"{r.points:.1f} pts"]
        else:
            labels[zone] += [f"{r.points:.1f} pts", f"{r.points_share:.0f}% of pts"]
    return court_svg(colours, labels)


# ---------- player shot maps (made from the games folder) ----------
@st.cache_data(show_spinner="Reading every shot from your games folder...")
def load_shots(folder, files, modified):  # reloads when games are added
    rows = []
    for name in files:
        try:
            with open(os.path.join(folder, name), encoding="utf-8") as f:
                plays = json.load(f)["game"]["actions"]
        except (ValueError, KeyError):
            continue  # a half-saved file, skip it
        for p in plays:
            if p.get("actionType") not in ("2pt", "3pt"):
                continue
            x, y = p.get("xLegacy"), p.get("yLegacy")
            if x is None or y is None:
                continue
            if p["actionType"] == "3pt":
                zone = ("LeftCorner3" if x < 0 else "RightCorner3") if y <= 87 else "Arc3"
            else:
                feet = (x * x + y * y) ** 0.5 / 10
                zone = "AtRim" if feet < 4 else "ShortMidRange" if feet < 14 else "LongMidRange"
            made = p.get("shotResult") == "Made"
            rows.append((int(name[:-5]), p.get("teamId"), p.get("personId"), p.get("assistPersonId") if made else None,
                         zone, int(made)))
    return pd.DataFrame(rows, columns=["game_id", "team_id", "player_id", "assist_id", "zone", "made"])


GROUPS = {"All players": None, "Guards": "guard", "Forwards": "forward", "Centres": "center"}


@st.cache_data
def position_ids(column):
    p = pd.read_csv(os.path.join(HERE, "Players.csv"), usecols=["personId", column])
    return list(p.personId[p[column].astype(str).str.lower().isin(["true", "1", "1.0", "yes"])])


def against(z, shots, group):
    """The same table as zones.csv, counting only shots by guards, forwards or centres."""
    column = GROUPS[group]
    if shots is None:
        return z
    part = shots if column is None else shots[shots.player_id.isin(position_ids(column))]
    part = part.assign(assisted=part.assist_id.notna().astype(int), shots=1)
    part = part.groupby(["game_id", "team_id", "zone"], as_index=False)[["shots", "made", "assisted"]].sum()
    games = z[z.game_id.isin(shots.game_id)][["date", "game_id", "team_id", "opponent"]].drop_duplicates()
    out = games.merge(part, on=["game_id", "team_id"], how="left")
    return out.fillna({"zone": "AtRim", "shots": 0, "made": 0, "assisted": 0})


def position_picker(key, shots):
    if shots is None or not os.path.exists(os.path.join(HERE, "Players.csv")):
        return "All players"
    return st.selectbox("Defense against", list(GROUPS), key=key)


def get_shots():
    path = zones_path()
    folder = os.path.join(os.path.dirname(path), "games") if path else ""
    if not os.path.isdir(folder):
        return None
    files = tuple(sorted(f for f in os.listdir(folder) if f.endswith(".json") and f[:-5].isdigit()))
    return load_shots(folder, files, os.path.getmtime(folder)) if files else None


@st.cache_data
def player_ids(name):
    p = pd.read_csv(os.path.join(HERE, "Players.csv"), usecols=["personId", "firstName", "lastName"])
    full = (p.firstName.fillna("") + " " + p.lastName.fillna("")).str.strip()
    return list(p.personId[full == name])


def player_zones(df, shots, player, window):
    """His per-game shots, makes, points, and the baskets he assisted, by zone."""
    mine = df[(df.player == player) & (df.season == df.season.max())].sort_values("date")
    mine = mine[mine.game_id.isin(shots.game_id)]
    if window:
        mine = mine.tail(window)
    if mine.empty or not os.path.exists(os.path.join(HERE, "Players.csv")):
        return None, 0
    ids = player_ids(player)
    part = shots[shots.game_id.isin(mine.game_id)]
    taken = part[part.player_id.isin(ids)]
    passed = part[part.assist_id.isin(ids)]
    zones = list(COURT_ZONES.values())
    t = pd.DataFrame({
        "shots": taken.groupby("zone").size(),
        "made": taken.groupby("zone").made.sum(),
        "own_assisted": taken[taken.assist_id.notna()].groupby("zone").size(),
        "assists": passed.groupby("zone").size(),
    }, index=zones).fillna(0)
    value = pd.Series([3 if x.endswith("3") else 2 for x in zones], index=zones)
    t["points"] = t.made * value
    t["fg"] = 100 * t.made / t.shots
    t["assisted_pct"] = 100 * t.own_assisted / t.made
    for col, total in [("shots", "shots_share"), ("points", "points_share"), ("assists", "assist_share")]:
        t[total] = 100 * t[col] / max(t[col].sum(), 1)
    for col in ["shots", "made", "assists", "points"]:
        t[col] = t[col] / len(mine)
    return t, len(mine)


def player_court(rows, defense, opp, assists=False):
    """Brighter orange = more of his shots come from there."""
    colours, labels = {}, {}
    share = "assist_share" if assists else "shots_share"
    top = max(rows[share].max(), 1)
    for zone, r in rows.iterrows():
        d = defense.loc[zone]
        colours[zone] = f"hsl(24, 75%, {16 + 30 * r[share] / top:.0f}%)"
        if assists:
            labels[zone] = [f"{r.assist_share:.0f}% of ast", f"{r.assists:.1f} ast given"]
            rank, allowed = int(d.assisted_rank), d.assist_share
        else:
            labels[zone] = [f"{r.shots_share:.0f}% shots", f"{r.points:.1f} pts", f"{r.shots:.1f} att"]
            rank, allowed = int(d.points_rank), d.points_share
        if "Corner3" in zone:
            labels[zone][0] = labels[zone][0].replace(" shots", "").replace(" of ast", " ast")
            labels[zone] += [f"Def #{rank}", f"Def {allowed:.0f}%"]
        elif zone == "AtRim":
            labels[zone][0] = labels[zone][0].replace(" shots", "").replace(" of ast", " ast")
            labels[zone] += [f"Def #{rank}, {allowed:.0f}%"]
        else:
            labels[zone] += [f"{opp}: rank {rank}, {allowed:.0f}%"]
    return court_svg(colours, labels)


def matchup_maps(df, z, player, key, opp=None, stat="points"):
    shots = get_shots()
    st.subheader(f"Shot map: {player} against a defense")
    if shots is None or z is None:
        st.info("No games folder found. Run zones.py first.")
        return
    c = st.columns(3)
    if opp is None:
        teams = sorted(z.opponent.dropna().unique())
        own = df[df.player == player].sort_values("date").team.iloc[-1]
        first = next((i for i, t in enumerate(teams) if t != own), 0)
        opp = c[0].selectbox("Defense to compare", teams, index=first, key=key + "opp")
    window = c[1].selectbox("Games", ["Season", "L5", "L10", "L15"], key=key + "games")
    with c[2]:
        group = position_picker(key + "group", shots)
    view = st.radio("Show", ["Both", "Player only", "Defense only"], horizontal=True, key=key + "view")
    n = 0 if window == "Season" else int(window[1:])
    assists = stat == "assists"
    rank_col = "assisted_rank" if assists else "points_rank"
    word = "assists" if assists else "points"
    mine, played = player_zones(df, shots, player, n)
    if mine is None:
        st.info("No shot data for this player this season.")
        return
    defense = zone_summary(against(z, shots, group), n).loc[opp]
    boxes = st.columns(2) if view == "Both" else [st.container()]
    if view != "Defense only":
        with boxes[0], st.container(border=True, key="box_1"):
            what = "where his assists lead to baskets" if assists else "where he shoots and scores"
            st.markdown(f"**{player}**: {what} ({played} games). Last line: {opp} rank against "
                        f"{group.lower()} and share of {word} allowed there.")
            show_court(player_court(mine, defense, opp, assists))
    if view != "Player only":
        with boxes[-1], st.container(border=True, key="box_2"):
            st.markdown(f"**{opp} against {group.lower()}**: {word} they allow (rank 1 = toughest)")
            show_court(court_map(defense, rank_col))
    mine, defense = mine.loc[list(COURT_ZONES.values())], defense.loc[list(COURT_ZONES.values())]
    if assists:
        columns = {"His assists": mine.assists.round(1).values,
                   "% of his assists": mine.assist_share.round(0).values,
                   f"{opp} rank": defense.assisted_rank.astype(int).values,
                   f"{opp} assists allowed": defense.assisted.round(1).values,
                   f"% of assists {opp} allow": defense.assist_share.round(0).values}
    else:
        columns = {"His % of shots": mine.shots_share.round(0).values,
                   "His FG%": mine.fg.round(0).values,
                   "His points": mine.points.round(1).values,
                   "His baskets assisted %": mine.assisted_pct.round(0).values,
                   f"{opp} rank": defense.points_rank.astype(int).values,
                   f"{opp} points allowed": defense.points.round(1).values,
                   f"% of points {opp} allow": defense.points_share.round(0).values}
    st.dataframe(pd.DataFrame({"Zone": list(COURT_ZONES), **columns}), hide_index=True, width="stretch")
    st.caption("Per game, this season. Points and percentages are from shots only, no free throws.")
    position = df[df.player == player].sort_values("date").position.iloc[-1]
    similar_players(df, opp, key + "sim_", position)


def team_breakdown(df, z):
    st.subheader("Team defense map")
    teams = sorted(z.opponent.dropna().unique())
    c = st.columns(4)
    team = c[0].selectbox("Team", teams, key="map_team")
    by = c[1].selectbox("Colour and rank by", ["Points allowed", "Shooting % allowed", "Assists allowed"])
    window = c[2].selectbox("Games", ["Season", "L5", "L10", "L15"], key="map_window")
    games = 0 if window == "Season" else int(window[1:])
    rank_col = {"Points allowed": "points_rank", "Shooting % allowed": "fg_rank",
                "Assists allowed": "assisted_rank"}[by]
    shots = get_shots()
    with c[3]:
        group = position_picker("map_group", shots)
    rows = zone_summary(against(z, shots, group), games).loc[team]
    if group != "All players":
        st.caption(f"Only shots taken by {group.lower()}: points, percentages and ranks below are for them.")

    left, right = st.columns([1.1, 1])
    with left, st.container(border=True, key="box_3"):
        show_court(court_map(rows, rank_col))
        st.caption("1 (red) = toughest, 30 (green) = softest. Percentages are the share of points from "
                   "shots and of assisted baskets (free throws not counted). Court not to scale.")
    with right:
        names = zone_names(rows.index)
        table = rows.loc[list(names.values())]
        st.dataframe(pd.DataFrame({
            "Zone": list(names),
            "Rank": table[rank_col].astype(int).values,
            "Points": table.points.round(1).values,
            "% of points": table.points_share.round(0).values,
            "FG%": table.fg.round(0).values,
            "Assists": table.assisted.round(1).values,
            "% of assists": table.assist_share.round(0).values,
        }), hide_index=True, width="stretch")

    similar_players(df, team, "sim_")


@st.cache_data
def _saved_lines(stamps):
    """The last line seen before each game: {(US date, player, stat): line}."""
    out = {}
    # later files win: saved picks, then every line fetched, then true closing lines
    for name in ("picks_history.csv", "lines_history.csv", "closing_lines.csv"):
        path = os.path.join(HERE, name)
        if not os.path.exists(path):
            continue
        t = pd.read_csv(path)
        t.columns = [c.lower() for c in t.columns]
        if name == "closing_lines.csv":
            t = t.assign(day=t.game_date.astype(str).str[:10], player=t.player_name,
                         stat=t.market.str.replace("player_", "", regex=False))
        elif name == "picks_history.csv":
            t = t.assign(day=t.us_date.astype(str).str[:10])
        else:  # UK date and time; the logs use the American date
            start = pd.to_datetime(t.date.astype(str) + " " + t.time.astype(str), errors="coerce")
            start = start.dt.tz_localize("Europe/London", ambiguous="NaT", nonexistent="NaT")
            t = t.assign(day=start.dt.tz_convert("America/New_York").dt.strftime("%Y-%m-%d"))
        for r in t.dropna(subset=["day", "player", "stat", "line"]).itertuples():
            out[(r.day, plain(r.player), str(r.stat).lower())] = float(r.line)
    return out


def saved_lines(games, stat):
    """The closing line for each of these games (player and date), blank where none was saved."""
    paths = [os.path.join(HERE, x) for x in ("picks_history.csv", "lines_history.csv", "closing_lines.csv")]
    have = _saved_lines(tuple(os.path.getmtime(x) if os.path.exists(x) else 0 for x in paths))
    return pd.Series([have.get((d, plain(n), stat), np.nan)
                      for d, n in zip(games.date.dt.strftime("%Y-%m-%d"), games.player)], index=games.index)


def similar_players(df, team, key, position=None, minutes=(20, 48)):
    st.subheader(f"How similar players did against the {team}")
    now = df[df.season == df.season.max()]
    c = st.columns(2)
    positions = [p for p in POSITIONS if p in set(now.position)]
    start = positions.index(position) if position in positions else 0
    pos = c[0].selectbox("Position", positions, index=start, key=key + "pos")
    low, high = c[1].slider("Minutes played in the game", 0, 48, minutes, key=key + "minutes")
    usual = now.groupby("player")[["points", "rebounds", "assists"]].mean()
    games_vs = now[(now.opponent == team) & (now.position == pos) & now.minutes.between(low, high)]
    if len(games_vs):  # only games that had a line saved
        lined = [saved_lines(games_vs, s).notna() for s in ("points", "rebounds", "assists", "threes")]
        games_vs = games_vs[np.logical_or.reduce(lined)]
    if games_vs.empty:
        st.info("No games with a saved line match yet.")
        return
    shown = games_vs.sort_values(["date", "minutes"], ascending=False)
    table = pd.DataFrame({"Date": shown.date.dt.date, "Player": shown.player, "Team": shown.team,
                          "Minutes": shown.minutes.round(0)})
    record = []
    for stat in ["points", "rebounds", "assists", "threes"]:
        table[stat.title()] = shown[stat].astype(int)
        line = saved_lines(shown, stat)
        if line.notna().any():
            table[stat.title() + " line"] = line
            have = line.notna()
            record.append(f"{stat} {(shown[stat][have] > line[have]).sum()} of {have.sum()}")
        if stat != "threes":
            table[stat.title() + " vs his avg"] = (shown[stat] - shown.player.map(usual[stat])).round(1)
    beat = (table["Points vs his avg"] > 0).sum()
    st.caption(f"{len(table)} games this season. {beat} of them scored above their own average."
               + (f" Over their closing line: {', '.join(record)}." if record else
                  " No closing lines saved for these games yet."))
    st.dataframe(table, hide_index=True, width="stretch")


def zones_page(z, df):
    st.header("Shot zones")
    team_breakdown(df, z)
    st.subheader("All teams")
    c = st.columns(3)
    measure = c[0].selectbox("Show", list(MEASURES))
    window = c[1].selectbox("Games", ["Season", "L5", "L10", "L15"])
    sort = c[2].selectbox("Sort by", list(ZONES))
    games = 0 if window == "Season" else int(window[1:])
    tables = {zone: zone_table(zone_games(z, zone, measure), window=games) for zone in ZONES}
    order = tables[sort].sort_values("rank").index
    table = pd.DataFrame({zone: t.value for zone, t in tables.items()}).loc[order]
    ranks = pd.DataFrame({zone: t["rank"] for zone, t in tables.items()}).loc[order]
    table.index.name = "Team"
    st.caption(f"Rank (average per game). Rank 1 = allows the least (toughest), 30 = softest. Data up to {z.date.max():%d %b %Y}.")
    st.dataframe(rank_style(table, ranks, "{:.1f}"), height=1090, width="stretch")


def play_type_defense(df):
    """Points a game each team allows from every shot type, to one position."""
    have = df.dropna(subset=["drive"])
    if have.empty:
        st.info("Play types come from the games folder, and it has no games yet.")
        return
    column = {name: c for c, name in FILE_STATS.items()}
    types = {name: column[raw] for name, raw in BREAKDOWN}
    types.update({"Free throws": "ftm", "All points": "points"})
    with st.container(border=True, key="box_def_plays"):
        c = st.columns(4)
        positions = [p for p in POSITIONS if p in set(df.position)]
        pos = c[0].selectbox("Position", positions, key="play_def_pos")
        season = c[1].selectbox("Season", sorted(have.season.unique(), reverse=True), key="play_def_season")
        span = c[2].selectbox("Games", COLUMNS, key="play_def_span")
        sort = c[3].selectbox("Sort by", list(types), index=len(types) - 1, key="play_def_sort")
    part = have[(have.season == season) & (have.position == pos)]
    games = part.groupby(["opponent", "date"], as_index=False)[list(types.values())].sum()
    table = cut(games, span, "opponent").groupby("opponent")[list(types.values())].mean()
    table.columns = list(types)
    table = table.sort_values(sort)
    table.index.name = "Team"
    st.caption(f"Rank (points a game allowed to {pos}). Rank 1 = allows the least, 30 = allows the most. "
               "The shot types and free throws add up to All points.")
    st.dataframe(rank_style(table, table.rank(method="min"), "{:.1f}"), height=1090, width="stretch")


def defense_page(df):
    st.header("Defense rankings")
    data = real_data()
    views = ["Stats", "Shot types"] + (["Real play types"] if data else [])
    view = st.segmented_control("Show", views, default="Stats", key="def_view",
                                label_visibility="collapsed") or "Stats"
    if view == "Real play types":
        allowed = data[1].rename(columns=synergy.TYPES)
        sort = st.selectbox("Sort by", REAL_TYPES, key="real_def_sort")
        table = allowed[REAL_TYPES].sort_values(sort)
        table.index.name = "Team"
        st.caption("Rank (points a game allowed). Rank 1 = allows the least, 30 = the most. Real NBA numbers, "
                   "whole season, all positions.")
        st.dataframe(rank_style(table, table.rank(method="min"), "{:.1f}"), height=1090, width="stretch")
        return
    if view == "Shot types":
        play_type_defense(df)
        return
    with st.container(border=True, key="box_def_filters"):
        c = st.columns(4)
        stat = c[0].selectbox("Stat", STATS + ["three_attempts", "fta", "pace"],
                              format_func=lambda x: {"three_attempts": "3PA", "fta": "FTA"}.get(x, x))
        positions = [p for p in POSITIONS if p in set(df.position)]
        pos = c[1].selectbox("Position", positions, disabled=stat == "pace")
        season = c[2].selectbox("Season", sorted(df.season.unique(), reverse=True))
        sort = c[3].selectbox("Sort by", COLUMNS)

    part = df[df.season == season]
    values = {}
    if stat == "pace":
        try:
            from proj import team_games
        except ImportError as e:
            st.warning(f"Pace needs proj.py and nba_projections.py in this folder ({e}).")
            return
        games, team_col = team_games(part), "team"
    else:
        games = part[part.position == pos].groupby(["opponent", "date"], as_index=False)[stat].sum()
        team_col = "opponent"
    for col in COLUMNS:
        piece = cut(games, col, team_col)
        if stat == "pace":
            values[col] = piece.groupby(team_col).pace.mean()
        else:
            values[col] = piece.groupby(team_col)[stat].mean() / piece[stat].mean()
    table = pd.DataFrame(values).sort_values(sort, ascending=stat != "pace")
    table.index.name = "Team"
    ranks = table.rank(ascending=stat != "pace", method="min")
    fmt = "{:.1f}" if stat == "pace" else "{:.2f}"
    st.caption("Rank (value). Rank 1 = " + ("fastest." if stat == "pace" else
               "toughest defense, 30 = softest. 1.00 = league average."))
    st.dataframe(rank_style(table, ranks, fmt), height=1090, width="stretch")


ESPN = ("atl bos cle no chi dal den gs hou lac lal mia mil min bkn ny orl ind phi phx por sac sa okc "
        "tor utah mem wsh det cha").split()  # same order as NAMES


@st.cache_data(show_spinner="Getting team logos...", ttl=3600)
def team_logos():
    """Download each logo once into a logos folder. Teams that fail just show their name."""
    folder = os.path.join(HERE, "logos")
    os.makedirs(folder, exist_ok=True)
    logos = {}
    for name, code in zip(NAMES, ESPN):
        path = os.path.join(folder, code + ".png")
        if not os.path.exists(path):
            try:
                r = requests.get(f"https://a.espncdn.com/i/teamlogos/nba/500/{code}.png", timeout=10)
                r.raise_for_status()
            except requests.ConnectionError:
                break  # no internet, so don't try the other 29
            except requests.RequestException:
                continue
            with open(path, "wb") as f:
                f.write(r.content)
        with open(path, "rb") as f:
            logos[name] = "data:image/png;base64," + base64.b64encode(f.read()).decode()
    return logos


def bigger(chart):
    return (chart.configure(background="transparent").configure_view(strokeWidth=0)
            .configure_axis(labelFontSize=13, titleFontSize=13, titleFontWeight="normal", labelColor="#8b919e",
                            titleColor="#8b919e", gridColor="#222427", domain=False, ticks=False))


def line_chart(games, stat, line, compact=False, ranks=None, stat_ranks=None, stat_name="", blue_name="", coming=None, small=False, mins=None, tall=None):
    """One bar per game: opponent underneath, the number inside the bar, and the line across."""
    data = pd.DataFrame({
        "game": games.date.dt.strftime("%d %b %y") + "|" + games.opponent.astype(str),
        "date": games.date.dt.strftime("%d %b %Y"),
        "opponent": games.opponent.astype(str),
        "value": games[stat].astype(int),
    })
    data["label"] = games.date.dt.strftime("%b\n%d").values
    data["result"] = ["Over" if v > line else "Under" for v in data.value]
    data["shown"] = data.value.astype(str)
    # everything shown in the little box when the mouse is over a bar
    tips = [alt.Tooltip("date:N", title="Date"), alt.Tooltip("opponent:N", title="Against")]
    wanted = [("minutes", "Minutes"), ("points", "Points"), ("fga", "Field goal attempts"),
              ("three_attempts", "3-point attempts"), ("ftm", "Free throws made"), ("fta", "Free throws att")]
    if stat != "points":
        wanted.insert(1, (stat, stat_name or "This stat"))
    for i, (column, title) in enumerate(wanted):
        if column in games:
            data[f"tip{i}"] = ["-" if pd.isna(v) else f"{v:.0f}" for v in games[column]]
            tips.append(alt.Tooltip(f"tip{i}:N", title=title))
    if stat_ranks:
        data["stat_rank"] = [str(stat_ranks.get(o, "-")) for o in data.opponent]
        tips.append(alt.Tooltip("stat_rank:N", title=f"Opp {stat_name.lower()} rank (30 = softest)"))
    if ranks is not None and blue_name:
        data["blue_rank"] = [str(ranks.get(o, "-")) for o in data.opponent]
        tips.append(alt.Tooltip("blue_rank:N", title=f"Blue line: {blue_name}"))
    if coming and pd.Timestamp(coming[1]) > games.date.max():  # his next game: just a ? until he has played it
        opp, day = coming[0], pd.Timestamp(coming[1])
        row = {column: "-" for column in data.columns}
        row.update(game=day.strftime("%d %b %y") + "|" + opp, date=day.strftime("%d %b %Y"), opponent=opp,
                   value=line, label=day.strftime("%b\n%d"), result="Next", shown="?")
        if "stat_rank" in row:
            row["stat_rank"] = str(stat_ranks.get(opp, "-"))
        if "blue_rank" in row:
            row["blue_rank"] = str(ranks.get(opp, "-"))
        data = pd.concat([data, pd.DataFrame([row])], ignore_index=True)
    logos = team_logos()
    data["logo"] = data.opponent.map(logos)
    use_logos = data.logo.notna().all()
    top = max(data.value.max(), line) * 1.15 + 1
    bottom = -top * 0.2 if use_logos else 0  # room under the bars for the logos
    if use_logos:
        axis = alt.Axis(labels=False, ticks=False, domain=False)
    else:
        axis = alt.Axis(labelExpr="[slice(datum.label, 3, 6), slice(datum.label, 0, 2)]", labelAngle=0,
                        labelOverlap=False, labelFontSize=11, ticks=False, domain=False)
    # the order is spelt out, so filtered graphs keep the next game at the end
    x = alt.X("game:N", sort=None, title=None, axis=axis, scale=alt.Scale(domain=list(data.game)))
    step = max(1, int(top // 8))
    y = alt.Y("value:Q", title=None, scale=alt.Scale(domain=[bottom, top], nice=False),
              axis=alt.Axis(values=list(range(0, int(top) + 1, step))))
    base = alt.Chart(data).encode(x=x, y=y)
    bars = base.transform_filter(alt.datum.result != "Next").mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4).encode(
        color=alt.Color("result:N", legend=None,
                        scale=alt.Scale(domain=["Over", "Under"], range=["#16a34a", "#dc2626"])),
        tooltip=tips)
    numbers = alt.Chart(data).mark_text(dy=-13, fontSize=10 if small else 13 if compact else 16, fontWeight=600, color="#ffffff",
                                        stroke=None).encode(
        x=x, y=alt.datum(0), text="shown:N", tooltip=tips)  # inside the bar, near the bottom
    across = alt.Chart(pd.DataFrame({"line": [line], "text": [f"{line:g}"]}))
    mark = across.mark_rule(color="#facc15", strokeWidth=2, strokeDash=[7, 5]).encode(y="line:Q")
    box = across.mark_point(shape="M-1,-0.45H1V0.45H-1Z", size=1100, filled=True, color="#3a3211", opacity=1).encode(
        x=alt.value(18), y="line:Q")
    tag = across.mark_text(fontSize=12, fontWeight=700, color="#facc15").encode(x=alt.value(18), y="line:Q", text="text:N")
    chart = bars + mark + numbers + box + tag
    if use_logos:
        chart += alt.Chart(data).mark_image(width=16 if small else 24 if compact else 32, height=16 if small else 24 if compact else 32).encode(
            x=x, y=alt.datum(bottom * 0.36), url="logo:N", tooltip=tips)
        chart += alt.Chart(data).mark_text(fontSize=8 if small else 11 if compact else 13, color="#9aa0ad", lineBreak="\n").encode(
            x=x, y=alt.datum(bottom * 0.78), text="label:N")
    if mins is not None and "minutes" in games:  # blue line: minutes played, on their own scale
        played = data[data.result != "Next"].assign(mins=games.minutes.round(0).values)
        most = max(float(played.mins.max()), mins[1] if mins else 0, 1.0)
        scale = alt.Scale(domain=[-most * 0.9, most * 1.08], nice=False)
        side = alt.Axis(orient="right", values=[0, 12, 24, 36, 48], grid=False, title=None if small else "Minutes",
                        titleColor="#60a5fa", labelColor="#60a5fa")
        over_top = alt.Chart(played).encode(x=x, y=alt.Y("mins:Q", scale=scale, axis=side), tooltip=tips).mark_line(
            color="#2563eb", strokeWidth=2.5, interpolate="monotone", point=alt.OverlayMarkDef(fill="#2563eb", size=45))
        if mins and (data.result == "Next").any():  # the range he is expected to play next game
            span = data[data.result == "Next"].assign(low=mins[0], high=mins[1])
            over_top += alt.Chart(span).mark_rule(color="#2563eb", strokeWidth=3, strokeDash=[6, 4]).encode(
                x=x, y=alt.Y("low:Q", scale=scale, axis=side), y2="high:Q")
        chart = alt.layer(chart, over_top).resolve_scale(y="independent")
    elif ranks is not None:  # blue line: every opponent's defense rank, on its own 1-30 scale
        data["rank"] = data.opponent.map(ranks)
        zero = -bottom / (top - bottom)
        low_at = zero + 0.18 * (1 - zero)  # rank 1 sits just above the numbers in the bars
        span = 29 / (0.95 - low_at)
        low = 1 - low_at * span
        ranked = data[data["rank"].notna()].copy()
        blue = alt.Chart(ranked).encode(
            x=x, y=alt.Y("rank:Q", scale=alt.Scale(domain=[low, low + span], nice=False),
                         axis=alt.Axis(orient="right", values=[1, 5, 10, 15, 20, 25, 30], grid=False,
                                       title=None if small else "Defense rank (30 = softest)", titleColor="#7c93b8",
                                       labelColor="#7c93b8")),
            tooltip=tips)
        dots = blue.mark_line(color="#7c93b8", strokeWidth=1.5, opacity=0.8,
                              point=alt.OverlayMarkDef(fill="#7c93b8", size=28))
        chart = alt.layer(chart, dots).resolve_scale(y="independent")
    if small:  # a phone showing the computer layout: little room beside the filters
        return bigger(chart.properties(height=tall or 330))
    if compact:  # narrow bars packed close together
        return bigger(chart.properties(height=380, width=alt.Step(30)))
    return bigger(chart.properties(height=tall or 540))


def on_phone():
    """True when the site is opened on a phone."""
    try:
        return "Mobi" in (st.context.headers.get("User-Agent") or "")
    except Exception:
        return False


def pick_player(df, modified, key):
    """Two matching drop-downs side by side: team first, then every player on that team."""
    latest = latest_teams(modified)
    now = df[df.season == df.season.max()]
    left, right = st.columns(2)
    team = left.selectbox("Team", sorted(now.team.dropna().unique()) + ["All teams"], key=key + "team")
    if team == "All teams":
        return right.selectbox("Player (click and type to search)", sorted(latest.index), key=key + "any")
    # this season's players still on the team, most minutes first
    here = now[now.player.isin(latest[latest == team].index)]
    names = list(here.groupby("player").minutes.mean().sort_values(ascending=False).index)
    if st.session_state.get(key + "pills" + team) not in names:
        st.session_state[key + "pills" + team] = names[0]
    return right.selectbox("Player", names, key=key + "pills" + team)


# ---------- player splits ----------
TABS = {"Points": "points", "Assists": "assists", "Rebounds": "rebounds", "Threes": "threes",
        "Pts+Ast": "pts+ast", "Pts+Reb": "pts+reb", "Reb+Ast": "reb+ast", "Pts+Reb+Ast": "pts+reb+ast",
        "3PA": "three_attempts", "FTA": "fta",
        "FTM": "ftm", "Off reb": "off_reb", "Def reb": "def_reb", "Paint pts": "paint",
        "Pull-up pts": "pullup_pts", "Pull-up att": "pullup_att", "Fast break pts": "fastbreak",
        "2nd chance pts": "second", "Off TO pts": "turnover_pts", "At rim pts": "rim",
        "Mid-range pts": "mid", **{label: c for label, c, _ in PLAY_TYPES},
        **{label: c for _, c, label, _ in SPLITS}}
# everything a defense can be ranked on
FILTER_STATS = ["Points", "Rebounds", "Assists", "Threes", "3PA", "FTA", "FTM", "Off reb", "Def reb", "Paint pts",
                "Pull-up pts", "Pull-up att", "Fast break pts", "2nd chance pts", "Off TO pts",
                "At rim pts", "Mid-range pts"] + [label for label, _, _ in PLAY_TYPES] + [t[2] for t in SPLITS]
# the player's own stats that get tabs and hit rates
HIT_STATS = ["Points", "Rebounds", "Assists", "Threes"]
SHOWN_TABS = ["Points", "Assists", "Rebounds", "Threes", "Pts+Ast", "Pts+Reb", "Reb+Ast", "Pts+Reb+Ast"]


POINT_RANKS = ["Points", "Pull-up pts", "Pull-up att", "At rim pts", "Paint pts", "Mid-range pts",
               "Threes", "3PA", "FTA", "FTM", "Fast break pts", "2nd chance pts", "Off TO pts"]
POINT_RANKS += [label for label, _, _ in PLAY_TYPES]
STAT_RANKS = {"Points": POINT_RANKS, "Rebounds": ["Rebounds", "Off reb", "Def reb"],
              "Assists": ["Assists", "Points", "Threes", "Spot-up pts"] + [t[2] for t in AST_TYPES + AST_PLAYS],
              "Threes": ["Threes", "3PA", "Spot-up pts"] + [t[2] for t in THREE_TYPES]}
PARTS = {"Pts+Ast": ["Points", "Assists"], "Pts+Reb": ["Points", "Rebounds"], "Reb+Ast": ["Rebounds", "Assists"],
         "Pts+Reb+Ast": ["Points", "Rebounds", "Assists"]}


REAL_TYPES = list(synergy.TYPES.values())


@st.cache_data(ttl=3600, show_spinner="Getting the real play types...")
def _real(marker):
    players = synergy.players()
    allowed, ranks = synergy.defence(NAMES)
    if players is None or allowed is None:
        return None
    return players, allowed, ranks


def real_data():
    """(players' points a game by type, what each team allows, its ranks), or None if never fetched."""
    synergy.refresh()
    if not os.path.exists(synergy.PLAYERS):
        return None
    try:
        return _real(os.path.getmtime(synergy.PLAYERS))
    except Exception:
        return None


def real_player(df, player):
    """His points a game from each real play type, and what is left of his average that none of them cover."""
    data = real_data()
    if data is None or plain(player) == "" or synergy.plain(player) not in data[0].index:
        return None
    points = data[0].loc[synergy.plain(player)].rename(synergy.TYPES)
    mine = df[(df.player == player) & (df.season == df.season.max()) & (df.minutes > 0)]
    average = mine.points.mean() if len(mine) else 0
    if points.sum() <= 0:
        return None
    return points, max(average - points.sum(), 0.0)


def real_ranks(label):
    """{opponent: rank} for one real play type."""
    data = real_data()
    if data is None:
        return {}
    code = next(c for c, name in synergy.TYPES.items() if name == label)
    return data[2][code].to_dict()


def full_name(stat):
    """Spell out the two that people read as something else."""
    if str(stat).startswith("real:"):
        return "Real " + stat[5:]
    return {"FTM": "Free throws made", "FTA": "Free throws att", "3PA": "3PT att"}.get(stat, stat)


def rankings_for(df, label):
    """The rankings that have something to do with the stat on the graph, its own first."""
    names = [x for part in PARTS.get(label, [label]) for x in STAT_RANKS.get(part, [part])]
    return [x for x in dict.fromkeys([label] + names) if df[TABS[x]].notna().any()]


def ranking_filters(key, df, only=None, narrow=False):
    """Pick anything the opponent allows, each with its own 1 to 30 range."""
    names = [x for x in FILTER_STATS if df[TABS[x]].notna().any()]
    if only is not None:  # keep anything already picked, so it does not vanish
        names = [x for x in names if x in only or x in st.session_state.get(key, [])]
    chosen = st.multiselect("Opponent ranking filters (offensive rebounds allowed, pull-up points allowed...)",
                            names, key=key, format_func=full_name)
    ranges = {}
    cols = [st, st] if narrow else st.columns(2)
    for i, name in enumerate(chosen):
        ranges[name] = cols[i % 2].slider(f"{full_name(name)} allowed: rank", 1, 30, (21, 30), key=f"{key}_{name}")
    if chosen:
        st.caption("1 = allows the least (toughest), 30 = allows the most (softest), against his position.")
    return ranges


@st.cache_data
def toughness(modified, position, stat):
    """{opponent: rank} for what they allow to this position this season. 1 = toughest."""
    df = load(modified)
    g = df[(df.season == df.season.max()) & (df.position == position)].dropna(subset=[stat])
    allowed = g.groupby(["opponent", "date"])[stat].sum().groupby("opponent").mean()
    return allowed.rank(method="min").to_dict()


def headshot(name, shots):
    """The NBA photo for this player; an empty circle if it will not load."""
    if not os.path.exists(os.path.join(HERE, "Players.csv")):
        return ""
    ids = player_ids(name)
    if not ids:
        return ""
    if shots is not None:
        ids = [i for i in ids if (shots.player_id == i).any()] or ids
    return f"url(https://cdn.nba.com/headshots/nba/latest/1040x760/{int(ids[-1])}.png)"


def next_projection(df, modified, player, label):
    """(projection, opponent) for his next game, the same number as the Player projections page. None if no game."""
    try:
        stamp = model_stamp()
        games, _ = slate(df, modified)
        game = next((g for g in games if g[0] == player), None)
        if game is None:
            return None
        table = all_projections(modified, stamp, tuple(games)).set_index("player")
        if player not in table.index:
            return None
        book = picks(df, modified) if upcoming_lines() is not None else pd.DataFrame()
        if len(book):
            found = book[(book.Player == player) & (book.Stat == label)]
            if len(found):
                return float(found.Projected.iloc[0]), game[3]
        total = 0.0
        for part in PARTS.get(label, [label]):
            col = TABS[part]
            total += (table.at[player, col] * matchup_factor(modified, game[2], game[3], col)
                      * zone_factor(modified, player, game[3], col) * learned(df, col))
        return float(total), game[3]
    except Exception:  # the graph still matters if the model cannot run
        return None


def player_header(player, position, team, photo, games, stat, label, line, projection=None, season=None, odds=None):
    over = int((games[stat] > line).sum())
    rate = over / len(games)
    colour = "#22c55e" if rate >= 0.5 else "#ef4444"
    against = lambda v: "#22c55e" if v > line else "#ef4444"

    def block(title, value, tint):
        return (f'<div style="text-align:center;flex:1"><div style="font-size:.78rem;color:#9aa0ad">{title}</div>'
                f'<div class="pm-num" style="font-size:1.15rem;font-weight:700;color:{tint};white-space:nowrap">{value}</div></div>')

    price = ""
    if odds:
        price = "".join(f' <span style="color:#666">|</span> {word} <span style="color:{tint}">'
                        f'{"N/A" if value is None or pd.isna(value) else format(value, ".2f")}</span>'
                        for word, value, tint in [("O", odds[0], "#22c55e"), ("U", odds[1], "#ef4444")])
    numbers = ("" if season is None else block("SEASON AVG", f"{season:.1f}", against(season))) \
        + block("GRAPH AVG", f"{games[stat].mean():.1f}", against(games[stat].mean())) \
        + block("HIT RATE", f"{rate:.1%} ({over}/{len(games)})", colour)
    if projection is not None:
        numbers += block("PROJECTION", f"{projection[0]:.1f}", "#4f86f7")
    st.markdown(
        '<div style="background:#161719;border:1px solid #2a2c30;border-radius:14px;padding:12px 14px;margin-bottom:8px">'
        '<div style="display:flex;gap:14px;align-items:center">'
        f'<div style="width:62px;height:62px;flex:none;border-radius:50%;border:2px solid #4f86f7;'
        f'background:#0a0a0a {photo} center/cover"></div>'
        f'<div><div style="font-size:1.25rem;font-weight:700">{player} <span style="color:#9aa0ad;font-size:.9rem">'
        f'{position} · {team}</span></div>'
        f'<div class="pm-num" style="display:inline-block;background:#232427;border-radius:8px;padding:4px 10px;'
        f'margin-top:4px;font-weight:700">{line:g} {label}{price}</div></div></div>'
        f'<div style="display:flex;gap:6px;margin-top:10px;max-width:640px">{numbers}</div></div>',
        unsafe_allow_html=True)


def vs_court(mine, defense, assists):
    """One label per zone: his share | the defense's rank. Green = soft, red = tough."""
    share, rank = ("assist_share", "assisted_rank") if assists else ("shots_share", "points_rank")
    colours, labels = {}, {}
    for zone, r in mine.iterrows():
        d = int(defense.loc[zone, rank])
        colours[zone] = f"hsl({(d - 1) / 29 * 120:.0f}, 70%, 40%)"
        labels[zone] = [f"{r[share]:.0f}% | #{d}"]
    return court_svg(colours, labels, pill=True)


def zones_panel(df, shots, z, player, opp, group, window, stat):
    st.markdown("#### Shooting zones")
    if shots is None or z is None:
        st.info("No games folder found. Run zones.py first.")
        return
    view = st.segmented_control("View", ["Player", "vs", "Opp defense"], default="vs",
                                key="split_zone_view", label_visibility="collapsed") or "vs"
    n = 0 if window == "Season" else int(window[1:])
    assists = "assists" == stat
    word = "assists" if assists else "points"
    mine, played = player_zones(df, shots, player, n)
    if mine is None:
        st.info("No shot data for this player this season.")
        return
    defense = zone_summary(against(z, shots, group), n).loc[opp]
    share = "assists" if assists else "shots"
    if view == "Player":
        show_court(player_court(mine, defense, opp, assists))
        st.caption(f"{player}, {played} games. The last line in each zone is the {opp} rank "
                   f"and share of {word} allowed.")
    elif view == "Opp defense":
        show_court(court_map(defense, "assisted_rank" if assists else "points_rank"))
        st.caption(f"{word.title()} the {opp} allow to {group.lower()}. 1 = toughest, 30 = softest.")
    else:
        show_court(vs_court(mine, defense, assists))
        st.caption(f"Left number: share of his {share} from that zone. Right number: {opp} rank against "
                   f"{group.lower()} for {word} there (1 = toughest, 30 = softest).")
    with st.expander("Zone numbers"):
        mine, defense = mine.loc[list(COURT_ZONES.values())], defense.loc[list(COURT_ZONES.values())]
        if assists:
            columns = {"His assists": mine.assists.round(1).values,
                       "His %": mine.assist_share.round(0).values,
                       "Rank": defense.assisted_rank.astype(int).values,
                       "Allowed": defense.assisted.round(1).values,
                       "Allowed %": defense.assist_share.round(0).values}
        else:
            columns = {"His points": mine.points.round(1).values,
                       "His % of shots": mine.shots_share.round(0).values,
                       "His FG%": mine.fg.round(0).values,
                       "Rank": defense.points_rank.astype(int).values,
                       "Allowed": defense.points.round(1).values,
                       "Allowed %": defense.points_share.round(0).values}
        st.dataframe(pd.DataFrame({"Zone": list(COURT_ZONES), **columns}), hide_index=True, width="stretch")


def style_table(df, modified, by):
    """How each player scores or passes, as shares: one row each, one table per source."""
    now = df[(df.season == df.season.max()) & (df.minutes > 0)]
    games = now.player.value_counts()
    names = games[games >= 5].index
    zm, data = zone_matchup(modified), real_data()
    blocks = []
    if zm and by in ("Shooting zones", "Passing style"):
        rows = {n: zm.shares(n, "assists" if by == "Passing style" else "points")[0] for n in names}
        blocks.append(pd.DataFrame({n: s for n, s in rows.items() if s is not None}).T)
    if by == "Passing style":
        cols = [c for _, c, _, _ in AST_TYPES if c in now]
        if cols:
            made = now.groupby("player")[cols].sum()
            blocks.append(made.div(made.sum(axis=1).replace(0, np.nan), axis=0).dropna())
    if by == "Play types" and data is not None:
        rows = {n: data[0].loc[synergy.plain(n)] for n in names if synergy.plain(n) in data[0].index}
        t = pd.DataFrame(rows).T
        blocks.append(t.div(t.sum(axis=1).replace(0, np.nan), axis=0).dropna())
    return [b.reindex([n for n in b.index if n in names]) for b in blocks if len(b)]


def similar_style(df, modified, player, by, many=15):
    """The players most like him: by his mix of play types, shooting zones or assists, or threes taken."""
    if by == "3s taken":
        now = df[(df.season == df.season.max()) & (df.minutes > 0)]
        games = now.player.value_counts()
        tried = now.groupby("player").three_attempts.mean().reindex(games[games >= 5].index).dropna()
        if player not in tried:
            return []
        return list((tried - tried[player]).abs().drop(player).sort_values().head(many).index)
    blocks = [b for b in style_table(df, modified, by) if player in b.index]
    if not blocks:
        return []
    # 0 = the same mix, 1 = nothing in common, averaged over the sources both players have
    apart = pd.concat([(b - b.loc[player]).abs().sum(axis=1) / 2 for b in blocks], axis=1, join="inner")
    return list(apart.mean(axis=1).drop(player).sort_values().head(many).index)


def shot_type_bar(df, player, position, opp):
    """His points split three ways, each with the opponent's rank against his position."""
    groups = {"Catch & shoot (est.)": ["spot"], "Near the basket": ["drive", "cut", "putback", "floater", "hook", "rimother"],
              "Off the dribble": ["pullup_pts", "stepback", "otherjump", "fade"]}
    every = [c for cols in groups.values() for c in cols]
    if any(c not in df for c in every):
        return
    season = df[(df.season == df.season.max()) & (df.minutes > 0)].dropna(subset=every)
    mine = season[season.player == player]
    total = mine[every].sum().sum()
    if not total:
        return
    cells = []
    for name, cols in groups.items():
        part = season[season.position == position]
        allowed = part.assign(v=part[cols].sum(axis=1)).groupby(["opponent", "date"]).v.sum().groupby("opponent").mean()
        rank = allowed.rank(method="min").get(opp)
        share = 100 * mine[cols].sum().sum() / total
        back = "#3a3d42" if rank is None else "#b4534b" if rank <= 10 else "#f4c521" if rank <= 20 else "#afbb5a"
        tag = f"{share:.0f}%" + ("" if rank is None else f" | #{int(rank)}")
        cells.append(f'<div style="flex:1;text-align:center;min-width:0">'
                     f'<div style="color:#9aa0ad;font-size:.8rem;padding-bottom:4px">{name}</div>'
                     f'<div style="background:{back};padding:14px 2px;border-radius:8px"><span class="pm-num" style="background:#fff;color:#111;'
                     f'border-radius:5px;padding:2px 7px;font-weight:700;white-space:nowrap">{tag}</span></div></div>')
    st.markdown("#### Shot type analysis")
    st.markdown(f'<div style="display:flex;gap:2px;max-width:640px;margin-bottom:6px;align-items:flex-end">{"".join(cells)}</div>',
                unsafe_allow_html=True)
    st.caption(f"Share of his points, and the {opp} rank against {position} (1 = toughest, 30 = softest).")


@st.cache_data(show_spinner="Working out who was on the court (the first time takes a minute)...")
def lineup_table(folder, changed):
    try:
        lineups.update(folder)
    except OSError:
        pass  # cannot write here: show what is already saved
    return lineups.load()


def on_court():
    folder = games_folder()
    if folder is None:
        return lineups.load()
    return lineup_table(folder, os.path.getmtime(folder))


def lineup_panel(df, player, team, opp):
    """Every teammate's line, with the players you switch On or Off."""
    season = df[(df.season == df.season.max()) & (df.minutes > 0)]
    latest = latest_teams(os.path.getmtime(CSV))
    clubs = [team] + ([opp] if opp != team else [])
    club = st.segmented_control("Team", clubs, default=team, key="lineup_club" + team + opp,
                                format_func=lambda t: f"{t} · Teammates" if t == team else f"{t} · Opponent",
                                label_visibility="collapsed") or team
    how = st.segmented_control("Count", ["Games with / without", "On / off court"], default="Games with / without",
                               key="lineup_how", label_visibility="collapsed") or "Games with / without"
    court = how == "On / off court"
    mine = season[season.team == club]  # games played for this team
    names = [n for n in mine.groupby("player").minutes.mean().sort_values(ascending=False).index
             if latest.get(n) == club]
    if not names:
        st.info("No games for this team yet.")
        return
    stints = None
    if court:
        stints = on_court()
        number = next((i for i, n in scores.TEAMS.items() if n == club), None)
        stints = stints[(stints.team == number) & stints.game_id.isin(mine.game_id)]
        if stints.empty:
            st.info("On and off the court needs the full game files. On your PC run: py lineups.py. "
                    "Games with / without works now.")
            return
    report = injury_report()
    status = {n: report.get(plain(n), ("", ""))[0] for n in names}
    keys = {n: f"onoff_{club}_{n}" for n in names}
    on = [n for n in names if st.session_state.get(keys[n]) == "On"]
    off = [n for n in names if st.session_state.get(keys[n]) == "Off"]
    games_of = {n: set(mine[mine.player == n].game_id) for n in names}
    ids = {n: set(player_ids(n)) for n in names} if court else {}

    def figures(name, on, off):
        """(points, rebounds, assists, threes), and what they are averaged over."""
        if court:
            rows = stints[stints.player.isin(ids[name])]
            for other in on:
                if other != name:
                    rows = rows[[bool(ids[other] & set(map(int, m.split()))) for m in rows.mates]]
            for other in off:
                rows = rows[[not (ids[other] & set(map(int, m.split()))) for m in rows.mates]]
            minutes = rows.seconds.sum() / 60
            if minutes < 1:
                return None, 0
            return [rows[s].sum() * 36 / minutes for s in ["points", "rebounds", "assists", "threes"]], minutes
        played = set(games_of[name])
        for other in on:
            played &= games_of[other]
        for other in off:
            played -= games_of[other]
        rows = mine[(mine.player == name) & mine.game_id.isin(played)]
        if rows.empty:
            return None, 0
        return [rows[s].mean() for s in ["points", "rebounds", "assists", "threes"]], len(rows)

    words = ("Per 36 minutes on the court" if court else "Averages per game") + " · green and red are the change"
    picked = ([f"With {', '.join(on)}"] if on else []) + ([f"Without {', '.join(off)}"] if off else [])
    st.caption(f"This season · {words}")
    if picked:
        c = st.columns([4, 1], vertical_alignment="center")
        c[0].markdown(f"**{' · '.join(picked)}**")
        c[1].button("Clear", key="lineup_clear",
                    on_click=lambda: st.session_state.update({k: None for k in keys.values()}))

    ready = [n for n in names if not is_out(status[n])]
    groups = [("STARTERS · PROJECTED", ready[:5]), ("BENCH", ready[5:]),
              ("NOT EXPECTED TO PLAY", [n for n in names if is_out(status[n])])]
    shots = get_shots()
    with st.container(key="lineup_rows"):
        for title, group in groups:
            if not group:
                continue
            st.markdown(f'<div class="pm-num" style="color:#9aa0ad;font-weight:700;margin-top:6px">{title}</div>',
                        unsafe_allow_html=True)
            if title == "NOT EXPECTED TO PLAY":
                st.button("All off", key="lineup_all_off" + club,
                          on_click=lambda g=group: st.session_state.update({keys[n]: "Off" for n in g}))
            for n in group:
                left, right = st.columns([11, 4], vertical_alignment="center")
                now, over = (None, 0) if n in off else figures(n, on, off)
                before, _ = figures(n, [], [])
                cells = ""
                for i, head in enumerate(["PTS", "REB", "AST", "3PM"]):
                    value, change = "–", ""
                    if now:
                        value = f"{now[i]:.1f}"
                        gap = now[i] - before[i]
                        if picked and abs(gap) >= 0.05:
                            change = f'<span style="color:{"#22c55e" if gap > 0 else "#ef4444"}">{gap:+.1f}</span>'
                    cells += (f'<div style="flex:1;text-align:center;min-width:0"><div style="font-size:.65rem;'
                              f'color:#9aa0ad">{head}</div><div class="pm-num" style="font-weight:700;font-size:.9rem;white-space:nowrap">{value}</div>'
                              f'<div style="font-size:.7rem;height:.9rem;line-height:.9rem">{change}</div></div>')
                sample = "" if n in off else f" · {over:.0f} mins" if court else f" · {over} game{'' if over == 1 else 's'}"
                who = f"{n[0]}. {n.split(' ', 1)[-1]}"
                weight = "color:#4f86f7" if n == player else ""
                left.markdown(
                    f'<div style="display:flex;gap:6px;align-items:center;margin-bottom:1.1rem;line-height:1.25">'
                    f'<div style="width:34px;height:34px;flex:none;border-radius:50%;border:1px solid #3a3d42;'
                    f'background:#0a0a0a {headshot(n, shots)} center/cover"></div>'
                    f'<div style="width:82px;flex:none;line-height:1.2;font-size:.85rem"><div style="font-weight:600;{weight}">'
                    f'{html.escape(who)}</div><div style="font-size:.7rem;color:#9aa0ad">'
                    f'{mine[mine.player == n].position.iloc[-1]}{sample}</div></div>{cells}</div>',
                    unsafe_allow_html=True)
                right.segmented_control(n, ["On", "Off"], key=keys[n], label_visibility="collapsed")


def similar_panel(df, player, position, opp, stat, label, modified):
    st.markdown(f"#### Similar players: {label} vs {opp}")
    now = df[df.season == df.season.max()].dropna(subset=[stat])
    ways = {"assists": ["Passing style"], "rebounds": [], "threes": ["3s taken"],
            "reb+ast": ["Passing style"]}.get(stat, ["Play types", "Shooting zones"])
    by = st.selectbox("Similar by", ["Position"] + ways, key="split_sim_by" + stat)
    like = [] if by == "Position" else similar_style(df, modified, player, by)
    if by != "Position":
        if not like:
            st.info("Not enough data on him to find players like him yet.")
            return
        st.caption("Most alike: " + ", ".join(like) + ".")
    low, high = st.slider("Minutes played in the game", 0, 48, (20, 48), key="split_sim_minutes")
    usual = now.groupby("player")[stat].mean()
    same = now.position == position if by == "Position" else now.player.isin(like)
    vs = now[(now.opponent == opp) & same & (now.player != player) & now.minutes.between(low, high)].sort_values(["date", "minutes"], ascending=False)
    vs = vs[vs.player.map(usual) > 0]
    if len(vs):
        vs = vs[saved_lines(vs, stat).notna()]  # only games that had a line saved
    if vs.empty:
        st.info("No games with a saved line match yet.")
        return
    line = saved_lines(vs, stat)
    diff = vs[stat] - line
    percent = 100 * diff / line.where(line > 0)
    have = vs[stat] != line
    over = vs[stat] > line
    cells = [("AVG DIFF", f"{diff.mean():+.2f}", diff.mean() > 0), ("AVG DIFF %", f"{percent.mean():+.0f}%", percent.mean() > 0),
             ("HIT RATE", f"{over[have].mean():.1%}<br>({over[have].sum()}/{have.sum()})" if have.any() else "-",
              bool(have.any()) and over[have].mean() >= 0.5)]
    st.markdown('<div style="display:flex;max-width:520px;margin:6px 0 10px">' + "".join(
        f'<div style="flex:1;text-align:center"><div style="font-size:.78rem;color:#9aa0ad">{t}</div><div class="pm-num" '
        f'style="font-size:1.15rem;font-weight:700;color:{"#22c55e" if good else "#ef4444"}">{v}</div></div>'
        for t, v, good in cells) + '</div>', unsafe_allow_html=True)
    table = pd.DataFrame({"Date": vs.date.dt.strftime("%b %d"), "Team": vs.team, "Player": vs.player,
                          "Line": line, "Result": vs[stat].astype(int), "Diff %": percent})
    colour = lambda v: f"background-color: {'#166534' if v > 0 else '#991b1b'}; color: white"
    beaten = pd.DataFrame("", index=table.index, columns=table.columns)
    beaten.loc[have & over, "Line"] = beaten.loc[have & over, "Result"] = colour(1)
    beaten.loc[have & ~over, "Line"] = beaten.loc[have & ~over, "Result"] = colour(-1)
    st.dataframe(table.style.apply(lambda _: beaten, axis=None).map(colour, subset=["Diff %"])
                 .format({"Diff %": "{:+.0f}%", "Line": "{:g}"}, na_rep="-"),
                 hide_index=True, width="stretch", height="content")
    st.caption((f"Players listed as {position}. " if by == "Position" else "") + f"Only games with a saved line are shown (from 26 Dec), "
               "and Line is the last one saved before that game. Diff % is the result against that line.")


def scoring_panel(games):
    """How he scored in the games currently shown (only those with a game file)."""
    have = games.dropna(subset=["pullup_pts"])
    total = have.points.sum()
    if have.empty or not total:
        return
    sources = {"Pull-up jumpers": have.pullup_pts, "In the paint": have.paint, "Free throws": have.ftm,
               "Threes": 3 * have.threes, "Fast break": have.fastbreak, "2nd chance": have.second,
               "Off turnovers": have.turnover_pts}
    table = pd.DataFrame({"How": list(sources), "Points per game": [v.mean() for v in sources.values()],
                          "Share of his points": [100 * v.sum() / total for v in sources.values()]})
    with st.container(border=True, key="box_scoring"):
        st.markdown("#### Where his points come from")
        st.dataframe(table, hide_index=True, width="stretch", column_config={
            "Points per game": st.column_config.NumberColumn(format="%.1f"),
            "Share of his points": st.column_config.NumberColumn(format="%.0f%%")})
        st.caption(f"{len(have)} of the games shown above. These overlap (a pull-up three is also a three), "
                   "so they add up to more than 100%.")
        if not have.pullup_pts.sum():
            st.warning("No pull-ups found in your game files, so that 0 is not real.")


def chips(title, words):
    pills = "".join(
        f'<span style="display:inline-block;border:1px solid #4f86f7;border-radius:999px;'
        f'padding:1px 10px;margin:0 6px 4px 0;font-size:0.82rem">{html.escape(str(a))}</span>'
        for a in words)
    st.markdown(f'<div style="padding-bottom:14px"><b>{title}:</b>&nbsp; {pills}</div>', unsafe_allow_html=True)


def rank_box(rank):
    """A small pill in a table: red (1 = toughest), yellow, then green (30 = softest)."""
    if rank is None or pd.isna(rank):
        return '<td style="border:none;text-align:center;color:#8b919e">-</td>'
    back, words = ("#dc2626", "#fff") if rank <= 10 else ("#facc15", "#111") if rank <= 20 else ("#16a34a", "#fff")
    return (f'<td style="border:none;text-align:center;padding:4px 10px"><span class="pm-num" style="display:inline-block;'
            f'min-width:52px;border-radius:7px;padding:1px 8px;font-weight:700;background:{back};color:{words}">'
            f'#{int(rank)}</span></td>')


def rank_grid(heads, rows):
    """rows = [(name, [cells already made with rank_box or plain td])]"""
    top = "".join(f'<th style="border:none;text-align:{"left" if not i else "center"};padding:4px 10px;'
                  f'font-size:0.85rem;color:#8b919e">{html.escape(h)}</th>' for i, h in enumerate(heads))
    body = "".join(f'<tr><td style="border:none;padding:4px 10px">{html.escape(n)}</td>{"".join(c)}</tr>'
                   for n, c in rows)
    st.markdown(f'<table style="border-collapse:separate;border-spacing:4px;border:none;margin-bottom:12px">'
                f'<tr>{top}</tr>{body}</table>', unsafe_allow_html=True)


def stat_rank_grid(df, modified, opp, position, names, window, title, narrow=False):
    """Where this opponent ranks now for each thing they allow, the same way the filters rank it."""
    soon = (pd.Timestamp.today().normalize() + pd.Timedelta(days=2),)
    cells = []
    for name in names:
        rank = span_ranks(modified, position, TABS[name], span_games()).get(opp)
        cells.append((f"{full_name(name)} allowed", [rank_box(rank)]))
    st.markdown(f"**{title}** (1 = toughest, 30 = softest)")
    if narrow:
        rank_grid(["Stat", "Rank"], cells)
        return
    half = (len(cells) + 1) // 2
    for col, part in zip(st.columns(2), [cells[:half], cells[half:]]):
        with col:
            rank_grid(["Stat", "Rank"], part)


def zone_rank_grid(df, modified, z, opp, player, window):
    """Where this opponent ranks in every shot zone, beside how much of his game comes from there."""
    this = z[z.date >= df[df.season == df.season.max()].date.min()]
    zm = zone_matchup(modified)
    shares = {}
    for kind, stat in [("points", "points"), ("assists", "assists")]:
        share = zm.shares(player, stat)[0] if zm else None
        shares[kind] = share
    measures = list(MEASURES)
    tables = {(zone, m): zone_table(zone_games(this, zone, m), window=window) for zone in ZONES for m in measures}
    rows = []
    for zone, code in ZONES.items():
        cells = []
        for kind in ["points", "assists"]:
            text = "-" if shares[kind] is None else f"{100 * shares[kind].get(code, 0):.0f}%"
            cells.append(f'<td style="border:none;text-align:center">{text}</td>')
        for m in measures:
            t = tables[(zone, m)]
            cells.append(rank_box(t["rank"].get(opp)))
        rows.append((zone, cells))
    st.markdown(f"**{opp} by shot zone** (1 = toughest, 30 = softest, all positions)")
    rank_grid(["Zone", "His points", "His assists", "Shots rank", "Makes rank", "Assists rank"], rows)


def top_plays(mine, most=2):
    """The play types he scores from most (at least 15% of his points)."""
    total = mine.dropna(subset=["drive"]).points.sum()
    if not total:
        return []
    share = {label: mine[c].sum() / total for label, c, _ in PLAY_TYPES}
    return [x for x in sorted(share, key=share.get, reverse=True)[:most] if share[x] >= 0.15]


def real_table(df, player, opp):
    """Rows for the real play types: (name, points a game, share, opponent allows, rank)."""
    real, data = real_player(df, player), real_data()
    if not real or opp not in data[1].index:
        return None
    points, rest = real
    total = points.sum() + rest
    allowed, ranks = data[1].rename(columns=synergy.TYPES), data[2].rename(columns=synergy.TYPES)
    rows = [(name, value, value / total, allowed.at[opp, name], int(ranks.at[opp, name]))
            for name, value in points.sort_values(ascending=False).items()]
    if rest >= 0.05:
        rows.append(("Not listed", rest, rest / total, None, None))
    return rows


def real_panel(df, player, opp):
    rows = real_table(df, player, opp)
    if rows is None:
        return False
    total = sum(r[1] for r in rows)
    st.markdown(f"**Play type analysis: {player} v {opp}**")
    line = 'border:none;border-bottom:1px solid #26282c;padding:9px 6px'
    body = "".join(
        f'<tr><td style="{line}">{html.escape(n)}</td>'
        f'<td style="{line};text-align:right;white-space:nowrap">{v:.1f} <span style="color:#8b919e;display:inline-block;'
        f'min-width:56px">({100 * share:.0f}%)</span></td>'
        + rank_box(r).replace("border:none;", line + ";") + "</tr>"
        for n, v, share, a, r in rows)
    heads = "".join(f'<th style="{line};text-align:{side};color:#9aa0ad;font-size:.8rem">{h}</th>' for h, side in
                    [("PLAY TYPE", "left"), ("PLAYER POINTS", "right"), ("OPP DEF RANK", "center")])
    st.markdown(f'<table style="width:100%;max-width:640px;border-collapse:collapse;border:none;margin-bottom:8px">'
                f'<tr>{heads}</tr>{body}</table>', unsafe_allow_html=True)
    st.caption(f"{total:.1f} points a game in total.")
    st.caption("Real NBA (Synergy) numbers for the whole season, so the last-games buttons do not change them. "
               "The opponent figures are for all positions. Not listed is the part of his average the source "
               "does not break down.")
    return True


def play_type_panel(df, modified, player, position, opp):
    """Every way he scores, beside how much of it this opponent allows to his position."""
    mine = df[(df.player == player) & (df.season == df.season.max()) & (df.minutes > 0)].dropna(subset=["drive"])
    if mine.empty or not mine.points.sum():
        st.info("Play types come from the games folder, and there are no games for him there yet.")
        return
    column = {name: c for c, name in FILE_STATS.items()}
    soon = (pd.Timestamp.today().normalize() + pd.Timedelta(days=2),)
    rank_of = {"Pull-up points": "Pull-up pts", **{name: label for label, _, name in PLAY_TYPES}, "FT made": "FTM"}
    points = {name: mine[column[name]] for _, name in BREAKDOWN}
    points["FT made"] = mine.ftm
    tried = {name: mine[column[name + " tried"]] for _, name in BREAKDOWN}
    # a miss has no assist to go by, so plain jumpers are split the way his makes are
    both = tried["Spot-up points"] + tried["Other jumper points"]
    spot, other = points["Spot-up points"].sum(), points["Other jumper points"].sum()
    if spot + other:
        tried["Spot-up points"] = both * spot / (spot + other)
        tried["Other jumper points"] = both * other / (spot + other)
    all_points, all_tried = sum(x.sum() for x in points.values()), sum(x.sum() for x in tried.values())
    cell = lambda text: f'<td style="border:none;text-align:center">{text}</td>'
    rows = []
    for name, key in BREAKDOWN + [("Free throws", "FT made")]:
        shots = tried.get(key, mine.fta_file)
        rank = span_ranks(modified, position, TABS[rank_of[key]], span_games()).get(opp)
        rows.append((points[key].sum(), name, [
            cell(f"{shots.mean():.1f}" + (" FTs" if key == "FT made" else "")),
            cell("-" if key == "FT made" else f"{100 * shots.sum() / max(all_tried, 1):.0f}%"),
            cell(f"{points[key].mean():.1f}"), cell(f"{100 * points[key].sum() / max(all_points, 1):.0f}%"),
            rank_box(rank)]))
    rows.sort(key=lambda r: -r[0])
    total = [cell(f"<b>{sum(x.mean() for x in tried.values()):.1f}</b>"), cell("<b>100%</b>"),
             cell(f"<b>{all_points / len(mine):.1f}</b>"), cell("<b>100%</b>"), rank_box(None)]
    st.markdown(f"**How {player} scores, and where {opp} rank against {position}** (1 = toughest, 30 = softest)")
    rank_grid(["Play type", "Shots a game", "Share of shots", "Points a game", "Share of points", f"{opp} rank"],
              [(n, c) for _, n, c in rows] + [("Total", total)])
    st.caption("Every shot is in exactly one row, going by how the play-by-play describes it, so nothing is left "
               "out or counted twice. Spot-up means an assisted jump shot with no dribble move, so it is an estimate, and misses are split "
               "between spot-ups and other jumpers the same way his makes are. "
               f"Ranks are for {span_words()}.")


def menu_choices(label):
    """[(group, what it counts, {name: (column, ranking)})] for the stat on the graph."""
    points = {name: (col, "Pull-up pts" if name == "Pull-up" else "FTM" if name == "Free throws" else name + " pts")
              for name, col in shot_type_columns().items()}
    groups = {"Points": ("Points", "points", points),
              "Assists": ("Assist", "assists", {n: (c, r) for n, c, r, _ in AST_TYPES}),
              "Rebounds": ("Rebound", "rebounds", {"Offensive": ("off_reb", "Off reb"),
                                                   "Defensive": ("def_reb", "Def reb")}),
              "Threes": ("Three", "threes", {n: (c, r) for n, c, r, _ in THREE_TYPES})}
    found = [groups[x] for x in PARTS.get(label, [label]) if x in groups]
    if "Assists" in PARTS.get(label, [label]):  # who the assists go to, beside where from
        found.append(("Assist to", "assists", {n: (c, r) for n, c, r, _ in AST_PLAYS}))
    return found


def filter_box(df, modified, z, player, label):
    """Every defensive ranking beside the graph, with the opponent's place in each. Picking one moves the
    blue line, and the slider under it keeps only games against that range."""
    mine = df[(df.player == player) & (df.season == df.season.max()) & (df.minutes > 0)]
    if mine.empty:
        return
    position, team = mine.sort_values("date")[["position", "team"]].iloc[-1]
    coming = next_opponent(team)
    clubs = set(df[df.season == df.season.max()].opponent.dropna())
    opp = st.session_state.get("rank_for" + team) or (coming[0] if coming and coming[0] in clubs else None)
    soon = (pd.Timestamp.today().normalize() + pd.Timedelta(days=2),)

    options = {}  # name in the list -> (words before the rank, stat or None, zone ranking or None)
    real = real_player(df, player)
    estimates = {t[0] for t in PLAY_TYPES} | {"Pull-up pts"}
    if real and "Points" in PARTS.get(label, [label]):
        points, rest = real
        total = points.sum() + rest
        for name, value in points.sort_values(ascending=False).items():
            options[f"Real: {name}"] = (f"{name} {100 * value / total:.0f}%", f"real:{name}", None)
    if "drive" in df:
        files = mine.dropna(subset=["drive"])
        for group, word, types in menu_choices(label):
            if real and group == "Points":
                continue
            totals = {name: files[col].sum() for name, (col, _) in types.items()}
            total = sum(totals.values())
            for name in sorted(totals, key=totals.get, reverse=True):
                if total > 0:
                    stat = types[name][1]
                    options[f"{group}: {name}"] = (f"{name} {100 * totals[name] / total:.0f}%", stat, None)
    listed_ = {v[1] for v in options.values()}
    for name, (kind, what) in blue_line_choices(df, z, label).items():
        if kind == "zone":
            options[name] = (name, None, what)
        elif kind == "stat" and what not in listed_ and not (real and what in estimates):
            if what.startswith("Ast ") and "Assists" not in PARTS.get(label, [label]):
                continue  # who a team lets assist only matters for assists
            options[name] = (full_name(what), what, None)
    this = None if z is None else z[z.date >= df[df.season == df.season.max()].date.min()]

    games_back = span_games()

    def words(key):
        if key is None:
            return f"{label} (normal)"
        text, stat, zone = options[key]
        if stat == "3PA":
            text = "3PT att allowed"
        if opp:
            if stat and stat.startswith("real:"):
                rank = real_ranks(stat[5:]).get(opp)
            elif stat:
                rank = span_ranks(modified, position, TABS[stat], games_back).get(opp)
            else:
                rank = zone_table(zone_games(this, *zone), window=games_back)["rank"].get(opp)
            if rank is not None and not pd.isna(rank):
                colour = "red" if rank <= 10 else "gray" if rank <= 20 else "green"
                text += f" :{colour}[#{int(rank)}]"
        return text

    key = "side_pick" + label + player

    def show():
        picked = st.session_state.get(key)
        st.session_state["rank_line"] = True
        if picked is None:
            stat = rankings_for(df, label)[0]
            st.session_state["rank_on" + label] = f"{full_name(stat)} allowed"
            st.session_state.pop("side_stat", None)
            return
        _, stat, zone = options[picked]
        st.session_state["rank_on" + label] = f"{full_name(stat)} allowed" if stat else picked
        st.session_state["side_stat"] = (player, label, stat)
        st.session_state["side_range" + label] = (1, 30)

    st.markdown("**Filters**" + (f" v {opp}" if opp else ""))
    groups = {"Team defense": [], "Play types": [], "Shooting zones": []}
    for name, (_, stat, zone) in options.items():
        groups["Shooting zones" if zone else "Play types" if ":" in name and not name.startswith("Zone")
               else "Team defense"].append(name)

    def chosen(group):
        value = st.session_state.get(f"{key}_{group}")
        for other in groups:  # one chip at a time across all the groups
            if other != group:
                st.session_state[f"{key}_{other}"] = None
        st.session_state[key] = value
        show()

    for group, names in groups.items():
        if names:
            st.pills(group.upper(), names, format_func=words, key=f"{key}_{group}", on_change=chosen, args=(group,))
    picked = st.session_state.get(key)
    if picked and options.get(picked, (None, None))[1]:
        st.slider("Only games against ranks", 1, 30, (1, 30), key="side_range" + label)
    st.caption("% = his share. Box = opponent rank (1 = toughest, 30 = softest)."
               + (" Play types are the real NBA ones: whole season, all positions." if real else ""))


def player_page(df, modified, z):
    with st.container(border=True, key="box_pick"):
        st.session_state.setdefault("split_stat", "Points")
        player = pick_player(df, modified, "split_")
        label = st.segmented_control("Stat", SHOWN_TABS, key="split_stat",
                                     label_visibility="collapsed") or "Points"
        stat = TABS[label]
        view = st.segmented_control("Look at", ["Graph", "Shooting", "Play types", "Lineups", "Similar", "Stats"],
                                    default="Graph", key="split_view", label_visibility="collapsed") or "Graph"
    for name in ("graph_height", "mins_line", "rank_line"):  # remembered while another view is open
        if name in st.session_state:
            st.session_state[name] = st.session_state[name]

    mine = df[df.player == player].sort_values("date")
    position = mine.position.iloc[-1]
    team = mine.team.iloc[-1]
    recent = mine[mine.season == mine.season.max()][stat].dropna()
    if recent.empty:
        st.info("No data for this stat. It comes from the games folder.")
        return
    top_line = st.container()  # the header sits here, above the filters
    real = odds = None
    book = upcoming_lines()
    if book is not None:
        found = book[(book.player.map(plain) == plain(player)) & (book.stat == stat)]
        if len(found):
            real = float(found.line.iloc[0])
            if "over_odds" in found:
                odds = (found.over_odds.iloc[0], found.under_odds.iloc[0])

    match_slot = st.container()  # Shooting, Play types, Similar and Stats show here, above the filters
    main_box = st.container(border=True, key="box_line")  # the graph on the left, every filter on the right
    with main_box:
        chart_area, side = st.columns([5, 2])
    with chart_area:
        graph_box = st.container()
        c = st.columns([1, 3])
        st.session_state.setdefault(f"line_{player}_{stat}", real or float(int(recent.median())) + 0.5)
        line = c[0].number_input("Line", 0.0, 120.0, step=0.5, key=f"line_{player}_{stat}")
        guess, guess_from = tonight_minutes(df, modified, player)
        near = None
    with side.container(key="side_filters"):
        with st.expander("Season & Games"):
            years = sorted(mine.season.unique(), reverse=True)
            seasons = st.multiselect("Seasons", years, default=years[:1], key="split_seasons" + player)
            st.session_state.setdefault("split_last", "15" if on_phone() else "Max")
            shown_last = st.segmented_control("Last games", ["10", "15", "20", "Max"], key="split_last") or "Max"
            last = 0 if shown_last == "Max" else int(shown_last)
        with st.expander("Splits"):
            opps = st.multiselect("Against teams", sorted(df.opponent.dropna().unique()))
            venue = st.selectbox("Home or away", ["Both", "Home", "Away"])
            teammates = sorted(df[df.team.isin(mine.team.unique())].player.dropna().unique())
            teammates = [p for p in teammates if p != player]
            with_p = st.multiselect("With teammates", teammates)
            without_p = st.multiselect("Without teammates", teammates)
            rest = st.selectbox("Rest", ["Any", "Back-to-back", "1+ days off"])
        with st.expander("Player Stats"):
            top = int(max(mine.minutes.max(), 1)) + 1
            lo, hi = st.slider("Minutes", 0, top, (0, top))
            if not pd.isna(guess):
                near = (max(int(round(guess)) - 5, 0), int(round(guess)) + 5)
                if not st.toggle(f"Expected minutes ({near[0]} to {near[1]})", key="exp_mins",
                                 help=f"Only games where he played about {guess:.0f} minutes, from {guess_from}."):
                    near = None
        with st.expander("Opponent Rankings"):
            st.segmented_control("Timeframe (each opponent's games)", list(SPANS), key="rank_span", default="Season")
            clubs = sorted(df[df.season == df.season.max()].opponent.dropna().unique())
            coming = next_opponent(team)
            facing = st.selectbox("Show ranks for (his next opponent is picked)", clubs,
                                  index=clubs.index(coming[0]) if coming and coming[0] in clubs else 0,
                                  key="rank_for" + team)
            lo_rank, hi_rank = st.slider("Opponent rank vs his position (1 = toughest, 30 = softest)",
                                         1, 30, (1, 30))
            window = span_games() or 100  # set by the "Rankings over" buttons above the graph
            st.caption(f"Ranks use {span_words()}.")
            filter_box(df, modified, z, player, label)  # play types and every other ranking
            mine_ranks = rankings_for(df, label)
            every = st.session_state.get("all_ranks", False)
            stat_rank_grid(df, modified, facing, position, mine_ranks, window,
                           f"{facing} against {position}: {label.lower()}", narrow=True)
            if "Spot-up pts" in mine_ranks:
                st.caption("Spot-up is an estimate: assisted jump shots with no dribble move in the play-by-play.")
            allow = ranking_filters("split_rank", df, None if every else mine_ranks, narrow=True)
            st.toggle("All rankings", key="all_ranks")
            if every:
                others = [x for x in FILTER_STATS if x not in mine_ranks and df[TABS[x]].notna().any()]
                stat_rank_grid(df, modified, facing, position, others, window, "Everything else", narrow=True)
        zone = "Any"
        if z is not None:
            with st.expander("Shot zone"):
                st.caption("This season only. Teams need at least 5 earlier games to be ranked.")
                ranks_here = st.container()  # ranks sit above the filter they help with
                zone, measure, zlo, zhi, zwindow = zone_controls("split_", narrow=True)
                with ranks_here:
                    zone_rank_grid(df, modified, z, facing, player, span_games())

    games = mine.dropna(subset=[stat])
    # rest is worked out from his team's schedule, before any filtering
    schedule = df[["team", "date"]].drop_duplicates().sort_values(["team", "date"])
    schedule["b2b"] = schedule.groupby("team").date.diff().dt.days == 1
    games = games.merge(schedule, on=["team", "date"], how="left")
    if last:
        games = games.tail(last)  # same order as splits.py: last N first
    games = games[games.minutes.between(lo, hi)]
    if opps:
        games = games[games.opponent.isin(opps)]
    if seasons:
        games = games[games.season.isin(seasons)]
    if venue != "Both":
        games = games[games.home == (1 if venue == "Home" else 0)]
    if rest != "Any":
        games = games[games.b2b == (rest == "Back-to-back")]
    for names_, wanted in [(with_p, True), (without_p, False)]:
        for name in names_:
            played = df[df.player == name][["game_id", "team"]]
            keys = set(zip(played.game_id, played.team))
            there = pd.Series([k in keys for k in zip(games.game_id, games.team)],
                              index=games.index, dtype=bool)
            games = games[there == wanted]
    if (lo_rank, hi_rank) != (1, 30) and not games.empty:
        ranks = soft_ranks(modified, position, stat, window,
                           tuple(games.date), tuple(games.opponent))
        keep = [r is not None and total >= hi_rank and lo_rank <= r <= hi_rank for r, total in ranks]
        games = games.assign(def_rank=[r for r, _ in ranks])[keep]
    for name, (alo, ahi) in allow.items():  # every one has to be in its range
            if games.empty:
                break
            ranks = soft_ranks(modified, position, TABS[name], window,
                               tuple(games.date), tuple(games.opponent))
            games = games[[r is not None and total >= ahi and alo <= r <= ahi for r, total in ranks]]

    if zone != "Any" and not games.empty:
        games = zone_filter(games, z, zone, measure, zlo, zhi, zwindow)

    side_note = None
    if near and not games.empty:
        kept = games[games.minutes.between(near[0] - 0.5, near[1] + 0.49)]
        if kept.empty:
            side_note, near = f"No games with {near[0]} to {near[1]} minutes, so that is not applied.", None
        else:
            games = kept

    # the range picked in the Filters box beside the graph
    picked = st.session_state.get("side_stat")
    if picked and picked[:2] == (player, label) and picked[2]:
        slo, shi = st.session_state.get("side_range" + label, (1, 30))
        if (slo, shi) != (1, 30) and not games.empty:
            if picked[2].startswith("real:"):  # where each opponent ranks now
                kept = games[games.opponent.map(real_ranks(picked[2][5:])).between(slo, shi)]
            else:
                ranks = soft_ranks(modified, position, TABS[picked[2]], span_games() or 100,
                                   tuple(games.date), tuple(games.opponent))
                kept = games[[r is not None and total >= shi and slo <= r <= shi for r, total in ranks]]
            if kept.empty:
                side_note = "No games against that rank range, so it is not applied."
            else:
                games, allow = kept, {**allow, picked[2]: (slo, shi)}

    focus = st.session_state.get("focus")
    if focus and (focus["player"] != player or focus["stat"] != stat):
        del st.session_state["focus"]
        focus = None
    if focus:
        games = games[games.game_id.isin(focus["ids"])]
        c = st.columns([4, 1])
        c[0].info(f"Showing only the games from Hit rates: {focus['words']}")
        c[1].button("Show all games", on_click=lambda: st.session_state.pop("focus", None))

    if games.empty:
        graph_box.info("No games match these filters.")
        return
    with top_line:
        player_header(player, position, team, headshot(player, get_shots()), games, stat, label, line,
                      next_projection(df, modified, player, label), season=recent.mean(), odds=odds)
        if real is not None:
            try:
                mine_pick = picks(df, modified)
                if not mine_pick.empty:
                    mine_pick = mine_pick[(mine_pick.Player == player) & (mine_pick.Stat == label)]
                if len(mine_pick):
                    r = mine_pick.iloc[0]
                    st.info(f"Bookmaker line {r.Line:g}. {r.Pick} {r.Chance:.0f}%. {r.Why}.")
            except Exception as e:
                st.warning(f"Could not project this line: {e}")

    applied = [f"Season {', '.join(map(str, sorted(seasons)))}" if seasons else "All seasons"]
    if opps:
        applied.append("Against " + ", ".join(opps))
    if venue != "Both":
        applied.append(venue + " games only")
    if last:
        applied.append(f"Last {last} games")
    if (lo, hi) != (0, top):
        applied.append(f"{lo} to {hi} minutes")
    if near:
        applied.append(f"Expected minutes: {near[0]} to {near[1]}")
    applied += [f"With {n}" for n in with_p] + [f"Without {n}" for n in without_p]
    if rest != "Any":
        applied.append(rest)
    if (lo_rank, hi_rank) != (1, 30):
        applied.append(f"{stat_words(label).capitalize()} defense rank {lo_rank} to {hi_rank}")
    applied += [f"{stat_words(n).capitalize()} allowed rank {a_} to {b_}" for n, (a_, b_) in allow.items()]
    if zone != "Any":
        applied.append(f"Shot zone: {zone}, {measure.lower()}, rank {zlo} to {zhi}")
    if focus:
        applied.append("From Hit rates: " + focus["words"])

    with graph_box if view == "Graph" else st.empty():
      if view == "Graph":
        if side_note:
            st.warning(side_note)
        chips("Filters applied", applied)
        ranks = None
        graph_here = st.container()
        c = st.columns(3)
        st.session_state.setdefault("graph_height", 330 if on_phone() else 540)
        tall = c[0].slider("Graph height", 260, 660, step=10, key="graph_height")
        show_mins = c[1].toggle("Minutes line", key="mins_line")
        st.session_state.setdefault("rank_line", False)  # picking a ranking turns it on
        show_rank = c[2].toggle("Blue defense rank line", key="rank_line", disabled=show_mins)
        # filtering by minutes shows the minutes line by itself
        show_mins = show_mins or bool(near) or (lo, hi) != (0, top)
        show_rank = show_rank and not show_mins
        ranked_on = f"{label.lower()} allowed to {position}"
        if show_rank:
            choices = blue_line_choices(df, z, label)
            active = {}
            if (lo_rank, hi_rank) != (1, 30):
                active[list(choices)[0]] = (lo_rank, hi_rank)
            active.update({f"{full_name(name)} allowed": span for name, span in allow.items()})
            if zone != "Any":
                active[zone_choice(zone, measure)] = (zlo, zhi, zwindow)
            follow_filters(label, choices, active)
            # no drop-down: the line follows whichever filter was picked or changed last
            choice = st.session_state.get("rank_on" + label)
            if choice not in choices:
                choice = list(choices)[0]
            kind, what = choices[choice]
            if kind == "real":
                ranks = real_ranks(what)
                ranked_on = f"real {what.lower()} points allowed (all positions, whole season)"
            elif kind == "stat":
                col = TABS[what]
                ranks = span_ranks(modified, position, col, span_games())
                ranked_on = f"{stat_words(what)} allowed to {position}"
            else:
                this = z[z.date >= df[df.season == df.season.max()].date.min()]
                table = zone_table(zone_games(this, *what), window=span_games())
                ranks = table["rank"].astype(int).to_dict()
                ranked_on = choice.lower() + " (all positions)"
        with graph_here:
            # computer view on a phone has less room for bars, so it draws the latest 10
            small = bool(st.session_state.get("computer_view")) or on_phone()
            drawn = games.tail(15 if small else 40 if focus else 30)
            coming = next_opponent(team)  # one more slot at the end for the game still to be played
            # on a phone each game keeps a readable width and the graph swipes sideways
            if not on_phone() or len(drawn) > 15:
                st.html(f"<style>@media (max-width: 640px) {{.st-key-graph [data-testid='stElementContainer'] "
                    f"{{min-width: {(len(drawn) + bool(coming)) * 34 + 90}px;}}}}</style>")
            st.container(key="graph").altair_chart(line_chart(drawn, stat, line, False, ranks,
                                       span_ranks(modified, position, stat, span_games()), label,
                                       choice if show_rank and choices[choice] != ("stat", label) else "",
                                       coming, small,
                                       (near or (() if pd.isna(guess) else (guess - 5, guess + 5))) if show_mins else None, tall=tall),
                            width="stretch")
        this_season = mine[mine.season == mine.season.max()]
        key = f'<span style="color:#facc15">&#9632;</span> LINE {line:g}'
        if show_mins:
            key += (f' &nbsp;&nbsp; <span style="color:#2563eb">&#9632;</span> MINUTES [AVG: {drawn.minutes.mean():.1f}'
                    f' | SZN: {this_season.minutes[this_season.minutes > 0].mean():.1f}]')
        elif show_rank and ranks:
            named = choice if choices[choice] != ("stat", label) else f"{label} allowed"
            named = "3PT att allowed" if named.startswith("3PA") else named
            key += f' &nbsp;&nbsp; <span style="color:#7c93b8">&#9632;</span> {html.escape(named.upper())} RANK'
        st.markdown(f'<div class="pm-num" style="text-align:center;font-weight:600">{key}</div>', unsafe_allow_html=True)
        season_name = ", ".join(map(str, sorted(seasons))) if seasons else "all"
        st.caption(f"Season {season_name} | Use filters below to refine")

    # --- everything about the matchup in one box, one tab each ---
    shots = get_shots()
    teams = sorted(df[df.season == df.season.max()].opponent.dropna().unique())
    if view == "Graph":
        return
    with match_slot, st.container(border=True, key="box_match"):
        first = next((i for i, t in enumerate(teams) if t != team), 0)
        fixture = next_opponent(team)
        if fixture and fixture[0] in teams:
            first = teams.index(fixture[0])
        if fixture:
            st.caption(f"Next game: {team} v {fixture[0]}, {fixture[1]:%a %d %b} {fixture[2]} UK time.")
        c = st.columns(3)
        opp = c[0].selectbox("Against", teams, index=first, key="split_opp" + team)
        st.session_state["rank_span_match"] = st.session_state.get("rank_span") or "Season"
        c[1].selectbox("Games", list(SPANS), key="rank_span_match",
                       on_change=lambda: st.session_state.update(rank_span=st.session_state["rank_span_match"]))
        window = f"L{span_games()}" if span_games() else "Season"
        with c[2]:
            group = position_picker("split_group", shots)
        if view == "Play types":
            if real_panel(df, player, opp):
                with st.expander("Shot styles from your game files (these follow the last-games buttons)"):
                    play_type_panel(df, modified, player, position, opp)
            else:
                play_type_panel(df, modified, player, position, opp)
        elif view == "Shooting":
            zones_panel(df, shots, z, player, opp, group, window, stat)
            shot_type_bar(df, player, position, opp)
        elif view == "Lineups":
            lineup_panel(df, player, team, opp)
        elif view == "Similar":
            similar_panel(df, player, position, opp, stat, label, modified)
        else:
            extra_panel(df, player, opp, group, window)
            cols = ["date", "opponent", "home", "minutes"] + [TABS[x] for x in SHOWN_TABS]
            if "def_rank" in games:
                cols.insert(2, "def_rank")
            if "zone_rank" in games:
                cols.insert(2, "zone_rank")
            table = games[cols].sort_values("date", ascending=False).copy()
            table["date"] = table.date.dt.date
            table["home"] = table.home.map({1: "Home", 0: "Away"})
            st.dataframe(table, hide_index=True, width="stretch")


# ---------- extra stats from the game files ----------
EXTRA = ["Off. rebounds", "Def. rebounds", "Paint points", "Fast break points", "2nd chance points",
         "Points off turnovers", "FT made", "FT attempts", "Pull-up points", "Pull-up attempts",
         "At rim points", "Mid-range points"] + [n for _, _, n in PLAY_TYPES] + ATTEMPTS + [n for *_, n in SPLITS]


@st.cache_data(show_spinner="Reading rebounds, free throws and more from your games folder...")
def load_extra(folder, files, modified):
    """One row per player per game."""
    rows = {}
    for name in files:
        try:
            with open(os.path.join(folder, name), encoding="utf-8") as f:
                plays = json.load(f)["game"]["actions"]
        except (ValueError, KeyError):
            continue
        game = int(name[:-5])
        teams = {p.get("teamId") for p in plays if p.get("teamId")}
        for p in plays:
            kind, player, team = p.get("actionType"), p.get("personId"), p.get("teamId")
            if kind not in ("2pt", "3pt", "freethrow", "rebound") or not player or not team:
                continue  # team rebounds have no player
            row = rows.get((game, player))
            if row is None:
                other = next((t for t in teams if t != team), None)
                row = rows[(game, player)] = dict.fromkeys(EXTRA, 0)
                row.update(game_id=game, player_id=player, defense=other)
            if kind == "rebound":
                sub_type = str(p.get("subType", "")).lower()
                if sub_type == "offensive":
                    row["Off. rebounds"] += 1
                elif sub_type == "defensive":
                    row["Def. rebounds"] += 1
                continue
            made = p.get("shotResult") == "Made"
            points = (1 if kind == "freethrow" else int(kind[0])) if made else 0
            tags = p.get("qualifiers") or []
            for tag, column in [("pointsinthepaint", "Paint points"), ("fastbreak", "Fast break points"),
                                ("2ndchance", "2nd chance points"), ("fromturnover", "Points off turnovers")]:
                if tag in tags:
                    row[column] += points
            if kind == "3pt" and made:
                style = play_type_of(p)
                if style == "Spot-up points" and not p.get("assistPersonId"):
                    style = "Other"
                name = {"Spot-up points": "Spot-up threes", "Pull-up points": "Pull-up threes",
                        "Step-back points": "Step-back threes"}.get(style, "Other threes")
                row[name] += 1
            passer = p.get("assistPersonId")
            if kind != "freethrow" and made and passer:
                other_row = rows.get((game, passer))
                if other_row is None:
                    other_row = rows[(game, passer)] = dict.fromkeys(EXTRA, 0)
                    other_row.update(game_id=game, player_id=passer,
                                     defense=next((t for t in teams if t != team), None))
                x, y = p.get("xLegacy"), p.get("yLegacy")
                if x is not None and y is not None:
                    feet = (x * x + y * y) ** 0.5 / 10
                    spot = (("Assisted corner threes" if y <= 87 else "Assisted above-the-break threes")
                            if kind == "3pt" else "Assisted baskets at rim" if feet < 4
                            else "Assisted short mid-range" if feet < 14 else "Assisted long mid-range")
                    other_row[spot] += 1
                other_row[{"Spot-up points": "Assisted spot-ups", "Cutting points": "Assisted cuts",
                           "Driving points": "Assisted drives",
                           "Other at-rim points": "Assisted layups and dunks"}.get(
                               play_type_of(p), "Assisted other shots")] += 1
            if kind != "freethrow":
                play = play_type_of(p)
                if play == "Spot-up points" and made and not passer:
                    play = "Other jumper points"  # nobody set him up, so it was not a spot-up
                row[play + " tried"] += 1
                row[play] += points if play != "Pull-up points" else 0  # pull-up points are added below
            x, y = p.get("xLegacy"), p.get("yLegacy")
            if points and kind != "freethrow" and x is not None and y is not None:
                at_rim = kind == "2pt" and (x * x + y * y) ** 0.5 / 10 < 4
                if at_rim:
                    row["At rim points"] += points
                elif kind == "2pt":
                    row["Mid-range points"] += points
            if kind == "freethrow":
                row["FT attempts"] += 1
                row["FT made"] += int(made)
            elif "pullup" in str(p.get("descriptor", "")).lower().replace("-", "").replace(" ", ""):
                row["Pull-up attempts"] += 1
                row["Pull-up points"] += points
    out = pd.DataFrame(list(rows.values()), columns=EXTRA + ["game_id", "player_id", "defense"])
    out["defense"] = out.defense.map({1610612737 + i: n for i, n in enumerate(NAMES)})
    return out


def get_extra(df):
    path = zones_path()
    folder = os.path.join(os.path.dirname(path), "games") if path else ""
    if not os.path.isdir(folder):
        return None
    files = tuple(sorted(f for f in os.listdir(folder) if f.endswith(".json") and f[:-5].isdigit()))
    if not files:
        return None
    extra = load_extra(folder, files, os.path.getmtime(folder))
    dates = df[df.season == df.season.max()].drop_duplicates("game_id").set_index("game_id").date
    return extra.assign(date=extra.game_id.map(dates)).dropna(subset=["date", "defense"])


def defense_extra(extra, group, last):
    """What each team allows per game, and the rank (1 = allows the least)."""
    games = extra[["defense", "game_id", "date"]].drop_duplicates().sort_values("date")
    if last:
        games = games.groupby("defense").tail(last)
    part = extra
    if GROUPS[group] and os.path.exists(os.path.join(HERE, "Players.csv")):
        part = extra[extra.player_id.isin(position_ids(GROUPS[group]))]
    totals = part.groupby(["defense", "game_id"])[EXTRA].sum()
    full = games.join(totals, on=["defense", "game_id"]).fillna(0)
    values = full.groupby("defense")[EXTRA].mean()
    return values, values.rank(method="min")


def player_extra(df, extra, player, last):
    mine = df[(df.player == player) & (df.season == df.season.max()) & (df.minutes > 0)].sort_values("date")
    mine = mine[mine.game_id.isin(extra.game_id)]
    if last:
        mine = mine.tail(last)
    if mine.empty or not os.path.exists(os.path.join(HERE, "Players.csv")):
        return None
    part = extra[extra.player_id.isin(player_ids(player)) & extra.game_id.isin(mine.game_id)]
    return part[EXTRA].sum() / len(mine)


def missing_note(table):
    empty = [c for c in EXTRA if not table[c].sum()]
    if empty:
        st.warning("Your game files have nothing for: " + ", ".join(empty) + ". Those columns are not real zeros.")


def extra_panel(df, player, opp, group, window):
    extra = get_extra(df)
    if extra is None:
        return
    last = 0 if window == "Season" else int(window[1:])
    mine = player_extra(df, extra, player, last)
    if mine is None:
        return
    values, ranks = defense_extra(extra, group, last)
    if opp not in values.index:
        return
    st.markdown(f"#### More stats: {player} and the {opp}")
    st.dataframe(pd.DataFrame({"Stat": EXTRA, "His per game": mine[EXTRA].values,
                               f"{opp} allow": values.loc[opp].values,
                               f"{opp} rank": ranks.loc[opp].astype(int).values}),
                 hide_index=True, width="stretch", column_config={
                     "His per game": st.column_config.NumberColumn(format="%.1f"),
                     f"{opp} allow": st.column_config.NumberColumn(format="%.1f")})
    st.caption(f"From your game files. Rank is against {group.lower()}: 1 = allows the least, 30 = the most.")


def extra_page(df, modified):
    st.header("More stats")
    extra = get_extra(df)
    if extra is None:
        st.info("No games folder found. Run zones.py first.")
        return
    with st.container(border=True, key="box_extra_filters"):
        view = st.segmented_control("View", ["Team defense", "Players"], default="Team defense",
                                    key="extra_view", label_visibility="collapsed") or "Team defense"
        c = st.columns(2)
        window = c[0].selectbox("Games", ["Season", "L5", "L10", "L15"], key="extra_window")
        last = 0 if window == "Season" else int(window[1:])
        if view == "Team defense":
            group = c[1].selectbox("Allowed to", list(GROUPS), key="extra_group")
        else:
            teams = sorted(df[df.season == df.season.max()].team.dropna().unique())
            team = c[1].selectbox("Team", ["All teams"] + teams, key="extra_team")
    missing_note(extra)
    config = {c: st.column_config.NumberColumn(format="%.1f") for c in EXTRA}
    if view == "Team defense":
        values, ranks = defense_extra(extra, group, last)
        sort = st.selectbox("Sort by", EXTRA, key="extra_sort")
        order = values[sort].sort_values().index
        table = values.loc[order]
        table.index.name = "Team"
        st.caption("Rank (allowed per game). Rank 1 = allows the least, 30 = the most.")
        st.dataframe(rank_style(table, ranks.loc[order], "{:.1f}"), height=1090, width="stretch")
        return
    latest = latest_teams(modified)
    names = sorted(df[df.season == df.season.max()].player.dropna().unique())
    if team != "All teams":
        names = [n for n in names if latest[n] == team]
    rows = {n: player_extra(df, extra, n, last) for n in names}
    rows = {n: r for n, r in rows.items() if r is not None}
    if not rows:
        st.info("No players to show.")
        return
    table = pd.DataFrame(rows).T
    table.index.name = "Player"
    st.caption("Per game. Click a column name to sort.")
    st.dataframe(table.sort_values("Paint points", ascending=False), height=900, width="stretch",
                 column_config=config)


def games_ahead_of(team):
    """This team's fixtures that have not tipped off yet, soonest first."""
    path = os.path.join(HERE, "fixtures.csv")
    if not os.path.exists(path):
        return None
    f = pd.read_csv(path, parse_dates=["date"])
    f = f[(f.home == team) | (f.away == team)]
    start = pd.to_datetime(f.date.dt.strftime("%Y-%m-%d") + " " + f.uk_time.astype(str), errors="coerce")
    now = pd.Timestamp.now(tz="Europe/London").tz_localize(None)
    f = f[start.fillna(f.date + pd.Timedelta(days=1)) > now]
    return None if f.empty else f.sort_values(["date", "uk_time"])


def upcoming_games():
    """Fixtures that have not tipped off, with their UK start time."""
    path = os.path.join(HERE, "fixtures.csv")
    if not os.path.exists(path):
        return pd.DataFrame(columns=["home", "away", "start"])
    f = pd.read_csv(path, parse_dates=["date"])
    f["start"] = pd.to_datetime(f.date.dt.strftime("%Y-%m-%d") + " " + f.uk_time.astype(str), errors="coerce")
    return f[f.start > pd.Timestamp.now(tz="Europe/London").tz_localize(None)]


def tonight_cutoff():
    """Where the next night of games ends. Games run into the small hours UK time, so it ends at midday."""
    games = upcoming_games()
    first = games.start.min() if len(games) else pd.Timestamp.now(tz="Europe/London").tz_localize(None)
    midday = first.normalize() + pd.Timedelta(hours=12)
    return midday if first < midday else midday + pd.Timedelta(days=1)


def tonight_teams():
    """Teams playing in the next night of games."""
    games = upcoming_games()
    games = games[games.start < tonight_cutoff()]
    return set(games.home) | set(games.away)


def next_opponent(team):
    """From fixtures.csv, made by fetch_nba.py. None if there is no fixture."""
    f = games_ahead_of(team)
    if f is None:
        return None
    game = f.iloc[0]
    return (game.away if game.home == team else game.home), game.date, game.uk_time


def next_is_home(team):
    return games_ahead_of(team).iloc[0].home == team


# ---------- injury report ----------
def plain(name):
    """Make names from different sites match: no accents, dots or Jr."""
    text = unicodedata.normalize("NFKD", str(name)).encode("ascii", "ignore").decode().lower()
    words = re.sub(r"[^a-z ]", "", text.replace("-", " ")).split()
    return " ".join(w for w in words if w not in ("jr", "sr", "ii", "iii", "iv"))


def injury_report():
    """From injuries.csv: {plain name: (status, injury)}."""
    path = os.path.join(HERE, "injuries.csv")
    if not os.path.exists(path):
        return {}
    table = pd.read_csv(path).fillna("")
    return {plain(r.player): (r.status, r.injury) for r in table.itertuples()}


def is_out(status):
    return status.lower().startswith(("out", "doubtful", "suspen"))


def listed(df, team):
    """This team's players on the injury report, as (name, status, injury)."""
    report = injury_report()
    latest = latest_teams(os.path.getmtime(CSV))
    now = df[df.season == df.season.max()].player.dropna().unique()
    return [(n, *report[plain(n)]) for n in sorted(now) if latest[n] == team and plain(n) in report]


def key_outs(df, team, player=None):
    """Teammates who are out, play 15+ minutes and played in one of the last 10 games.
    Anyone out longer than that is already in the recent numbers."""
    now = df[(df.season == df.season.max()) & (df.team == team) & (df.minutes > 0)]
    last = now[["game_id", "date"]].drop_duplicates().sort_values("date").tail(10).game_id
    usual = now.groupby("player").minutes.mean()
    recent = set(now[now.game_id.isin(last)].player)
    return [n for n, status, _ in listed(df, team)
            if is_out(status) and n != player and n in recent and usual.get(n, 0) >= 15]


def injury_lines(df, team):
    rows = listed(df, team)
    text = ", ".join(f"{n} ({status}{', ' + injury if injury else ''})" for n, status, injury in rows)
    st.markdown(f"**{team} injuries:** {text or 'nobody listed'}")


def status_warning(player):
    entry = injury_report().get(plain(player))
    if entry:
        st.warning(f"{player} is on the injury report: {entry[0]}" + (f" ({entry[1]})" if entry[1] else ""))


def blue_line_choices(df, z, label):
    """What the blue line can rank defenses on: the graph's own stat first, then anything else they allow."""
    mine = rankings_for(df, label)
    have = [x for x in FILTER_STATS if x not in mine and df[TABS[x]].notna().any()]
    out = {f"{full_name(x)} allowed": ("stat", x) for x in mine + have}
    if real_data() is not None:
        for name in REAL_TYPES:
            out[f"Real {name} allowed"] = ("real", name)
    if z is not None:
        for measure in MEASURES:
            for zone in ZONES:
                out[zone_choice(zone, measure)] = ("zone", (zone, measure))
    return out


def zone_choice(zone, measure):
    """The name of a shot zone ranking in the blue line's list."""
    words = {"Makes allowed": "makes allowed", "Assisted makes allowed (assist zones)": "assists allowed"}
    return f"{zone}: {words.get(measure, measure.lower())}"


def follow_filters(label, choices, active):
    """Point the blue line at whichever ranking filter was added or changed last.
    active = {name in the blue line's list: that filter's setting}"""
    before_label, before = st.session_state.get("blue_follows", (label, {}))
    if before_label != label:
        before = {}
    active = {name: setting for name, setting in active.items() if name in choices}
    changed = [name for name, setting in active.items() if before.get(name) != setting]
    key = "rank_on" + label
    if changed:
        st.session_state[key] = changed[-1]
    elif st.session_state.get(key) in before and st.session_state.get(key) not in active:
        st.session_state[key] = list(active)[-1] if active else list(choices)[0]  # that filter was removed
    st.session_state["blue_follows"] = (label, active)


def softness(modified, position, stat):
    """{opponent: rank} for what they allow to this position this season. 1 = softest."""
    df = load(modified)
    g = df[(df.season == df.season.max()) & (df.position == position)].dropna(subset=[stat])
    allowed = g.groupby(["opponent", "date"])[stat].sum().groupby("opponent").mean()
    return allowed.rank(ascending=False, method="min").to_dict()


def update_button():
    """Fetch fixtures and injuries from inside the site."""
    if st.sidebar.button("Update fixtures, injuries and lines"):
        try:
            import fetch_nba
        except ImportError:
            st.sidebar.error("Put fetch_nba.py in the same folder as app.py.")
            return
        for name, job in [("Fixtures", fetch_nba.fixtures), ("Injuries", fetch_nba.injuries)]:
            try:
                with st.spinner(f"Getting {name.lower()}..."):
                    st.sidebar.success(f"{name}: {len(job())} saved")
            except Exception as e:
                st.sidebar.error(f"{name} failed: {e}")
        try:
            import lines
            with st.spinner("Getting lines..."):
                st.sidebar.success(f"Lines: {len(lines.get())} saved")
        except Exception as e:
            st.sidebar.error(f"Lines failed: {e}")
    path = os.path.join(HERE, "injuries.csv")
    if os.path.exists(path):
        st.sidebar.caption(f"Injuries fetched {pd.Timestamp.fromtimestamp(os.path.getmtime(path), tz='Europe/London'):%d %b %H:%M}")
    else:
        st.sidebar.caption("No injury report yet. Press the button.")


# ---------- jumping from a hit rate to its graph ----------
def open_graph(player, stat, line, ids, words):
    st.session_state["jump"] = {"player": player, "stat": stat, "line": line, "ids": list(ids), "words": words}
    st.rerun()


def apply_jump(df, modified):
    """Set the Player splits controls before they are drawn."""
    jump = st.session_state.pop("jump", None)
    if not jump:
        return
    team = latest_teams(modified)[jump["player"]]
    label = next(k for k, v in TABS.items() if v == jump["stat"])
    st.session_state["page"] = "Player splits"
    st.session_state["split_team"] = team
    st.session_state["split_pills" + team] = jump["player"]
    st.session_state["split_stat"] = label
    st.session_state[f"line_{jump['player']}_{jump['stat']}"] = float(jump["line"])
    st.session_state["focus"] = jump


# ---------- hit rates ----------
def minute_floors(now, gap):
    """Each player's own minimum minutes: his last 10 average, less the gap (33 minutes gives 28+)."""
    recent = now[now.minutes > 0].sort_values("date").groupby("player").tail(10)
    return (np.floor(recent.groupby("player").minutes.mean()) - gap).clip(lower=0)


@st.cache_data
def hit_rates(modified, low_rank, high_rank, gap, last, shift, extras=(), venue="", number=0):
    """Every player and stat: how often he cleared his line in the matching games this season."""
    df = load(modified)
    now = df[df.season == df.season.max()].sort_values("date")
    keys = pd.MultiIndex.from_frame(now[["position", "opponent"]])
    also = pd.Series(True, index=now.index)
    for name, elo, ehi in extras:  # every one of these must be in its range too
        col = TABS[name]
        allowed = now.dropna(subset=[col]).groupby(["position", "opponent", "date"])[col].sum()
        allowed = allowed.groupby(["position", "opponent"]).mean()
        order = allowed.groupby("position").rank(method="min")  # 1 = toughest
        also &= pd.Series(order.reindex(keys).values, index=now.index).between(elo, ehi)
    rows = []
    floors = minute_floors(now, gap)
    for label in HIT_STATS:
        stat = TABS[label]
        have = now.dropna(subset=[stat])
        by_game = have.groupby(["position", "opponent", "date"])[stat].sum()
        allowed = by_game.groupby(["position", "opponent"]).mean()
        ranks = allowed.groupby("position").rank(method="min")  # 1 = toughest
        rank = pd.Series(ranks.reindex(pd.MultiIndex.from_frame(now[["position", "opponent"]])).values,
                         index=now.index)
        for player, games in have.groupby("player"):
            usual = games[games.minutes > 0]
            if usual.empty:
                continue
            line = number - 0.5 if number else max(int(usual[stat].median()) + 0.5 + shift, 0.5)
            part = usual[usual.minutes >= floors.get(player, 0)]
            part = part[rank.loc[part.index].between(low_rank, high_rank) & also.loc[part.index]]
            if venue:
                part = part[part.home == (1 if venue == "Home" else 0)]
            if last:
                part = part.tail(last)
            if part.empty:
                continue
            over = int((part[stat] > line).sum())
            rows.append((player, games.team.iloc[-1], games.position.iloc[-1], label, line, len(part), over,
                         part[stat].mean(), 100 * (usual[stat] > line).mean(),
                         tuple(int(g) for g in part.game_id)))
    return pd.DataFrame(rows, columns=["Player", "Team", "Pos", "Stat", "Line", "Games", "over",
                                       "Average", "All games over %", "ids"])


@st.cache_data
def angle_games(modified, player, stat, out):
    """His games this season with everything the angle search can filter on."""
    df = load(modified)
    now = df[df.season == df.season.max()].dropna(subset=[stat])
    mine = now[(now.player == player) & (now.minutes > 0)].sort_values("date").copy()
    position, team = mine.position.iloc[-1], mine.team.iloc[-1]
    same = now[now.position == position]
    allowed = same.groupby(["opponent", "date"])[stat].sum().groupby("opponent").mean()
    mine["softness"] = mine.opponent.map(allowed.rank(ascending=False, method="min"))  # 1 = softest
    for label in FILTER_STATS:  # the same rank for everything else they allow to his position
        col = TABS[label]
        other = now[now.position == position].dropna(subset=[col])
        other = other.groupby(["opponent", "date"])[col].sum().groupby("opponent").mean()
        mine["soft_" + col] = mine.opponent.map(other.rank(ascending=False, method="min"))
    mates = now[(now.team == team) & (now.player != player) & (now.minutes > 0)]
    usual = mates.groupby("player").minutes.agg(["mean", "count"])
    names = list(usual[usual["count"] >= 8].sort_values("mean", ascending=False).head(7).index)
    played = {n: set(mates[mates.player == n].game_id) for n in names + list(out)}
    for name in out:  # teammates he says are out tonight: only count games without them
        mine = mine[~mine.game_id.isin(played.get(name, set()))]
    there = {n: mine.game_id.isin(played[n]).to_numpy() for n in names if n not in out}
    zm = zone_matchup(modified)
    if zm is not None:  # opponents' rank in the zones he uses most (1 = softest)
        for words, table in zone_filters(zm, player, stat):
            mine["zone|" + words] = mine.opponent.map(table)
    return mine, there


def zone_filters(zm, player, stat):
    """[(words, {opponent: rank})] for the zones that give him a quarter or more of this stat."""
    share, total = zm.shares(player, stat)
    if share is None or total < 20:
        return []
    kind = "assisted" if stat == "assists" else "made"
    what = "assist" if stat == "assists" else "scoring"
    return [(f"{zonematch.ZONES[x]} {what}", zm.ranks[kind][x].to_dict()) for x in share.index[share >= 0.25]]


def expected_minutes(df, player, out):
    """His last 10 games, leaning on games without the teammates who are out tonight."""
    now = df[(df.season == df.season.max()) & (df.minutes > 0)]
    mine = now[now.player == player].sort_values("date")
    recent = mine.tail(10).minutes.mean()
    if out:
        missing = now[now.team.isin(mine.team.tail(1)) & now.player.isin(out)].game_id
        without = mine[~mine.game_id.isin(missing)]
        if len(without) >= 3:
            recent = (without.minutes.sum() + 3 * recent) / (len(without) + 3)
    return float(recent)


def tonight_minutes(df, modified, player):
    """(minutes expected in his next game, how we know). The same figure as the Player projections page."""
    try:
        stamp = model_stamp()
        games, _ = slate(df, modified)
        if any(g[0] == player for g in games):
            table = all_projections(modified, stamp, tuple(games)).set_index("player")
            if player in table.index:
                return float(table.at[player, "minutes"]), "his projection for the next game"
    except Exception:  # the button still works if the model cannot run
        pass
    return expected_minutes(df, player, []), "his last 10 games"


STAT_WORDS = {"3PA": "three attempts", "FTA": "free throw attempts", "FTM": "free throws made",
              "Off reb": "offensive rebounds", "Def reb": "defensive rebounds", "Paint pts": "paint points",
              "Pull-up pts": "pull-up points", "Pull-up att": "pull-up attempts", "Spot-up pts": "spot-up points",
              "At rim pts": "at rim points", "Mid-range pts": "mid-range points",
              "Fast break pts": "fast break points", "2nd chance pts": "second chance points",
              "Off TO pts": "points off turnovers"}


STAT_WORDS.update({label: name.lower() for label, _, name in PLAY_TYPES})
STAT_WORDS.update({label: name.lower() for _, _, label, name in SPLITS})


def stat_words(label):
    if str(label).startswith("real:"):
        return "real " + label[5:].lower() + " points"
    return STAT_WORDS.get(label, label.lower())


def angle_masks(mine, there, expected, extras, label, ahead=None):
    """Every combination of up to three filters, one for each different set of games."""
    everything = np.ones(len(mine), dtype=bool)
    main = [(f"facing a top {n} {stat_words(label)} matchup", (mine.softness <= n).to_numpy())
            for n in range(4, 21)]
    others = {name: [(f"facing a top {n} {stat_words(name)} matchup", (mine["soft_" + TABS[name]] <= n).to_numpy())
                     for n in (8, 10, 12, 15)] for name in extras}
    matchup = [((), everything)] + [((w,), m) for w, m in main]
    for column in [c for c in mine.columns if c.startswith("zone|")]:
        others[column] = [(f"facing a top {n} {column[5:]} matchup", (mine[column] <= n).to_numpy())
                          for n in (8, 10, 12, 15)]
    matchup += [((w,), m) for group in others.values() for w, m in group]
    # two defense filters together, e.g. rebounds allowed and offensive rebounds allowed
    pairs = [[main[n - 4] for n in (8, 10, 12, 15)]] + list(others.values())
    for first, second in itertools.combinations(pairs, 2):
        matchup += [((a, c), b & d) for (a, b), (c, d) in itertools.product(first, second)]
    if ahead:  # only filters that will also be true in his next game
        ranks, at_home = ahead[:2]
        fits = {f"facing a top {n} {stat_words(x)} matchup" for x, r in ranks.items()
                for n in range(4, 31) if r <= n}
        fits |= {f"facing a top {n} {words} matchup" for words, r in ahead[2].items()
                 for n in (8, 10, 12, 15) if r <= n}
        matchup = [(w, m) for w, m in matchup if all(x in fits for x in w)]
    minutes = [("", everything)] + [(f"playing {m}+ minutes", (mine.minutes >= m).to_numpy())
                                    for m in (15, 20, 25, 30, 35)
                                    if m <= expected - 3]  # only minutes he can be relied on to reach
    venue = [("", everything), ("at home", (mine.home == 1).to_numpy()), ("away", (mine.home == 0).to_numpy())]
    if ahead:
        venue = [venue[0], venue[1 if at_home else 2]]
    order = np.arange(len(mine))
    form = [("", everything)] + [(f"in his last {n} games", order >= len(mine) - n) for n in (5, 10, 15)]
    mates = [("", everything)]
    for name, played in there.items():
        mates += [(f"without {name}", ~played), (f"with {name}", played)]
    found = {}
    for groups in itertools.product(minutes, venue, form, mates):
        base_words = [w for w, _ in groups if w]
        if len(base_words) > 3:
            continue
        base = everything
        for w, m in groups:
            if w:
                base = base & m
        for defense, m in matchup:
            count = len(base_words) + len(defense)
            if count > 3:
                continue
            mask = base & m
            key = mask.tobytes()  # filters that pick the same games count once, shortest wording wins
            if key not in found or count < found[key][1]:
                found[key] = (mask, count, list(defense) + base_words)
    masks = np.array([f[0] for f in found.values()])
    return masks, [(f[1], ", ".join(f[2]) or "all games") for f in found.values()]


def find_angles(mine, combos, stat, target, fewest):
    """Best hit rate first, then more games, then fewer filters."""
    masks, info = combos
    games = masks.sum(axis=1)
    hits = masks[:, (mine[stat] >= target).to_numpy()].sum(axis=1)
    keep = np.flatnonzero(games >= fewest)
    count = np.array([c for c, _ in info])
    order = keep[np.lexsort((count[keep], -games[keep], -hits[keep] / games[keep]))][:15]
    ids = mine.game_id.to_numpy()
    return [(hits[i] / games[i], int(games[i]), int(hits[i]), info[i][0], info[i][1],
             tuple(int(g) for g in ids[masks[i]])) for i in order]


def player_angles(df, modified):
    now = df[(df.season == df.season.max()) & (df.minutes > 0)]
    with st.container(border=True, key="box_angle_inputs"):
        c = st.columns([2, 1, 1, 1])
        names = sorted(now.player.unique())
        player = c[0].selectbox("Player (click and type to search)", names,
                                index=names.index("Tyrese Maxey") if "Tyrese Maxey" in names else 0, key="angle_player")
        label = c[1].selectbox("Stat", HIT_STATS, key="angle_stat")
        stat = TABS[label]
        values = now[now.player == player][stat].dropna()
        if values.empty:
            st.info("No data for this stat. It comes from the games folder.")
            return
        usual = int(values.median())
        target = c[2].number_input("Target (this many or more)", 1, 80, max(usual, 1),
                                   key=f"angle_target_{player}_{stat}")
        fewest = c[3].number_input("At least this many games", 3, 30, 6, key="angle_fewest")
        team = now[now.player == player].sort_values("date").team.iloc[-1]
        position = now[now.player == player].sort_values("date").position.iloc[-1]
        others = sorted(now[(now.team == team) & (now.player != player)].player.unique())
        auto = [n for n in key_outs(df, team, player) if n in others]
        related = {"Points": ["Paint pts", "FTA", "Pull-up pts", "Spot-up pts"], "Rebounds": ["Off reb", "Def reb"],
                   "Assists": ["Points", "Threes"], "Threes": ["3PA", "Points"], "3PA": ["Threes"],
                   "FTA": ["FTM"], "FTM": ["FTA"], "Off reb": ["Rebounds"], "Def reb": ["Rebounds"],
                   "Paint pts": ["Points"], "Pull-up pts": ["Points"], "Pull-up att": ["Points"]}
        note = problem = None
        ahead = None
        fixture = next_opponent(team)
        with st.expander("Filters"):
            tonight, ranking = st.tabs(["Tonight's game", "Opponent rankings"])
            with tonight:
                c = st.columns([3, 1])
                out = c[0].multiselect("Teammates out tonight (filled in from the injury report)", others,
                                       default=auto, key="angle_out" + player + "|".join(auto))
                mine, there = angle_games(modified, player, stat, tuple(out))
                if len(mine) < fewest and out:
                    note = ("Too few games without " + ", ".join(out) + ", so these are all his games. "
                            "Expected minutes still allows for them being out.")
                    mine, there = angle_games(modified, player, stat, ())
                    used_out = []
                else:
                    used_out = out
                guess = expected_minutes(df, player, out)
                expected = c[1].number_input("Expected minutes tonight", 0.0, 48.0, round(guess, 1), 1.0,
                                             key=f"angle_minutes_{player}_{len(out)}")
                matching = bool(fixture) and st.toggle("Only use filters that match his next game",
                                                       value=True, key="angle_next")
            with ranking:
                extras = st.multiselect(
                    "Also combine with what the defense allows",
                    [x for x in FILTER_STATS if x != label and now[TABS[x]].notna().any()],
                    default=list(dict.fromkeys(
                        [x for x in related.get(label, []) if now[TABS[x]].notna().any()]
                        + (top_plays(now[now.player == player]) if label == "Points" else []))),
                    key="angle_extra" + stat)
                ranges = ranking_filters("angle_rank", df)
        if fixture:
            opp, date, time_ = fixture
            at_home = next_is_home(team)
            st.markdown(f"**Next game:** {'home to' if at_home else 'away at'} the {opp}, {date:%a %d %b} "
                        f"{time_} UK time.")
            if matching:
                ranks = {x: softness(modified, position, TABS[x]).get(opp, 99) for x in [label] + extras}
                zm = zone_matchup(modified)
                zones_next = {w: t.get(opp, 99) for w, t in zone_filters(zm, player, stat)} if zm else {}
                ahead = (ranks, at_home, zones_next)
        chips("Filters applied", [f"Without {n}" for n in used_out] + [f"{expected:g} expected minutes"]
              + (["Matches next game"] if ahead else [])
              + [f"{stat_words(n).capitalize()} allowed rank {a_} to {b_}" for n, (a_, b_) in ranges.items()])
        if note:
            st.info(note)

    status_warning(player)
    injury_lines(df, team)
    if len(mine) < fewest:
        st.info("Not enough games. Lower the number of games or remove a teammate.")
        return
    position = now[now.player == player].sort_values("date").position.iloc[-1]
    for name, (lo_, hi_) in ranges.items():
        keep = mine.opponent.map(toughness(modified, position, TABS[name])).between(lo_, hi_)
        mine, there = mine[keep], {n: m[keep.to_numpy()] for n, m in there.items()}
    if len(mine) < fewest:
        st.info("Not enough games pass those ranking filters. Widen a range or lower the number of games.")
        return
    combos = angle_masks(mine, there, expected, extras, label, ahead)
    found = find_angles(mine, combos, stat, target, fewest)
    hits = int((mine[stat] >= target).sum())
    with st.container(border=True, key="box_angle_best"):
        st.subheader(f"{player}: {target}+ {label}")
        st.markdown(f"All games{' without ' + ', '.join(used_out) if used_out else ''}: **{hits} of {len(mine)}** "
                    f"({hits / len(mine):.0%})")
        top = found[:15]
        st.caption("Click the box at the left of a row to see those games on the graph.")
        picked = st.dataframe(
            pd.DataFrame({"When": [r[4] for r in top], "Hit": [f"{r[2]} of {r[1]}" for r in top],
                          "Hit rate": [100 * r[0] for r in top]}), hide_index=True, width="stretch",
            column_config={"Hit rate": st.column_config.NumberColumn(format="%.0f%%")},
            on_select="rerun", selection_mode="single-row", key=f"pick_top_{player}_{stat}_{target}")
        if picked.selection.rows:
            r = top[picked.selection.rows[0]]
            open_graph(player, stat, target - 0.5, r[5], f"{target}+ {label}, {r[4]}")

    with st.container(border=True, key="box_angle_ladder"):
        st.markdown("**Best angle at each number**")
        rows, ladder = [], []
        for number in range(max(target - 2, 1), target + 4):
            r = find_angles(mine, combos, stat, number, fewest)[0]
            ladder.append((number, r))
            rows.append((f"{number}+", r[4], f"{r[2]} of {r[1]}", 100 * r[0],
                         100 * (mine[stat] >= number).mean()))
        picked = st.dataframe(
            pd.DataFrame(rows, columns=["Target", "When", "Hit", "Hit rate", "All games"]),
            on_select="rerun", selection_mode="single-row", key=f"pick_ladder_{player}_{stat}_{target}",
            hide_index=True, width="stretch", column_config={
                         "Hit rate": st.column_config.NumberColumn(format="%.0f%%"),
                         "All games": st.column_config.NumberColumn(format="%.0f%%")})
        if picked.selection.rows:
            number, r = ladder[picked.selection.rows[0]]
            open_graph(player, stat, number - 0.5, r[5], f"{number}+ {label}, {r[4]}")

    st.caption("Top 14 matchup = one of the 14 softest defenses against his position for that stat, this "
               "season. Minute filters are only suggested if they are at least 3 under his expected minutes. "
               "Thousands of combinations are tried, so some perfect records are luck: trust the ones with "
               "more games and a reason behind them.")


@st.cache_data(show_spinner="Looking for streaks...")
def streaks(modified, low_rank, high_rank, gap, last, extras, venues, number, fewest):
    """Hit 90% or more: tries his usual line and two easier ones, home, away and all games."""
    df = load(modified)
    now = df[df.season == df.season.max()].sort_values("date")
    keys = pd.MultiIndex.from_frame(now[["position", "opponent"]])

    def ranks_for(col):  # 1 = toughest, against his position
        allowed = now.dropna(subset=[col]).groupby(["position", "opponent", "date"])[col].sum()
        allowed = allowed.groupby(["position", "opponent"]).mean()
        return pd.Series(allowed.groupby("position").rank(method="min").reindex(keys).values, index=now.index)

    also = pd.Series(True, index=now.index)
    for name, elo, ehi in extras:
        also &= ranks_for(TABS[name]).between(elo, ehi)
    floors = minute_floors(now, gap)
    tables = []
    for label in HIT_STATS:
        stat = TABS[label]
        have = now.dropna(subset=[stat])
        usual = have[have.minutes > 0]
        by_player = usual.groupby("player")
        base = np.floor(by_player[stat].median()) + 0.5
        team, pos = have.groupby("player").team.last(), have.groupby("player").position.last()
        ok = (usual.minutes >= usual.player.map(floors)) & ranks_for(stat).loc[usual.index].between(low_rank, high_rank) & also.loc[usual.index]
        matching = usual[ok]
        for venue in venues:
            part = matching[matching.home == (1 if venue == "Home" else 0)] if venue else matching
            if last:
                part = part.groupby("player").tail(last)
            for shift in ([0] if number else [0, -1, -2]):
                line = pd.Series(number - 0.5, index=base.index) if number else (base + shift).clip(lower=0.5)
                count = part.groupby("player").size()
                over = (part[stat] > part.player.map(line)).groupby(part.player).sum()
                hot = count.index[(count >= fewest) & (over >= 0.9 * count) & (line.reindex(count.index) >= 1.5)]
                if not len(hot):
                    continue
                chosen = part[part.player.isin(hot)].groupby("player")
                every = (usual[stat] > usual.player.map(line)).groupby(usual.player).mean()
                ids = chosen.game_id.apply(lambda g: tuple(int(x) for x in g))
                tables.append(pd.DataFrame({
                    "Player": hot, "Team": team[hot].values, "Pos": pos[hot].values, "Stat": label,
                    "Line": line[hot].values, "Games": count[hot].values, "over": over[hot].astype(int).values,
                    "Average": chosen[stat].mean()[hot].values, "All games over %": 100 * every[hot].values,
                    "ids": ids[hot].values, "Venue": venue}))
    if not tables:
        return pd.DataFrame(columns=["Player", "Team", "Pos", "Stat", "Line", "Games", "over", "Average",
                                     "All games over %", "ids", "Venue"])
    table = pd.concat(tables, ignore_index=True)
    # one row for each player, stat and venue: the hardest number he still clears
    return table.sort_values("Line", ascending=False, kind="stable").drop_duplicates(["Player", "Stat", "Venue"])


# the other things a defense allows that go with each stat
RELATED = {"Points": ["Pull-up pts", "Paint pts", "FTA", "Spot-up pts"], "Rebounds": ["Off reb", "Def reb"],
           "Assists": ["Points", "Threes"], "Threes": ["3PA", "Points"]}


@st.cache_data(show_spinner="Trying the filters for every player...")
def best_angles(modified, low_rank, high_rank, last, shift, extras, venue, number, fewest, side, ahead_only, stamps):
    """For every player and stat, the set of filters that gives the best hit rate at his usual line.

    The minutes filter comes from his own predicted minutes, so it differs from player to player.
    "stamps" only makes it search again when the fixtures or injuries change.
    """
    df = load(modified)
    now = df[df.season == df.season.max()].sort_values("date")

    softness_of = {}  # column -> {(position, opponent): 1 = softest}
    for label in (set(HIT_STATS) | {x for names in RELATED.values() for x in names} | {e[0] for e in extras}
                  | {x for x, _, _ in PLAY_TYPES}):
        col = TABS[label]
        have = now.dropna(subset=[col])
        if have.empty:
            continue
        allowed = have.groupby(["position", "opponent", "date"])[col].sum().groupby(["position", "opponent"]).mean()
        softness_of[label] = allowed.groupby("position").rank(ascending=False, method="min").to_dict()

    latest = latest_teams(modified)
    zm = zone_matchup(modified)
    ahead, outs, rows = {}, {}, []
    for player, mine in now[now.minutes > 0].groupby("player"):
        if len(mine) < fewest:
            continue
        team, position = latest[player], mine.position.iloc[-1]
        if team not in ahead:
            fixture = next_opponent(team)
            ahead[team] = (fixture[0], next_is_home(team)) if fixture else None
        if team not in outs:
            outs[team] = [(n, set(now[(now.player == n) & (now.team == team) & (now.minutes > 0)].game_id))
                          for n in key_outs(df, team)]
        nxt = ahead[team] if ahead_only else None
        opponents = mine.opponent.to_numpy()
        ranks = {label: np.array([table.get((position, o), np.nan) for o in opponents])
                 for label, table in softness_of.items()}
        everything = np.ones(len(mine), dtype=bool)
        base = everything.copy()
        for name, elo, ehi in extras:  # your own ranking filters, 1 = toughest
            order = 31 - ranks.get(name, np.full(len(mine), np.nan))
            base &= (order >= elo) & (order <= ehi)
        if venue:
            base &= (mine.home == (1 if venue == "Home" else 0)).to_numpy()

        # minutes he should reach: a little, or a bit more, under what he is predicted to play
        away_now = tuple(n for n, _ in outs[team] if n != player)
        predicted = expected_minutes(df, player, away_now)
        steps = sorted({max(int(predicted) - gap, 10) for gap in (3, 5, 8)})
        play = [(f"playing {m}+ minutes", (mine.minutes >= m).to_numpy()) for m in steps]
        place = [("", everything)]
        if not venue:
            options = [("at home", 1), ("away", 0)]
            if nxt:
                options = [options[0 if nxt[1] else 1]]
            place += [(words, (mine.home == flag).to_numpy()) for words, flag in options]
        mates = [("", everything)]
        for name, played in outs[team]:
            if name != player:
                mates.append((f"without {name}", ~mine.game_id.isin(played).to_numpy()
                              & (mine.team == team).to_numpy()))
        context = [(tuple(w for w, _ in g if w), np.logical_and.reduce([base] + [m for _, m in g]))
                   for g in itertools.product(play, place, mates)]
        context_masks = np.array([m for _, m in context])

        for label in HIT_STATS:
            stat = TABS[label]
            have = mine[stat].notna().to_numpy()
            if not have.any() or label not in ranks:
                continue
            line = number - 0.5 if number else max(int(mine[stat].median()) + 0.5 + shift, 0.5)
            if not number and line < 1.5:
                continue  # "1 or more" is not worth showing
            order = 31 - ranks[label]  # 1 = toughest, for your slider
            start = have & (order >= low_rank) & (order <= high_rank)
            defense = [("", everything)]
            for name in [label] + RELATED.get(label, []) + (top_plays(mine) if label == "Points" else []):
                if name not in ranks:
                    continue
                theirs = softness_of[name].get((position, nxt[0])) if nxt else None
                for n in (8, 10, 12, 15):
                    for words, mask, fits in [
                            ("top", ranks[name] <= n, theirs is None or theirs <= n),
                            ("bottom", ranks[name] >= 31 - n, theirs is None or theirs >= 31 - n)]:
                        if fits:
                            defense.append((f"facing a {words} {n} {stat_words(name)} matchup", mask))
            if zm is not None:  # the zones he gets this stat from
                for words, table in zone_filters(zm, player, stat):
                    theirs = table.get(nxt[0]) if nxt else None
                    rank = np.array([table.get(o, np.nan) for o in opponents])
                    for n in (8, 10, 12, 15):
                        for side_, mask, fits in [("top", rank <= n, theirs is None or theirs <= n),
                                                  ("bottom", rank >= 31 - n, theirs is None or theirs >= 31 - n)]:
                            if fits:
                                defense.append((f"facing a {side_} {n} {words} matchup", mask))
            defense_masks = np.array([m for _, m in defense])
            # every context with every defense filter at once
            masks = (context_masks[:, None, :] & defense_masks[None, :, :]).reshape(-1, len(mine)) & start
            over = (mine[stat] > line).to_numpy()
            from_end = masks[:, ::-1].cumsum(axis=1)[:, ::-1]  # 1 = his latest matching game
            extra_count = np.array([len(c[0]) + bool(d[0]) for c in context for d in defense])
            found = None
            for recent in ([last] if last else [0, 5, 10, 15]):
                part = masks & (from_end <= recent) if recent else masks
                games = part.sum(axis=1)
                hit = part[:, over].sum(axis=1)
                good = {"Over": hit, "Under": games - hit, "Either": np.maximum(hit, games - hit)}[side]
                usable = games >= fewest
                if recent and not last:
                    usable &= masks.sum(axis=1) > recent
                keep = np.flatnonzero(usable)
                if not len(keep):
                    continue
                rate = good[keep] / games[keep]
                i = keep[np.lexsort((extra_count[keep], -games[keep], -rate))[0]]
                score = (good[i] / games[i], games[i], -(extra_count[i] + bool(recent)))
                if found is None or score > found[0]:
                    found = (score, i, part[i], int(hit[i]), recent)
            if found is None:
                continue
            _, i, chosen_mask, hit, recent = found
            chosen = mine[chosen_mask]
            (words_context, _), (words_defense, _) = context[i // len(defense)], defense[i % len(defense)]
            when = ([words_defense] if words_defense else []) + list(words_context)
            when += [venue.lower() + " games"] if venue else []
            when += [f"last {recent} of those games"] if recent else []
            when += [f"{stat_words(x)} allowed ranked {a} to {b}" for x, a, b in extras]
            rows.append((player, team, position, label, line, len(chosen), hit, chosen[stat].mean(),
                         100 * over[have].mean(), tuple(int(g) for g in chosen.game_id), venue, ", ".join(when),
                         round(predicted, 1)))
    return pd.DataFrame(rows, columns=["Player", "Team", "Pos", "Stat", "Line", "Games", "over", "Average",
                                       "All games over %", "ids", "Venue", "When", "Predicted mins"])


def hits_page(df, modified):
    st.header("Hit rates")
    view = st.segmented_control("View", ["Look up a player", "All players"], default="Look up a player",
                                key="hit_view", label_visibility="collapsed") or "Look up a player"
    if view == "Look up a player":
        player_angles(df, modified)
        return
    with st.container(border=True, key="box_hit_filters"):
        label = st.segmented_control("Stat", ["All"] + HIT_STATS, default="All",
                                     key="hit_stat") or "All"
        c = st.columns(3)
        show = c[0].radio("Show", ["90%+ streaks", "Each player's best", "All hit rates"], horizontal=True, key="hit_show")
        side = c[1].radio("Over or under", ["Over", "Under", "Either"], horizontal=True, key="hit_side")
        teams = sorted(df[df.season == df.season.max()].team.dropna().unique())
        team = c[2].selectbox("Team", ["All teams"] + teams, key="hit_team")
        with st.expander("Filters"):
            games_tab, rank_tab = st.tabs(["Games", "Opponent rankings"])
            with rank_tab:
                low, high = st.slider("Only games against defenses ranked (against his position, for that "
                                      "stat). 1 = toughest, 30 = softest", 1, 30, (1, 30), key="hit_ranks")
                extras = tuple((n, a_, b_) for n, (a_, b_) in ranking_filters("hit_rank", df).items())
            with games_tab:
                c = st.columns(2)
                venue_pick = c[0].selectbox("Home or away", ["Any", "Home only", "Away only"], key="hit_venue")
                number = c[1].number_input("Check this number, this many or more (0 = his usual)", 0, 60, 0,
                                           key="hit_number")
                c = st.columns(4)
                gap = c[0].number_input("Minutes: how far under his usual still counts", 0, 30, 5, key="hit_gap",
                                        help="5 means a player who usually plays 33 minutes needs 28 or more.")
                fewest = c[1].number_input("At least this many games", 1, 40, 8, key="hit_fewest")
                last = c[2].number_input("Only his last N games (0 = all)", 0, 82, 0, key="hit_last")
                shift = c[3].number_input("Move every line up or down", -10, 10, 0, key="hit_shift",
                                          help="0 = his usual game. Minus makes the lines easier to beat on the over.")
                hide_out = bool(injury_report()) and st.checkbox("Hide players who are out", value=True,
                                                                 key="hit_hide_out")
        venue = {"Home only": "Home", "Away only": "Away"}.get(venue_pick, "")
        words = [f"Each player's usual minutes less {gap}", f"{fewest}+ games"]
        if venue:
            words.append(venue + " games only")
        if number:
            words.append(f"{number} or more")
        if last:
            words.append(f"Last {last} games")
        if shift:
            words.append(f"Lines moved {shift:+d}")
        if (low, high) != (1, 30):
            words.append(f"Defense rank {low} to {high}")
        words += [f"{stat_words(x).capitalize()} allowed rank {a_} to {b_}" for x, a_, b_ in extras]
        if hide_out:
            words.append("Players who are out hidden")
        chips("Filters applied", words)

    if show == "90%+ streaks":
        side = "Over"  # a streak is always the over
        table = streaks(modified, low, high, gap, last, extras, (venue,) if venue else ("", "Home", "Away"),
                        number, fewest)
    elif show == "Each player's best":
        ahead_only = st.checkbox("Only use filters that match their next game", value=True, key="hit_next")
        stamps = tuple(os.path.getmtime(p) if os.path.exists(p) else 0
                       for p in (os.path.join(HERE, x) for x in ("fixtures.csv", "injuries.csv")))
        stamps += (str(pd.Timestamp.now().floor("30min")),)  # search again once games have tipped off
        st.caption("Minutes come from each player's own predicted minutes.")
        table = best_angles(modified, low, high, last, shift, extras, venue, number, fewest, side, ahead_only, stamps)
    else:
        table = hit_rates(modified, low, high, gap, last, shift, extras, venue, number).assign(Venue=venue)
        table = table[table.Games >= fewest]
    if label != "All":
        table = table[table.Stat == label]
    if team != "All teams":
        table = table[table.Team == team]
    if tonight_teams():
        table = table[table.Team.isin(tonight_teams())]
    if table.empty:
        st.info("No players match. Try a wider rank range or fewer games.")
        return
    under = table.Games - table.over  # lines end in .5, so it is always one or the other
    is_over = (table.over >= under) if side == "Either" else pd.Series(side == "Over", index=table.index)
    hits = table.over.where(is_over, under)
    table = table.assign(**{"Pick": is_over.map({True: "Over", False: "Under"}),
                            "Hit rate": 100 * hits / table.Games,
                            "Hits": hits.astype(str) + " of " + table.Games.astype(str)})
    table["All games"] = table["All games over %"].where(is_over, 100 - table["All games over %"])
    table = table.sort_values(["Hit rate", "Games"], ascending=False)
    if show == "Each player's best":
        table = table.drop_duplicates("Player")
    report = injury_report()
    status = table.Player.map(lambda n: report.get(plain(n), ("", ""))[0])
    if hide_out:
        table, status = table[~status.map(is_out)], status[~status.map(is_out)]
    games_ahead = {}
    for t in table.Team.unique():
        fixture = next_opponent(t)
        if fixture:
            games_ahead[t] = f"{'v' if next_is_home(t) else 'at'} {fixture[0]}, {fixture[1]:%d %b}"
    table = table.assign(Status=status, **{"Next game": table.Team.map(games_ahead)})
    chosen = table[["Player", "Stat", "Line", "Pick", "ids", "Venue"]]  # same order as the rows shown
    table["Line"] = np.where(table.Pick == "Over", (table.Line + 0.5).astype(int).astype(str) + "+",
                             "under " + table.Line.astype(str))
    season = df[df.season == df.season.max()]
    floors = minute_floors(season, gap)

    def when(name, place, player):  # spell out what each row's record is counting
        floor = int(floors.get(player, 0))
        words = [f"played {floor}+ minutes" if floor else "any minutes"]
        if (low, high) != (1, 30):
            words.append(f"{stat_words(name)} defense ranked {low} to {high}")
        else:
            words.append("any defense")
        words += [f"{stat_words(x)} allowed ranked {a_} to {b_}" for x, a_, b_ in extras]
        if place:
            words.insert(0, "at home" if place == "Home" else "away")
        if last:
            words.append(f"last {last} of those games")
        return ", ".join(words)

    if show != "Each player's best":  # the search already says which filters it used
        table["When"] = [when(n, v, p) for n, v, p in zip(table.Stat, table.Venue, table.Player)]
    table = table[["Player", "Status", "Team", "Next game", "Pos", "Stat", "Pick", "Line", "Hit rate", "Hits",
                   "When", "Average", "All games"] + (["Predicted mins"] if "Predicted mins" in table else [])]
    about = ("90% or better, trying his usual game and one or two below it. " if show == "90%+ streaks"
             else "The filters are picked automatically to give the best hit rate, so some perfect records "
             "are luck. " if show == "Each player's best" else "The line is each player's usual (median) game. ")
    st.caption(f"{len(table)} rows, this season, highest first. {about}These are not bookmaker lines. "
               "'All games' is the same pick with no defense or minutes filter. "
               "Click the box at the left of a row to see those games on the graph.")
    picked = st.dataframe(table, hide_index=True, width="stretch", height=900,
                          on_select="rerun", selection_mode="single-row",
                          key=f"pick_all_{venue}_{number}_{label}_{show}_{side}_{team}_{low}_{high}_{gap}_{fewest}_{last}_{shift}_{extras}",
                          column_config={
        "When": st.column_config.TextColumn(width="large"),
        "Hit rate": st.column_config.NumberColumn(format="%.0f%%"),
        "Average": st.column_config.NumberColumn(format="%.1f"),
        "All games": st.column_config.NumberColumn(format="%.0f%%")})
    if picked.selection.rows and show == "Each player's best":
        r = chosen.iloc[picked.selection.rows[0]]
        open_graph(r.Player, TABS[r.Stat], float(r.Line), r.ids,
                   f"{r.Pick.lower()} {r.Line:g} {r.Stat.lower()}, {table.When.iloc[picked.selection.rows[0]]}")
    elif picked.selection.rows:
        r = chosen.iloc[picked.selection.rows[0]]
        open_graph(r.Player, TABS[r.Stat], float(r.Line), r.ids,
                   f"{r.Pick.lower()} {r.Line:g} {r.Stat.lower()}, defense rank {low} to {high}, "
                   f"{int(floors.get(r.Player, 0))}+ minutes" + (f", {r.Venue.lower()} games" if r.Venue else "")
                   + (f", last {last}" if last else "")
                   + "".join(f", {x.lower()} allowed rank {a_} to {b_}" for x, a_, b_ in extras))


BOOST = 0.08  # the most a very soft or very tough matchup moves a projection


def matchup_factor(modified, position, opp, stat):
    """Rank 21 to 30 (soft) raises the number, rank 10 to 1 (tough) lowers it, more the further out."""
    rank = toughness(modified, position, stat).get(opp)
    if rank is None or pd.isna(rank):
        return 1.0
    up = min(max((rank - 20) / 10, 0), 1)
    down = min(max((11 - rank) / 10, 0), 1)
    return 1 + BOOST * (up - down)


def games_folder():
    path = zones_path()
    folder = os.path.join(os.path.dirname(path), "games") if path else ""
    return folder if os.path.isdir(folder) else None


@st.cache_resource(show_spinner="Working out shot zone matchups...")
def _zone_matchup(modified, folder, folder_modified):
    players = pd.read_csv(os.path.join(HERE, "Players.csv"), usecols=["personId", "firstName", "lastName"])
    return zonematch.Matchup(zonematch.read_shots(folder), load(modified), players)


def zone_matchup(modified):
    """None if there are no game files or no Players.csv."""
    folder = games_folder()
    if folder is None or not os.path.exists(os.path.join(HERE, "Players.csv")):
        return None
    return _zone_matchup(modified, folder, os.path.getmtime(folder))


def shot_type_columns():
    """{shot type: column of its points in the game logs}. Together they are all of a player's points."""
    column = {name: c for c, name in FILE_STATS.items()}
    return {**{name: column[raw] for name, raw in BREAKDOWN}, "Free throws": "ftm"}


@st.cache_data
def shot_type_ratios(modified, position):
    """What each team allows to this position from every shot type, against the league (1.10 = 10% more),
    averaged over its last 5, 10, 15 and 30 games and the season."""
    df = load(modified)
    if "drive" not in df:
        return None
    cols = list(shot_type_columns().values())
    have = df[(df.season == df.season.max()) & (df.position == position)].dropna(subset=["drive"])
    if have.empty:
        return None
    games = have.groupby(["opponent", "date"], as_index=False)[cols].sum().sort_values("date")
    league = games[cols].mean().replace(0, float("nan"))
    ratios = []
    for n in (5, 10, 15, 30, 0):
        recent = games.groupby("opponent").tail(n) if n else games
        ratios.append(recent.groupby("opponent")[cols].mean() / league)
    ratio = sum(ratios) / len(ratios)
    played = games.groupby("opponent").size().reindex(ratio.index)
    return ratio[played >= 5].fillna(1.0).clip(0.5, 1.5)


def shot_type_factor(modified, player, opp):
    """Points up or down for how he scores against what this team allows. None if there is nothing to go on."""
    df = load(modified)
    real, data = real_player(df, player), real_data()
    if real and opp in data[1].index:
        points = real[0]
        allowed = data[1].rename(columns=synergy.TYPES)
        ratio = (allowed.loc[opp] / allowed.mean().replace(0, float("nan"))).fillna(1.0).clip(0.5, 1.5)
        edge = float((points / points.sum() * (ratio - 1)).sum())
        return 1 + min(max(edge, -0.10), 0.10)
    if "drive" not in df:
        return None
    mine = df[(df.player == player) & (df.season == df.season.max()) & (df.minutes > 0)].dropna(subset=["drive"])
    if mine.empty:
        return None
    ratios = shot_type_ratios(modified, mine.sort_values("date").position.iloc[-1])
    totals = mine[list(shot_type_columns().values())].sum()
    if ratios is None or opp not in ratios.index or totals.sum() <= 0:
        return None
    edge = float((totals / totals.sum() * (ratios.loc[opp] - 1)).sum())  # weighted by where he gets them
    edge *= totals.sum() / (totals.sum() + 100)  # little to go on = smaller move
    return 1 + min(max(edge, -0.10), 0.10)


def zone_factor(modified, player, opp, stat):
    """Raise or lower a projection for where he gets his points or assists against what they allow there."""
    zm = zone_matchup(modified)
    zone = 1.0 if zm is None else zm.factor(player, opp, stat)
    types = shot_type_factor(modified, player, opp) if stat == "points" else None
    if types is None:
        return zone
    # both describe the same matchup, so they are averaged rather than stacked
    return types if zm is None else (zone + types) / 2


LEARN_FROM = 100  # finished picks needed for a stat before its projections are corrected


def learned(df, stat):
    """How much to scale a stat's projections, from how far out the finished picks have been."""
    if not os.path.exists(HISTORY):
        return 1.0
    past = graded(df)
    past = past[(past.Stat == stat.title()) & past.Actual.notna()]
    n = len(past)
    if n < LEARN_FROM or past.Base.sum() <= 0:
        return 1.0
    off = past.Actual.sum() / past.Base.sum() - 1
    return 1 + min(max(off * n / (n + 300), -0.10), 0.10)  # cautious at first, never more than 10%


AVERAGE = "Average of all"
MY_BOOK = "fanduel"


def chosen_book():
    try:
        with open(os.path.join(HERE, "book.txt"), encoding="utf-8") as f:
            return f.read().strip() or MY_BOOK
    except OSError:
        return MY_BOOK  # also what the online updates save picks against


def book_picker():
    """Choose whose lines and odds to use."""
    books = []
    path = os.path.join(HERE, "lines_books.csv")
    if os.path.exists(path) and os.path.getsize(path) > 5:
        books = sorted(pd.read_csv(path, usecols=["book"]).book.unique())
    options = [AVERAGE] + books
    now = chosen_book()
    pick = st.selectbox("Bookmaker (lines and odds)", options, index=options.index(now) if now in options else 0,
                        format_func=lambda b: b if b == AVERAGE else b.title(), key="book_box")
    if pick != now and (now in options or pick != AVERAGE):
        with open(os.path.join(HERE, "book.txt"), "w", encoding="utf-8") as f:
            f.write(pick)
    if not books:
        st.caption("No single bookmaker is in the saved lines yet. Press Update on the left to fetch them.")


def upcoming_lines(book=None):
    """Bookmaker lines saved by lines.py, for games from today on."""
    path = os.path.join(HERE, "lines.csv")
    if not os.path.exists(path):
        return None
    table = pd.read_csv(path, parse_dates=["date"])
    book = book or chosen_book()
    single = os.path.join(HERE, "lines_books.csv")
    if book != AVERAGE and os.path.exists(single) and os.path.getsize(single) > 5:
        mine = pd.read_csv(single, parse_dates=["date"])
        mine = mine[mine.book == book]
        if len(mine):
            table = mine
    table = table[table.date >= pd.Timestamp.today().normalize()]
    return None if table.empty else table


def picks(df, modified):
    """Every saved line with its projection, chance and the hit rates behind it."""
    # worked out once, then remembered until the logs, lines or injuries change
    files = tuple(os.path.getmtime(p) if os.path.exists(p) else 0
                  for p in (os.path.join(HERE, x) for x in ("lines.csv", "injuries.csv")))
    table = build_picks(modified, model_stamp(), files, str(pd.Timestamp.today().date()), chosen_book())
    if not table.empty:  # checked every time, so a game drops off as soon as it tips off
        start = pd.to_datetime(table.Date + " " + table.Time).dt.tz_localize("Europe/London")
        table = table[start > pd.Timestamp.now(tz="Europe/London")].reset_index(drop=True)
    save_picks(df, table)  # every upcoming pick is saved, whatever is shown
    if not table.empty:  # only the next night of games
        table = table[pd.to_datetime(table.Date + " " + table.Time) < tonight_cutoff()].reset_index(drop=True)
    return table


HISTORY = os.path.join(HERE, "picks_history.csv")


def save_picks(df, table):
    """Keep each pick as it stood before tip-off, so it can be marked right or wrong later."""
    if table.empty:
        return
    start = pd.to_datetime(table.Date + " " + table.Time).dt.tz_localize("Europe/London")
    us_date = start.dt.tz_convert("America/New_York").dt.strftime("%Y-%m-%d")  # the date the logs use
    keep = (start > pd.Timestamp.now(tz="Europe/London")) & (pd.to_datetime(us_date) > df.date.max())
    if not keep.any():
        return  # never save a pick after the game has started
    new = table[keep][["Date", "Time", "Player", "Team", "Game", "Stat", "Line", "Projected", "Pick", "Chance",
                       "Odds", "Edge", "Base", "Best"]].assign(US_date=us_date[keep])
    old = pd.read_csv(HISTORY) if os.path.exists(HISTORY) else new.head(0)
    both = pd.concat([old, new], ignore_index=True) if len(old) else new
    both = both.drop_duplicates(["US_date", "Player", "Stat"], keep="last")
    if not both.reset_index(drop=True).equals(old.reset_index(drop=True)):
        both.to_csv(HISTORY, index=False)


def graded(df):
    """Every saved pick with what really happened."""
    if not os.path.exists(HISTORY):
        return pd.DataFrame()
    table = pd.read_csv(HISTORY, parse_dates=["US_date"])
    played = df[df.date >= table.US_date.min()]
    try:  # games finished since the last data update
        import scores
        new = scores.recent()
        new = new[new.final & (new.date > df.date.max()) & (new.date >= table.US_date.min())]
        if len(new):
            played = pd.concat([played, new], ignore_index=True)
    except ImportError:
        pass
    mine = played[played.minutes > 0].drop_duplicates(["date", "player"])
    stats = mine.set_index(["date", "player"])
    teams = set(zip(played.date, played.team))
    actual, result = [], []
    for r in table.itertuples():
        key = (r.US_date, r.Player)
        if key not in stats.index:
            actual.append(np.nan)
            result.append("Did not play" if (r.US_date, r.Team) in teams else "Waiting")
            continue
        got = float(stats.at[key, TABS[r.Stat]])
        actual.append(got)
        if got == r.Line:
            result.append("Push")
        else:
            result.append("Right" if (got > r.Line) == (r.Pick == "Over") else "Wrong")
    return with_edge(table).assign(Actual=actual, Result=result)


def with_edge(table):
    """Edge: the model's chance times the odds. Above 1 the price pays more than the risk."""
    if "Odds" not in table or "Chance" not in table:
        return table
    return table.assign(Edge=table.Chance / 100 * table.Odds)  # worked out again, so old picks match


EDGE_GROUPS = [("1.20 or more", 1.2, np.inf), ("1.10 to 1.20", 1.1, 1.2), ("1.00 to 1.10", 1.0, 1.1),
               ("0.90 to 1.00", 0.9, 1.0), ("under 0.90", -np.inf, 0.9)]


def by_edge(done):
    """How the finished picks did, grouped by the size of the edge before tip-off."""
    rows = []
    for name, low, high in EDGE_GROUPS:
        part = done[(done.Edge >= low) & (done.Edge < high)]
        if len(part):
            won = (part.Result == "Right").sum()
            money = np.where(part.Result == "Right", part.Odds - 1, -1)
            rows.append({"Edge": name, "Picks": len(part), "Won": won, "Lost": len(part) - won,
                         "Hit rate": 100 * won / len(part), "Profit": np.nansum(money)})
    return pd.DataFrame(rows)


def day_picks(box, day):
    """Whether the picks for one day's games were right."""
    found, words = None, ""
    for path, column, note in [(HISTORY, "US_date", "Your saved picks"),
                               (os.path.join(HERE, "past_results.csv"), "date", "Picks from the past-lines test")]:
        if not os.path.exists(path):
            continue
        table = with_edge(pd.read_csv(path, parse_dates=[column]))
        table = table[table[column] == day]
        if len(table):
            found, words = table, note
            break
    if found is None:
        st.caption("No picks saved for this day.")
        return
    stats = {"points": "Points", "rebounds": "Rebounds", "assists": "Assists", "threes": "Threes"}
    got = box.drop_duplicates("player").set_index("player")
    rows = []
    for r in found.itertuples():
        stat = getattr(r, "Stat", None) or getattr(r, "stat")
        stat = stats.get(stat, stat)
        player = getattr(r, "Player", None) or getattr(r, "player")
        line = getattr(r, "Line", None)
        line = r.line if line is None else line
        pick = getattr(r, "Pick", None) or getattr(r, "pick")
        if player not in got.index:
            continue
        value = got.at[player, {"Points": "points", "Rebounds": "rebounds", "Assists": "assists",
                                "Threes": "threes"}[stat]]
        if not got.at[player, "final"]:
            result = "In play"
        elif value == line:
            result = "Push"
        else:
            result = "Won" if (value > line) == (pick == "Over") else "Lost"
        odds, edge = getattr(r, "Odds", np.nan), getattr(r, "Edge", np.nan)
        rows.append((player, stat, pick, line, odds, edge, value, result))
    if not rows:
        st.caption("No picks saved for this day.")
        return
    out = pd.DataFrame(rows, columns=["Player", "Stat", "Pick", "Line", "Odds", "Edge", "Got", "Result"])
    out = out.sort_values("Edge", ascending=False)
    if out.Odds.isna().all():
        out = out.drop(columns=["Odds", "Edge"])
    won, lost = (out.Result == "Won").sum(), (out.Result == "Lost").sum()
    with st.expander(f"{words}: {won} won, {lost} lost"):
        st.dataframe(out, hide_index=True, width="stretch", height="content",
                     column_config={"Odds": st.column_config.NumberColumn(format="%.2f"),
                                    "Edge": st.column_config.NumberColumn(format="%.2f")})


def just_played():
    """A button for the latest games, and what every player did in them."""
    try:
        import scores
    except ImportError:
        st.warning("Put scores.py in the same folder as app.py.")
        return
    with st.container(border=True, key="box_scores"):
        st.markdown("#### Games just played")
        if st.button("Get the latest games", type="primary"):
            try:
                with st.spinner("Getting the latest games..."):
                    st.success(f"{scores.refresh()} game files updated")
            except Exception as e:
                st.error(f"Could not get the games: {e}")
        box = scores.recent()
        if box.empty:
            st.info("No games saved yet. Press the button.")
            return
        days = sorted(box.date.unique(), reverse=True)[:14]
        day = st.selectbox("Games on (US date)", days, format_func=lambda d: f"{pd.Timestamp(d):%a %d %b}",
                           key="scores_day")
        box = box[box.date == day].sort_values("points", ascending=False)
        box = box.assign(Status=box.final.map({True: "Final", False: "Still playing when fetched"}))
        for _, game in box.groupby("game"):
            totals = game.groupby("team").points.sum().sort_values(ascending=False)
            if len(totals) != 2:
                continue
            first, second = totals.index
            if not game.final.all():
                st.write(f"{first} {totals.iloc[0]} - {totals.iloc[1]} {second} (still playing)")
            else:
                st.write(f"**{first} won** {totals.iloc[0]} - {totals.iloc[1]} against {second}")
        day_picks(box, pd.Timestamp(day))
        with st.expander("Every player"):
            st.dataframe(box[["player", "team", "points", "rebounds", "assists", "threes", "Status"]].rename(
                columns={"player": "Player", "team": "Team", "points": "Pts", "rebounds": "Reb",
                         "assists": "Ast", "threes": "3PM"}), hide_index=True, width="stretch", height="content")


def edge_drop_downs(done):
    """One drop-down per edge size: its record on the outside, every play inside."""
    st.html("""<style>
        .st-key-edge_groups summary > span {flex-direction: row-reverse; justify-content: space-between; width: 100%;}
    </style>""")  # the arrow sits on the right
    with st.container(key="edge_groups"):
        for row in by_edge(done).to_dict("records"):
            low, high = next((low, high) for name, low, high in EDGE_GROUPS if name == row["Edge"])
            part = done[(done.Edge >= low) & (done.Edge < high)].sort_values(["US_date", "Edge"], ascending=False)
            title = (f"Edge {row['Edge']}: {row['Won']} won, {row['Lost']} lost "
                     f"({row['Hit rate']:.0f}%), {row['Profit']:+.1f} units, ROI {100 * row['Profit'] / row['Picks']:+.0f}%")
            with st.expander(title):
                plays = pd.DataFrame({
                    "Result": part.Result.map({"Right": "✅ Won", "Wrong": "❌ Lost"}),
                    "Player": part.Player, "Pick": part.Pick + " " + part.Line.map("{:g}".format) + " " + part.Stat.str.lower(),
                    "Odds": part.Odds, "Edge": part.Edge, "Got": part.Actual, "Date": part.US_date,
                    "Best price": part["Best"] if "Best" in part else None})
                st.dataframe(plays, hide_index=True, width="stretch",
                             column_config={"Odds": st.column_config.NumberColumn(format="%.2f"),
                                            "Edge": st.column_config.NumberColumn(format="%.2f"),
                                            "Got": st.column_config.NumberColumn(format="%g"),
                                            "Date": st.column_config.DateColumn(format="DD MMM")})


def results_view(df):
    just_played()
    table = graded(df)
    if table.empty:
        st.info("Nothing saved yet. Picks are saved when you open Today's picks before the games.")
        return
    with st.container(border=True, key="box_results"):
        c = st.columns(2)
        label = c[0].selectbox("Stat", ["All"] + HIT_STATS, key="res_stat")
        days = sorted(table.US_date.dt.strftime("%Y-%m-%d").unique(), reverse=True)
        day = c[1].selectbox("Game date (US)", ["All dates"] + days, key="res_day")
        if label != "All":
            table = table[table.Stat == label]
        if day != "All dates":
            table = table[table.US_date == pd.Timestamp(day)]
        side = st.segmented_control("Show", ["All", "Overs", "Unders"], default="All", key="res_side") or "All"
        if side != "All":
            table = table[table.Pick == side[:-1]]
        done = table[table.Result.isin(["Right", "Wrong"])]
        if len(done):
            c = st.columns(5)
            c[0].metric("Right", f"{(done.Result == 'Right').sum()} of {len(done)}")
            c[1].metric("Hit rate", f"{(done.Result == 'Right').mean():.0%}")
            money = np.where(done.Result == "Right", done.Odds - 1, -1)
            c[2].metric("Profit, 1 unit each", f"{np.nansum(money):+.1f}")
            c[3].metric("ROI", f"{100 * np.nansum(money) / len(done):+.0f}%",
                        help="Profit as a share of everything staked.")
            c[4].metric("Real minus projected", f"{(done.Actual - done.Projected).mean():+.2f}",
                        help="Above zero means the projections are running low.")
            words = []
            for name in ["Over", "Under"]:
                part = done[done.Pick == name]
                if side == "All" and len(part):
                    words.append(f"{name}s {(part.Result == 'Right').sum()} of {len(part)}")
            if words:
                st.markdown(" · ".join(words))
        else:
            st.info("No finished games yet. Results appear after the next data update.")
        if len(done):
            st.markdown("##### Which edges won (click one to see the plays)")
            edge_drop_downs(done)
        notes = []
        every = graded(df)
        for name in HIT_STATS:
            have = int(((every.Stat == name) & every.Actual.notna()).sum())
            if have < LEARN_FROM:
                notes.append(f"{name.lower()} {have} of {LEARN_FROM}")
            else:
                notes.append(f"{name.lower()} {learned(df, TABS[name]) - 1:+.1%}")
        st.caption("Self-correction from these results (starts once a stat has enough): " + ", ".join(notes) + ".")
    with st.expander(f"All saved picks ({len(table)})"):
        st.dataframe(table[["US_date", "Player", "Stat", "Line", "Projected", "Pick", "Odds", "Edge", "Chance",
                            "Actual", "Result"]].sort_values(["US_date", "Edge"], ascending=False), hide_index=True, width="stretch", height="content",
                     column_config={"US_date": st.column_config.DateColumn("Game date", format="DD MMM"),
                                    "Odds": st.column_config.NumberColumn(format="%.2f"),
                                    "Edge": st.column_config.NumberColumn(format="%.2f"),
                                    "Chance": st.column_config.NumberColumn(format="%.0f%%")})


BOOK_NAMES = {"draftkings": "DraftKings", "fanduel": "FanDuel", "caesars": "Caesars", "betmgm": "BetMGM",
              "espnbet": "ESPN BET", "bovada": "Bovada"}


def best_books():
    """Every bookmaker's line, grouped by (UK date, player, stat)."""
    path = os.path.join(HERE, "lines_books.csv")
    if not os.path.exists(path) or os.path.getsize(path) < 5:
        return {}
    table = pd.read_csv(path)
    return {key: part for key, part in table.groupby(["date", "player", "stat"])}


def best_price(books, date, player, stat, side):
    """Where this side is best: the easiest line first, then the biggest odds."""
    part = books.get((date, player, stat))
    if part is None:
        return None
    price = "over" if side == "Over" else "under"
    part = part.dropna(subset=["line", price])
    if part.empty:
        return None
    r = part.sort_values(["line", price], ascending=[side == "Over", False]).iloc[0]
    return f"{BOOK_NAMES.get(r.book, r.book.title())} {r.line:g} at {r[price]:.2f}"


@st.cache_data(show_spinner="Working out today's picks. About a minute, only the first time...")
def build_picks(modified, stamp, files, day, bookmaker):
    df = load(modified)
    book = upcoming_lines(bookmaker)
    if book is None:
        return pd.DataFrame()
    # one game per team: the next one that has not tipped off (two for a team would break the model)
    book = book.assign(start=book.date.dt.strftime("%Y-%m-%d") + " " + book.time)
    book = book[pd.to_datetime(book.start).dt.tz_localize("Europe/London") > pd.Timestamp.now(tz="Europe/London")]
    taken, first = set(), set()
    for g in book[["start", "home", "away"]].drop_duplicates().sort_values("start").itertuples(index=False):
        if g.home not in taken and g.away not in taken:
            first.add((g.start, g.home, g.away))
        taken.update([g.home, g.away])
    book = book[pd.Series([g in first for g in zip(book.start, book.home, book.away)], index=book.index,
                        dtype=bool)].drop(columns="start")  # also works when every game has started
    now = df[(df.season == df.season.max()) & (df.minutes > 0)]
    latest = latest_teams(modified)
    known = {plain(n): n for n in now.player.unique()}
    nicknames = sorted(df.opponent.dropna().unique())
    nick = lambda full: next((t for t in nicknames if str(full).endswith(t)), None)
    games, info = [], {}
    for row in book.drop_duplicates("player").itertuples():
        name = known.get(plain(row.player))
        if not name or (now.player == name).sum() < 5:
            continue
        team, home, away = latest[name], nick(row.home), nick(row.away)
        if team not in (home, away):
            continue
        opp, at_home = (away, 1) if team == home else (home, 0)
        out = tuple(sorted(n for n, status, _ in listed(df, team) if is_out(status)))
        if name in out:
            continue
        position = df[df.player == name].sort_values("date").position.iloc[-1]
        games.append((name, team, position, opp, row.date, at_home, out))
        info[row.player] = (name, team, position, opp, at_home, out)
    if not games:
        return pd.DataFrame()
    means = all_projections(modified, stamp, tuple(games)).set_index("player")
    fixes = {x: learned(df, x) for x in ("points", "rebounds", "assists", "threes")}
    weights = model_weights(modified, stamp)
    labels = {"points": "Points", "rebounds": "Rebounds", "assists": "Assists", "threes": "Threes"}
    rows, books = [], best_books()
    for row in book.itertuples():
        if row.player not in info or info[row.player][0] not in means.index:
            continue
        name, team, position, opp, at_home, out = info[row.player]
        stat, line = row.stat, float(row.line)
        mean = float(means.loc[name, stat])
        factor = matchup_factor(modified, position, opp, stat)
        mean *= factor
        base = mean  # before any correction, so the correction never feeds on itself
        mean *= fixes[stat]
        a, b = weights["var_" + stat]
        over, under, _ = probabilities(mean, max(a * mean + b * mean ** 2, mean), line)
        side = "Over" if over >= under else "Under"
        chance = max(over, under)
        price = row.over if side == "Over" else row.under
        edge = None
        if pd.notna(price):
            edge = chance * price
        mine = now[now.player == name].sort_values("date").dropna(subset=[stat])
        hit = mine[stat] > line if side == "Over" else mine[stat] < line
        rank = toughness(modified, position, stat).get(opp)
        zoned = zone_factor(modified, name, opp, stat)
        why = [f"Projected {mean:.1f} against a line of {line:g}",
               f"{side.lower()} in {int(hit.tail(10).sum())} of his last {len(hit.tail(10))}"]
        if rank:
            why.append(f"{opp} rank {int(rank)} of 30 for {labels[stat].lower()} allowed to {position}")
            near = mine.opponent.map(toughness(modified, position, stat)).between(rank - 5, rank + 5)
            if near.sum() >= 3:
                why.append(f"{int(hit[near].sum())} of {int(near.sum())} against similar defenses")
        if round(zoned, 3) != 1:
            why.append(f"shot zones {'raised' if zoned > 1 else 'lowered'} it {abs(zoned - 1):.0%}")
        if round(factor, 3) != 1:
            why.append(f"projection {'raised' if factor > 1 else 'lowered'} {abs(factor - 1):.0%} for the matchup")
        if out:
            without = pd.Series(True, index=mine.index)
            for other in out:
                there = df[(df.player == other) & (df.team == team) & (df.minutes > 0)].game_id
                without &= ~mine.game_id.isin(there)
            if 3 <= without.sum() < len(mine):
                why.append(f"{int(hit[without].sum())} of {int(without.sum())} without {', '.join(out)}")
        rows.append({"Date": row.date.strftime("%Y-%m-%d"), "Time": row.time,
                     "Player": name, "Team": team, "Game": ("v " if at_home else "at ") + opp,
                     "Stat": labels[stat], "Line": line, "Projected": round(mean, 1), "Base": base, "Pick": side,
                     "Odds": price, "Chance": 100 * chance, "Edge": edge,
                     "Best": best_price(books, row.date.strftime("%Y-%m-%d"), row.player, stat, side),
                     "Last 10": 100 * hit.tail(10).mean(), "Season": 100 * hit.mean(),
                     "Why": "; ".join(why), "ids": tuple(int(g) for g in mine.game_id)})
    return pd.DataFrame(rows)


def picks_page(df, modified):
    st.header("Today's picks")
    view = st.segmented_control("View", ["Today", "Results"], default="Today", key="picks_view",
                                label_visibility="collapsed") or "Today"
    if view == "Results":
        if upcoming_lines() is not None:
            picks(df, modified)  # makes sure the newest picks are saved
        results_view(df)
        return
    if upcoming_lines() is None:
        st.info("No lines saved yet. Put your SportsGameOdds key in sgo_key.txt, then press "
                "Update fixtures, injuries and lines on the left.")
        return
    book_picker()
    if upcoming_lines() is None:
        st.info("That bookmaker has no lines for upcoming games. Choose another.")
        return
    try:
        table = picks(df, modified)
    except Exception as e:
        st.error(f"Could not work out the picks: {e}")
        return
    if table.empty:
        st.info("No lines for upcoming games. Press the update button on the left to fetch them.")
        return
    top_ten(table)
    st.markdown("#### Every pick")
    with st.container(border=True, key="box_picks_filters"):
        label = st.segmented_control("Stat", ["All"] + HIT_STATS, default="All", key="picks_stat") or "All"
        side = st.segmented_control("Over or under", ["Both", "Over", "Under"], default="Both",
                                    key="picks_side") or "Both"
        c = st.columns(2)
        team = c[0].selectbox("Team", ["All teams"] + sorted(table.Team.unique()), key="picks_team")
        order = c[1].radio("Biggest first", ["Edge", "Chance"], horizontal=True, key="picks_order")
        agree = st.checkbox("Only picks the last 10 games back up (more than half)", key="picks_agree")
    if label != "All":
        table = table[table.Stat == label]
    if team != "All teams":
        table = table[table.Team == team]
    if side != "Both":
        table = table[table.Pick == side]
    if agree:
        table = table[table["Last 10"] > 50]
    table = table.sort_values(order, ascending=False)
    if table.empty:
        st.info("No picks match.")
        return
    st.caption(f"Lines from SportsGameOdds ({chosen_book()}), odds are decimal. "
               "Check the price with your bookmaker before betting. Edge = the model's chance times the odds: above 1.00 is worth a look, under 1.00 leave it. "
               "The model has not yet been tested against real lines, so treat big edges with suspicion. "
               f"Your logs go up to {df.date.max():%d %b}. Click a row's box to see his graph.")
    percent = {x: st.column_config.NumberColumn(format="%.0f%%") for x in ["Chance", "Last 10", "Season"]}
    picked = st.dataframe(
        table.drop(columns=["ids", "Why", "Date", "Time", "Base"]), hide_index=True, width="stretch", height="content",
        on_select="rerun", selection_mode="single-row", key=f"pick_lines_{label}_{team}_{side}_{order}_{agree}",
        column_config={**percent, "Edge": st.column_config.NumberColumn(format="%.2f"),
                       "Best": st.column_config.TextColumn("Best price"),
                       "Odds": st.column_config.NumberColumn(format="%.2f")})
    if picked.selection.rows:
        r = table.iloc[picked.selection.rows[0]]
        open_graph(r.Player, TABS[r.Stat], float(r.Line), r.ids, f"{r.Why}")
    st.markdown("#### Why: the top 10")
    for r in table.head(10).itertuples():
        st.markdown(f"**{r.Player}: {r.Pick.lower()} {r.Line:g} {r.Stat.lower()}** ({r.Chance:.0f}%). {r.Why}.")


def top_ten(table):
    """The ten biggest edges for each stat, one tab each."""
    start = pd.to_datetime(table.Date + " " + table.Time).dt.tz_localize("Europe/London")
    table = table[(start > pd.Timestamp.now(tz="Europe/London")) & (table.Edge > 1)]
    if table.empty:
        return
    st.markdown("#### Top 10 by stat")
    way = st.segmented_control("Show", ["Both", "Overs", "Unders"], default="Both", key="top_side") or "Both"
    if way != "Both":
        table = table[table.Pick == way[:-1]]
    for tab, label in zip(st.tabs(HIT_STATS), HIT_STATS):
        with tab:
            best = table[table.Stat == label].sort_values("Edge", ascending=False).head(10)
            if best.empty:
                st.caption("No picks with an edge.")
                continue
            columns = st.columns(2)
            for i, r in enumerate(best.itertuples()):
                colour = "#16a34a" if r.Pick == "Over" else "#dc2626"
                price = f" at {r.Odds:.2f}" if pd.notna(r.Odds) else ""
                columns[i // 5].markdown(
                    f'<div style="display:flex;align-items:center;gap:12px;background:#1c1d20;border-radius:12px;'
                    f'border-left:6px solid {colour};padding:8px 14px;margin-bottom:8px">'
                    f'<div style="font-size:1.5rem;font-weight:800;color:#4f86f7;min-width:34px">{i + 1}</div>'
                    f'<div style="flex:1"><b>{html.escape(r.Player)}</b><br>'
                    f'<span style="color:{colour};font-weight:700">{r.Pick.upper()} {r.Line:g}</span> '
                    f'<span style="font-size:0.8rem;color:#9aa0ad">{html.escape(r.Team)} {html.escape(r.Game)}'
                    f' &middot; projected {r.Projected:g}</span></div>'
                    f'<div style="text-align:right"><span style="font-size:1.3rem;font-weight:800">{r.Edge:.2f}</span>'
                    f'<br><span style="font-size:0.75rem;color:#9aa0ad">{r.Chance:.0f}%{price}</span>'
                    f'<br><span style="font-size:0.75rem;color:#9aa0ad">{"Best: " + r.Best if r.Best else ""}</span></div></div>',
                    unsafe_allow_html=True)
    st.caption("Ranked by edge: the model's chance times the odds (above 1.00 is worth a look). Green bar = over, red = under.")


EDGE_FLOORS = {"1.00": 1.0, "1.10": 1.1, "1.20": 1.2}
ALLOWED = [("Points", "points"), ("Rebounds", "rebounds"), ("Assists", "assists"), ("Threes", "threes"),
           ("3PT att", "three_attempts"), ("Shots", "fga"), ("Free throws att", "fta")]


def match_name(r):
    """Tip-off time (UK) and the two teams, for one row of the picks."""
    other = r.Game.split(" ", 1)[1]
    teams = f"{other} at {r.Team}" if r.Game.startswith("v ") else f"{r.Team} at {other}"
    return f"{r.Time} {teams}"


def edges_page(df, modified):
    """Only the plays with a big enough edge. Each opens up to show the matchup behind it."""
    st.header("Edges")
    book_picker()
    if upcoming_lines() is None:
        st.info("No lines saved for upcoming games. Press Update on the left.")
        return
    try:
        table = picks(df, modified)
    except Exception as e:
        st.error(f"Could not work out the picks: {e}")
        return
    if not table.empty:  # only games that have not tipped off
        start = pd.to_datetime(table.Date + " " + table.Time).dt.tz_localize("Europe/London")
        table = table[(start > pd.Timestamp.now(tz="Europe/London")) & table.Edge.notna()]
    if table.empty:
        st.info("No lines for upcoming games. Press Update on the left to fetch them.")
        return
    table = table.assign(Match=[match_name(r) for r in table.itertuples()])
    games = table.sort_values(["Date", "Time", "Match"]).Match.unique().tolist()
    with st.container(border=True, key="box_edges"):
        side = st.segmented_control("Over or under", ["Over", "Under", "Both"], default="Over", key="edge_side") or "Over"
        floor = st.segmented_control("Edge at least", list(EDGE_FLOORS), default="1.10", key="edge_floor") or "1.10"
        order = st.segmented_control("Sort by", ["Edge", "Game time"], default="Edge", key="edge_sort") or "Edge"
        c = st.columns(2)
        game = c[0].selectbox("Game (first tip-off at the top)", ["All games"] + games, key="edge_game")
        label = c[1].selectbox("Stat", ["All"] + HIT_STATS, key="edge_stat")
    table = table[table.Edge.round(2) >= EDGE_FLOORS[floor]]
    if side != "Both":
        table = table[table.Pick == side]
    if game != "All games":
        table = table[table.Match == game]
    if label != "All":
        table = table[table.Stat == label]
    if table.empty:
        st.info("No plays match right now. Lower the edge, or choose Both.")
        return
    if order == "Game time":  # earliest game first, biggest edge first inside each game
        table = table.sort_values(["Date", "Time", "Match", "Edge"], ascending=[True, True, True, False])
    else:
        table = table.sort_values("Edge", ascending=False)
    st.caption(f"{len(table)} play{'s' if len(table) != 1 else ''}. Tap one to see the matchup. "
               "Times are UK. Edge = the model's chance times the odds.")
    last_match = None
    for r in table.itertuples():
        if order == "Game time" and r.Match != last_match:
            st.markdown(f"#### {r.Match}")
            last_match = r.Match
        colour = "green" if r.Pick == "Over" else "red"
        price = f" at {r.Odds:.2f}" if pd.notna(r.Odds) else ""
        when = "" if order == "Game time" else f" · {r.Team} {r.Game} {r.Time}"
        title = (f"**{r.Player}** :{colour}[**{r.Pick.upper()} {r.Line:g} {r.Stat.lower()}**] · "
                 f"Edge **{r.Edge:.2f}** · {r.Chance:.0f}%{price}{when}")
        with st.expander(title):
            edge_detail(df, modified, r)


def best_filters(df, modified, r, position, opp, mine, many=5):
    """His record against defenses like tonight's, for each kind of shot or pass that matters to him.
    A defense counts as alike when it is in the same third of the ranking as tonight's opponent."""
    stat = TABS[r.Stat]
    checks = []  # (what the ranking is, ranking to use, share of his number that comes that way)
    for _, _, choices in menu_choices(r.Stat):
        for name, (col, ranking) in choices.items():
            if col not in mine or mine[col].notna().sum() < 5:
                continue
            total = mine.loc[mine[col].notna(), stat].sum()
            share = mine[col].sum() / total if total > 0 else 0
            if share >= 0.15:  # only the ways he really gets it
                label = ranking.replace(" pts", " points").replace("FTM", "free throws made")
                label = label.replace("Ast ", "assists ").replace("Off reb", "offensive rebounds")
                checks.append((label.replace("Def reb", "defensive rebounds"), ranking, share))
    general = {"Points": [("points", "Points"), ("shot attempts", None), ("3-point attempts", "3PA"),
                          ("free throws att", "FTA")],
               "Rebounds": [("rebounds", "Rebounds")], "Assists": [("assists", "Assists")],
               "Threes": [("threes", "Threes"), ("3-point attempts", "3PA")]}
    checks += [(label, ranking, None) for label, ranking in general[r.Stat] if ranking]
    found = []
    for label, ranking, share in checks:
        ranks = span_ranks(modified, position, TABS[ranking], 0)
        now_rank = ranks.get(opp)
        if now_rank is None:
            continue
        low, high, word = (1, 10, "Top 10 (tough)") if now_rank <= 10 else (
            (21, 30, "Bottom 10 (soft)") if now_rank >= 21 else (11, 20, "Middle 10"))
        games = mine[mine.opponent.map(ranks).between(low, high)]
        if len(games) < 4:
            continue
        hit = games[stat] > r.Line if r.Pick == "Over" else games[stat] < r.Line
        found.append((hit.mean(), len(games), int(hit.sum()), label, word, now_rank, share, tuple(games.index)))
    found.sort(key=lambda x: (x[0], x[1]), reverse=True)
    out, seen = [], set()
    for f in found:
        if f[7] not in seen:  # two rankings that pick out the very same games say the same thing
            seen.add(f[7])
            out.append(f)
    return out[:many]


def show_best_filters(df, modified, r, position, opp, mine):
    found = best_filters(df, modified, r, position, opp, mine)
    if not found:
        return
    st.markdown("**Best filters for this play**")
    for rate, games, hits, label, word, rank, share, _ in found:
        colour = "#16a34a" if rate >= 0.6 else "#dc2626" if rate < 0.5 else "#d97706"
        his = f" · {share:.0%} of his {r.Stat.lower()}" if share else ""
        st.markdown(
            f'<div style="display:flex;gap:10px;align-items:center;margin-bottom:6px">'
            f'<div style="min-width:74px;text-align:center;border-radius:8px;padding:4px 0;font-weight:800;'
            f'color:white;background:{colour}">{hits} of {games}</div>'
            f'<div style="line-height:1.25">{r.Pick} against <b>{word}</b> {html.escape(label)} defenses'
            f'<br><span style="font-size:0.75rem;color:#9aa0ad">{html.escape(opp)} rank {rank}{his}</span></div></div>',
            unsafe_allow_html=True)
    st.caption("This season, out of many filters, so the best ones can look better than they are. "
               "A handful of games is not much to go on.")


def edge_detail(df, modified, r):
    """Inside one play's drop-down: the reason, the defensive rankings and the hit rates."""
    stat = TABS[r.Stat]
    opp = r.Game.split(" ", 1)[1]
    position = df[df.player == r.Player].sort_values("date").position.iloc[-1]
    mine = df[(df.player == r.Player) & (df.season == df.season.max()) & (df.minutes > 0)]
    mine = mine.dropna(subset=[stat]).sort_values("date")
    st.markdown(f"Projected **{r.Projected:g}** against a line of **{r.Line:g}** · {r.Team} {r.Game}, {r.Time}")
    if r.Best:
        st.markdown(f"Best price: **{r.Best}**")
    status_warning(r.Player)
    st.markdown(f"**What {opp} allow to {position}** (1 = toughest, 30 = softest)")
    ranks = {name: toughness(modified, position, col).get(opp) for name, col in ALLOWED}
    cells = "".join(
        f'<div style="text-align:center;min-width:74px"><div style="font-size:0.75rem;color:#9aa0ad">{name}</div>'
        f'<div style="margin-top:3px;padding:4px 0;border-radius:8px;font-weight:800;color:white;'
        f'background:hsl({(rank - 1) / 29 * 120:.0f},55%,30%);'
        f'{"outline:2px solid white" if name == r.Stat else ""}">{int(rank)}</div></div>'
        for name, rank in ranks.items() if rank is not None and pd.notna(rank))
    st.markdown(f'<div style="display:flex;flex-wrap:wrap;gap:8px;margin-bottom:10px">{cells}</div>',
                unsafe_allow_html=True)
    st.write(r.Why + ".")
    show_best_filters(df, modified, r, position, opp, mine)
    # one set of games for each reason, so the hit rate shows whether the reason holds up
    views = {"Last 5": mine.tail(5), "Last 10": mine.tail(10), "Last 20": mine.tail(20), "Season": mine}
    allowed = toughness(modified, position, stat)
    if opp in allowed:
        views["Similar defenses"] = mine[mine.opponent.map(allowed).between(allowed[opp] - 5, allowed[opp] + 5)]
    at_home = r.Game.startswith("v ")
    views["Home" if at_home else "Away"] = mine[mine.home == int(at_home)]
    out = [n for n, status, _ in listed(df, r.Team) if is_out(status) and n != r.Player]
    key_out = [n for n in out if n in set(key_outs(df, r.Team, r.Player))]
    if key_out:
        there = df[df.player.isin(key_out) & (df.team == r.Team) & (df.minutes > 0)].game_id
        views["Without " + ", ".join(n.split()[-1] for n in key_out)] = mine[~mine.game_id.isin(there)
                                                                              & (mine.team == r.Team)]
    views["Against " + opp] = df[(df.player == r.Player) & (df.opponent == opp) & (df.minutes > 0)
                                 ].dropna(subset=[stat]).sort_values("date")
    rows = []
    for name, games in views.items():
        if len(games):
            hit = games[stat] > r.Line if r.Pick == "Over" else games[stat] < r.Line
            rows.append((name, f"{int(hit.sum())} of {len(games)}", 100 * hit.mean(),
                         round(float(games[stat].mean()), 1)))
    st.dataframe(pd.DataFrame(rows, columns=["When", f"Games {r.Pick.lower()}", "Hit rate", "Average"]),
                 hide_index=True, width="stretch",
                 column_config={"Hit rate": st.column_config.ProgressColumn(format="%.0f%%", min_value=0,
                                                                            max_value=100),
                                "Average": st.column_config.NumberColumn(format="%.1f")})
    key = f"{r.Player}_{r.Stat}"
    if r.Stat == "Points" and "drive" in df and st.toggle("Show his play types against them", key=f"edge_types_{key}"):
        play_type_panel(df, modified, r.Player, position, opp)
    if st.button("Open his full graph", key=f"edge_open_{key}"):
        open_graph(r.Player, stat, float(r.Line), r.ids, r.Why)


def model_stamp():
    """Changes when model.py or zones.csv changes, so the model is trained again."""
    zones_file = zones_path()
    stamp = os.path.getmtime(os.path.join(HERE, "model.py"))
    return stamp + (os.path.getmtime(zones_file) if zones_file else 0)


@st.cache_data(show_spinner="Training the projection model on your logs (first time only)...")
def model_weights(modified, model_modified):
    import model
    zones_file = zones_path()
    return model.fit(load(modified), pd.read_csv(zones_file, parse_dates=["date"]) if zones_file else None)


@st.cache_data(show_spinner="Projecting...")
def model_projection(modified, model_modified, player, team, position, opp, date, home, outs, minutes):
    import model
    return model.predict(load(modified), model_weights(modified, model_modified), player, team, position, opp,
                         date, home, outs, list(minutes) if minutes else None)


@st.cache_data(show_spinner="Projecting every player...")
def all_projections(modified, model_modified, games):
    import model
    return model.predict_many(load(modified), model_weights(modified, model_modified), list(games))


def slate(df, modified):
    """Every player who should play in his team's next game."""
    now = df[(df.season == df.season.max()) & (df.minutes > 0)]
    latest = latest_teams(modified)
    games, info = [], {}
    for team in sorted(now.team.dropna().unique()):
        fixture = next_opponent(team)
        if not fixture:
            continue
        opp, date, time_ = fixture
        home = 1 if next_is_home(team) else 0
        report = listed(df, team)
        out = {n for n, status, _ in report if is_out(status)}
        flag = {n: status for n, status, _ in report}
        mine = now[now.team == team]
        last = mine[["game_id", "date"]].drop_duplicates().sort_values("date").tail(10).game_id
        for name in sorted(set(mine[mine.game_id.isin(last)].player)):
            if name in out or latest[name] != team:
                continue
            position = df[df.player == name].sort_values("date").position.iloc[-1]
            games.append((name, team, position, opp, date, home, tuple(sorted(out))))
            info[name] = {"Team": team, "Opponent": ("v " if home else "at ") + opp,
                          "Date": f"{date:%a %d %b}", "Time": time_, "Status": flag.get(name, ""), "day": date}
    return games, info


def sheet_page(df, modified):
    st.header("All projections")
    try:
        stamp = model_stamp()
        games, info = slate(df, modified)
    except FileNotFoundError:
        st.warning("Put model.py in the same folder as app.py.")
        return
    if not games:
        st.info("No upcoming fixtures. Put fixtures.csv in this folder or press Update fixtures, injuries and lines.")
        return
    try:
        table = all_projections(modified, stamp, tuple(games))
    except Exception as e:
        st.error(f"Could not make the projections: {e}")
        return
    about = {g[0]: (g[2], g[3]) for g in games}
    for col in ["points", "rebounds", "assists", "threes"]:
        fix = learned(df, col)
        table[col] = [v * matchup_factor(modified, *about[n], col) * zone_factor(modified, n, about[n][1], col) * fix for n, v in zip(table.player, table[col])]
    extra = pd.DataFrame([info[n] for n in table.player])
    table = pd.concat([extra, table.rename(columns={"player": "Player", "minutes": "Mins", "points": "Pts",
                                                     "rebounds": "Reb", "assists": "Ast", "threes": "3PM"})], axis=1)
    table["Pts+Reb+Ast"] = table.Pts + table.Reb + table.Ast
    with st.container(border=True, key="box_sheet_filters"):
        c = st.columns(2)
        days = sorted(table.day.unique())
        day = c[0].selectbox("Games on", ["Next game for every team"] + [f"{pd.Timestamp(d):%a %d %b}" for d in days],
                             index=1, key="sheet_day")
        if day != "Next game for every team":
            table = table[table.Date == day]
        team = c[1].selectbox("Team", ["All teams"] + sorted(table.Team.unique()), key="sheet_team")
        if team != "All teams":
            table = table[table.Team == team]
    table = table[["Player", "Team", "Opponent", "Date", "Time", "Status", "Mins", "Pts", "Reb", "Ast", "3PM",
                   "Pts+Reb+Ast"]].sort_values(["Pts"], ascending=False)
    numbers = ["Mins", "Pts", "Reb", "Ast", "3PM", "Pts+Reb+Ast"]
    table[numbers] = table[numbers].round(1)
    st.caption(f"{len(table)} players. Click a column name to sort. Times are UK. Players listed as out are left off. Soft and tough matchups are adjusted for. "
               f"Your logs go up to {df.date.max():%d %b}.")
    st.dataframe(table, hide_index=True, width="stretch", height=800,
                 column_config={x: st.column_config.NumberColumn(format="%.1f") for x in numbers})
    st.download_button("Download this sheet (opens in Excel)", table.to_csv(index=False).encode("utf-8-sig"),
                       file_name=f"projections {day} {team}.csv", mime="text/csv")


def shot_type_boxes(df, modified, players):
    """A box for each player: share of his points from each shot type, and the opponent's rank against it."""
    if real_data() is not None:
        cols, shown = None, 0
        for name, _, opp in players:
            rows = real_table(df, name, opp)
            if rows is None:
                continue
            if not shown:
                st.markdown("#### Play types")
            if shown % 3 == 0:
                cols = st.columns(3)
            with cols[shown % 3].container(border=True):
                st.markdown(f"**{name}** vs {opp}")
                rank_grid(["Play type", "His points", "Rank"],
                          [(n, [f'<td style="border:none;text-align:center">{100 * share:.0f}%</td>', rank_box(r)])
                           for n, _, share, _, r in rows if share >= 0.005])
            shown += 1
        if shown:
            st.caption("Real NBA play types, whole season. Rank = what the opponent allows from it, all positions "
                       "(1 = toughest, 30 = softest).")
            return
    soon = (pd.Timestamp.today().normalize() + pd.Timedelta(days=2),)
    rank_of = {name: ("Pull-up pts" if name == "Pull-up" else "FTM" if name == "Free throws" else name + " pts")
               for name in shot_type_columns()}
    cols = None
    shown = 0
    for name, position, opp in players:
        mine = df[(df.player == name) & (df.season == df.season.max()) & (df.minutes > 0)]
        if "drive" not in mine:
            return
        mine = mine.dropna(subset=["drive"])
        totals = pd.Series({k: mine[c].sum() for k, c in shot_type_columns().items()})
        if totals.sum() <= 0:
            continue
        if not shown:
            st.markdown("#### Shot types")
        if shown % 3 == 0:
            cols = st.columns(3)
        share = (totals / totals.sum()).sort_values(ascending=False)
        rows = [(k, [f'<td style="border:none;text-align:center">{100 * v:.0f}%</td>',
                     rank_box(soft_ranks(modified, position, TABS[rank_of[k]], 30, soon, (opp,))[0][0])])
                for k, v in share.items() if v >= 0.005]
        with cols[shown % 3].container(border=True):
            st.markdown(f"**{name}** vs {opp}")
            rank_grid(["Shot type", "His points", "Rank"], rows)
        shown += 1
    if shown:
        st.caption("His points = share of his points this season. Rank = what the opponent allows to his "
                   "position from that shot, last 30 games (1 = toughest, 30 = softest).")


def real_play_page(df, tonight):
    with st.container(border=True, key="box_plays"):
        c = st.columns(4)
        kind = c[0].selectbox("Play type", ["All"] + REAL_TYPES, key="real_type")
        least = c[1].slider("At least this % of his points", 5, 60, 20, key="plays_share")
        softest = c[2].slider("Opponent rank at least (30 = softest)", 1, 30, 21, key="plays_rank")
        minutes = c[3].slider("At least this many minutes a game", 0, 40, 20, key="plays_mins")
    season = df[(df.season == df.season.max()) & (df.minutes > 0)]
    usual = season.groupby("player")[["minutes", "points"]].mean()
    rows = []
    for name, team, _, opp, *_ in tonight:
        if name not in usual.index or usual.at[name, "minutes"] < minutes:
            continue
        for label, value, share, allowed, rank in real_table(df, name, opp) or []:
            if rank is None or (kind != "All" and label != kind) or 100 * share < least or rank < softest:
                continue
            rows.append({"Player": name, "Team": team, "Opponent": opp, "Play type": label,
                         "Share of his points": 100 * share, "Points a game from it": value,
                         "Opponent allows": allowed, "Opponent rank": rank,
                         "His points a game": usual.at[name, "points"]})
    if not rows:
        st.info("Nothing tonight fits those settings. Try a lower share or rank.")
        return
    table = pd.DataFrame(rows).sort_values(["Opponent rank", "Share of his points"], ascending=False)
    shade = lambda r: f"background-color: hsl({(r - 1) / 29 * 120:.0f}, 55%, 30%); color: white"
    st.dataframe(table.style.map(shade, subset=["Opponent rank"]).format(
        {"Share of his points": "{:.0f}%", "Points a game from it": "{:.1f}", "Opponent allows": "{:.1f}",
         "His points a game": "{:.1f}"}), hide_index=True, width="stretch", height="content")
    st.caption("Real NBA play types, whole season. Softest matchups first. Rank = what the opponent allows from "
               "that play type, all positions (1 = toughest, 30 = softest).")


def play_types_page(df, modified):
    """Tonight's players beside what their opponent allows from the shots they score with most."""
    st.header("Play types")
    if "drive" not in df and real_data() is None:
        st.info("Play types come from the games folder, and there are no games in it yet.")
        return
    try:
        games, _ = slate(df, modified)
    except FileNotFoundError:
        st.warning("Put model.py in the same folder as app.py.")
        return
    tonight = [g for g in games if g[1] in tonight_teams()] or games
    if not tonight:
        st.info("No upcoming fixtures. Press Update fixtures, injuries and lines on the left.")
        return
    if real_data() is not None:
        real_play_page(df, tonight)
        return
    columns = shot_type_columns()
    with st.container(border=True, key="box_plays"):
        c = st.columns(4)
        kind = c[0].selectbox("Shot type", ["All"] + list(columns), key="plays_type")
        least = c[1].slider("At least this % of his points", 5, 60, 20, key="plays_share")
        softest = c[2].slider("Opponent rank at least (30 = softest)", 1, 30, 21, key="plays_rank")
        minutes = c[3].slider("At least this many minutes a game", 0, 40, 20, key="plays_mins")
    season = df[(df.season == df.season.max()) & (df.minutes > 0)].dropna(subset=["drive"])
    by_player = dict(tuple(season.groupby("player")))
    soon = (pd.Timestamp.today().normalize() + pd.Timedelta(days=2),)
    ranks, rows = {}, []
    for name, team, position, opp, *_ in tonight:
        mine = by_player.get(name)
        if mine is None or mine.minutes.mean() < minutes:
            continue
        total = sum(mine[x].sum() for x in columns.values())
        for label, col in columns.items():
            if total <= 0 or (kind != "All" and label != kind) or 100 * mine[col].sum() / total < least:
                continue
            key = (position, label, opp)
            if key not in ranks:
                stat = "Pull-up pts" if label == "Pull-up" else "FTM" if label == "Free throws" else label + " pts"
                ranks[key] = soft_ranks(modified, position, TABS[stat], 30, soon, (opp,))[0][0]
            rank = ranks[key]
            if rank is None or pd.isna(rank) or rank < softest:
                continue
            rows.append({"Player": name, "Team": team, "Opponent": opp, "Shot type": label,
                         "Share of his points": 100 * mine[col].sum() / total,
                         "Points a game from it": mine[col].mean(), "Opponent rank": int(rank),
                         "His points a game": mine.points.mean()})
    if not rows:
        st.info("Nothing tonight fits those settings. Try a lower share or rank.")
        return
    table = pd.DataFrame(rows).sort_values(["Opponent rank", "Share of his points"], ascending=False)
    shade = lambda r: f"background-color: hsl({(r - 1) / 29 * 120:.0f}, 55%, 30%); color: white"
    st.dataframe(table.style.map(shade, subset=["Opponent rank"]).format(
        {"Share of his points": "{:.0f}%", "Points a game from it": "{:.1f}", "His points a game": "{:.1f}"}),
        hide_index=True, width="stretch", height="content")
    st.caption("Softest matchups first. Rank = what the opponent allows to his position from that shot over "
               "its last 30 games (1 = toughest, 30 = softest).")


def teams_page(df, modified):
    """One team at a time: a small table for each player with all four projections."""
    st.header("Player projections")
    try:
        stamp = model_stamp()
        games, info = slate(df, modified)
    except FileNotFoundError:
        st.warning("Put model.py in the same folder as app.py.")
        return
    if not games:
        st.info("No upcoming fixtures. Press Update fixtures, injuries and lines on the left.")
        return
    playing = sorted({g[1] for g in games})
    playing = [t for t in playing if t in tonight_teams()] or playing
    team = st.pills("Team", playing, default=playing[0], key="teams_pick") or playing[0]
    mine = [g for g in games if g[1] == team]
    try:
        table = all_projections(modified, stamp, tuple(games)).set_index("player")
        book = picks(df, modified) if upcoming_lines() is not None else pd.DataFrame()
    except Exception as e:
        st.error(f"Could not make the projections: {e}")
        return
    first = info[mine[0][0]]
    st.markdown(f"**{team} {first['Opponent']}**, {first['Date']} {first['Time']} UK time")
    out = [f"{n} ({status})" for n, status, _ in listed(df, team) if is_out(status)]
    if out:
        st.caption("Out: " + ", ".join(out))
    stats = {"Points": "points", "Rebounds": "rebounds", "Assists": "assists", "Threes": "threes"}
    fixes = {col: learned(df, col) for col in stats.values()}
    lines = {} if book.empty else {(r.Player, r.Stat): r for r in book.itertuples()}
    mine = [g for g in mine if g[0] in table.index]
    mine.sort(key=lambda g: -table.at[g[0], "minutes"])
    grid = ['<table style="width:100%;border-collapse:separate;border-spacing:6px;border:none;table-layout:fixed">',
            '<tr><th style="width:30%;text-align:left;border:none;padding:4px 10px">Player</th>'
            '<th style="width:14%;text-align:center;border:none;padding:4px 0">Mins</th>']
    grid += [f'<th style="width:{56 / len(stats)}%;text-align:center;border:none;padding:4px 0;font-size:.8rem">{label}</th>' for label in stats]
    grid.append("</tr>")
    for name, _, position, opp, *_ in mine:
        status = info[name]["Status"]
        note = f'<br><span style="font-size:0.75rem;color:#9aa0ad">{html.escape(status)}</span>' if status else ""
        grid.append('<tr><td style="border:none;border-radius:10px;background:#1c1d20;padding:8px 10px">'
                    f'<b style="font-size:1.15rem">{html.escape(name)}</b>{note}</td>'
                    '<td style="border:none;border-radius:10px;background:#1c1d20;text-align:center;padding:8px 2px">'
                    f'<span style="font-size:1.35rem;font-weight:800">{table.at[name, "minutes"]:.0f}</span></td>')
        for label, col in stats.items():
            line = lines.get((name, label))
            value = line.Projected if line else (table.at[name, col]
                                                 * matchup_factor(modified, position, opp, col)
                                                 * zone_factor(modified, name, opp, col) * fixes[col])
            rank = toughness(modified, position, col).get(opp)
            if rank is None or rank != rank:
                shade, words = "#2a2e3a", ""
            else:  # 1 = toughest (red) through to 30 = softest (green)
                shade, words = f"hsl({(rank - 1) / 29 * 130:.0f}, 62%, 30%)", f"rank {int(rank)}"
            small = [words] if words else []
            if line:
                small.append(f"{line.Pick.lower()} {line.Line:g} ({line.Chance:.0f}%)")
            grid.append(f'<td style="border:none;border-radius:10px;background:{shade};color:#fff;'
                        f'text-align:center;padding:8px 4px"><span style="font-size:1.35rem;font-weight:800">'
                        f'{value:.1f}</span><br><span style="font-size:0.75rem">{" &middot; ".join(small)}</span></td>')
        grid.append("</tr>")
    st.markdown("".join(grid) + "</table>", unsafe_allow_html=True)
    st.caption("Big number = projection. Box colour = the matchup for that stat against his position: red is tough, "
               "green is soft (rank 1 = toughest, 30 = softest). The pick shows where your bookmaker has a line.")
    shot_type_boxes(df, modified, [(g[0], g[2], g[3]) for g in mine])


def show_zone_matchup(modified, player, opp):
    """Where he gets his points and assists, and what this opponent allows there."""
    types = shot_type_factor(modified, player, opp)
    if types is not None:
        st.caption(f"Points: shot types say {types - 1:+.1%}. That is averaged with the zone figure below, "
                   f"so the change used is {zone_factor(modified, player, opp, 'points') - 1:+.1%}.")
    zm = zone_matchup(modified)
    if zm is None:
        st.caption("Shot zone boost not included: no game files found.")
        return
    for stat in zonematch.STATS:
        t, _ = zm.breakdown(player, opp, stat)
        if t is None:
            continue
        st.markdown(f"**{stat.title()} by zone: {zm.factor(player, opp, stat) - 1:+.1%}**")
        t = t[t.share > 0].sort_values("share", ascending=False)
        st.dataframe(pd.DataFrame({
            "Zone": [zonematch.ZONES[x].capitalize() for x in t.index],
            f"His {stat}": 100 * t.share, f"{opp} rank (1 = softest)": t["rank"].astype(int),
            "Against league": 100 * (t.ratio - 1)}), hide_index=True, width="stretch", height="content",
            column_config={f"His {stat}": st.column_config.NumberColumn(format="%.0f%%"),
                           "Against league": st.column_config.NumberColumn(format="%+.0f%%")})


def projection_page(df, modified, z):
    st.header("Projection")
    try:
        import proj
    except ImportError as e:
        st.warning(f"Put proj.py and nba_projections.py in the same folder as app.py ({e}).")
        return
    with st.container(border=True, key="box_proj_inputs"):
        player = pick_player(df, modified, "proj_")
        team = latest_teams(modified)[player]
        fixture = next_opponent(team)
        opponents = sorted(df.opponent.dropna().unique())
        status_warning(player)
        c = st.columns(2)
        first, where = 0, 2
        if fixture and fixture[0] in opponents:
            first, where = opponents.index(fixture[0]), 0 if next_is_home(team) else 1
            st.caption(f"Next game filled in: {fixture[0]}, {fixture[1]:%a %d %b} {fixture[2]} UK time.")
        opp = c[0].selectbox("Opponent", opponents, index=first, key="proj_opp" + player)
        venue = c[1].radio("Venue", ["Home", "Away", "Not set"], index=where, horizontal=True,
                           key="proj_venue" + player)
        injury_lines(df, team)
        injury_lines(df, opp)
        mates = sorted(n for n in df[(df.season == df.season.max())].player.dropna().unique()
                       if latest_teams(modified)[n] == team and n != player)
        auto = [n for n in key_outs(df, team, player) if n in mates]
        out_mates = st.multiselect("Teammates out (filled in from the injury report)", mates, default=auto,
                                   key="proj_out" + player + "|".join(auto))
        c = st.columns(3)
        minutes = c[0].text_input("Minutes (blank = default, or 34, or 30-36)")
        usage = c[1].number_input("Expected usage % (0 = his own)", 0.0, 60.0, 0.0)
        b2b = c[2].checkbox("Second night of a back-to-back")
        c = st.columns(4)
        lines = {s: c[i].number_input(f"{s.title()} line (0 = skip)", 0.0, 80.0, 0.0, 0.5, key="line_" + s)
                 for i, s in enumerate(STATS)}
        zone = "Any"
        if z is not None:
            with st.expander("Shot zone filter"):
                st.caption("Shows the matchup and his record against similar teams. "
                           "The projection already allows a little for soft and tough matchups.")
                zone, measure, zlo, zhi, zwindow = zone_controls("proj_")

    if not st.button("Project", type="primary"):
        return

    args = ["proj.py", CSV, player, opp]
    if venue != "Not set":
        args.append("--" + venue.lower())
    if minutes.strip():
        args += ["--minutes", minutes.strip()]
    if usage:
        args += ["--usage", str(usage)]
    if b2b:
        args.append("--b2b")

    # run your own proj.py so the numbers match the command line exactly
    out, err, old = io.StringIO(), io.StringIO(), sys.argv
    # keep what project() returns, so your probabilities() can use it for the lines
    runs, original = {s: [] for s in STATS}, proj.project

    def record(games, stat, mins=None, matchup=1.0):
        result = original(games, stat, mins, matchup)
        runs[stat].append(result)
        return result

    try:
        proj.project = record
        sys.argv = args
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            proj.main()
    except SystemExit:
        st.error(err.getvalue() or "proj.py stopped.")
    except Exception as e:
        st.error(f"proj.py failed: {e}")
    finally:
        sys.argv, proj.project = old, original
    new = None
    try:
        import proj as _proj
        typed = tuple(_proj.minute_values(minutes.strip())) if minutes.strip() else ()
        stamp = model_stamp()
        others = [n for n, status_, _ in listed(df, team) if is_out(status_) and n not in auto and n != player]
        if fixture and fixture[0] == opp:
            date = fixture[1]
        else:
            date = max(pd.Timestamp.today().normalize(), df.date.max() + pd.Timedelta(days=1))
        home = {"Home": 1, "Away": 0, "Not set": None}[venue]
        position = df[df.player == player].sort_values("date").position.iloc[-1]
        new = model_projection(modified, stamp, player, team, position, opp, date, home,
                               tuple(out_mates + others), typed)
    except (ImportError, FileNotFoundError):
        st.warning("Put model.py in the same folder as app.py to get the improved projection.")
    except Exception as e:
        st.error(f"The improved model failed: {e}")
    if new:
        used_minutes, numbers = new
        position = df[df.player == player].sort_values("date").position.iloc[-1]
        factors = {s_: matchup_factor(modified, position, opp, s_) for s_ in STATS}
        numbers = {**numbers, **{s_: (numbers[s_][0] * f, numbers[s_][1] * f) for s_, f in factors.items()}}
        zoned = {s_: zone_factor(modified, player, opp, s_) for s_ in STATS}
        numbers = {**numbers, **{s_: (numbers[s_][0] * f, numbers[s_][1] * f) for s_, f in zoned.items()}}
        fixes = {s_: learned(df, s_) for s_ in STATS}
        numbers = {**numbers, **{s_: (numbers[s_][0] * f, numbers[s_][1] * f) for s_, f in fixes.items()}}
        new = used_minutes, numbers
        with st.container(border=True, key="box_proj_new"):
            st.markdown(f"#### Projection: {player} v {opp}, {used_minutes:.1f} minutes")
            boxes = st.columns(4)
            for box, s_ in zip(boxes, STATS):
                box.metric(s_.title(), f"{numbers[s_][0]:.1f}")
            st.caption("Matchup adjustment included: " + ", ".join(
                f"{name} {f - 1:+.0%}" for name, f in factors.items()) + ".")
            show_zone_matchup(modified, player, opp)
            st.caption("Tested by replaying past games. It allows for minutes, form, the opponent, pace and "
                       "teammates who are out. The usage box only changes the old method below.")
            if numbers.get("zones"):
                st.caption("Shot zones moved it by: " + ", ".join(
                    f"{name} {numbers['zones'][name]:+.2f}" for name in STATS) + " (already included above).")
            else:
                st.caption("Shot zones are not included: zones.csv was not found.")
    if out.getvalue():
        with st.expander("Old method (proj.py)", expanded=new is None):
            st.code(out.getvalue(), language=None)
    rows = []
    for stat, line in lines.items():
        if line and (new or runs[stat]):
            pairs = [new[1][stat]] if new else [(mean, var) for mean, var, _ in runs[stat]]
            chances = [probabilities(mean, var, line) for mean, var in pairs]
            over, under, push = (sum(x) / len(chances) for x in zip(*chances))
            rows.append({"Stat": stat, "Line": f"{line:g}", "Over": f"{over:.1%}",
                         "Under": f"{under:.1%}", "Push": f"{push:.1%}"})
    if rows:
        st.dataframe(pd.DataFrame(rows), hide_index=True)

    if z is None:
        return
    matchup_maps(df, z, player, "proj_map_", opp)
    extra_panel(df, player, opp, "All players", "Season")
    st.subheader(f"{opp} by shot zone ({measure.lower()})")
    found = []
    for name in ZONES:
        t = zone_table(zone_games(z, name, measure), window=zwindow)
        if opp in t.index:
            found.append({"Zone": name, "Per game": round(float(t.loc[opp, "value"]), 1),
                          "Rank": int(t.loc[opp, "rank"]), "Teams ranked": len(t)})
    st.caption("Rank 1 = allows the least (toughest), 30 = softest.")
    st.dataframe(pd.DataFrame(found), hide_index=True)

    if zone == "Any":
        return
    mine = df[df.player == player].sort_values("date")
    similar = zone_filter(mine, z, zone, measure, zlo, zhi, zwindow)
    st.subheader(f"His games against teams ranked {zlo} to {zhi}: {zone.lower()}")
    if similar.empty:
        st.info("No games match this filter.")
        return
    summary = []
    for stat in STATS:
        row = {"Stat": stat.title(), "Games": len(similar), "Average": f"{similar[stat].mean():.1f}"}
        line = lines[stat]
        row["Over your line"] = f"{(similar[stat] > line).sum()}/{len(similar)}" if line else "-"
        summary.append(row)
    st.dataframe(pd.DataFrame(summary), hide_index=True)


if not os.path.exists(CSV):
    st.error("logs.csv not found. Put app.py in the same folder as logs.csv.")
    st.stop()
stamp = os.path.getmtime(CSV)
data = load(stamp)
path = zones_path()
zones = load_zones(path, os.path.getmtime(path), stamp) if path else None
apply_jump(data, stamp)
# the three main pages, with the full team tables folded into a drop-down underneath
page = st.sidebar.radio("Page", ["Today's picks", "Edges", "Teams", "Player splits"], key="page", index=3,
                        format_func=lambda x: {"Teams": "Player projections"}.get(x, x),
                        on_change=lambda: st.session_state.update(more_page=None))
with st.sidebar.expander("More pages", expanded=st.session_state.get("more_page") is not None):
    more = st.radio("More pages", ["Play types", "Hit rates", "Projection", "All projections", "Defense rankings", "Shot zones", "More stats"], index=None, key="more_page",
                    label_visibility="collapsed", on_change=lambda: st.session_state.update(page=None))
page = more or page or "Player splits"
update_button()
st.sidebar.caption(f"Data up to {data.date.max():%d %b %Y}")
if page == "Defense rankings":
    defense_page(data)
elif page == "Shot zones":
    if zones is None:
        st.info("zones.csv not found. Run zones.py first.")
    else:
        zones_page(zones, data)
elif page == "Today's picks":
    picks_page(data, stamp)
elif page == "Edges":
    edges_page(data, stamp)
elif page == "Play types":
    play_types_page(data, stamp)
elif page == "Teams":
    teams_page(data, stamp)
elif page == "Player splits":
    player_page(data, stamp, zones)
elif page == "Hit rates":
    hits_page(data, stamp)
elif page == "All projections":
    sheet_page(data, stamp)
elif page == "More stats":
    extra_page(data, stamp)
else:
    projection_page(data, stamp, zones)
