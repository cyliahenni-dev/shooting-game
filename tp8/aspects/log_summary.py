"""Counts what happened in a game from its log file (the lines written by the logging aspect)."""
import re
from collections import Counter

LINE = re.compile(r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}) \| (\w+)\s*\| (.*)$")
FIELD = re.compile(r"(\w+)=('[^']*'|\S+)")


def parse_line(line):
    """(time, event, fields, text) of a log line, or None if it is not one."""
    match = LINE.match(line.strip())
    if not match:
        return None
    stamp, event, text = match.groups()
    fields = {key: value.strip("'") for key, value in FIELD.findall(text)}
    return stamp, event, fields, text


def _number(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def summarize(lines):
    events, kills, rewards, hits_by_weapon = Counter(), Counter(), Counter(), Counter()
    summary = {"events": events, "kills": kills, "rewards": rewards, "hits_by_weapon": hits_by_weapon,
               "bullets": 0, "damage": 0.0, "resisted": 0, "weakness": 0, "points": 0.0, "hurt": 0.0,
               "level_ups": 0, "game_overs": []}
    for line in lines:
        parsed = parse_line(line)
        if not parsed:
            continue
        _, event, fields, text = parsed
        events[event] += 1
        if event == "SHOT":
            summary["bullets"] += int(_number(fields.get("bullets")))
        elif event == "HIT":
            summary["damage"] += _number(fields.get("damage"))
            hits_by_weapon[fields.get("weapon", "?")] += 1
            summary["resisted"] += "(resisted)" in text
            summary["weakness"] += "(weakness)" in text
        elif event == "DEFEATED":
            kills[fields.get("monster", "?")] += 1
            summary["points"] += _number(fields.get("points"))
        elif event == "REWARD":
            rewards[fields.get("reward", "?")] += 1
        elif event == "PLAYER_HURT":
            summary["hurt"] += _number(fields.get("damage"))
        elif event == "LEVEL_UP":
            summary["level_ups"] += 1
        elif event == "GAME_OVER":
            summary["game_overs"].append(int(_number(fields.get("score"))))
    summary["accuracy"] = events["HIT"] / summary["bullets"] if summary["bullets"] else 0.0
    return summary


def format_summary(summary):
    events = summary["events"]
    rows = [
        "Games started        %d" % events["GAME_START"],
        "Bullets fired        %d   (in %d shots)" % (summary["bullets"], events["SHOT"]),
        "Monsters hit         %d   (accuracy %.0f %%: hits per bullet)" % (events["HIT"], 100 * summary["accuracy"]),
        "Damage dealt         %.1f   (%d resisted, %d weaknesses)" % (summary["damage"], summary["resisted"], summary["weakness"]),
        "Monsters defeated    %d   (%d points)" % (events["DEFEATED"], summary["points"]),
        "Rewards collected    %d" % events["REWARD"],
        "Damage taken         %.1f" % summary["hurt"],
        "Levels gained        %d" % summary["level_ups"],
        "Games lost           %d   (scores: %s)" % (events["GAME_OVER"], ", ".join(map(str, summary["game_overs"])) or "-"),
    ]
    if summary["kills"]:
        rows.append("Defeated by type     " + ", ".join("%s x%d" % kv for kv in summary["kills"].most_common()))
    if summary["rewards"]:
        rows.append("Rewards by type      " + ", ".join("%s x%d" % kv for kv in summary["rewards"].most_common()))
    if summary["hits_by_weapon"]:
        rows.append("Hits by weapon type  " + ", ".join("%s x%d" % kv for kv in summary["hits_by_weapon"].most_common()))
    return "\n".join(rows)
