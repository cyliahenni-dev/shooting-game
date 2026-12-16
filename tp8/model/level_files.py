"""LEVELS FROM FILES: a new level is a JSON file in data/levels/. No code has to change.

  level file  -->  FileLevelBuilder (a concrete LevelBuilder, see level_builder.py)
              -->  LevelDirector runs the usual steps  -->  Level (a World the board can play)

The file describes the components of the level: its background (the theme), its monsters (new types
defined in the file, the waves and the monsters placed at the start), its weapons, its rewards, and
their positions.
Positions are fractions of the arena (0.5, 0.1 = middle, near the top).
A file with a mistake is skipped and the mistake is reported: it never stops the game."""
import json
import os
import re
from functools import partial

from model.damage import DamageStrategy
from model.level_builder import LevelBuilder, LevelDirector
from model.monster_factory import (MonsterFactory, NormalFactory, FastFactory, FlyingFactory, StrongFactory,
                                   ImmobileFactory, ZombieFactory, DragonFactory, RobotFactory)
from model.reward import Reward
from model.weapons import Weapon

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_LEVELS_DIR = os.path.join(PROJECT_ROOT, "data", "levels")

MONSTER_FACTORIES = {factory.name: factory for factory in (
    NormalFactory, FastFactory, FlyingFactory, StrongFactory, ImmobileFactory,
    ZombieFactory, DragonFactory, RobotFactory)}
DAMAGE_TYPES = ("bullet", "fire", "laser")
REWARD_KINDS = (Reward.POINTS, Reward.HEALTH)
MAX_WEAPONS = 3                                          # the keys 1, 2 and 3
SHOOTERS = ("immobile", "dragon", "robot")               # the monsters that shoot: only they have a shoot_delay
NAME_PATTERN = re.compile(r"[a-z][a-z0-9_]*$")


class LevelFileError(Exception):
    """The file does not describe a valid level."""


# ---------------------------------------------------------------- components made from data
class ConfiguredWeapon(Weapon):
    """A weapon whose name and numbers come from a level file."""

    def __init__(self, name, damage_type, damage, delay):
        self.name, self.damage_type, self.damage, self.delay = name, damage_type, damage, delay


class ConfiguredReward(Reward):
    """A reward whose name, kind (points or health) and value come from a level file."""

    def __init__(self, pos, name, kind, value):
        super().__init__(pos, kind)
        self.name, self.value = name, value


class ConfiguredDamage(DamageStrategy):
    """Resistances and weaknesses of a monster defined in a level file."""

    def __init__(self, resists, weak_to):
        self.resists, self.weak_to = list(resists), list(weak_to)

    def compute(self, weapon, base_damage):
        if weapon in self.weak_to:
            return base_damage * 2
        if weapon in self.resists:
            return base_damage * 0.5
        return base_damage

    def describe(self):
        return "resists %s, weak to %s" % (", ".join(self.resists) or "nothing", ", ".join(self.weak_to) or "nothing")


class ConfiguredFactory(MonsterFactory):
    """The factory of a monster type defined in a level file."""

    def __init__(self, name, monster_class):
        self.name, self.monster_class = name, monster_class

    def create_monster(self, width, height, rng, avoid=None):
        return self.monster_class.spawn(width, height, rng, avoid)


# ------------------------------------------------------------------- reading the data
def _get(spec, key, where, types, description, default=None, required=True):
    if not isinstance(spec, dict):
        raise LevelFileError("%s must be an object { ... }" % where)
    if key not in spec:
        if required:
            raise LevelFileError("%s: '%s' is missing" % (where, key))
        return default
    value = spec[key]
    if isinstance(value, bool) or not isinstance(value, types):
        raise LevelFileError("%s: '%s' must be %s" % (where, key, description))
    return value


def _text(spec, key, where):
    value = _get(spec, key, where, str, "a text")
    if not value.strip():
        raise LevelFileError("%s: '%s' must not be empty" % (where, key))
    return value.strip()


def _number(spec, key, where, low, high, default=None):
    value = _get(spec, key, where, (int, float), "a number", default=default, required=default is None)
    if not low <= value <= high:
        raise LevelFileError("%s: '%s' must be between %s and %s (it is %s)" % (where, key, low, high, value))
    return value


def _list(spec, key, where, default=None):
    return _get(spec, key, where, list, "a list [ ... ]", default=default, required=default is None)


