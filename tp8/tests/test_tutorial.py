"""Tests of the interactive tutorial: scenario file, commands (Command pattern), demo and practice modes."""
import json
import os
import random
import tempfile

import pytest

from model.game_board import GameBoard
from model.tutorial import (COMMANDS, DEFAULT_SCENARIO, GOALS, Aim, AimNearest, Controls, Instant, Move, MoveTo,
                            PlaceMonster, PlaceReward, ScenarioError, SelectFiring, SelectWeapon, Shoot, TutorialRunner,
                            Wait, load_scenario, make_command, parse_scenario)

DT = 1 / 60


def runner_for(mode="demo"):
    return TutorialRunner(load_scenario(), GameBoard.tutorial(), mode)


def drive(runner, seconds):
    """Run the tutorial like the controller does: the script gives the controls, the board plays them."""
    board = runner.board
    for _ in range(int(seconds / DT)):
        runner.update(DT)
        c = runner.controls
        board.player.move(c.move, DT, board.width, board.height)
        if c.aim is not None:
            board.player.aim(c.aim)
        if c.fire:
            board.fire()
        board.update(DT)
        if runner.finished:
            break


def ok(step_text="text"):
    return {"title": "t", "text": step_text}


# ---- the scenario file
def test_the_scenario_is_stored_in_a_file_and_can_be_read():
    assert os.path.isfile(DEFAULT_SCENARIO) and DEFAULT_SCENARIO.endswith(os.path.join("data", "tutorial.json"))
    scenario = load_scenario()
    assert len(scenario.steps) >= 8 and scenario.title and scenario.end_text
    assert len({s.title for s in scenario.steps}) == len(scenario.steps)


def test_every_step_of_the_file_teaches_something_checkable():
    for step in load_scenario().steps:
        assert step.text and step.goal in GOALS and all(isinstance(c, Instant) for c in step.setup)
    goals = {s.goal for s in load_scenario().steps}
    assert {"move", "aim", "kill", "weapon", "firing", "pickup", "continue"} <= goals


def test_the_file_covers_the_features_of_the_game():
    text = " ".join(s.text.lower() for s in load_scenario().steps)
    for word in ("move", "aim", "shoot", "weapon", "reward", "shield", "copies", "level", "extreme", "health"):
        assert word in text, word


def test_a_missing_file_gives_a_clear_error():
    with pytest.raises(ScenarioError):
        load_scenario(os.path.join(tempfile.gettempdir(), "no_such_tutorial_file.json"))


def test_a_file_that_is_not_json_gives_a_clear_error():
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        f.write("{ this is not json")
    try:
        with pytest.raises(ScenarioError):
            load_scenario(f.name)
    finally:
        os.remove(f.name)


def test_a_small_scenario_can_be_loaded_from_any_file():
    data = {"title": "Mini", "steps": [dict(ok(), goal="move", demo=[{"do": "move", "direction": "up", "seconds": 1}])]}
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        json.dump(data, f)
    try:
        scenario = load_scenario(f.name)
        assert scenario.title == "Mini" and isinstance(scenario.steps[0].demo[0], Move)
    finally:
        os.remove(f.name)


@pytest.mark.parametrize("bad", [
    [],                                                                 # not an object
    {},                                                                 # no steps
    {"steps": []},
    {"steps": [{"title": "only a title"}]},                             # no text
    {"steps": [dict(ok(), goal="fly")]},                                # unknown goal
    {"steps": [dict(ok(), demo=[{"do": "jump"}])]},                     # unknown command
    {"steps": [dict(ok(), demo=[{"seconds": 1}])]},                     # no 'do'
    {"steps": [dict(ok(), demo=[{"do": "move", "direction": "up"}])]},  # missing argument
    {"steps": [dict(ok(), demo=[{"do": "move", "direction": "north", "seconds": 1}])]},
    {"steps": [dict(ok(), demo=[{"do": "wait", "seconds": -1}])]},
    {"steps": [dict(ok(), setup=[{"do": "wait", "seconds": 1}])]},      # setup must be instant
    {"steps": [dict(ok(), lead="soon")]},
])
def test_a_wrong_scenario_is_refused_with_an_error(bad):
    with pytest.raises(ScenarioError):
        parse_scenario(bad)


