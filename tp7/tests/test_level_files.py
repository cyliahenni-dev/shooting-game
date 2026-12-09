"""Tests of the levels described by FILES (model only: no window needed)."""
import copy
import json
import os
import pathlib
import random
import tempfile

import pytest

from model.game_board import GameBoard
from model.level_builder import Level
from model.level_files import (DEFAULT_LEVELS_DIR, LevelFileError, discover_levels, load_level_file,
                               ConfiguredWeapon, ConfiguredReward)
from model.levels import campaign_worlds, default_worlds
from model.player import Player
from model.reward import Reward
from model.worlds import World

ROOT = pathlib.Path(__file__).resolve().parent.parent
ARENA = (800, 600)

GOOD = {
    "title": "Test Arena",
    "theme": "space",
    "pace": 0.7,
    "monsters": {
        "waves": [{"type": "normal", "weight": 3, "from": 0}, {"type": "robot", "weight": 2, "from": 40}],
        "placed": [{"type": "zombie", "x": 0.1, "y": 0.2}, {"type": "immobile", "x": 0.9, "y": 0.2}],
    },
    "weapons": [{"name": "Pea Shooter", "type": "bullet", "damage": 20, "delay": 0.2},
                {"name": "Torch", "type": "fire", "damage": 25, "delay": 0.4}],
    "rewards": {
        "types": [{"name": "Shiny", "type": "points", "value": 80}, {"name": "Tonic", "type": "health", "value": 33}],
        "placed": [{"reward": "Tonic", "x": 0.5, "y": 0.8}],
    },
}


def write(folder, name, data):
    path = os.path.join(folder, name)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(data if isinstance(data, str) else json.dumps(data))
    return path


def build(data, seed=1):
    with tempfile.TemporaryDirectory() as folder:
        return load_level_file(write(folder, "level.json", data), random.Random(seed))


def broken(**changes):
    """A copy of the good level with some parts replaced (a value of None removes the part)."""
    data = copy.deepcopy(GOOD)
    for path, value in changes.items():
        node = data
        keys = path.split(".")
        for key in keys[:-1]:
            node = node[int(key)] if key.isdigit() else node[key]
        last = keys[-1]
        if value is None:
            node.pop(last) if not last.isdigit() else node.pop(int(last))
        elif last.isdigit():
            node[int(last)] = value
        else:
            node[last] = value
    return data


# ---- a file describes a level
def test_a_file_builds_a_level_that_the_board_can_play():
    level = build(GOOD)
    assert isinstance(level, Level) and isinstance(level, World)
    assert level.title == "Test Arena" and level.key == "space" and level.spawn_scale == 0.7
    assert sorted(level.monster_names()) == ["normal", "robot"]


def test_the_weapons_come_from_the_file():
    weapons = build(GOOD).create_weapons()
    assert [w.name for w in weapons] == ["Pea Shooter", "Torch"]
    assert isinstance(weapons[0], ConfiguredWeapon)
    assert (weapons[1].damage_type, weapons[1].damage, weapons[1].delay) == ("fire", 25, 0.4)


def test_the_rewards_come_from_the_file_and_work():
    level = build(GOOD)
    kinds = {(r.name, r.type, r.value) for r in (level.create_reward((0, 0)) for _ in range(60))}
    assert kinds == {("Shiny", "points", 80), ("Tonic", "health", 33)}
    player = Player((400, 300))
    player.health = 50
    reward = level.create_reward((0, 0))
    assert isinstance(reward, ConfiguredReward) and isinstance(reward, Reward)
    reward.apply(player)
    assert player.score == 80 or player.health == 83


def test_the_monsters_and_rewards_are_placed_where_the_file_says():
    level = build(GOOD)
    player = Player((400, 300))
    monsters = level.opening_monsters(ARENA, player)
    assert [m.kind for m in monsters] == ["zombie", "immobile"]
    assert abs(monsters[0].pos.x - 80) < 1e-6 and abs(monsters[0].pos.y - 120) < 1e-6      # 0.1 and 0.2
    assert all(m.target is player for m in monsters)
    rewards = level.opening_rewards(ARENA)
    assert len(rewards) == 1 and rewards[0].name == "Tonic" and abs(rewards[0].pos.y - 480) < 1e-6


def test_optional_parts_can_be_left_out():
    data = broken(**{"pace": None, "monsters.placed": None, "rewards.placed": None})
    level = build(data)
    assert level.spawn_scale == 1.0
    assert level.opening_monsters(ARENA, Player((400, 300))) == [] and level.opening_rewards(ARENA) == []


