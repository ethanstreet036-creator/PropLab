"""Local NBA site. Keep this file next to your scripts and logs.csv.

Run:  py -m streamlit run app.py
"""
import base64
import contextlib
import io
import json
import os
import sys

import altair as alt
import pandas as pd
import requests
import streamlit as st

from defense import COLUMNS, STATS, cut
from nba_projections import probabilities

HERE = os.path.dirname(os.path.abspath(__file__))
CSV = os.path.join(HERE, "logs.csv")

st.set_page_config(page_title="NBA stats", page_icon="🏀", layout="wide")

st.markdown("""
<style>
.block-container {padding: 4.2rem 1.5rem 2rem 1.5rem; max-width: 100%;}
h1, h2, h3 {letter-spacing: -0.5px;}
div[data-testid="stMetric"] {
    background: #1a1d27; border: 1px solid #2a2f3d;
    border-radius: 12px; padding: 14px 16px;
}
div[data-testid="stMetricValue"] {font-size: 2rem;}
section[data-testid="stSidebar"] div[role="radiogroup"] p {font-size: 1.35rem; font-weight: 600;}
section[data-testid="stSidebar"] div[role="radiogroup"] label {padding: 6px 0;}
.app-title {
    background: #1a1d27; border: 1px solid #2a2f3d; border-left: 6px solid #f97316;
    border-radius: 12px; padding: 12px 20px; margin-bottom: 8px;
    font-size: 2rem; font-weight: 800; color: #e8eaf0;
}
div[data-testid="stExpander"] {
    border: 1px solid #2a2f3d; border-radius: 12px; background: #151821;
}
section[data-testid="stSidebar"] {border-right: 1px solid #2a2f3d;}
</style>
""", unsafe_allow_html=True)
st.markdown('<div class="app-title">🏀 NBA Stats</div>', unsafe_allow_html=True)


@st.cache_data
def load(modified):  # "modified" makes it reload when logs.csv changes
    df = pd.read_csv(CSV, parse_dates=["date"])
    year = df.date.dt.year - (df.date.dt.month < 8)
    df["season"] = year.astype(str) + "-" + ((year + 1) % 100).astype(str).str.zfill(2)
    df["pts+ast"] = df.points + df.assists
    df["pts+reb"] = df.points + df.rebounds
    df["reb+ast"] = df.rebounds + df.assists
    df["pts+reb+ast"] = df.points + df.rebounds + df.assists
    return df


@st.cache_data
def latest_teams(modified):
    """Each player's most recent team, for the team picker."""
    df = load(modified)
    return df.sort_values("date").groupby("player").team.last().dropna()


@st.cache_data
def soft_ranks(modified, position, stat, window, dates, opponents, min_games=5):
    """Same ranking as splits.py: only games before each date. Returns (rank, teams) per game."""
    df = load(modified)
    g = df[df.position == position].groupby(["opponent", "date"])[stat].sum().reset_index()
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
MEASURES = {"Shots allowed": "shots", "Makes allowed": "made", "Assisted makes allowed": "assisted"}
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