def _resolve(name, custom, where):
    """The factory of a monster type: one defined in the file, or a built-in one."""
    if name in custom:
        return custom[name]
    if name not in MONSTER_FACTORIES:
        raise LevelFileError("%s: unknown monster type '%s' (choose from: %s)"
                             % (where, name, ", ".join(sorted(set(MONSTER_FACTORIES) | set(custom)))))
    return MONSTER_FACTORIES[name]()


def _damage_list(spec, key, where):
    values = _list(spec, key, where, default=[])
    for value in values:
        if value not in DAMAGE_TYPES:
            raise LevelFileError("%s: '%s' can only contain: %s" % (where, key, ", ".join(DAMAGE_TYPES)))
    return values


def _define_monster(spec, where):
    """A new type of monster made from a built-in one ('like') with other numbers and rules."""
    if not isinstance(spec, dict):
        raise LevelFileError("%s must be an object { ... }" % where)
    name = _text(spec, "name", where)
    if not NAME_PATTERN.match(name):
        raise LevelFileError("%s: 'name' must be lowercase letters, digits and _ (for example 'grave_golem')" % where)
    if name in MONSTER_FACTORIES:
        raise LevelFileError("%s: '%s' is already a built-in monster, choose another name" % (where, name))
    like = _text(spec, "like", where)
    if like not in MONSTER_FACTORIES:
        raise LevelFileError("%s: 'like' must be one of: %s" % (where, ", ".join(sorted(MONSTER_FACTORIES))))
    base = MONSTER_FACTORIES[like].monster_class
    sprite = _text(spec, "sprite", where) if "sprite" in spec else base.kind          # the name of its picture
    if not NAME_PATTERN.match(sprite):
        raise LevelFileError("%s: 'sprite' must be lowercase letters, digits and _" % where)
    attrs = {"name": name.replace("_", " ").title(), "kind": sprite}
    for key, attr, low, high in (("health", "base_health", 1, 5000), ("speed", "base_speed", 0, 600),
                                 ("attack", "base_attack", 0, 200), ("radius", "base_radius", 6, 60),
                                 ("score", "score_value", 1, 1000)):
        if key in spec:
            attrs[attr] = _number(spec, key, where, low, high)
    if "max_alive" in spec:
        attrs["max_alive"] = _number(spec, "max_alive", where, 1, 50)
    if "shoot_delay" in spec:
        if like not in SHOOTERS:
            raise LevelFileError("%s: 'shoot_delay' only works for monsters that shoot (%s)"
                                 % (where, ", ".join(SHOOTERS)))
        attrs["SHOOT_DELAY"] = _number(spec, "shoot_delay", where, 0.3, 10)
    if "resists" in spec or "weak_to" in spec:             # the file's rules replace the ones of the built-in monster
        resists, weak_to = _damage_list(spec, "resists", where), _damage_list(spec, "weak_to", where)

        def __init__(self, pos, **kwargs):
            kwargs.setdefault("damage_strategy", ConfiguredDamage(resists, weak_to))
            base.__init__(self, pos, **kwargs)
        attrs["__init__"] = __init__
    monster_class = type(base)("File" + name.title().replace("_", ""), (base,), attrs)
    return name, ConfiguredFactory(name, monster_class)