def test_the_level_is_played_by_the_board_with_its_own_weapons_and_monsters():
    level = build(GOOD)
    board = GameBoard(rng=random.Random(2), worlds=[level])
    assert board.world is level and [w.name for w in board.player.weapons] == ["Pea Shooter", "Torch"]
    assert len(board.monsters) == 2 + 1 and len(board.rewards) == 1       # placed ones + the first wave
    for frame in range(60 * 30):
        if board.monsters:
            target = min(board.monsters, key=lambda m: m.pos.distance_to(board.player.pos))
            board.player.aim(target.pos)
            board.fire()
        board.player.health = max(board.player.health, 30)
        board.update(1 / 60)
    assert board.player.score > 0


def test_levels_of_the_file_keep_their_world_for_all_the_difficulty_levels():
    board = GameBoard(rng=random.Random(3), worlds=[build(GOOD)])
    for level in range(1, 6):
        board.player.score = (level - 1) * GameBoard.LEVEL_SCORE_STEP
        board.update(1 / 60)
        assert board.level == level and board.world.title == "Test Arena"


# ---- the files of the game
def test_the_levels_folder_has_example_levels_and_a_template():
    names = sorted(os.listdir(DEFAULT_LEVELS_DIR))
    assert "_template.json" in names and "README.txt" in names
    assert len([n for n in names if n.endswith(".json") and not n.startswith("_")]) >= 2


def test_the_template_is_a_valid_level_too():
    level = load_level_file(os.path.join(DEFAULT_LEVELS_DIR, "_template.json"), random.Random(1))
    assert level.title == "My New Level"


def test_the_example_levels_load_and_can_be_played():
    levels, problems = discover_levels(random.Random(1))
    assert problems == [] and len(levels) >= 2
    for index, level in enumerate(levels):
        board = GameBoard(rng=random.Random(10 + index), worlds=[level])
        for frame in range(60 * 20):
            if board.monsters:
                target = min(board.monsters, key=lambda m: m.pos.distance_to(board.player.pos))
                board.player.aim(target.pos)
                board.fire()
            board.player.health = max(board.player.health, 30)
            board.update(1 / 60)
        assert board.player.score >= 0 and board.world is level


# ---- adding a level = adding a file
def test_adding_a_file_adds_a_level_without_changing_any_code():
    with tempfile.TemporaryDirectory() as folder:
        before, _ = campaign_worlds(random.Random(1), folder)
        assert len(before) == 3                                        # only the built-in worlds
        write(folder, "brand_new.json", broken(title="Brand New"))
        after, problems = campaign_worlds(random.Random(1), folder)
        assert problems == [] and len(after) == 4 and after[3].title == "Brand New"
        board = GameBoard(rng=random.Random(4), worlds=after, start_world=3)
        assert board.world.title == "Brand New" and board.world.key == "space"


def test_the_campaign_has_the_built_in_worlds_then_the_files():
    board = GameBoard.campaign(rng=random.Random(5))
    built_in = [w.key for w in default_worlds(random.Random(5))]
    assert [w.key for w in board.worlds[:3]] == built_in
    assert len(board.worlds) >= 5 and board.level_problems == []
    assert "Haunted Woods" in [w.title for w in board.worlds]


def test_files_are_read_in_the_order_of_their_names_and_the_odd_ones_are_ignored():
    with tempfile.TemporaryDirectory() as folder:
        write(folder, "b_level.json", broken(title="B"))
        write(folder, "a_level.json", broken(title="A"))
        write(folder, "_draft.json", broken(title="Draft"))
        write(folder, "notes.txt", "not a level")
        levels, problems = discover_levels(random.Random(1), folder)
        assert [lv.title for lv in levels] == ["A", "B"] and problems == []


def test_a_missing_folder_means_no_extra_levels():
    assert discover_levels(random.Random(1), "/no/such/folder") == ([], [])


def test_a_bad_file_is_reported_and_does_not_stop_the_other_levels():
    with tempfile.TemporaryDirectory() as folder:
        write(folder, "good.json", GOOD)
        write(folder, "bad.json", broken(**{"monsters.waves.0.type": "ogre"}))
        write(folder, "worse.json", "{ this is not json")
        levels, problems = discover_levels(random.Random(1), folder)
        assert [lv.title for lv in levels] == ["Test Arena"] and len(problems) == 2
        assert any("bad.json" in p and "ogre" in p for p in problems)
        assert any("worse.json" in p and "JSON" in p for p in problems)


