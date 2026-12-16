"""Counts what happened in the game from its log.   python3 summarize_log.py [log file ...]"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from aspects.log_summary import format_summary, summarize


def main(paths):
    paths = paths or [os.path.join(HERE, "logs", "monster_defender.log")]
    lines = []
    for path in paths:
        try:
            with open(path, encoding="utf-8") as handle:
                lines += handle.readlines()
        except OSError as error:
            print("Cannot read %s (%s). Play the game first: it writes the log." % (path, error))
            return 1
    print(format_summary(summarize(lines)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