# ---- the commands
def test_each_command_of_the_registry_is_a_command_class():
    assert {"wait", "move", "move_to", "aim", "aim_nearest", "shoot", "weapon", "firing", "monster", "reward"} <= set(COMMANDS)


def test_move_and_shoot_set_the_controls_during_their_time():
    runner = runner_for()
    move = make_command({"do": "move", "direction": "right", "seconds": 0.5}, "t")
    move.start(runner)
    assert move.update(0.3, runner) is False and runner.controls.move.x == 1
    assert move.update(0.3, runner) is True
    shoot = Shoot(0.2)
    shoot.start(runner)
    shoot.update(0.1, runner)
    assert runner.controls.fire is True


def test_move_to_walks_to_the_place_and_stops():
    runner = runner_for()
    board = runner.board
    command = MoveTo(0.75, 0.5)
    command.start(runner)
    for _ in range(300):
        runner.controls = Controls()
        if command.update(DT, runner):
            break
        board.player.move(runner.controls.move, DT, board.width, board.height)
    assert abs(board.player.pos.x - 600) < 8 and abs(board.player.pos.y - 300) < 8


def test_aim_and_aim_nearest():
    runner = runner_for()
    Aim(0.5, 0.0).run(runner)
    assert (runner.aim_point.x, runner.aim_point.y) == (400, 0)
    runner.board.place_monster("normal", (100, 100))
    runner.board.place_monster("normal", (700, 500))
    AimNearest().run(runner)
    runner.update(DT)
    assert (runner.controls.aim.x, runner.controls.aim.y) == (100, 100) or runner.controls.aim.distance_to(runner.board.player.pos) < 500


def test_the_commands_that_act_on_the_board():
    runner = runner_for()
    PlaceMonster("zombie", 0.5, 0.1, speed=0.5).run(runner)
    zombie = runner.board.monsters[-1]
    assert zombie.kind == "zombie" and abs(zombie.pos.y - 60) < 1e-6 and zombie.speed < 40
    PlaceReward("shield", 0.2, 0.2).run(runner)
    assert runner.board.rewards[-1].type == "shield"
    SelectWeapon(2).run(runner)
    SelectFiring(3).run(runner)
    assert runner.board.player.weapon_index == 2 and runner.board.player.firing_index == 3


def test_a_new_action_needs_only_a_new_command_class():
    class Heal(Instant):                                                # a brand new command
        def run(self, runner):
            runner.board.player.health = 100

    COMMANDS["heal"] = Heal
    try:
        scenario = parse_scenario({"steps": [dict(ok(), setup=[{"do": "heal"}])]})
        assert isinstance(scenario.steps[0].setup[0], Heal)
    finally:
        del COMMANDS["heal"]


# ---- the tutorial board
def test_the_tutorial_board_is_calm_and_counts_what_the_player_does():
    board = GameBoard.tutorial()
    assert board.monsters == [] and board.single_level and not board.waves
    for _ in range(60 * 30):
        board.update(DT)
    assert board.monsters == []                                         # nothing comes by itself
    board.player.aim((700, 300))
    board.fire()
    assert board.shots_fired == 1


def test_things_can_be_placed_by_name():
    board = GameBoard.tutorial()
    assert all(board.place_reward(name, (100, 100)) is not None
               for name in ("points", "health", "shield", "speed", "power", "copies"))
    assert board.place_monster("robot", (50, 50)) is None               # the forest has no robot
    assert board.place_monster("dragon", (50, 50)).kind == "dragon"


# ---- demo mode: the script plays by itself
def test_the_demo_plays_the_whole_scenario_by_itself():
    runner = runner_for("demo")
    board = runner.board
    visited = []
    for _ in range(60 * 200):
        runner.update(DT)
        c = runner.controls
        board.player.move(c.move, DT, board.width, board.height)
        board.player.aim(c.aim)
        if c.fire:
            board.fire()
        board.update(DT)
        if not visited or visited[-1] != runner.index:
            visited.append(runner.index)
            assert len(board.monsters) <= 1 and board.rewards.__len__() <= 3      # each step starts on a clean field
        if runner.finished:
            break
    assert runner.finished and visited == list(range(len(runner.scenario.steps) + 1))
    assert board.shots_fired > 20 and board.kills >= 1 and board.pickups >= 3 and board.player.is_alive


