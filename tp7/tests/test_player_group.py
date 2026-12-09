"""Tests of the COMPOSITE pattern: the player and its copies (model only: no window needed)."""
import random

import pytest

from model.firing import default_firing_strategies
from model.game_board import GameBoard
from model.enemy_shot import EnemyShot
from model.monster_types import NormalMonster
from model.player import Player
from model.player_abilities import Invincibility, SpeedBoost, AttackBoost, grant
from model.player_group import PlayerGroup, with_copies, settle
from model.reward import CopyPickup, GoldCoin, PowerUp
from model.worlds import ForestWorld

STEP = GameBoard.LEVEL_SCORE_STEP


def make(x=400, y=300):
    player = Player((x, y))
    player.aim((700, y))
    return player


def group_of(count=3, x=400, y=300):
    return PlayerGroup(make(x, y), count)


# ---- one interface for a player alone and for a group
def test_a_player_alone_is_a_group_of_one():
    player = make()
    assert player.members() == [player] and player.copies_remaining == 0 and not player.is_copy


def test_the_group_has_a_leader_and_copies_around_it():
    group = group_of()
    members = group.members()
    assert len(members) == 4 and members[0] is group.leader
    assert all(m.is_copy for m in members[1:]) and not members[0].is_copy
    for copy in members[1:]:
        assert abs(copy.pos.distance_to(group.leader.pos) - PlayerGroup.COPY_DISTANCE) < 1e-6
    assert len({(round(m.pos.x), round(m.pos.y)) for m in members}) == 4        # nobody on top of another


def test_the_group_can_be_used_like_the_player_itself():
    group = group_of()
    group.score += 40                                   # reaches the leader
    group.health = 70
    assert group.leader.score == 40 and group.leader.health == 70 and group.score == 40
    assert group.pos is group.leader.pos and group.is_alive and group.weapon is group.leader.weapon


# ---- the group as a SINGLE player: the copies move and shoot together
def test_the_copies_move_together_with_the_leader():
    group = group_of()
    before = [(m.pos.x, m.pos.y) for m in group.members()]
    group.move((1, 0), 0.1, 800, 600)
    after = [(m.pos.x, m.pos.y) for m in group.members()]
    shift = after[0][0] - before[0][0]
    assert shift > 0
    for (x0, y0), (x1, y1) in zip(before, after):
        assert abs((x1 - x0) - shift) < 1e-9 and abs(y1 - y0) < 1e-9


def test_the_formation_stays_inside_the_arena():
    group = group_of(x=20, y=20)
    for _ in range(10):
        group.move((-1, -1), 0.1, 800, 600)
    assert all(0 <= m.pos.x <= 800 and 0 <= m.pos.y <= 600 for m in group.members())


def test_everyone_aims_at_the_same_target():
    group = group_of()
    group.aim((100, 500))
    assert all((m.aim_point.x, m.aim_point.y) == (100, 500) for m in group.members())


def test_the_group_shoots_one_bullet_per_member_from_their_own_places():
    group = group_of()
    bullets = group.shoot()
    assert len(bullets) == 4
    assert len({(round(b.pos.x), round(b.pos.y)) for b in bullets}) == 4
    assert sorted(b.damage for b in bullets) == [12.5, 12.5, 12.5, 25]          # copies hit half as hard


def test_the_whole_group_changes_weapon_and_firing_method_together():
    group = group_of()
    group.select_weapon(1)
    group.next_firing()
    for member in group.members():
        assert member.weapon.name == "Fire Staff" and member.firing.name == "Burst fire"
    group.set_firing(3)
    assert len(group.shoot()) == 4 * 12                  # circular fire: 12 bullets for each of the four


def test_a_burst_is_fired_by_every_member():
    group = group_of()
    group.set_firing(1)
    first = group.shoot()
    later = group.update(0.2)
    assert len(first) == 4 and len(later) == 8           # 3 bullets each: 1 now, 2 later


# ---- the group as INDIVIDUAL players
def test_damage_to_a_copy_hurts_only_that_copy():
    group = group_of()
    copy = group.members()[2]
    group.take_damage(20, copy)
    assert copy.health == PlayerGroup.COPY_HEALTH - 20 and group.leader.health == 100


def test_damage_without_a_target_goes_to_the_leader():
    group = group_of()
    group.take_damage(15)
    assert group.leader.health == 85 and all(c.health == PlayerGroup.COPY_HEALTH for c in group.copies)


def test_a_copy_that_dies_leaves_the_group():
    group = group_of()
    group.take_damage(999, group.copies[0])
    group.update(0.01)
    assert len(group.copies) == 2 and len(group.members()) == 3


def test_a_monster_touching_a_copy_hurts_the_copy():
    group = group_of()
    copy = group.copies[0]
    monster = NormalMonster(copy.pos)
    monster.attack_player(group)
    assert copy.health == PlayerGroup.COPY_HEALTH - monster.attack and group.leader.health == 100


def test_a_monster_still_hurts_a_player_alone():
    player = make()
    monster = NormalMonster(player.pos)
    monster.attack_player(player)
    assert player.health == 100 - monster.attack


# ---- one minute
def test_the_copies_leave_after_one_minute_and_the_player_is_alone_again():
    group = group_of()
    assert PlayerGroup.duration == 60.0
    group.update(59.0)
    assert len(group.copies) == 3 and 0 < group.copies_remaining <= 1.0
    group.update(2.0)
    assert group.copies == [] and group.copies_remaining == 0
    alone = settle(group)
    assert isinstance(alone, Player) and alone.members() == [alone]


