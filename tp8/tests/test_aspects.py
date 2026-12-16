"""Tests of the AOP logging (model only: no window needed)."""
import contextlib
import logging
import os
import pathlib
import random
import subprocess
import sys
import tempfile

import pytest

from aspects import (Aspect, GameLoggingAspect, JoinPoint, PointcutError, WeaveError, Weaver, after_returning, around,
                     before, install_logging, make_logger)
from aspects.log_summary import format_summary, parse_line, summarize
from model.damage import WeaknessDamage
from model.game_board import GameBoard
from model.monster_types import FlyingMonster, NormalMonster
from model.player import Player
from model.player_abilities import Invincibility, grant
from model.player_group import with_copies
from model.reward import CopyPickup, GoldCoin, ShieldPickup

ROOT = pathlib.Path(__file__).resolve().parent.parent
STEP = GameBoard.LEVEL_SCORE_STEP


# ---------------------------------------------------------------- a toy to test the weaver
class Toy:
    def add(self, a, b):
        return a + b

    @staticmethod
    def helper():
        return 1


class BigToy(Toy):
    def add(self, a, b):
        return super().add(a, b) * 10


@contextlib.contextmanager
def woven(aspect, **options):
    weaver = Weaver(**options)
    weaver.weave(aspect)
    try:
        yield weaver
    finally:
        weaver.unweave()


class Recorder(Aspect):
    def __init__(self):
        self.calls = []

    @before(Toy, "add")
    def seen_before(self, jp):
        self.calls.append(("before", jp.args, jp.result))

    @after_returning(Toy, "add")
    def seen_after(self, jp):
        self.calls.append(("after", jp.args, jp.result))


def test_before_and_after_advice_see_the_call_and_change_nothing():
    aspect = Recorder()
    with woven(aspect):
        assert Toy().add(1, 2) == 3
    assert aspect.calls == [("before", (1, 2), None), ("after", (1, 2), 3)]


def test_around_advice_can_change_the_result_the_arguments_or_skip_the_method():
    class Changer(Aspect):
        mode = "double"

        @around(Toy, "add")
        def change(self, jp):
            if self.mode == "double":
                return jp.proceed() * 2
            if self.mode == "other arguments":
                return jp.proceed(5, 6)
            return "skipped"                                   # never proceeds

    aspect = Changer()
    with woven(aspect):
        assert Toy().add(1, 2) == 6
        aspect.mode = "other arguments"
        assert Toy().add(1, 2) == 11
        aspect.mode = "skip"
        assert Toy().add(1, 2) == "skipped"


def test_a_method_redefined_in_a_subclass_is_woven_when_asked():
    class Counter(Aspect):
        def __init__(self):
            self.results = []

        @after_returning(Toy, "add", subclasses=True)
        def count(self, jp):
            self.results.append(jp.result)

    aspect = Counter()
    with woven(aspect):
        assert BigToy().add(1, 2) == 30
    assert 30 in aspect.results                                # the override of the subclass was woven too


def test_without_the_subclasses_option_only_the_class_is_woven():
    aspect = Recorder()
    with woven(aspect):
        BigToy().add(1, 2)                                     # BigToy.add calls Toy.add through super()
        assert BigToy.__dict__["add"] is not Toy.__dict__["add"]
    assert [c[0] for c in aspect.calls] == ["before", "after"]          # once, by the base method


def test_an_advice_that_fails_never_breaks_the_method():
    class Broken(Aspect):
        @before(Toy, "add")
        def oops(self, jp):
            raise ValueError("bug in the advice")

        @around(Toy, "name_it")
        def oops_around(self, jp):
            raise ValueError("bug in the around advice")

    Toy.name_it = lambda self: "toy"
    try:
        with woven(Broken()) as weaver:
            assert Toy().add(1, 2) == 3 and Toy().name_it() == "toy"      # both methods still work
            assert [type(e) for _, e in weaver.errors] == [ValueError, ValueError]
        with pytest.raises(ValueError):
            with woven(Broken(), swallow_errors=False):
                Toy().add(1, 2)
    finally:
        del Toy.name_it


def test_unweave_puts_the_original_methods_back():
    original = Toy.__dict__["add"]
    with woven(Recorder()) as weaver:
        assert Toy.__dict__["add"] is not original and weaver.woven_count == 1
    assert Toy.__dict__["add"] is original and Toy().add(2, 2) == 4


def test_the_wrapper_keeps_the_name_of_the_method():
    with woven(Recorder()):
        assert Toy.add.__name__ == "add"


def test_an_aspect_cannot_be_woven_twice_by_the_same_weaver():
    weaver, aspect = Weaver(), Recorder()
    weaver.weave(aspect)
    try:
        with pytest.raises(WeaveError):
            weaver.weave(aspect)
    finally:
        weaver.unweave()


def test_a_pointcut_that_matches_nothing_is_an_error_and_nothing_is_changed():
    class Wrong(Aspect):
        @after_returning(Toy, "add")
        def fine(self, jp):
            pass

        @after_returning(Toy, "renamed_method")
        def lost(self, jp):
            pass

    original = Toy.__dict__["add"]
    with pytest.raises(PointcutError):
        Weaver().weave(Wrong())
    assert Toy.__dict__["add"] is original                     # all or nothing


