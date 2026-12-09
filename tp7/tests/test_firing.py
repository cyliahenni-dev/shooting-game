"""Tests of the STRATEGY pattern: the ways of shooting (model only: no window needed)."""
import math
import random

import pytest

from model.firing import (FiringStrategy, Shot, SingleShot, BurstFire, RapidFire, CircularFire,
                          default_firing_strategies)
from model.game_board import GameBoard
from model.player import Player
from model.weapons import AcornSling, FireStaff

STEP = GameBoard.LEVEL_SCORE_STEP


def player_aiming_right():
    player = Player((400, 300), [AcornSling(), FireStaff()])
    player.aim((700, 300))
    return player


def count_bullets(player, seconds, dt=1 / 60):
    """Hold the trigger for some seconds and count every bullet that leaves the gun."""
    total = 0
    for _ in range(int(seconds / dt)):
        total += len(player.shoot()) + len(player.update(dt))
    return total


def test_the_strategy_is_abstract():
    with pytest.raises(TypeError):
        FiringStrategy()


def test_there_are_four_ways_of_shooting_in_order():
    assert [s.name for s in default_firing_strategies()] == ["Single shot", "Burst fire", "Rapid fire", "Circular fire"]


def test_single_shot_fires_one_bullet_with_the_damage_of_the_weapon():
    player = player_aiming_right()
    bullets = player.shoot()
    assert len(bullets) == 1 and bullets[0].damage == 25 and bullets[0].weapon == "bullet"
    assert bullets[0].dir.x > 0.99 and abs(bullets[0].dir.y) < 1e-9


def test_the_trigger_waits_for_the_cooldown():
    player = player_aiming_right()
    assert len(player.shoot()) == 1
    assert player.shoot() == []                        # still reloading
    player.update(0.3)
    assert len(player.shoot()) == 1


def test_burst_fire_sends_three_bullets_one_after_the_other():
    player = player_aiming_right()
    player.next_firing()                               # burst fire
    assert player.firing.name == "Burst fire"
    first = player.shoot()
    assert len(first) == 1                             # the first bullet leaves at once...
    later = player.update(BurstFire.GAP + 0.001) + player.update(BurstFire.GAP + 0.001)
    assert len(later) == 2                             # ...the other two follow
    assert all(b.damage == 21.2 or b.damage == 21.3 for b in first + later)       # 85 % of 25
    assert player.update(1.0) == []                    # and nothing more


def test_burst_fire_then_waits_longer_than_a_single_shot():
    burst, single = BurstFire(), SingleShot()
    assert burst.cooldown(AcornSling()) > single.cooldown(AcornSling())


def test_rapid_fire_shoots_much_faster_with_weaker_bullets():
    single, rapid = player_aiming_right(), player_aiming_right()
    rapid.set_firing(2)
    assert rapid.firing.name == "Rapid fire"
    assert count_bullets(rapid, 2) > 2 * count_bullets(single, 2)
    fresh = player_aiming_right()
    fresh.set_firing(2)
    assert fresh.shoot()[0].damage == 12.5                                 # half of 25


def test_circular_fire_surrounds_the_player():
    player = player_aiming_right()
    player.set_firing(3)
    bullets = player.shoot()
    assert len(bullets) == CircularFire.BULLETS
    angles = sorted(round(math.degrees(math.atan2(b.dir.y, b.dir.x)) % 360) for b in bullets)
    assert angles == [i * 30 for i in range(12)]                           # every 30 degrees
    assert any(abs(b.dir.x - 1) < 1e-9 for b in bullets)                   # one of them goes where you aim
    assert {b.damage for b in bullets} == {15.0}                           # 60 % of 25


def test_the_key_goes_through_the_methods_and_comes_back_to_the_first():
    player = player_aiming_right()
    names = [player.firing.name]
    for _ in range(4):
        player.next_firing()
        names.append(player.firing.name)
    assert names == ["Single shot", "Burst fire", "Rapid fire", "Circular fire", "Single shot"]


def test_the_weapon_and_the_firing_method_combine_freely():
    player = player_aiming_right()
    player.set_firing(3)
    player.select_weapon(1)                            # the Fire Staff
    bullets = player.shoot()
    assert len(bullets) == 12 and {b.weapon for b in bullets} == {"fire"} and bullets[0].damage == 12.0
    assert player.firing.name == "Circular fire"       # changing weapon keeps the way of shooting


def test_a_new_firing_method_needs_no_change_in_the_player():
    class DoubleShot(FiringStrategy):                  # a brand new strategy
        name = "Double shot"

        def volley(self, aim):
            return [Shot(0.0, aim, 1.0), Shot(0.0, aim, 1.0)]

        def cooldown(self, weapon):
            return weapon.delay

    player = Player((400, 300), firing_modes=[DoubleShot()])
    player.aim((700, 300))
    assert len(player.shoot()) == 2 and player.firing.name == "Double shot"


def test_the_board_collects_the_bullets_of_every_method():
    board = GameBoard(rng=random.Random(1))
    board.player.aim((700, 300))
    board.fire()
    assert len(board.bullets) == 1
    board.player.set_firing(3)
    board.player.update(1.0)
    board.fire()
    assert len(board.bullets) == 1 + 12
    board.player.set_firing(1)
    board.player.update(1.0)
    before = len(board.bullets)
    board.fire()
    for _ in range(20):                                # the rest of the burst arrives by itself
        board.update(1 / 60)
    assert len(board.bullets) >= before + 1


def test_the_way_of_shooting_survives_a_level_up():
    board = GameBoard(rng=random.Random(2))
    board.player.set_firing(2)
    board.player.score = STEP
    board.update(1 / 60)
    assert board.level == 2 and board.player.firing.name == "Rapid fire"


@pytest.mark.parametrize("mode", [0, 1, 2, 3])
def test_a_long_game_with_each_method(mode):
    board = GameBoard(rng=random.Random(20 + mode))
    board.player.set_firing(mode)
    for frame in range(60 * 30):
        if board.monsters:
            target = min(board.monsters, key=lambda m: m.pos.distance_to(board.player.pos))
            board.player.aim(target.pos)
            board.fire()
        board.player.health = max(board.player.health, 30)
        board.update(1 / 60)
    assert board.player.score > 0