def zone_controls(key):
    c = st.columns(3)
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
    grid = games.merge(pd.DataFrame({"zone": list(ZONES.values())}), how="cross")
    part = z.groupby(keys + ["zone"], as_index=False)[["shots", "made", "assisted"]].sum()
    full = grid.merge(part, on=keys + ["zone"], how="left").fillna({"shots": 0, "made": 0, "assisted": 0})
    t = full.groupby(["opponent", "zone"])[["shots", "made", "assisted"]].mean()
    value = t.index.get_level_values("zone").map(lambda x: 3 if x in ("Corner3", "Arc3") else 2)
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
    # basket is at (250, 360); the baseline is the bottom edge
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 500 420" font-family="Arial">'
        '<defs><clipPath id="court"><rect width="500" height="420"/></clipPath></defs>'
        '<g clip-path="url(#court)"><g transform="matrix(1 0 0 -1 0 420)">'
        f'<rect width="500" height="420" fill="{colours["Arc3"]}" {line}/>'
        f'<path d="M70 420 V234 A220 220 0 0 1 430 234 V420 Z" fill="{colours["LongMidRange"]}" {line}/>'
        f'<rect x="0" y="234" width="70" height="186" fill="{colours["Corner3"]}" {line}/>'
        f'<rect x="430" y="234" width="70" height="186" fill="{colours["Corner3"]}" {line}/>'
        f'<path d="M110 420 V360 A140 140 0 0 1 390 360 V420 Z" fill="{colours["ShortMidRange"]}" {line}/>'
        f'<path d="M188 420 V360 A62 62 0 0 1 312 360 V420 Z" fill="{colours["AtRim"]}" {line}/>'
        f'<line x1="222" y1="412" x2="278" y2="412" stroke="#e8eaf0" stroke-width="4"/>'
        f'<circle cx="250" cy="399" r="10" fill="none" stroke="#f97316" stroke-width="3"/>'
        + '</g>'
        + text(250, 45, "Arc3") + text(250, 165, "LongMidRange") + text(250, 244, "ShortMidRange")
        + text(250, 328, "AtRim") + text(35, 300, "Corner3", True) + text(465, 300, "Corner3", True)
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
                zone = "Corner3" if y <= 87 else "Arc3"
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
    if column is None:
        return z
    part = shots[shots.player_id.isin(position_ids(column))]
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
    zones = list(ZONES.values())
    t = pd.DataFrame({
        "shots": taken.groupby("zone").size(),
        "made": taken.groupby("zone").made.sum(),
        "own_assisted": taken[taken.assist_id.notna()].groupby("zone").size(),
        "assists": passed.groupby("zone").size(),
    }, index=zones).fillna(0)
    value = pd.Series([3 if x in ("Corner3", "Arc3") else 2 for x in zones], index=zones)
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
        if zone == "Corner3":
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
        with boxes[0], st.container(border=True):
            what = "where his assists lead to baskets" if assists else "where he shoots and scores"
            st.markdown(f"**{player}**: {what} ({played} games). Last line: {opp} rank against "
                        f"{group.lower()} and share of {word} allowed there.")
            show_court(player_court(mine, defense, opp, assists))
    if view != "Player only":
        with boxes[-1], st.container(border=True):
            st.markdown(f"**{opp} against {group.lower()}**: {word} they allow (rank 1 = toughest)")
            show_court(court_map(defense, rank_col))
    mine, defense = mine.loc[list(ZONES.values())], defense.loc[list(ZONES.values())]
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
    st.dataframe(pd.DataFrame({"Zone": list(ZONES), **columns}), hide_index=True, width="stretch")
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
    with left, st.container(border=True):
        show_court(court_map(rows, rank_col))
        st.caption("1 (red) = toughest, 30 (green) = softest. Percentages are the share of points from "
                   "shots and of assisted baskets (free throws not counted). Court not to scale.")
    with right:
        table = rows.loc[list(ZONES.values())]
        st.dataframe(pd.DataFrame({
            "Zone": list(ZONES),
            "Rank": table[rank_col].astype(int).values,
            "Points": table.points.round(1).values,
            "% of points": table.points_share.round(0).values,
            "FG%": table.fg.round(0).values,
            "Assists": table.assisted.round(1).values,
            "% of assists": table.assist_share.round(0).values,
        }), hide_index=True, width="stretch")

    similar_players(df, team, "sim_")


def similar_players(df, team, key, position=None, minutes=(20, 48)):
    st.subheader(f"How similar players did against the {team}")
    now = df[df.season == df.season.max()]
    c = st.columns(2)
    positions = [p for p in ["G", "F", "C", "G-F", "F-C"] if p in set(now.position)]
    start = positions.index(position) if position in positions else 0
    pos = c[0].selectbox("Position", positions, index=start, key=key + "pos")
    low, high = c[1].slider("Minutes played in the game", 0, 48, minutes, key=key + "minutes")
    usual = now.groupby("player")[["points", "rebounds", "assists"]].mean()
    games_vs = now[(now.opponent == team) & (now.position == pos) & now.minutes.between(low, high)]
    if games_vs.empty:
        st.info("No games match.")
        return
    shown = games_vs.sort_values(["date", "minutes"], ascending=False)
    table = pd.DataFrame({"Date": shown.date.dt.date, "Player": shown.player, "Team": shown.team,
                          "Minutes": shown.minutes.round(0)})
    for stat in ["points", "rebounds", "assists"]:
        table[stat.title()] = shown[stat].astype(int)
        table[stat.title() + " vs his avg"] = (shown[stat] - shown.player.map(usual[stat])).round(1)
    table["Threes"] = shown.threes.astype(int)
    beat = (table["Points vs his avg"] > 0).sum()
    st.caption(f"{len(table)} games this season. {beat} of them scored above their own average.")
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


def defense_page(df):
    st.header("Defense rankings")
    c = st.columns(4)
    stat = c[0].selectbox("Stat", STATS + ["pace"])
    positions = [p for p in ["G", "F", "C", "G-F", "F-C"] if p in set(df.position)]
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
    return chart.configure_axis(labelFontSize=15, titleFontSize=17)


