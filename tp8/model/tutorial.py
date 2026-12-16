"""TUTORIAL: a scenario stored in a file, read when the game starts and played as a demo.

  data/tutorial.json  ->  load_scenario()  ->  Scenario (steps of commands)  ->  TutorialRunner

COMMAND pattern: every action of the script is an object.
  Command (abstract)   start() once, then update() every frame until it says it is finished
  Concrete commands    Wait, Move, MoveTo, Aim, AimNearest, Shoot, SelectWeapon, SelectFiring,
                       PlaceMonster, PlaceReward
  Client               load_scenario() / parse_scenario(): reads the file and creates the commands
  Invoker              TutorialRunner: executes the commands of the current step, one after the other
  Receiver             the GameBoard and the Controls (what the script 'presses')

Two modes with the SAME file:
  demo      the script plays by itself and shows how to play
  practice  the script shows the same steps and waits until the player does each action
A new action is a new Command class and one line in COMMANDS: the runner is not modified."""
import json
import os
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
import pygame

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_SCENARIO = os.path.join(PROJECT_ROOT, "data", "tutorial.json")

DIRECTIONS = {"left": (-1, 0), "right": (1, 0), "up": (0, -1), "down": (0, 1),
              "up-left": (-1, -1), "up-right": (1, -1), "down-left": (-1, 1), "down-right": (1, 1)}


class ScenarioError(Exception):
    """The scenario file is missing or wrong (the message says where)."""


class Controls:
    """What the script 'presses' in a frame: the same three things the keyboard and the mouse give."""

    def __init__(self):
        self.move = pygame.Vector2(0, 0)
        self.aim = None
        self.fire = False


# ------------------------------------------------------------------ the commands
class Command(ABC):
    def start(self, runner):
        """Called once, when the command begins."""

    @abstractmethod
    def update(self, dt, runner):
        """Called every frame. Returns True when the command is finished."""


class Instant(Command):
    """Does its job at once."""

    def update(self, dt, runner):
        self.run(runner)
        return True

    @abstractmethod
    def run(self, runner):
        """The job."""


class Timed(Command):
    """Acts during some seconds."""

    def __init__(self, seconds):
        if seconds < 0:
            raise ValueError("'seconds' must not be negative")
        self.seconds = float(seconds)
        self._left = self.seconds

    def start(self, runner):
        self._left = self.seconds

    def update(self, dt, runner):
        self._left -= dt
        self.act(runner)
        return self._left <= 0

    def act(self, runner):
        """What is done in every frame."""


class Wait(Timed):
    """Do nothing (the player reads)."""


class Move(Timed):
    """Hold a direction (left, right, up, down or a diagonal like up-left)."""

    def __init__(self, direction, seconds):
        super().__init__(seconds)
        if direction not in DIRECTIONS:
            raise ValueError("unknown direction '%s' (known: %s)" % (direction, ", ".join(sorted(DIRECTIONS))))
        self.direction = direction

    def act(self, runner):
        runner.controls.move = pygame.Vector2(DIRECTIONS[self.direction])


class MoveTo(Command):
    """Walk to a place of the arena. x and y are fractions of the arena (0.5, 0.5 is the middle)."""

    def __init__(self, x, y, timeout=6.0):
        self.x, self.y, self.timeout = x, y, float(timeout)
        self._left = self.timeout

    def start(self, runner):
        self._left = self.timeout

    def update(self, dt, runner):
        self._left -= dt
        delta = runner.point(self.x, self.y) - runner.board.player.pos
        if delta.length() < 6 or self._left <= 0:
            return True
        runner.controls.move = delta.normalize()
        return False


class Aim(Instant):
    """Point the gun at a place of the arena (fractions)."""

    def __init__(self, x, y):
        self.x, self.y = x, y

    def run(self, runner):
        runner.aim_mode, runner.aim_point = "point", runner.point(self.x, self.y)


class AimNearest(Instant):
    """From now on, the gun follows the nearest monster."""

    def run(self, runner):
        runner.aim_mode = "nearest"


class Shoot(Timed):
    """Hold the trigger."""

    def act(self, runner):
        runner.controls.fire = True


class SelectWeapon(Instant):
    def __init__(self, index):
        self.index = index

    def run(self, runner):
        runner.board.player.select_weapon(self.index)


class SelectFiring(Instant):
    def __init__(self, index):
        self.index = index

    def run(self, runner):
        runner.board.player.set_firing(self.index)