# ---- the mistakes are explained
@pytest.mark.parametrize("changes,expected", [
    ({"title": None}, "'title' is missing"),
    ({"theme": ""}, "must not be empty"),
    ({"pace": 9}, "between 0.2 and 3.0"),
    ({"pace": "fast"}, "must be a number"),
    ({"monsters": None}, "'monsters' is missing"),
    ({"monsters.waves": []}, "at least one monster type"),
    ({"monsters.waves.0.type": "ogre"}, "unknown monster type 'ogre'"),
    ({"monsters.waves": [{"type": "robot", "from": 40}]}, "'from': 0"),
    ({"monsters.waves": [{"type": "dragon"}]}, "'from': 0"),
    ({"monsters.placed.0.x": 1.5}, "between 0 and 1"),
    ({"weapons": []}, "between 1 and 3"),
    ({"weapons.0.type": "ice"}, "must be one of: bullet, fire, laser"),
    ({"weapons.0.damage": -5}, "between 1 and 500"),
    ({"weapons.0.delay": 0}, "between 0.03 and 5"),
    ({"rewards.types": []}, "at least one reward type"),
    ({"rewards.types.0.type": "gold"}, "must be one of: points, health"),
    ({"rewards.placed.0.reward": "Nothing"}, "unknown reward 'Nothing'"),
])
def test_a_mistake_in_a_file_is_explained(changes, expected):
    with pytest.raises(LevelFileError):
        build(broken(**changes))
    try:
        build(broken(**changes))
    except LevelFileError as error:
        assert expected in str(error) and "level.json" in str(error)


def test_four_weapons_are_too_many_for_the_keys():
    data = broken()
    data["weapons"] = data["weapons"] * 2
    with pytest.raises(LevelFileError):
        build(data)


def test_two_rewards_with_the_same_name_are_refused():
    data = broken()
    data["rewards"]["types"].append({"name": "Shiny", "type": "health", "value": 5})
    with pytest.raises(LevelFileError):
        build(data)


# ---- the core stays untouched
def test_the_board_does_not_know_any_level_file():
    text = (ROOT / "model" / "game_board.py").read_text().lower()
    for name in ("haunted", "dragon_canyon", "dragon canyon", "level_files", "json"):
        assert name not in text, name


# ---- monsters defined in the file
def level_with(types, waves=None, placed=None):
    data = broken()
    data["monsters"]["types"] = types
    if waves is not None:
        data["monsters"]["waves"] = waves
    if placed is not None:
        data["monsters"]["placed"] = placed
    return data


GHOST = {"name": "ghost", "like": "normal", "health": 40, "speed": 70, "attack": 8, "radius": 17, "score": 12,
         "resists": ["bullet"], "weak_to": ["fire"]}


def make_monster(level, name, pos=(100, 100)):
    factory = next(f for f, _, _ in level.spawner.catalog if f.name == name)
    return factory.place(pos, target=Player((400, 300)))


def test_a_level_can_define_a_new_monster_from_a_built_in_one():
    level = build(level_with([GHOST], waves=[{"type": "ghost", "weight": 1, "from": 0}]))
    ghost = make_monster(level, "ghost")
    assert (ghost.health.max_hp, ghost.speed, ghost.attack, ghost.radius, ghost.score_value) == (40, 70, 8, 17, 12)
    assert ghost.name == "Ghost" and ghost.kind == "normal"                  # it uses the picture of its model
    from model.monster_types import NormalMonster
    assert isinstance(ghost, NormalMonster) and type(ghost) is not NormalMonster
    start = ghost.pos.x
    ghost.update(0.5)
    assert ghost.pos.x > start                                               # and it behaves like a normal monster


def test_the_new_monster_has_the_rules_of_the_file():
    level = build(level_with([GHOST], waves=[{"type": "ghost"}]))
    ghost = make_monster(level, "ghost")
    assert ghost.take_hit("bullet", 25) == 12.5                              # resists bullets
    assert ghost.take_hit("fire", 20) == 40                                  # weak to fire
    assert ghost.take_hit("laser", 12) == 12                                 # nothing special for lasers


def test_without_rules_in_the_file_the_monster_keeps_the_rules_of_its_model():
    level = build(level_with([{"name": "bat", "like": "flying"}], waves=[{"type": "bat"}]))
    assert make_monster(level, "bat").take_hit("bullet", 25) == 12.5         # flying monsters resist bullets


def test_empty_rules_mean_no_rule_at_all():
    level = build(level_with([{"name": "plain_bat", "like": "flying", "resists": []}], waves=[{"type": "plain_bat"}]))
    assert make_monster(level, "plain_bat").take_hit("bullet", 25) == 25


def test_the_new_monster_can_have_a_picture_of_its_own():
    level = build(level_with([{"name": "banshee", "like": "flying", "sprite": "banshee"}], waves=[{"type": "banshee"}]))
    assert make_monster(level, "banshee").kind == "banshee" and "banshee" in level.monster_kinds()


def test_new_monsters_come_in_the_waves_and_at_their_places():
    level = build(level_with([GHOST], waves=[{"type": "ghost", "weight": 4}, {"type": "normal"}],
                             placed=[{"type": "ghost", "x": 0.3, "y": 0.4}, {"type": "zombie", "x": 0.7, "y": 0.4}]))
    assert sorted(level.monster_names()) == ["ghost", "normal"]
    placed = level.opening_monsters(ARENA, Player((400, 300)))
    assert [m.name for m in placed] == ["Ghost", "Zombie"] and abs(placed[0].pos.x - 240) < 1e-6
    board = GameBoard(rng=random.Random(5), worlds=[level])
    assert any(m.name == "Ghost" for m in board.monsters)
    assert board.spawn_on_demand("ghost").name == "Ghost"