def line_chart(games, stat, line, compact=False):
    """One bar per game: opponent underneath, the number inside the bar, and the line across."""
    data = pd.DataFrame({
        "game": games.date.dt.strftime("%d %b %y") + "|" + games.opponent.astype(str),
        "date": games.date.dt.strftime("%d %b %Y"),
        "opponent": games.opponent.astype(str),
        "value": games[stat].astype(int),
    })
    data["label"] = games.date.dt.strftime("%b\n%d").values
    data["result"] = ["Over" if v > line else "Under" for v in data.value]
    logos = team_logos()
    data["logo"] = data.opponent.map(logos)
    use_logos = data.logo.notna().all()
    top = max(data.value.max(), line) * 1.15 + 1
    bottom = -top * 0.2 if use_logos else 0  # room under the bars for the logos
    if use_logos:
        axis = alt.Axis(labels=False, ticks=False, domain=False)
    else:
        axis = alt.Axis(labelExpr="split(datum.label, '|')[1]", labelAngle=-60, labelOverlap=False)
    x = alt.X("game:N", sort=None, title=None, axis=axis)
    step = max(1, int(top // 8))
    y = alt.Y("value:Q", title=stat.title(), scale=alt.Scale(domain=[bottom, top], nice=False),
              axis=alt.Axis(values=list(range(0, int(top) + 1, step))))
    base = alt.Chart(data).encode(x=x, y=y)
    bars = base.mark_bar().encode(
        color=alt.Color("result:N", legend=None,
                        scale=alt.Scale(domain=["Over", "Under"], range=["#22c55e", "#ef4444"])),
        tooltip=["date", "opponent", "value"])
    numbers = alt.Chart(data).mark_text(dy=-13, fontSize=14 if compact else 18, fontWeight="bold", color="#ffffff").encode(
        x=x, y=alt.datum(0), text="value:Q")  # inside the bar, near the bottom
    mark = alt.Chart(pd.DataFrame({"line": [line]})).mark_rule(
        color="#f97316", strokeWidth=3, strokeDash=[8, 4]).encode(y="line:Q")
    chart = bars + mark + numbers
    if use_logos:
        chart += alt.Chart(data).mark_image(width=24 if compact else 32, height=24 if compact else 32).encode(
            x=x, y=alt.datum(bottom * 0.36), url="logo:N", tooltip=["date", "opponent", "value"])
        chart += alt.Chart(data).mark_text(fontSize=11 if compact else 13, color="#9aa0ad", lineBreak="\n").encode(
            x=x, y=alt.datum(bottom * 0.78), text="label:N")
    if compact:  # narrow bars packed close together
        return bigger(chart.properties(height=380, width=alt.Step(30)))
    return bigger(chart.properties(height=540))


def pick_player(df, modified, key):
    """Team first, then every player on that team as buttons underneath."""
    latest = latest_teams(modified)
    now = df[df.season == df.season.max()]
    team = st.selectbox("Team", sorted(now.team.dropna().unique()) + ["All teams"], key=key + "team")
    if team == "All teams":
        return st.selectbox("Player (click and type to search)", sorted(latest.index), key=key + "any")
    # this season's players still on the team, most minutes first
    here = now[now.player.isin(latest[latest == team].index)]
    names = list(here.groupby("player").minutes.mean().sort_values(ascending=False).index)
    player = st.pills("Player", names, default=names[0], key=key + "pills" + team)
    return player or names[0]


# ---------- player splits ----------
TABS = {"Points": "points", "Assists": "assists", "Rebounds": "rebounds", "Threes": "threes",
        "Pts+Ast": "pts+ast", "Pts+Reb": "pts+reb", "Reb+Ast": "reb+ast", "Pts+Reb+Ast": "pts+reb+ast"}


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


def player_header(player, position, team, photo, games, stat, label, line):
    over = int((games[stat] > line).sum())
    rate = over / len(games)
    colour = "#22c55e" if rate >= 0.5 else "#ef4444"

    def block(title, value, extra="", tint="#e8eaf0"):
        return (f'<div style="text-align:center;min-width:64px"><div style="font-size:.8rem;color:#9aa0ad">{title}</div>'
                f'<div style="font-size:1.35rem;font-weight:800;color:{tint}">{value}</div>'
                f'<div style="font-size:.75rem;color:#9aa0ad">{extra}</div></div>')

    stats = "".join(block(t, f"{games[c].mean():.1f}") for t, c in
                    [("PTS", "points"), ("AST", "assists"), ("REB", "rebounds"), ("3PM", "threes"),
                     ("MINS", "minutes"), ("FGA", "fga")] if c in games)
    st.markdown(
        '<div style="display:flex;flex-wrap:wrap;gap:28px;align-items:center;background:#1a1d27;'
        'border:1px solid #2a2f3d;border-radius:12px;padding:12px 20px;margin-bottom:10px">'
        f'<div style="width:74px;height:74px;border-radius:50%;border:3px solid #f97316;'
        f'background:#0f1117 {photo} center/cover"></div>'
        f'<div><div style="font-size:1.6rem;font-weight:800">{player} <span style="color:#9aa0ad;font-size:1rem">'
        f'{position} · {team}</span></div><div style="color:#9aa0ad">{line:g} {label}</div></div>'
        + block("HIT RATE", f"{rate:.0%} ({over}/{len(games)})", f"average {games[stat].mean():.1f}, "
                f"median {games[stat].median():.1f}", colour)
        + f'<div style="display:flex;gap:14px;flex-wrap:wrap;margin-left:auto">{stats}</div></div>',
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
        mine, defense = mine.loc[list(ZONES.values())], defense.loc[list(ZONES.values())]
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
        st.dataframe(pd.DataFrame({"Zone": list(ZONES), **columns}), hide_index=True, width="stretch")


def similar_panel(df, player, position, opp, stat, label):
    st.markdown(f"#### Similar players: {label} vs {opp}")
    now = df[df.season == df.season.max()]
    low, high = st.slider("Minutes played in the game", 0, 48, (20, 48), key="split_sim_minutes")
    usual = now.groupby("player")[stat].mean()
    vs = now[(now.opponent == opp) & (now.position == position) & (now.player != player)
             & now.minutes.between(low, high)].sort_values(["date", "minutes"], ascending=False)
    vs = vs[vs.player.map(usual) > 0]
    if vs.empty:
        st.info("No games match.")
        return
    average = vs.player.map(usual)
    diff = vs[stat] - average
    percent = 100 * diff / average
    c = st.columns(3)
    c[0].metric("Avg diff", f"{diff.mean():+.2f}")
    c[1].metric("Avg diff %", f"{percent.mean():+.0f}%")
    c[2].metric("Beat average", f"{(diff > 0).mean():.0%}", f"{(diff > 0).sum()} of {len(vs)}", delta_color="off")
    table = pd.DataFrame({"Date": vs.date.dt.strftime("%b %d"), "Team": vs.team, "Player": vs.player,
                          "His avg": average, "Result": vs[stat].astype(int), "Diff %": percent})
    colour = lambda v: f"background-color: {'#166534' if v > 0 else '#991b1b'}; color: white"
    st.dataframe(table.style.map(colour, subset=["Diff %"]).format({"His avg": "{:.1f}", "Diff %": "{:+.0f}%"}),
                 hide_index=True, width="stretch", height=390)
    st.caption(f"Players listed as {position}. Each result is compared with that player's season average, "
               "not a bookmaker line.")


def player_page(df, modified, z):
    player = pick_player(df, modified, "split_")
    label = st.segmented_control("Stat", list(TABS), default="Points", key="split_stat",
                                 label_visibility="collapsed") or "Points"
    stat = TABS[label]

    mine = df[df.player == player].sort_values("date")
    position = mine.position.iloc[-1]
    team = mine.team.iloc[-1]
    recent = mine[mine.season == mine.season.max()][stat]
    top_line = st.container()  # the header sits here, above the filters

    c = st.columns([1, 4])
    line = c[0].number_input("Line", 0.0, 120.0, float(int(recent.median())) + 0.5, 0.5,
                             key=f"line_{player}_{stat}")
    # --- extra filters, folded away ---
    with c[1].expander("Filters"):
        c = st.columns(4)
        opps = c[0].multiselect("Against teams", sorted(df.opponent.dropna().unique()))
        years = sorted(mine.season.unique(), reverse=True)
        seasons = c[1].multiselect("Seasons", years, default=years[:1], key="split_seasons" + player)
        venue = c[2].selectbox("Home or away", ["Both", "Home", "Away"])
        last = c[3].number_input("Only his last N games (0 = all)", 0, 500, 0)

        c = st.columns(4)
        top = int(max(mine.minutes.max(), 1)) + 1
        lo, hi = c[0].slider("Minutes", 0, top, (0, top))
        teammates = sorted(df[df.team.isin(mine.team.unique())].player.dropna().unique())
        teammates = [p for p in teammates if p != player]
        with_p = c[1].multiselect("With teammates", teammates)
        without_p = c[2].multiselect("Without teammates", teammates)
        rest = c[3].selectbox("Rest", ["Any", "Back-to-back", "1+ days off"])

    with c[1].expander("Defense rank filter"):
        lo_rank, hi_rank = st.slider("Opponent rank vs his position (1 = toughest, 30 = softest)",
                                     1, 30, (1, 30))
        window = st.number_input("Ranking uses each team's last N games", 5, 100, 30)

    zone = "Any"
    if z is not None:
        with c[1].expander("Shot zone filter"):
            st.caption("This season only. Teams need at least 5 earlier games to be ranked.")
            zone, measure, zlo, zhi, zwindow = zone_controls("split_")

    games = mine.copy()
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

    if zone != "Any" and not games.empty:
        games = zone_filter(games, z, zone, measure, zlo, zhi, zwindow)

    if games.empty:
        st.info("No games match these filters.")
        return
    with top_line:
        player_header(player, position, team, headshot(player, get_shots()), games, stat, label, line)

    with st.container(border=True):  # the graph gets its own box
        compact = st.toggle("Compact graph", key="compact_graph")
        st.altair_chart(line_chart(games.tail(30), stat, line, compact),
                        width="content" if compact else "stretch")
        st.caption(f"Last {len(games.tail(30))} matching games, oldest on the left. "
                   f"Green is over {line:g}, red is at or under.")

    # --- the matchup: shooting zones on the left, similar players on the right ---
    shots = get_shots()
    teams = sorted(df[df.season == df.season.max()].opponent.dropna().unique())
    c = st.columns(3)
    first = next((i for i, t in enumerate(teams) if t != team), 0)
    opp = c[0].selectbox("Against", teams, index=first, key="split_opp")
    window = c[1].selectbox("Zone games", ["Season", "L5", "L10", "L15"], key="split_zone_games")
    with c[2]:
        group = position_picker("split_group", shots)
    left, right = st.columns(2)
    with left, st.container(border=True):
        zones_panel(df, shots, z, player, opp, group, window, stat)
    with right, st.container(border=True):
        similar_panel(df, player, position, opp, stat, label)

    with st.expander("Game log"):
        cols = ["date", "opponent", "home", "minutes"] + list(TABS.values())
        if "def_rank" in games:
            cols.insert(2, "def_rank")
        if "zone_rank" in games:
            cols.insert(2, "zone_rank")
        table = games[cols].sort_values("date", ascending=False).copy()
        table["date"] = table.date.dt.date
        table["home"] = table.home.map({1: "Home", 0: "Away"})
        st.dataframe(table, hide_index=True, width="stretch")


def projection_page(df, modified, z):
    st.header("Projection")
    try:
        import proj
    except ImportError as e:
        st.warning(f"Put proj.py and nba_projections.py in the same folder as app.py ({e}).")
        return
    player = pick_player(df, modified, "proj_")
    c = st.columns(2)
    opp = c[0].selectbox("Opponent", sorted(df.opponent.dropna().unique()))
    venue = c[1].radio("Venue", ["Home", "Away", "Not set"], horizontal=True)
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
                       "It does not change the projection number.")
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
    if out.getvalue():
        st.code(out.getvalue(), language=None)
    rows = []
    for stat, line in lines.items():
        if line and runs[stat]:
            chances = [probabilities(mean, var, line) for mean, var, _ in runs[stat]]
            over, under, push = (sum(x) / len(chances) for x in zip(*chances))
            rows.append({"Stat": stat, "Line": f"{line:g}", "Over": f"{over:.1%}",
                         "Under": f"{under:.1%}", "Push": f"{push:.1%}"})
    if rows:
        st.dataframe(pd.DataFrame(rows), hide_index=True)

    if z is None:
        return
    matchup_maps(df, z, player, "proj_map_", opp)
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
page = st.sidebar.radio("Page", ["Defense rankings", "Shot zones", "Player splits", "Projection"])
st.sidebar.caption(f"Data up to {data.date.max():%d %b %Y}")
if page == "Defense rankings":
    defense_page(data)
elif page == "Shot zones":
    if zones is None:
        st.info("zones.csv not found. Run zones.py first.")
    else:
        zones_page(zones, data)
elif page == "Player splits":
    player_page(data, stamp, zones)
else:
    projection_page(data, stamp, zones)