def test_only_plain_methods_can_be_woven():
    class OnStatic(Aspect):
        @before(Toy, "helper")
        def nope(self, jp):
            pass

    with pytest.raises(PointcutError):
        Weaver().weave(OnStatic())


def test_a_join_point_gives_the_arguments_by_position_or_by_name():
    jp = JoinPoint(object(), "m", (1,), {"b": 2}, lambda t, *a, **k: None)
    assert jp.arg(0, "a") == 1 and jp.arg(1, "b") == 2 and jp.arg(2, "c", "none") == "none"


# --------------------------------------------------------------- the logging aspect on the game
class ListHandler(logging.Handler):
    def __init__(self):
        super().__init__()
        self.lines = []

    def emit(self, record):
        self.lines.append((record.event, record.getMessage()))


def capture():
    logger = logging.getLogger("test_game_%d" % random.randrange(10 ** 9))
    logger.setLevel(logging.INFO)
    logger.propagate = False
    handler = ListHandler()
    logger.addHandler(handler)
    return logger, handler


def play(seed, seconds=30, worlds=None):
    board = GameBoard(rng=random.Random(seed), worlds=worlds)
    for frame in range(60 * seconds):
        if board.monsters:
            target = min(board.monsters, key=lambda m: m.pos.distance_to(board.player.pos))
            board.player.aim(target.pos)
            board.fire()
        board.player.health = max(board.player.health, 30)
        board.update(1 / 60)
    return board


def result(board):
    return (board.player.score, board.kills, board.shots_fired, board.pickups, board.player.health, len(board.monsters))


def events(handler, name):
    return [message for event, message in handler.lines if event == name]


def test_the_aspect_weaves_into_the_real_methods():
    logger, handler = capture()
    with woven(GameLoggingAspect(logger)) as weaver:
        assert weaver.woven_count >= 8                         # every pointcut found its method
        play(1, seconds=5)
        assert weaver.errors == []


def test_the_events_of_a_game_are_logged_and_agree_with_the_game():
    logger, handler = capture()
    with woven(GameLoggingAspect(logger)):
        board = play(2, seconds=40)
    assert len(events(handler, "GAME_START")) == 1
    assert sum(int(m.split("bullets=")[1]) for m in events(handler, "SHOT")) == board.shots_fired > 0
    assert len(events(handler, "DEFEATED")) == board.kills > 0
    assert len(events(handler, "REWARD")) == board.pickups
    assert len(events(handler, "HIT")) >= len(events(handler, "DEFEATED"))
    names = [event for event, _ in handler.lines]
    assert names.index("HIT") < names.index("DEFEATED")        # a monster is hit before it is defeated


def test_logging_changes_nothing_in_the_game():
    plain = result(play(3, seconds=40))
    logger, _ = capture()
    with woven(GameLoggingAspect(logger)):
        with_logging = result(play(3, seconds=40))
    assert plain == with_logging


def test_a_hit_says_if_the_monster_resisted_or_was_weak():
    logger, handler = capture()
    with woven(GameLoggingAspect(logger)):
        FlyingMonster((0, 0)).take_hit("bullet", 25)
        NormalMonster((0, 0), damage_strategy=WeaknessDamage(["fire"])).take_hit("fire", 20)
        NormalMonster((0, 0)).take_hit("laser", 12)
    hits = events(handler, "HIT")
    assert "damage=12.5 (resisted)" in hits[0] and "damage=40 (weakness)" in hits[1] and hits[2].endswith("hp=38/50")


def test_a_monster_that_is_already_dead_is_not_hit_again_in_the_log():
    logger, handler = capture()
    monster = NormalMonster((0, 0))
    with woven(GameLoggingAspect(logger)):
        monster.take_hit("bullet", 999)
        monster.take_hit("bullet", 25)
    assert len(events(handler, "HIT")) == 1


def test_a_defeated_monster_is_logged_once_with_its_points():
    logger, handler = capture()
    with woven(GameLoggingAspect(logger)):
        board = GameBoard(rng=random.Random(4))
        board.monsters = []
        dead = NormalMonster((50, 50))
        dead.health.hp = 0
        board.monsters.append(dead)
        board.update(1 / 60)
        board.update(1 / 60)
    assert len(events(handler, "DEFEATED")) == 1 and "points=+10" in events(handler, "DEFEATED")[0]


def test_collected_rewards_and_power_ups_are_logged():
    logger, handler = capture()
    with woven(GameLoggingAspect(logger)):
        player = Player((400, 300))
        GoldCoin(player.pos).apply(player)
        ShieldPickup(player.pos).apply(player)
        CopyPickup(player.pos).apply(Player((400, 300)))
    rewards = events(handler, "REWARD")
    assert rewards == ["reward='Gold coin' points +50", "reward=Shield power-up shield", "reward=Copies power-up copies"]


