"""Tests of the DECORATOR pattern: temporary player abilities (model only: no window needed)."""
import random

import pytest

from model.game_board import GameBoard
from model.monster_types import NormalMonster
from model.player import Player
from model.player_abilities import (PlayerDecorator, Invincibility, SpeedBoost, AttackBoost, grant, strip_expired)
from model.reward import ShieldPickup, SpeedPickup, PowerPickup, GoldCoin, PowerUp

STEP = GameBoard.LEVEL_SCORE_STEP


def make():
    player = Player((400, 300))
    player.aim((700, 300))
    return player


def test_a_decorator_is_transparent():
    player = make()
    wrapped = Invincibility(player)
    assert wrapped.pos is player.pos and wrapped.radius == player.radius and wrapped.is_alive
    assert wrapped.weapon is player.weapon and wrapped.firing.name == "Single shot"
    wrapped.score += 40                                 # a change through the wrapper reaches the player
    wrapped.health = 70
    assert player.score == 40 and player.health == 70
    wrapped.next_firing()
    assert player.firing.name == "Burst fire"


def test_the_plain_player_has_no_ability():
    assert make().active_abilities() == []


def test_invincibility_blocks_every_damage_for_one_minute():
    player = grant(make(), Invincibility)
    assert Invincibility.duration == 60.0 and player.remaining == 60.0
    player.take_damage(50)
    assert player.health == 100
    player.update(59.0)
    player.take_damage(50)
    assert player.health == 100                          # still protected after 59 seconds
    player.update(2.0)
    player = strip_expired(player)
    assert not isinstance(player, PlayerDecorator)
    player.take_damage(30)
    assert player.health == 70                           # the protection is over


def test_speed_boost_makes_the_player_faster_then_normal_again():
    plain, fast = make(), grant(make(), SpeedBoost)
    plain.move((1, 0), 0.1, 800, 600)
    fast.move((1, 0), 0.1, 800, 600)
    gain = (fast.pos.x - 400) / (plain.pos.x - 400)
    assert abs(gain - SpeedBoost.FACTOR) < 1e-9
    fast.update(31.0)
    fast = strip_expired(fast)
    before = fast.pos.x
    fast.move((1, 0), 0.1, 800, 600)
    assert abs((fast.pos.x - before) - (plain.pos.x - 400)) < 1e-9


def test_attack_boost_raises_the_damage_of_every_bullet():
    strong = grant(make(), AttackBoost)
    assert strong.shoot()[0].damage == 37.5              # 25 x 1.5
    ring = make()
    ring.set_firing(3)
    ring = grant(ring, AttackBoost)
    assert {b.damage for b in ring.shoot()} == {22.5}    # circular: 15 x 1.5, for the 12 bullets
    burst = make()
    burst.set_firing(1)
    burst = grant(burst, AttackBoost)
    first = burst.shoot()
    later = burst.update(0.2)                            # the rest of the burst is boosted too
    assert {b.damage for b in first + later} == {31.8}   # 21.2 x 1.5


def test_abilities_stack_and_each_one_ends_by_itself():
    player = make()
    for ability in (Invincibility, SpeedBoost, AttackBoost):
        player = grant(player, ability)
    assert {a.kind for a in player.active_abilities()} == {"shield", "speed", "power"}
    player.take_damage(40)
    assert player.health == 100 and player.shoot()[0].damage == 37.5       # all three work at once
    player.update(31.0)                                  # speed and power (30 s) are over, the shield (60 s) is not
    player = strip_expired(player)
    assert [a.kind for a in player.active_abilities()] == ["shield"]
    player.update(1.0)
    assert player.shoot()[0].damage == 25                # no more attack bonus
    player.take_damage(40)
    assert player.health == 100                          # but still invincible
    player.update(30.0)
    assert strip_expired(player).active_abilities() == []


def test_an_ability_in_the_middle_can_end_first():
    player = grant(grant(grant(make(), SpeedBoost), Invincibility), AttackBoost)   # shield is in the middle
    player.update(1.0)
    player.inner.inner.remaining = 0                     # the speed boost (innermost) runs out
    player = strip_expired(player)
    assert sorted(a.kind for a in player.active_abilities()) == ["power", "shield"]


