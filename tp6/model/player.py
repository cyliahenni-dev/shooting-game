import pygame
from model.game_object import GameObject, direction
from model.bullet import Bullet
from model.firing import default_firing_strategies
from model.weapons import default_weapons
import settings as cfg


class Player(GameObject):
    def __init__(self, pos, weapons=None, firing_modes=None):
        super().__init__(pos, cfg.PLAYER_RADIUS)
        self.speed = cfg.PLAYER_SPEED
        self.health = self.max_health = cfg.PLAYER_HEALTH
        self.weapons = list(weapons) if weapons else default_weapons()     # given by the world
        self._selected = 0
        self.firing_modes = list(firing_modes) if firing_modes else default_firing_strategies()
        self._firing = 0                     # index of the strategy in use
        self._queue = []                     # bullets of a burst waiting for their turn
        self.score = 0
        self._cooldown = 0.0                 # private: time before next shot
        self.aim_point = pygame.Vector2(pos) + (1, 0)

    @property
    def is_alive(self):
        return self.health > 0

    @property
    def weapon(self):
        """The weapon in use."""
        return self.weapons[self._selected]

    @property
    def firing(self):
        """The firing strategy in use (single shot, burst fire...)."""
        return self.firing_modes[self._firing]

    def next_firing(self):
        """Change the way of shooting: the next strategy, and back to the first one after the last."""
        self._firing = (self._firing + 1) % len(self.firing_modes)

    def set_firing(self, index):
        if 0 <= index < len(self.firing_modes):
            self._firing = index

    is_copy = False                  # a copy made by a power-up is a Player too (see player_group.py)
    copies_remaining = 0.0           # seconds left for the copies: none for a player alone

    def members(self):
        """The players this object stands for: just itself (a group gives each of its members)."""
        return [self]

    @property
    def weapon_index(self):
        return self._selected

    @property
    def firing_index(self):
        return self._firing

    @property
    def health_ratio(self):
        return self.health / self.max_health

    def active_abilities(self):
        """The temporary abilities around the player: none for the plain player."""
        return []

    def set_weapons(self, weapons):
        """New weapons (a new world). The selected slot is kept."""
        self.weapons = list(weapons)
        self._selected = min(self._selected, len(self.weapons) - 1)

    def select_weapon(self, index):
        if 0 <= index < len(self.weapons):
            self._selected = index

    def aim(self, target):
        self.aim_point = pygame.Vector2(target)

    def move(self, move_dir, dt, width, height):
        """move_dir: vector built from the keys; the player stays in the area."""
        d = pygame.Vector2(move_dir)
        if d.length() > 0:
            self.pos += d.normalize() * self.speed * dt
        self.pos.x = max(self.radius, min(width - self.radius, self.pos.x))
        self.pos.y = max(self.radius, min(height - self.radius, self.pos.y))

    def shoot(self):
        """Pull the trigger. The firing strategy decides how many bullets, in which directions and when.
        Returns the bullets fired right now (a list, empty while reloading)."""
        if self._cooldown > 0:
            return []
        weapon = self.weapon
        self._cooldown = self.firing.cooldown(weapon)
        fired = []
        for shot in self.firing.volley(direction(self.pos, self.aim_point)):
            if shot.delay <= 0:
                fired.append(self._bullet(shot.direction, weapon, shot.damage_factor))
            else:
                self._queue.append([shot.delay, shot.direction, weapon, shot.damage_factor])
        return fired

    def _bullet(self, aim, weapon, damage_factor):
        return Bullet(self.pos, aim, round(weapon.damage * damage_factor, 1), weapon.damage_type)

    def take_damage(self, amount, member=None):
        """`member` tells which player of a group was hit; a single player ignores it."""
        self.health = max(0, self.health - amount)

    def heal(self, amount):
        self.health = min(self.max_health, self.health + amount)

    def update(self, dt):
        """Cool down the weapon. Returns the bullets of a burst that are due now."""
        self._cooldown = max(0.0, self._cooldown - dt)
        due, waiting = [], []
        for item in self._queue:
            item[0] -= dt
            (due if item[0] <= 0 else waiting).append(item)
        self._queue = waiting
        return [self._bullet(aim, weapon, factor) for _, aim, weapon, factor in due]