def test_level_ups_and_game_over_are_logged_once():
    logger, handler = capture()
    with woven(GameLoggingAspect(logger)):
        board = GameBoard(rng=random.Random(5))
        board.player.score = STEP
        board.update(1 / 60)
        board.player.health = 0
        board.update(1 / 60)
        board.update(1 / 60)
    assert len(events(handler, "LEVEL_UP")) == 1 and "level=2" in events(handler, "LEVEL_UP")[0]
    assert len(events(handler, "GAME_OVER")) == 1


def test_the_player_hurt_is_logged_but_not_when_a_shield_stops_the_damage():
    logger, handler = capture()
    with woven(GameLoggingAspect(logger)):
        player = Player((400, 300))
        player.take_damage(10)
        shielded = grant(Player((400, 300)), Invincibility)
        shielded.take_damage(10)
        group = with_copies(Player((400, 300)))
        group.take_damage(5, group.copies[0])
    hurt = events(handler, "PLAYER_HURT")
    assert hurt == ["who=player damage=10 hp=90/100", "who=copy damage=5 hp=45/50"]


def test_every_kind_of_game_says_how_it_started():
    logger, handler = capture()
    with woven(GameLoggingAspect(logger)):
        GameBoard(rng=random.Random(6))
        GameBoard.extreme(rng=random.Random(6))
        GameBoard.tutorial()
    starts = events(handler, "GAME_START")
    assert [s.split()[0] for s in starts] == ["mode=campaign", "mode=single-level", "mode=tutorial"]


# --------------------------------------------------------------------- starting and stopping it
def test_install_logging_writes_the_log_file_and_unweaving_stops_it():
    with tempfile.TemporaryDirectory() as folder:
        weaver = install_logging(enabled=True, log_dir=folder)
        try:
            GameBoard(rng=random.Random(7))
            path = os.path.join(folder, "monster_defender.log")
            text = open(path, encoding="utf-8").read()
            assert "APP_START" in text and "GAME_START" in text and text.count("\n") == 2
        finally:
            weaver.unweave()
            for handler in list(logging.getLogger("monster_defender").handlers):
                logging.getLogger("monster_defender").removeHandler(handler)
                handler.close()
        assert not hasattr(GameBoard.reset, "__wrapped__")


def test_the_log_file_is_limited_in_size():
    with tempfile.TemporaryDirectory() as folder:
        logger = make_logger(folder)
        handler = logger.handlers[0]
        assert handler.maxBytes == 1_000_000 and handler.backupCount == 3
        handler.close()
        logger.removeHandler(handler)


def test_logging_can_be_switched_off():
    assert install_logging(enabled=False) is None
    assert not hasattr(GameBoard.reset, "__wrapped__") and not hasattr(GameBoard.fire, "__wrapped__")


# ------------------------------------------------------------- the game does not know about logging
def test_no_object_of_the_game_contains_logging():
    for folder in ("model", "view", "controller"):
        for path in sorted((ROOT / folder).glob("*.py")):
            text = path.read_text()
            for word in ("logging", "logger", "aspects", "import log"):
                assert word not in text, "%s mentions %s" % (path.name, word)


def test_the_only_wiring_is_in_main():
    text = (ROOT / "main.py").read_text()
    assert "from aspects import" in text and text.count("install_logging()") == 1


# --------------------------------------------------------------------------------- the summary
def test_the_summary_counts_what_the_log_says():
    logger, handler = capture()
    with woven(GameLoggingAspect(logger)):
        board = play(8, seconds=40)
    lines = ["2026-12-11 10:00:00 | %-11s | %s" % (event, message) for event, message in handler.lines]
    summary = summarize(lines)
    assert summary["events"]["DEFEATED"] == board.kills and summary["bullets"] == board.shots_fired
    assert summary["events"]["REWARD"] == board.pickups and summary["events"]["GAME_START"] == 1
    assert sum(summary["kills"].values()) == board.kills and 0 < summary["accuracy"] <= 1
    text = format_summary(summary)
    assert "Monsters defeated" in text and "Rewards collected" in text


def test_a_line_of_the_log_is_read_back_with_its_quoted_names():
    stamp, event, fields, _ = parse_line(
        "2026-12-11 10:00:00 | HIT         | monster='Grave Golem' weapon=bullet damage=12.5 (resisted) hp=157.5/170")
    assert event == "HIT" and fields["monster"] == "Grave Golem" and fields["damage"] == "12.5"
    assert parse_line("not a log line") is None


def test_reading_a_log_does_not_need_the_game_or_pygame():
    code = ("import sys; import aspects.log_summary, aspects.weaver; "
            "assert 'pygame' not in sys.modules and 'model' not in sys.modules, sorted(sys.modules)")
    done = subprocess.run([sys.executable, "-c", code], cwd=str(ROOT), capture_output=True, text=True)
    assert done.returncode == 0, done.stderr


def test_the_names_of_the_package_still_import_the_usual_way():
    from aspects import PointcutError as A, install_logging as B, Weaver as C
    import aspects.weaver, aspects.game_logging
    assert A is aspects.weaver.PointcutError and C is aspects.weaver.Weaver and B is aspects.game_logging.install_logging
    with pytest.raises(AttributeError):
        import aspects
        aspects.does_not_exist
