"""The levels of the game.

The CAMPAIGN is Forest, Desert and Space, one after the other (worlds written by hand,
Abstract Factory, worlds.py). The Extreme level is NOT part of it: it is a complex level
assembled by a Builder (level_builder.py) and it is played alone.
Both kinds are a World: the game board plays them all the same way."""
from model.level_builder import LevelDirector, ExtremeLevelBuilder
from model.level_files import DEFAULT_LEVELS_DIR, discover_levels
from model.worlds import ForestWorld, DesertWorld, SpaceWorld


def default_worlds(rng):
    """The levels of the campaign, in order."""
    return [ForestWorld(rng), DesertWorld(rng), SpaceWorld(rng)]


def campaign_worlds(rng, folder=DEFAULT_LEVELS_DIR):
    """The three built-in worlds, then every level described by a file in data/levels/.
    Returns (worlds, problems): a file with a mistake is skipped and reported."""
    found, problems = discover_levels(rng, folder)
    return default_worlds(rng) + found, problems


def extreme_level(rng):
    """The Extreme level, built step by step by its builder."""
    return LevelDirector(ExtremeLevelBuilder(rng)).construct()