def test_picking_the_same_ability_again_restarts_its_time_without_a_second_copy():
    player = grant(make(), Invincibility)
    player.update(50.0)
    player = grant(player, Invincibility)
    assert player.remaining == 60.0 and len(player.active_abilities()) == 1


def test_a_new_ability_needs_no_change_in_the_player_or_the_board():
    class Regeneration(PlayerDecorator):                 # a brand new ability
        kind, name, duration = "regen", "Regeneration", 10.0

        def update(self, dt):
            self.inner.heal(5 * dt)
            return super().update(dt)

    player = make()
    player.health = 50
    player = grant(player, Regeneration)
    player.update(2.0)
    assert player.health == 60 and player.active_abilities()[0].name == "Regeneration"


@pytest.mark.parametrize("pickup,kind", [(ShieldPickup, "shield"), (SpeedPickup, "speed"), (PowerPickup, "power")])
def test_a_power_up_reward_wraps_the_player(pickup, kind):
    reward = pickup((400, 300))
    assert isinstance(reward, PowerUp) and reward.type == kind and reward.radius > 9
    player = reward.apply(make())
    assert [a.kind for a in player.active_abilities()] == [kind]


def test_the_usual_rewards_still_work():
    player = make()
    assert GoldCoin((0, 0)).apply(player) is player and player.score == 50


def test_the_board_gives_the_ability_when_the_player_picks_the_reward_up():
    board = GameBoard(rng=random.Random(1))
    board.monsters = []
    board.rewards = [ShieldPickup(board.player.pos)]
    board.update(1 / 60)
    assert [a.kind for a in board.player.active_abilities()] == ["shield"] and board.rewards == []
    monster = NormalMonster(board.player.pos)
    monster.target = board.player
    board.monsters = [monster]
    for _ in range(120):                                 # a monster on top of the player for two seconds
        board.update(1 / 60)
    assert board.player.health == 100                    # not a scratch


def test_the_board_removes_the_abilities_when_their_time_is_over():
    board = GameBoard(rng=random.Random(2))
    board.monsters = []
    board.rewards = [ShieldPickup(board.player.pos), SpeedPickup(board.player.pos)]
    board.update(1 / 60)
    assert len(board.player.active_abilities()) == 2
    for _ in range(31):                                  # 31 seconds: the speed boost (30 s) ends
        board.monsters = []
        board.update(1.0)
    assert [a.kind for a in board.player.active_abilities()] == ["shield"]
    for _ in range(30):
        board.monsters = []
        board.update(1.0)
    assert board.player.active_abilities() == [] and isinstance(board.player, Player)


def test_dead_monsters_can_drop_a_power_up():
    board = GameBoard(rng=random.Random(3))
    board.POWER_UP_CHANCE = 1.0
    board.LEVEL_SCORE_STEP = 10 ** 9
    for _ in range(30):
        dead = NormalMonster((50, 50))
        dead.health.hp = 0
        board.monsters.append(dead)
        board.update(0.01)
    assert any(isinstance(r, PowerUp) for r in board.rewards)
    assert {type(r).__name__ for r in board.rewards if isinstance(r, PowerUp)} <= {"ShieldPickup", "SpeedPickup", "PowerPickup", "CopyPickup"}


def test_the_abilities_survive_a_level_up_but_not_a_new_game():
    board = GameBoard(rng=random.Random(4))
    board.player = grant(board.player, Invincibility)
    board.player.score = STEP
    board.update(1 / 60)
    assert board.level == 2 and [a.kind for a in board.player.active_abilities()] == ["shield"]
    board.reset()
    assert board.player.active_abilities() == []


def test_the_extreme_level_has_the_abilities_too():
    board = GameBoard.extreme(rng=random.Random(5))
    board.rewards = [PowerPickup(board.player.pos)]
    board.update(1 / 60)
    assert [a.kind for a in board.player.active_abilities()] == ["power"]


@pytest.mark.parametrize("ability", [Invincibility, SpeedBoost, AttackBoost])
def test_a_long_game_with_each_ability(ability):
    board = GameBoard(rng=random.Random(30))
    board.player = grant(board.player, ability)
    for frame in range(60 * 30):
        if board.monsters:
            target = min(board.monsters, key=lambda m: m.pos.distance_to(board.player.pos))
            board.player.aim(target.pos)
            board.fire()
        board.player.health = max(board.player.health, 30)
        board.update(1 / 60)
    assert board.player.score > 0
