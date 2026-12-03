"""COMPOSITE pattern: the player and its copies are used as ONE player or as separate players.

  Component   the player interface: move(), aim(), shoot(), update(), take_damage(), members()...
  Leaf        Player (the real player, and each copy, which is a Player too)
  Composite   PlayerGroup   a leader and its copies; it has the same interface as a Player

As a single player: the whole game uses `board.player` as before. Moving, aiming, changing the
weapon or the firing method and shooting are sent to every member, so the copies move and shoot
together (a group of four shoots four bullets).
As individual players: members() gives each one, so a monster that touches a copy, or an enemy
shot that hits it, hurts that copy only, and a copy that dies leaves the group.
The group can be wrapped by the temporary abilities (Decorator) like any player."""
import pygame
from model.player import Player
from model.player_abilities import PlayerDecorator, strip_expired
import settings as cfg


class PlayerGroup:
    duration = 60.0              # seconds: the copies stay for one minute
    COPY_HEALTH = 50
    COPY_DAMAGE = 0.5            # a copy hits half as hard as the player
    COPY_DISTANCE = 52           # pixels between the player and each copy

    def __init__(self, leader, count=3):
        object.__setattr__(self, "leader", leader)
        object.__setattr__(self, "copies", [])
        object.__setattr__(self, "remaining", float(self.duration))
        object.__setattr__(self, "count", count)
        for index in range(count):
            self.copies.append(self._make_copy(index, count))
        self._arrange(cfg.WIDTH, cfg.HEIGHT)

    # ---- transparent: what the group does not define is the business of the leader
    def __getattr__(self, name):
        if name == "leader":
            raise AttributeError(name)
        return getattr(self.leader, name)

    def __setattr__(self, name, value):
        if name in ("leader", "copies", "remaining", "count"):
            object.__setattr__(self, name, value)
        else:
            setattr(self.leader, name, value)                     # for example: player.score += 10

    def _make_copy(self, index, count):
        leader = self.leader
        copy = Player(leader.pos, weapons=leader.weapons, firing_modes=leader.firing_modes)
        copy.select_weapon(leader.weapon_index)
        copy.set_firing(leader.firing_index)
        copy.health = copy.max_health = self.COPY_HEALTH
        copy.is_copy = True
        copy.offset = pygame.Vector2(self.COPY_DISTANCE, 0).rotate(360 * index / count - 90)
        return copy

    def _arrange(self, width, height):
        """Put every copy back at its place around the leader (inside the arena)."""
        for copy in self.copies:
            copy.pos = self.leader.pos + copy.offset
            copy.pos.x = max(copy.radius, min(width - copy.radius, copy.pos.x))
            copy.pos.y = max(copy.radius, min(height - copy.radius, copy.pos.y))

    def _weaker(self, bullets):
        for bullet in bullets:
            bullet.damage = round(bullet.damage * self.COPY_DAMAGE, 1)
        return bullets

    # ---- the group as INDIVIDUAL players
    def members(self):
        """The leader and each copy, one by one."""
        return [self.leader] + list(self.copies)

    def take_damage(self, amount, member=None):
        """Damage to one member (a monster touched it) or, by default, to the leader."""
        (member or self.leader).take_damage(amount)

    # ---- the group as a SINGLE player: every operation goes to every member
    def move(self, move_dir, dt, width, height):
        self.leader.move(move_dir, dt, width, height)
        self._arrange(width, height)                             # the copies follow, in formation

    def aim(self, target):
        for member in self.members():
            member.aim(target)

    def select_weapon(self, index):
        for member in self.members():
            member.select_weapon(index)

    def set_weapons(self, weapons):
        for member in self.members():
            member.set_weapons(weapons)

    def next_firing(self):
        for member in self.members():
            member.next_firing()

    def set_firing(self, index):
        for member in self.members():
            member.set_firing(index)

    def shoot(self):
        fired = self.leader.shoot()
        for copy in self.copies:
            fired += self._weaker(copy.shoot())
        return fired

    def update(self, dt):
        """Cool down every weapon, count the minute, and send away the copies that died or ran out of time."""
        self.remaining -= dt
        fired = self.leader.update(dt)
        for copy in self.copies:
            fired += self._weaker(copy.update(dt))
        self.copies = [c for c in self.copies if c.health > 0 and not self.expired]
        return fired

    # ---- life of the copies
    @property
    def expired(self):
        return self.remaining <= 0

    @property
    def copies_remaining(self):
        return max(0.0, self.remaining) if self.copies else 0.0

    def refresh(self):
        """Picked up again: the minute starts over and the lost copies come back."""
        self.remaining = float(self.duration)
        for index in range(len(self.copies), self.count):
            self.copies.append(self._make_copy(index, self.count))
        self._arrange(cfg.WIDTH, cfg.HEIGHT)

    def active_abilities(self):
        return []


def _innermost(player):
    """The object at the bottom of a chain of abilities, and the ability around it (or None)."""
    parent, node = None, player
    while isinstance(node, PlayerDecorator):
        parent, node = node, node.inner
    return parent, node


def with_copies(player, count=3):
    """The player with copies. The group goes INSIDE the abilities, so they protect the copies too."""
    parent, node = _innermost(player)
    if isinstance(node, PlayerGroup):
        node.refresh()
        return player
    group = PlayerGroup(node, count)
    if parent is None:
        return group
    parent.inner = group
    return player


def settle(player):
    """The player without what ran out: the finished abilities, and the group when no copy is left."""
    player = strip_expired(player)
    parent, node = _innermost(player)
    if isinstance(node, PlayerGroup) and not node.copies:
        if parent is None:
            return node.leader
        parent.inner = node.leader
    return player
