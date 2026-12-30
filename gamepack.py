"""Squeeze the games folder into a few small files for the online site, and unpack them there.

Only the parts of each game that the site reads are kept, so hundreds of megabytes become a few.
There is one zip for every 100 games, and a zip is only rewritten when its games change.
"""
import json
import os
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
PACKS = "slim_games"
KINDS = ("2pt", "3pt", "freethrow", "rebound")
FIELDS = ("actionType", "personId", "teamId", "subType", "shotResult", "qualifiers", "descriptor",
          "xLegacy", "yLegacy", "assistPersonId", "playerName", "assistPlayerNameInitial")


def games_folder(root=HERE):
    for where, folders, files in os.walk(root):
        folders[:] = [f for f in folders if not f.startswith(".")]
        if "zones.py" in files:
            return os.path.join(where, "games")
    return os.path.join(root, "mkdir pbp_data", "games")


def slim(path):
    with open(path, encoding="utf-8") as f:
        actions = json.load(f)["game"]["actions"]
    kept = []
    for i, a in enumerate(actions):
        first, last = i == 0, i == len(actions) - 1
        if not (first or a.get("actionType") in KINDS or (last and a.get("actionType") == "game")):
            continue
        row = {k: a[k] for k in FIELDS if k in a}
        if first and "timeActual" in a:  # the date of the game is read from this
            row["timeActual"] = a["timeActual"]
        kept.append(row)
    return json.dumps({"game": {"actions": kept}}, separators=(",", ":")).encode("utf-8")


def read_pack(path):
    try:
        with zipfile.ZipFile(path) as z:
            return {name: z.read(name) for name in z.namelist()}
    except (OSError, zipfile.BadZipFile):
        return {}


def pack(source, target):
    """Add the games in source to the zips in target. Returns how many games the zips now hold."""
    groups = {}
    for name in sorted(os.listdir(source)) if os.path.isdir(source) else []:
        if name.endswith(".json") and name[:-5].isdigit():
            groups.setdefault(name[:-7], []).append(name)
    os.makedirs(target, exist_ok=True)
    for group, names in groups.items():
        path = os.path.join(target, f"games_{group}.zip")
        old = read_pack(path)
        new = dict(old)
        for name in names:
            try:
                new[name] = slim(os.path.join(source, name))
            except (OSError, ValueError, KeyError):
                continue  # a half-saved game
        if new == old:
            continue
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            for name in sorted(new):
                z.writestr(zipfile.ZipInfo(name, (2020, 1, 1, 0, 0, 0)), new[name], zipfile.ZIP_DEFLATED)
    return sum(len(read_pack(os.path.join(target, f))) for f in os.listdir(target) if f.endswith(".zip"))


def unpack(root=HERE):
    """Put back any game that is in the zips but not in the games folder. Does nothing on your PC."""
    source = os.path.join(root, PACKS)
    if not os.path.isdir(source):
        return 0
    target, written = games_folder(root), 0
    os.makedirs(target, exist_ok=True)
    for name in sorted(os.listdir(source)):
        if not name.endswith(".zip"):
            continue
        for game, content in read_pack(os.path.join(source, name)).items():
            path = os.path.join(target, game)
            # a full file already there is left alone; a shorter one (saved mid-game) is replaced
            if not os.path.exists(path) or os.path.getsize(path) < len(content):
                with open(path, "wb") as f:
                    f.write(content)
                written += 1
    return written
