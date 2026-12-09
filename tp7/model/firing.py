"""STRATEGY pattern: the WAY the player shoots is a strategy that can be changed at any time.

  Strategy (abstract)   FiringStrategy      volley() and cooldown()
  Concrete strategies   SingleShot, BurstFire, RapidFire, CircularFire
  Context               Player              holds the current strategy and delegates the shooting to it

The weapon decides WHAT is fired (damage type, damage, delay); the strategy decides HOW:
how many bullets, in which directions, when, and how long to wait before the next trigger.
To add a method of shooting, write a new FiringStrategy: the Player is not modified."""
import math
from abc import ABC, abstractmethod
from collections import namedtuple
import pygame

# one bullet of a volley: seconds to wait, direction, and the share of the weapon's damage
Shot = namedtuple("Shot", "delay direction damage_factor")


class FiringStrategy(ABC):
    name = "Firing method"

    @abstractmethod
    def volley(self, aim):
        """The shots fired when the trigger is pulled. `aim` is the unit vector toward the target."""

    @abstractmethod
    def cooldown(self, weapon):
        """Seconds before the trigger works again."""


class SingleShot(FiringStrategy):
    """One bullet, at the pace of the weapon."""
    name = "Single shot"

    def volley(self, aim):
        return [Shot(0.0, aim, 1.0)]

    def cooldown(self, weapon):
        return weapon.delay


class BurstFire(FiringStrategy):
    """Three quick bullets, then a pause."""
    name = "Burst fire"
    SHOTS = 3
    GAP = 0.08                     # seconds between the bullets of a burst

    def volley(self, aim):
        return [Shot(i * self.GAP, aim, 0.85) for i in range(self.SHOTS)]

    def cooldown(self, weapon):
        return weapon.delay * 2.2


class RapidFire(FiringStrategy):
    """A stream of weaker bullets."""
    name = "Rapid fire"

    def volley(self, aim):
        return [Shot(0.0, aim, 0.5)]

    def cooldown(self, weapon):
        return weapon.delay * 0.4


class CircularFire(FiringStrategy):
    """A ring of bullets in every direction: the player is never surrounded."""
    name = "Circular fire"
    BULLETS = 12

    def volley(self, aim):
        start = math.atan2(aim.y, aim.x)
        return [Shot(0.0, pygame.Vector2(math.cos(start + 2 * math.pi * i / self.BULLETS),
                                         math.sin(start + 2 * math.pi * i / self.BULLETS)), 0.6)
                for i in range(self.BULLETS)]

    def cooldown(self, weapon):
        return weapon.delay * 2.5


def default_firing_strategies():
    """The methods of shooting the player can choose from, in the order of the key."""
    return [SingleShot(), BurstFire(), RapidFire(), CircularFire()]
