"""Checks the level files of data/levels/.   Run it from the project folder:  python3 check_levels.py
For each file it says whether the level can be used, or what is wrong with it."""
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import settings as cfg
from model.level_files import DEFAULT_LEVELS_DIR, LevelFileError, load_level_file


def main():
    if not os.path.isdir(DEFAULT_LEVELS_DIR):
        print("No levels folder:", DEFAULT_LEVELS_DIR)
        return 1
    themes_dir = os.path.join(HERE, cfg.ASSETS_DIR)
    rng, bad = random.Random(1), 0
    names = sorted(n for n in os.listdir(DEFAULT_LEVELS_DIR) if n.lower().endswith(".json"))
    for name in names:
        if name.startswith("_"):
            print("%-24s ignored (starts with _)" % name)
            continue
        try:
            level = load_level_file(os.path.join(DEFAULT_LEVELS_DIR, name), rng)
        except LevelFileError as error:
            bad += 1
            print("%-24s PROBLEM  %s" % (name, error))
            continue
        theme = os.path.join(themes_dir, level.key)
        if not os.path.isdir(theme):
            note = "   (warning: no theme folder '%s', plain shapes will be used)" % level.key
        else:
            missing = sorted(k for k in level.monster_kinds()
                             if not os.path.exists(os.path.join(theme, "monsters", k + ".png")))
            note = "   (warning: no picture for %s in the theme, a plain shape will be used)" % ", ".join(missing) if missing else ""
        print("%-24s OK       '%s', theme %s, %d monster types, %d placed, %d weapons%s" % (
            name, level.title, level.key, len(level.monster_names()),
            len(level.opening_monsters((800, 600), _Dummy())), len(level.create_weapons()), note))
    print("\n%d level file(s) checked, %d with a problem" % (len([n for n in names if not n.startswith('_')]), bad))
    return 1 if bad else 0


class _Dummy:
    """Just enough of a player to count the monsters a level places."""
    score = 0
    pos = None


if __name__ == "__main__":
    sys.exit(main())