def test_enter_skips_a_step_in_the_demo():
    runner = runner_for("demo")
    runner.next_step()
    assert runner.index == 1 and runner.step.title == "Move"


def test_the_tutorial_never_lets_the_player_die():
    runner = runner_for("demo")
    runner.board.player.health = 5
    runner.update(DT)
    assert runner.board.player.health >= runner.SAFE_HEALTH


def test_when_it_is_over_the_script_stops_and_shows_the_end_text():
    runner = runner_for("demo")
    for _ in range(len(runner.scenario.steps)):
        runner.next_step()
    assert runner.finished and runner.caption == runner.scenario.end_text and runner.step is None
    runner.update(DT)
    assert runner.controls.fire is False and runner.controls.move.length() == 0
    runner.next_step()                                                  # nothing happens, no error
    assert runner.finished


# ---- practice mode: the same steps, the player does the actions
def perform(runner, goal):
    """What a player would do to reach each goal."""
    board = runner.board
    if goal == "move":
        board.player.pos.x += 120
    elif goal == "aim":
        board.player.aim((60, 60))
    elif goal == "shoot":
        for _ in range(3):
            board.player.update(1.0)
            board.fire()
    elif goal == "kill":
        for monster in list(board.monsters):
            monster.health.hp = 0
        board.update(0.01)
    elif goal == "weapon":
        board.player.select_weapon(1)
    elif goal == "firing":
        board.player.next_firing()
    elif goal == "pickup":
        board.player.pos.x, board.player.pos.y = board.rewards[0].pos.x, board.rewards[0].pos.y
        board.update(0.01)
    elif goal == "continue":
        runner.next_step()


def test_practice_waits_for_the_player_and_goes_on_when_the_action_is_done():
    runner = runner_for("practice")
    for step_number in range(len(runner.scenario.steps)):
        step = runner.step
        index = runner.index
        for _ in range(60 * 5):                                          # five seconds of doing nothing...
            runner.update(DT)
            runner.board.update(DT)
        assert runner.index == index and not runner.goal_reached or step.goal == "continue", step.title
        perform(runner, step.goal)
        for _ in range(int((runner.PRAISE_TIME + 1) / DT)):
            runner.update(DT)
            if runner.index != index:
                break
        assert runner.index != index, "the step '%s' did not finish after its goal" % step.title
    assert runner.finished


def test_practice_shows_well_done_before_the_next_step():
    runner = runner_for("practice")
    runner.next_step()                                                   # the 'Move' step
    perform(runner, "move")
    runner.update(DT)
    assert runner.goal_reached and runner.index == 1
    for _ in range(int((runner.PRAISE_TIME + 0.2) / DT)):
        runner.update(DT)
    assert runner.index == 2


def test_practice_does_not_move_the_player_by_itself():
    runner = runner_for("practice")
    runner.next_step()
    start = (runner.board.player.pos.x, runner.board.player.pos.y)
    drive(runner, 3)
    assert runner.controls.move.length() == 0 and not runner.controls.fire
    assert (runner.board.player.pos.x, runner.board.player.pos.y) == start


def test_switching_mode_restarts_the_step_without_duplicating_anything():
    runner = runner_for("demo")
    for _ in range(3):
        runner.next_step()                                               # the 'Shoot' step: one monster
    assert runner.step.title == "Shoot" and len(runner.board.monsters) == 1
    drive(runner, 2)
    runner.set_mode("practice")
    assert runner.mode == "practice" and runner.index == 3 and len(runner.board.monsters) == 1
    runner.set_mode("demo")
    assert len(runner.board.monsters) == 1 and runner.mode == "demo"
    with pytest.raises(ValueError):
        runner.set_mode("sleep")


def test_the_goals_compare_with_the_start_of_the_step():
    runner = runner_for("practice")
    board = runner.board
    start = runner.baseline
    assert not GOALS["move"](board, start) and not GOALS["shoot"](board, start) and not GOALS["kill"](board, start)
    board.player.pos.x += 100
    assert GOALS["move"](board, start)