class PlaceMonster(Instant):
    """Put a monster at a place (fractions). `speed` 0.5 makes it half as fast: calm for a lesson."""

    def __init__(self, monster, x, y, speed=1.0):
        self.monster, self.x, self.y, self.speed = monster, x, y, speed

    def run(self, runner):
        placed = runner.board.place_monster(self.monster, runner.point(self.x, self.y))
        if placed is not None:
            placed.speed *= self.speed


class PlaceReward(Instant):
    """Put a reward at a place (fractions): points, health, shield, speed, power or copies."""

    def __init__(self, kind, x, y):
        self.kind, self.x, self.y = kind, x, y

    def run(self, runner):
        runner.board.place_reward(self.kind, runner.point(self.x, self.y))


COMMANDS = {"wait": Wait, "move": Move, "move_to": MoveTo, "aim": Aim, "aim_nearest": AimNearest,
            "shoot": Shoot, "weapon": SelectWeapon, "firing": SelectFiring,
            "monster": PlaceMonster, "reward": PlaceReward}


# ----------------------------------------------------------- what the player must do (practice mode)
def snapshot(board):
    """The situation at the start of a step: the goals compare the game with it."""
    p = board.player
    return {"pos": pygame.Vector2(p.pos), "aim": pygame.Vector2(p.aim_point), "shots": board.shots_fired,
            "kills": board.kills, "pickups": board.pickups, "weapon": p.weapon_index, "firing": p.firing_index}


GOALS = {
    "continue": None,                                                    # the player presses Enter
    "move": lambda b, s: b.player.pos.distance_to(s["pos"]) >= 80,
    "aim": lambda b, s: b.player.aim_point.distance_to(s["aim"]) >= 60,
    "shoot": lambda b, s: b.shots_fired - s["shots"] >= 3,
    "kill": lambda b, s: b.kills - s["kills"] >= 1,
    "weapon": lambda b, s: b.player.weapon_index != s["weapon"],
    "firing": lambda b, s: b.player.firing_index != s["firing"],
    "pickup": lambda b, s: b.pickups - s["pickups"] >= 1,
}


# ------------------------------------------------------------------ the scenario (read from the file)
@dataclass
class Step:
    title: str
    text: str
    setup: list = field(default_factory=list)       # instant commands: what is placed on the field
    demo: list = field(default_factory=list)        # commands played in demo mode
    goal: str = "continue"                          # what the player must do in practice mode
    lead: float = 1.0                               # seconds to read before the demo acts
    hold: float = 1.0                               # seconds to look at the result


@dataclass
class Scenario:
    title: str
    steps: list
    end_text: str


def make_command(spec, where):
    if not isinstance(spec, dict) or "do" not in spec:
        raise ScenarioError("%s: every command needs a 'do' name" % where)
    args = dict(spec)
    name = args.pop("do")
    command_class = COMMANDS.get(name)
    if command_class is None:
        raise ScenarioError("%s: unknown command '%s' (known: %s)" % (where, name, ", ".join(sorted(COMMANDS))))
    try:
        return command_class(**args)
    except TypeError as error:
        raise ScenarioError("%s: wrong arguments for '%s' (%s)" % (where, name, error))
    except ValueError as error:
        raise ScenarioError("%s: %s" % (where, error))


def parse_scenario(data):
    if not isinstance(data, dict):
        raise ScenarioError("the scenario must be a JSON object")
    raw_steps = data.get("steps")
    if not isinstance(raw_steps, list) or not raw_steps:
        raise ScenarioError("the scenario needs a 'steps' list with at least one step")
    steps = []
    for number, raw in enumerate(raw_steps, 1):
        where = "step %d" % number
        if not isinstance(raw, dict) or not raw.get("title") or not raw.get("text"):
            raise ScenarioError("%s: a step needs a 'title' and a 'text'" % where)
        setup = [make_command(spec, where + " setup") for spec in raw.get("setup", [])]
        if not all(isinstance(command, Instant) for command in setup):
            raise ScenarioError("%s: the 'setup' commands must be instant (no wait, move, move_to or shoot)" % where)
        demo = [make_command(spec, where + " demo") for spec in raw.get("demo", [])]
        goal = raw.get("goal", "continue")
        if goal not in GOALS:
            raise ScenarioError("%s: unknown goal '%s' (known: %s)" % (where, goal, ", ".join(sorted(GOALS))))
        try:
            lead, hold = float(raw.get("lead", 1.0)), float(raw.get("hold", 1.0))
        except (TypeError, ValueError):
            raise ScenarioError("%s: 'lead' and 'hold' must be numbers of seconds" % where)
        steps.append(Step(raw["title"], raw["text"], setup, demo, goal, lead, hold))
    return Scenario(data.get("title", "Tutorial"), steps, data.get("end_text", "You are ready to play!"))


