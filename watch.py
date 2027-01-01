"""Just before each tip-off: fetch the latest lines and injuries, and update the saved picks.

GitHub runs this; you never need to. A pick saved earlier is replaced by the newest one before the game.
"""
import os
import subprocess
import time

import pandas as pd

import gamepack
import lines
import update

HERE = os.path.dirname(os.path.abspath(__file__))
LEAD = pd.Timedelta(minutes=40)  # how long before tip-off the last look happens
RUN_FOR = pd.Timedelta(hours=5, minutes=30)  # GitHub stops a job at 6 hours
FILES = ["lines.csv", "lines_books.csv", "lines_history.csv", "game_lines.csv", "injuries.csv", "picks_history.csv"]


def now():
    return pd.Timestamp.now(tz="Europe/London").tz_localize(None)


def git(*args, check=True):
    return subprocess.run(["git", *args], cwd=HERE, check=check).returncode


def latest_copy():
    git("fetch", "-q", "origin", "main")
    git("reset", "-q", "--hard", "origin/main")


def read(name):
    path = os.path.join(HERE, name)
    return pd.read_csv(path) if os.path.exists(path) and os.path.getsize(path) > 5 else pd.DataFrame()


def tip_offs():
    """Every known start time, UK."""
    found = set()
    for name, column in (("fixtures.csv", "uk_time"), ("lines.csv", "time")):
        table = read(name)
        if len(table):
            found |= set(pd.to_datetime(table.date + " " + table[column], errors="coerce").dropna())
    return sorted(found)


def looked(start):
    """Whether the lines for this start time were already fetched close to it."""
    table = read("lines.csv")
    if table.empty:
        return False
    same = table[pd.to_datetime(table.date + " " + table.time) == start]
    return len(same) > 0 and pd.to_datetime(same.fetched).min() >= start - LEAD


def save_picks():
    """Open Today's picks without a screen, which saves them."""
    from streamlit.testing.v1 import AppTest
    app = AppTest.from_file(os.path.join(HERE, "app.py"), default_timeout=600).run()
    app.sidebar.radio[0].set_value("Today's picks").run()
    problems = [e.value for e in app.exception] + [e.value for e in app.error]
    if problems:
        raise RuntimeError(problems[0])


def refresh():
    for attempt in range(3):
        latest_copy()
        gamepack.unpack(HERE)
        print("Lines:", len(lines.get(hours=0.75)), flush=True)
        try:
            update.injuries()
        except Exception as e:
            print(f"::warning::Injuries failed: {e}")
        save_picks()
        git("add", *[f for f in FILES if os.path.exists(os.path.join(HERE, f))])
        if git("diff", "--cached", "--quiet", check=False) == 0:
            return
        git("commit", "-q", "-m", "Before tip-off update")
        if git("push", "-q", "origin", "HEAD:main", check=False) == 0:
            return
    raise RuntimeError("could not save to GitHub")


def main():
    end, done = now() + RUN_FOR, set()
    latest_copy()
    while now() < end:
        ahead = [t for t in tip_offs() if t > now() + pd.Timedelta(minutes=2) and t not in done]
        if not ahead or ahead[0] - LEAD > end:
            break  # nothing more tonight for this run
        if ahead[0] - LEAD <= now():
            due = [t for t in ahead if t - LEAD <= now()]
            try:
                if not all(looked(t) for t in due):
                    refresh()
                done.update(due)
            except Exception as e:
                print(f"::warning::Update failed, trying again: {e}")
        time.sleep(300)
    print("Finished")


if __name__ == "__main__":
    main()