class FileLevelBuilder(LevelBuilder):
    """Builds a level from the data of a level file, one step after the other."""

    def __init__(self, rng, data, source="level"):
        self.data, self.source = data, source
        super().__init__(rng)

    def build_background(self):
        self.set_background(_text(self.data, "theme", self.source), _text(self.data, "title", self.source))

    def build_monsters(self):
        section = _get(self.data, "monsters", self.source, dict, "an object { ... }")
        custom = {}                                    # the monster types defined in this file
        for i, spec in enumerate(_list(section, "types", self.source + ": monsters", default=[])):
            at = "%s: monsters.types[%d]" % (self.source, i)
            name, factory = _define_monster(spec, at)
            if name in custom:
                raise LevelFileError("%s: the monster '%s' is defined twice" % (at, name))
            custom[name] = factory
        where = self.source + ": monsters.waves"
        waves = _list(section, "waves", self.source + ": monsters")
        if not waves:
            raise LevelFileError("%s: needs at least one monster type" % where)
        can_always_spawn = False
        for i, wave in enumerate(waves):
            at = "%s[%d]" % (where, i)
            factory = _resolve(_text(wave, "type", at) if isinstance(wave, dict) else "", custom, at)
            weight = _number(wave, "weight", at, 1, 20, default=1)
            begin = _number(wave, "from", at, 0, 100000, default=0)
            self.add_monster_type(factory, weight, begin)
            if begin == 0 and factory.monster_class.max_alive is None:
                can_always_spawn = True
        if not can_always_spawn:                       # the spawner always needs a monster it may create
            raise LevelFileError("%s: needs a monster type with 'from': 0 and no limit "
                                 "(normal, fast, flying, strong or zombie)" % where)
        for i, spec in enumerate(_list(section, "placed", self.source + ": monsters", default=[])):
            at = "%s: monsters.placed[%d]" % (self.source, i)
            factory = _resolve(_text(spec, "type", at) if isinstance(spec, dict) else "", custom, at)
            self.place_monster(factory, _number(spec, "x", at, 0, 1), _number(spec, "y", at, 0, 1))
        self.set_pace(_number(self.data, "pace", self.source, 0.2, 3.0, default=1.0))

    def build_weapons(self):
        weapons = _list(self.data, "weapons", self.source)
        if not 1 <= len(weapons) <= MAX_WEAPONS:
            raise LevelFileError("%s: 'weapons' needs between 1 and %d weapons" % (self.source, MAX_WEAPONS))
        for i, spec in enumerate(weapons):
            at = "%s: weapons[%d]" % (self.source, i)
            kind = _text(spec, "type", at) if isinstance(spec, dict) else ""
            if kind not in DAMAGE_TYPES:
                raise LevelFileError("%s: 'type' must be one of: %s" % (at, ", ".join(DAMAGE_TYPES)))
            self.add_weapon(partial(ConfiguredWeapon, _text(spec, "name", at), kind,
                                    _number(spec, "damage", at, 1, 500), _number(spec, "delay", at, 0.03, 5)))

    def build_rewards(self):
        section = _get(self.data, "rewards", self.source, dict, "an object { ... }")
        at_section = self.source + ": rewards"
        types = _list(section, "types", at_section)
        if not types:
            raise LevelFileError("%s: needs at least one reward type" % at_section)
        made = {}
        for i, spec in enumerate(types):
            at = "%s.types[%d]" % (at_section, i)
            name = _text(spec, "name", at) if isinstance(spec, dict) else ""
            kind = _text(spec, "type", at) if isinstance(spec, dict) else ""
            if kind not in REWARD_KINDS:
                raise LevelFileError("%s: 'type' must be one of: %s" % (at, ", ".join(REWARD_KINDS)))
            if name in made:
                raise LevelFileError("%s: the reward '%s' is defined twice" % (at, name))
            made[name] = partial(ConfiguredReward, name=name, kind=kind, value=_number(spec, "value", at, 1, 1000))
            self.add_reward_type(made[name])
        for i, spec in enumerate(_list(section, "placed", at_section, default=[])):
            at = "%s.placed[%d]" % (at_section, i)
            ref = _text(spec, "reward", at) if isinstance(spec, dict) else ""
            if ref not in made:
                raise LevelFileError("%s: unknown reward '%s' (defined in 'types': %s)"
                                     % (at, ref, ", ".join(made) or "none"))
            self.place_reward(made[ref], _number(spec, "x", at, 0, 1), _number(spec, "y", at, 0, 1))


# ------------------------------------------------------------------ reading the files
def load_level_file(path, rng):
    """Read one level file and build the level. Raises LevelFileError if it is not valid."""
    name = os.path.basename(path)
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except json.JSONDecodeError as error:
        raise LevelFileError("%s: not valid JSON (%s)" % (name, error))
    except OSError as error:
        raise LevelFileError("%s: cannot be read (%s)" % (name, error))
    if not isinstance(data, dict):
        raise LevelFileError("%s: the file must contain one object { ... }" % name)
    return LevelDirector(FileLevelBuilder(rng, data, name)).construct()


def discover_levels(rng, folder=DEFAULT_LEVELS_DIR):
    """Every level file of the folder, in the order of the file names: (levels, problems).
    The files whose name starts with '_' (a template, for example) are ignored."""
    levels, problems = [], []
    if not os.path.isdir(folder):
        return levels, problems
    for name in sorted(os.listdir(folder)):
        if not name.lower().endswith(".json") or name.startswith("_"):
            continue
        try:
            levels.append(load_level_file(os.path.join(folder, name), rng))
        except LevelFileError as error:
            problems.append(str(error))
    return levels, problems