def test_picking_the_reward_again_restarts_the_minute_and_brings_the_lost_copies_back():
    player = with_copies(make())
    player.update(50.0)
    player.take_damage(999, player.copies[1])
    player.update(0.01)
    assert len(player.members()) == 3
    player = with_copies(player)
    assert len(player.members()) == 4 and player.remaining == 60.0


# ---- the group and the temporary abilities (Decorator) work together
def test_abilities_wrap_the_group_and_protect_every_member():
    player = grant(with_copies(make()), Invincibility)
    copy = player.members()[1]
    player.take_damage(30, copy)
    player.take_damage(30)
    assert copy.health == PlayerGroup.COPY_HEALTH and player.health == 100


def test_the_attack_boost_applies_to_every_member():
    player = grant(with_copies(make()), AttackBoost)
    assert sorted(b.damage for b in player.shoot()) == [18.8, 18.8, 18.8, 37.5]     # (12.5 or 25) x 1.5


def test_the_speed_boost_moves_the_whole_formation():
    player = grant(with_copies(make()), SpeedBoost)
    start = [m.pos.x for m in player.members()]
    player.move((1, 0), 0.1, 800, 600)
    assert all(abs((m.pos.x - x) - 0.1 * 280 * SpeedBoost.FACTOR) < 1e-6 for m, x in zip(player.members(), start))


def test_copies_can_be_picked_up_while_an_ability_is_active_and_it_stays_outermost():
    player = grant(make(), Invincibility)
    player = with_copies(player)
    assert [a.kind for a in player.active_abilities()] == ["shield"] and len(player.members()) == 4
    player.update(61.0)                                   # copies (60 s) are over, the shield (60 s) too
    player = settle(player)
    assert isinstance(player, Player) and player.active_abilities() == []


def test_the_copies_end_before_the_ability_and_the_ability_stays():
    player = grant(with_copies(make()), Invincibility)
    player.inner.remaining = 0.5                          # the group runs out of time
    player.update(1.0)
    player = settle(player)
    assert [a.kind for a in player.active_abilities()] == ["shield"] and player.members() == [player.inner]


# ---- the reward
def test_the_copy_reward_makes_a_group():
    reward = CopyPickup((400, 300))
    assert isinstance(reward, PowerUp) and reward.type == "copies"
    assert len(reward.apply(make()).members()) == 4


def test_the_worlds_can_offer_the_copy_reward():
    world = ForestWorld(random.Random(1))
    kinds = {world.create_power_up((0, 0)).type for _ in range(200)}
    assert kinds == {"shield", "speed", "power", "copies"}


# ---- in the game
def test_the_board_makes_the_copies_when_the_reward_is_picked_up():
    board = GameBoard(rng=random.Random(1))
    board.monsters = []
    board.rewards = [CopyPickup(board.player.pos)]
    board.update(1 / 60)
    assert len(board.player.members()) == 4 and board.rewards == []


def test_a_copy_can_pick_up_a_reward_for_the_group():
    board = GameBoard(rng=random.Random(2))
    board.monsters = []
    board.player = with_copies(board.player)
    copy = board.player.members()[1]
    board.rewards = [GoldCoin(copy.pos)]
    board.update(1 / 60)
    assert board.player.score == 50 and board.rewards == []


def test_an_enemy_shot_hitting_a_copy_hurts_only_the_copy():
    board = GameBoard(rng=random.Random(3))
    board.monsters = []
    board.player = with_copies(board.player)
    copy = board.player.members()[1]
    board.enemy_shots = [EnemyShot(copy.pos, (0, 0))]
    board.update(1 / 60)
    assert copy.health < PlayerGroup.COPY_HEALTH and board.player.health == 100 and board.enemy_shots == []


def test_the_game_ends_when_the_leader_dies_even_with_copies_left():
    board = GameBoard(rng=random.Random(4))
    board.player = with_copies(board.player)
    board.player.health = 0
    board.update(1 / 60)
    assert board.game_over


def test_the_copies_disappear_after_a_minute_of_play():
    board = GameBoard(rng=random.Random(5))
    board.player = with_copies(board.player)
    for _ in range(61):
        board.monsters = []
        board.update(1.0)
    assert isinstance(board.player, Player) and board.player.members() == [board.player]


def test_the_copies_survive_a_level_up_but_not_a_new_game():
    board = GameBoard(rng=random.Random(6))
    board.player = with_copies(board.player)
    board.player.score = STEP
    board.update(1 / 60)
    assert board.level == 2 and len(board.player.members()) == 4
    board.reset()
    assert board.player.members() == [board.player]


def test_the_extreme_level_has_the_copies_too():
    board = GameBoard.extreme(rng=random.Random(7))
    board.rewards = [CopyPickup(board.player.pos)]
    board.update(1 / 60)
    assert len(board.player.members()) == 4


def test_a_long_game_with_copies():
    board = GameBoard(rng=random.Random(8))
    board.player = with_copies(board.player)
    for frame in range(60 * 30):
        if board.monsters:
            target = min(board.monsters, key=lambda m: m.pos.distance_to(board.player.pos))
            board.player.aim(target.pos)
            board.fire()
        board.player.health = max(board.player.health, 30)
        board.update(1 / 60)
    assert board.player.score > 0