def test_a_new_shooting_monster_shoots_at_the_pace_of_the_file():
    level = build(level_with([{"name": "gunner", "like": "immobile", "shoot_delay": 1.0}],
                             waves=[{"type": "normal"}, {"type": "gunner", "from": 0}]))
    gunner = make_monster(level, "gunner")
    shots, time = [], 0.0
    while time < 6.0:
        shots += gunner.update(0.05)
        time += 0.05
    assert 4 <= len(shots) <= 6                                              # about one shot per second


def test_the_limit_of_a_new_monster_is_respected():
    level = build(level_with([{"name": "boss", "like": "strong", "max_alive": 1}],
                             waves=[{"type": "normal"}, {"type": "boss", "weight": 20}]))
    alive = [make_monster(level, "boss")]
    for _ in range(100):                                        # the boss is far more likely, but only one may live
        assert level.spawner.choose_factory(500, alive).name != "boss"
    assert any(level.spawner.choose_factory(500, []).name == "boss" for _ in range(100))


def test_defining_a_monster_never_changes_the_built_in_ones():
    from model.monster_types import NormalMonster
    before = (NormalMonster.base_health, NormalMonster.base_speed, NormalMonster.kind)
    build(level_with([dict(GHOST, health=999, speed=5, sprite="ghost")], waves=[{"type": "ghost"}]))
    assert (NormalMonster.base_health, NormalMonster.base_speed, NormalMonster.kind) == before


@pytest.mark.parametrize("types,expected", [
    ([{"name": "ghost"}], "'like' is missing"),
    ([{"name": "ghost", "like": "unicorn"}], "'like' must be one of"),
    ([{"name": "zombie", "like": "normal"}], "already a built-in monster"),
    ([{"name": "Ghost!", "like": "normal"}], "lowercase letters"),
    ([{"name": "ghost", "like": "normal", "sprite": "Big Ghost"}], "'sprite' must be lowercase"),
    ([{"name": "ghost", "like": "normal"}, {"name": "ghost", "like": "fast"}], "defined twice"),
    ([{"name": "ghost", "like": "normal", "shoot_delay": 1}], "only works for monsters that shoot"),
    ([{"name": "ghost", "like": "normal", "health": 0}], "between 1 and 5000"),
    ([{"name": "ghost", "like": "normal", "radius": 200}], "between 6 and 60"),
    ([{"name": "ghost", "like": "normal", "resists": ["ice"]}], "can only contain"),
    ([{"name": "ghost", "like": "normal", "max_alive": 0}], "between 1 and 50"),
    (["ghost"], "must be an object"),
])
def test_a_mistake_in_a_monster_definition_is_explained(types, expected):
    with pytest.raises(LevelFileError):
        build(level_with(types))
    try:
        build(level_with(types))
    except LevelFileError as error:
        assert expected in str(error) and "monsters.types[" in str(error)


def test_a_wave_can_only_use_a_monster_that_exists():
    with pytest.raises(LevelFileError):
        build(level_with([GHOST], waves=[{"type": "phantom"}]))
    try:
        build(level_with([GHOST], waves=[{"type": "phantom"}]))
    except LevelFileError as error:
        assert "unknown monster type 'phantom'" in str(error) and "ghost" in str(error)       # the list includes the new ones


def test_the_waves_still_need_a_monster_that_can_always_appear():
    with pytest.raises(LevelFileError):
        build(level_with([{"name": "gunner", "like": "immobile"}], waves=[{"type": "gunner"}]))        # limited by default


def test_the_haunted_woods_file_defines_its_own_monsters_and_can_be_played():
    path = os.path.join(DEFAULT_LEVELS_DIR, "haunted_woods.json")
    level = load_level_file(path, random.Random(1))
    custom = {f.name for f, _, _ in level.spawner.catalog} - {"zombie", "normal", "fast", "flying", "strong",
                                                           "immobile", "dragon", "robot"}
    assert len(custom) >= 5 and level.key == "haunted" and level.title == "Haunted Woods"
    board = GameBoard(rng=random.Random(2), worlds=[level])
    board.player.score = 300                                    # every monster of the level can come
    for frame in range(60 * 40):
        if board.monsters:
            target = min(board.monsters, key=lambda m: m.pos.distance_to(board.player.pos))
            board.player.aim(target.pos)
            board.fire()
        board.player.health = max(board.player.health, 30)
        board.update(1 / 60)
    assert board.player.score > 300
