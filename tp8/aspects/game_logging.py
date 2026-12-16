"""The LOGGING ASPECT: records what happens in the game without a single logging line in the game.

Join points (all of them existing methods, never edited):
  GameBoard.reset                 GAME_START    a new game, or a restart
  GameBoard.fire                  SHOT          the player shoots
  Monster.take_hit                HIT           a monster is hit
  GameBoard._remove_dead_monsters DEFEATED      a monster is defeated
  Reward.apply (and subclasses)   REWARD        a reward is collected (a power-up is a reward)
  GameBoard.update                LEVEL_UP, GAME_OVER
  Player.take_damage              PLAYER_HURT
install_logging() weaves the aspect when the game starts: see main.py."""
import logging
import os
from logging.handlers import RotatingFileHandler

from aspects.weaver import Aspect, Weaver, after_returning, around
from model.game_board import GameBoard
from model.monster import Monster
from model.player import Player
from model.reward import Reward

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_LOG_DIR = os.path.join(PROJECT_ROOT, "logs")
LOG_NAME = "monster_defender.log"


def q(value):
    """A value for the log: names with spaces are put between quotes."""
    text = str(value)
    return "'%s'" % text if " " in text else text


class GameLoggingAspect(Aspect):
    def __init__(self, logger):
        self.logger = logger

    def log(self, event, message):
        self.logger.info(message, extra={"event": event})

    @after_returning(GameBoard, "reset")
    def game_start(self, jp):
        board = jp.target
        mode = "tutorial" if not board.waves else ("single-level" if board.single_level else "campaign")
        self.log("GAME_START", "mode=%s world=%s level=%d weapon=%s"
                 % (mode, q(board.world.title), board.level, q(board.player.weapon.name)))

    @around(GameBoard, "fire")
    def shot(self, jp):
        board = jp.target
        before = board.shots_fired
        result = jp.proceed()
        fired = board.shots_fired - before
        if fired:
            self.log("SHOT", "weapon=%s method=%s bullets=%d"
                     % (q(board.player.weapon.name), q(board.player.firing.name), fired))
        return result

    @around(Monster, "take_hit")
    def hit(self, jp):
        monster = jp.target
        was_dead = monster.is_dead
        dealt = jp.proceed()
        if not was_dead:                                   # a monster already dead is not 'hit' again
            weapon, base = jp.arg(0, "weapon"), jp.arg(1, "base_damage", dealt)
            effect = " (resisted)" if dealt < base else " (weakness)" if dealt > base else ""
            self.log("HIT", "monster=%s weapon=%s damage=%g%s hp=%g/%g"
                     % (q(monster.name), weapon, dealt, effect, monster.health.hp, monster.health.max_hp))
        return dealt

    @around(GameBoard, "_remove_dead_monsters")
    def defeated(self, jp):
        board = jp.target
        dead = [monster for monster in board.monsters if monster.is_dead]
        result = jp.proceed()
        for monster in dead:
            self.log("DEFEATED", "monster=%s points=+%g score=%d" % (q(monster.name), monster.score_value, board.player.score))
        return result

    @after_returning(Reward, "apply", subclasses=True)
    def reward(self, jp):
        reward = jp.target
        if reward.type in (Reward.POINTS, Reward.HEALTH):
            detail = "%s +%g" % (reward.type, reward.value)
        else:
            detail = "power-up %s" % reward.type
        self.log("REWARD", "reward=%s %s" % (q(reward.name), detail))

    @around(GameBoard, "update")
    def progress(self, jp):
        board = jp.target
        level, was_over = board.level, board.game_over
        result = jp.proceed()
        if board.level > level:
            self.log("LEVEL_UP", "level=%d world=%s score=%d" % (board.level, q(board.world.title), board.player.score))
        if board.game_over and not was_over:
            self.log("GAME_OVER", "score=%d level=%d" % (board.player.score, board.level))
        return result

    @around(Player, "take_damage")
    def player_hurt(self, jp):
        player = jp.target
        before = player.health
        result = jp.proceed()
        lost = before - player.health
        if lost > 0:                                       # a shield stops the damage before it gets here
            self.log("PLAYER_HURT", "who=%s damage=%g hp=%g/%g"
                     % ("copy" if player.is_copy else "player", lost, player.health, player.max_health))
        return result


def make_logger(log_dir=None, console=False):
    """A logger that writes to logs/monster_defender.log (1 MB per file, 3 old files kept)."""
    log_dir = log_dir or DEFAULT_LOG_DIR
    os.makedirs(log_dir, exist_ok=True)
    logger = logging.getLogger("monster_defender")
    logger.setLevel(logging.INFO)
    logger.propagate = False
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()
    formatter = logging.Formatter("%(asctime)s | %(event)-11s | %(message)s", "%Y-%m-%d %H:%M:%S")
    handlers = [RotatingFileHandler(os.path.join(log_dir, LOG_NAME), maxBytes=1_000_000, backupCount=3, encoding="utf-8")]
    if console:
        handlers.append(logging.StreamHandler())
    for handler in handlers:
        handler.setFormatter(formatter)
        logger.addHandler(handler)
    return logger


def install_logging(enabled=None, log_dir=None, console=False):
    """Weave the logging aspect into the game. Returns the Weaver (call unweave() to remove the
    logging), or None when logging is switched off (LOGGING = False in settings.py)."""
    if enabled is None:
        import settings
        enabled = getattr(settings, "LOGGING", True)
    if not enabled:
        return None
    aspect = GameLoggingAspect(make_logger(log_dir, console))
    weaver = Weaver()
    weaver.weave(aspect)                                  # raises PointcutError if a method was renamed
    aspect.log("APP_START", "logging woven into %d methods" % weaver.woven_count)
    weaver.aspect = aspect
    return weaver
