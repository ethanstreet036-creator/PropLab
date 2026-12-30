"""The daily update when the site is online. GitHub runs this; you never need to."""
import os
import shutil

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)

import gamepack
import scores
import update


def zones_file():
    folder = update.find("zones.py")
    return os.path.join(folder, "zones.csv") if folder else None


def count(path):
    return pd.read_csv(path, usecols=["game_id"]).game_id.nunique() if path and os.path.exists(path) else 0


def cup_games():
    """Cup week games are numbered from 1201, outside the usual run."""
    import requests
    os.makedirs(scores.folder(), exist_ok=True)
    for number in range(1201, 1231):
        if not os.path.exists(scores.path(number)):
            r = requests.get(scores.URL.format(f"00226{number:05d}"), timeout=30)
            if r.status_code == 200:
                with open(scores.path(number), "w", encoding="utf-8") as f:
                    f.write(r.text)


def step(name, job):
    print(f"\n--- {name} ---", flush=True)
    try:
        job()
        print(name, "ok")
        return True
    except Exception as e:
        print(f"::warning::{name} failed: {e}")
        return False


def shot_data():
    path = zones_file()
    before = count(path)
    if before:
        shutil.copy(path, path + ".keep")
    try:
        step("Cup games", cup_games)
        update.shots()
    finally:
        if before:
            if count(path) < before:  # never swap a full file for a partial one
                shutil.copy(path + ".keep", path)
            os.remove(path + ".keep")


def summary():
    table = scores.recent()
    if len(table):
        table.to_csv(scores.SUMMARY, index=False)


def save_picks():
    """Open Today's picks without a screen, which saves them before tip-off."""
    from streamlit.testing.v1 import AppTest
    app = AppTest.from_file(os.path.join(HERE, "app.py"), default_timeout=600).run()
    app.sidebar.radio[0].set_value("Today's picks").run()
    problems = [e.value for e in app.exception] + [e.value for e in app.error]
    if problems:
        raise RuntimeError(problems[0])


def pack_games():
    gamepack.pack(gamepack.games_folder(HERE), os.path.join(HERE, gamepack.PACKS))


gamepack.unpack(HERE)
worked = [step("Results", update.results), step("Shot data", shot_data), step("Game summary", summary),
          step("Play types", update.play_types),
          step("Fixtures", update.schedule), step("Injuries", update.injuries), step("Lines", update.lines),
          step("Save picks", save_picks)]
step("Pack games", pack_games)
if not any(worked):
    raise SystemExit("Nothing worked")