def load_scenario(path=DEFAULT_SCENARIO):
    """Read the scenario file. Raises ScenarioError with a clear message if it cannot be used."""
    try:
        with open(path, encoding="utf-8") as scenario_file:
            data = json.load(scenario_file)
    except FileNotFoundError:
        raise ScenarioError("tutorial file not found: %s" % path)
    except json.JSONDecodeError as error:
        raise ScenarioError("tutorial file is not valid JSON (line %d): %s" % (error.lineno, error.msg))
    return parse_scenario(data)


# ------------------------------------------------------------------ the invoker
class TutorialRunner:
    """Plays a scenario on a board. Each frame: update(dt), then give runner.controls to the board."""
    SAFE_HEALTH = 50                 # the tutorial never lets the player die
    PRAISE_TIME = 1.2                # seconds of 'Well done!' before the next step (practice)

    def __init__(self, scenario, board, mode="demo"):
        self.scenario, self.board, self.mode = scenario, board, mode
        self.controls = Controls()
        self.index = 0
        self.finished = False
        self.goal_reached = False
        self.aim_mode = "point"
        self.aim_point = pygame.Vector2(0, 0)
        self.baseline = {}
        self._queue, self._current, self._praise = [], None, 0.0
        self._begin_step(0)

    # ---- what the view shows
    @property
    def step(self):
        return None if self.finished else self.scenario.steps[self.index]

    @property
    def step_count(self):
        return len(self.scenario.steps)

    @property
    def title(self):
        return self.scenario.title if self.finished else self.step.title

    @property
    def caption(self):
        return self.scenario.end_text if self.finished else self.step.text

    def point(self, x, y):
        """A place of the arena from fractions: (0.5, 0.5) is the middle."""
        return pygame.Vector2(x * self.board.width, y * self.board.height)

    # ---- moving through the steps
    def next_step(self):
        if not self.finished:
            self._begin_step(self.index + 1)

    def set_mode(self, mode):
        """Switch between 'demo' and 'practice': the current step starts again in the new mode."""
        if mode not in ("demo", "practice"):
            raise ValueError("mode must be 'demo' or 'practice'")
        self.mode = mode
        if not self.finished:
            self._begin_step(self.index)

    def _begin_step(self, index):
        self.index = index
        self.goal_reached, self._praise = False, 0.0
        self._queue, self._current = [], None
        self.board.reset_stage()                                   # an empty field and a fresh player
        center = self.board.player.pos
        self.aim_mode, self.aim_point = "point", pygame.Vector2(center.x + 200, center.y)
        if index >= len(self.scenario.steps):
            self.finished = True
            return
        self.finished = False
        step = self.scenario.steps[index]
        for command in step.setup:
            command.start(self)
            command.update(0.0, self)
        self.baseline = snapshot(self.board)
        if self.mode == "demo":
            self._queue = [Wait(step.lead)] + list(step.demo) + [Wait(step.hold)]
            self._advance()

    def _advance(self):
        self._current = self._queue.pop(0) if self._queue else None
        if self._current is not None:
            self._current.start(self)

    # ---- every frame
    def update(self, dt):
        self.controls.move = pygame.Vector2(0, 0)
        self.controls.fire = False
        player = self.board.player
        if player.health < self.SAFE_HEALTH:
            player.heal(self.SAFE_HEALTH - player.health)
        if not self.finished:
            if self.mode == "demo":
                self._run_demo(dt)
            else:
                self._run_practice(dt)
        self.controls.aim = self._aim_target()

    def _run_demo(self, dt):
        left = dt
        while self._current is not None:
            finished = self._current.update(left, self)
            left = 0.0
            if not finished:
                return
            self._advance()
        self.next_step()                                           # every command of the step is done

    def _run_practice(self, dt):
        if self.goal_reached:
            self._praise -= dt
            if self._praise <= 0:
                self.next_step()
            return
        goal = GOALS[self.step.goal]
        if goal is not None and goal(self.board, self.baseline):
            self.goal_reached, self._praise = True, self.PRAISE_TIME

    def _aim_target(self):
        if self.aim_mode == "nearest" and self.board.monsters:
            here = self.board.player.pos
            return min(self.board.monsters, key=lambda m: m.pos.distance_to(here)).pos
        return self.aim_point
